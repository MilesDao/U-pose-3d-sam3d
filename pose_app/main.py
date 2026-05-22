import os
import sys
import uuid
import time
import threading
import subprocess
import json
import concurrent.futures
from typing import List, Optional, Dict
import numpy as np

from fastapi import FastAPI, Request, Form, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

# Add rtm_3d to path
sys.path.append("/home/team_cv/lam/rtm_3d")

app = FastAPI()

# Setup directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")
STATIC_DIR = os.path.join(BASE_DIR, "static")

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))

# Simple job cache in memory
jobs = {}

def run_model(video_path: str, output_root: str, job_id: str, vid_type: str, device: str = "cuda:1", model_complexity: int = 3):
    """Run the 3D pose estimator and stream output for progress tracking."""
    # Ensure we use the exact virtual environment python that has the right optimizations 
    # instead of whatever system python Uvicorn was launched with.
    env_python = "/home/team_cv/lam/rtm_3d/rtm_env/bin/python"
    
    if model_complexity == 3:
        cmd = [
            env_python,
            os.path.join("/home/team_cv/lam/rtm_3d", "run_rtm3d_demo.py"),
            "--input", video_path,
            "--output-root", output_root,
            "--save-predictions",
            "--no-vis",
            "--device", device
        ]
    else:
        cmd = [
            env_python,
            os.path.join(BASE_DIR, "run_mediapipe.py"),
            "--input", video_path,
            "--output-root", output_root,
            "--complexity", str(model_complexity)
        ]
    
    # Run with Popen to read stdout in real-time, injecting the correct PYTHONPATH
    run_env = os.environ.copy()
    run_env["PYTHONPATH"] = f"/home/team_cv/lam/rtm_3d:/home/team_cv/lam/rtm_3d/mmpose:/home/team_cv/lam/rtm_3d/mmpose/projects/rtmpose3d:{run_env.get('PYTHONPATH', '')}"
    
    process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=run_env)
    
    for line in process.stdout:
        # Search for our custom print hook: FRAME_PROGRESS:idx/total
        if "FRAME_PROGRESS:" in line:
            parts = line.split("FRAME_PROGRESS:")[1].split("/")
            if len(parts) == 2:
                try:
                    curr = int(parts[0])
                    tot = int(parts[1])
                    if tot > 0:
                        pct = int((curr / tot) * 100)
                        # Initialize tracking if not present
                        if "progress_detail" not in jobs[job_id]:
                            jobs[job_id]["progress_detail"] = {}
                        jobs[job_id]["progress_detail"][vid_type] = pct
                except ValueError:
                    pass
                    
    process.wait()
    if process.returncode != 0:
        raise RuntimeError(f"MMpose process failed for {video_path}")
    
    # Expected JSON file
    base_name = os.path.splitext(os.path.basename(video_path))[0]
    json_path = os.path.join(output_root, f"results_{base_name}.json")
    
    return json_path, video_path
    
def run_delayed_rendering(job_id, ref_json, exam_json, ref_orig_vid, exam_orig_vid, output_root):
    """Render videos in the background after inference is complete."""
    try:
        # 1. Background 3D Overlay Generation is disabled in favor of frontend rendering.
        jobs[job_id]["overlay_video"] = None
        
        # 2. Transcode original reference video for web preview
        ref_base = os.path.splitext(os.path.basename(ref_orig_vid))[0]
        ref_web = os.path.join(output_root, f"{ref_base}_web.mp4")
        if not os.path.exists(ref_web):
            ffmpeg_ref = [
                "ffmpeg", "-y", "-i", ref_orig_vid,
                "-vcodec", "h264_nvenc", "-acodec", "aac", ref_web
            ]
            subprocess.run(ffmpeg_ref, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        jobs[job_id]["ref_url"] = f"/outputs/{os.path.basename(ref_web)}"

        # 3. Transcode original exam video for web preview (Fast-ish)
        exam_base = os.path.splitext(os.path.basename(exam_orig_vid))[0]
        exam_web = os.path.join(output_root, f"{exam_base}_web.mp4")
        ffmpeg_exam = [
            "ffmpeg", "-y", "-i", exam_orig_vid,
            "-vcodec", "h264_nvenc", "-acodec", "aac", exam_web
        ]
        subprocess.run(ffmpeg_exam, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        jobs[job_id]["output_video"] = f"/outputs/{os.path.basename(exam_web)}"
        
    except Exception as e:
        print(f"Background rendering failed: {e}")

def load_keypoints_from_json(json_path: str) -> List[np.ndarray]:
    """Parse output JSON to get keypoints per frame (assuming 1 person)."""
    with open(json_path, 'r') as f:
        data = json.load(f)
        
    is_mp = data.get("model") == "mediapipe"
    num_kpts = 33 if is_mp else 133
        
    frames_kpts = []
    for frame_info in data.get('instance_info', []):
        instances = frame_info.get('instances', [])
        if len(instances) > 0:
            kpts = np.array(instances[0]['keypoints'])
            frames_kpts.append(kpts)
        else:
            # Empty array for no detections
            if len(frames_kpts) > 0:
                frames_kpts.append(frames_kpts[-1]) # copy previous
            else:
                frames_kpts.append(np.zeros((num_kpts, 3)))
    return frames_kpts

def run_inference(job_id: str, ref_video: str, exam_videos: List[str], use_cpu: bool = False):
    try:
        jobs[job_id]["progress_detail"] = {} 
        videos_to_process = [(ref_video, "Reference")] + [(vid, f"Exam {i+1}") for i, vid in enumerate(exam_videos)]
        results = {}
        
        # Max workers for parallel execution. CPU can handle more threads, GPUs distribute across available devices (assuming 2 GPUs).
        model_complexity = jobs.get(job_id, {}).get("model_complexity", 3)
        max_workers = 4 if use_cpu else 2
        
        # Process videos in parallel
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_vid = {}
            for i, (vid, vtype) in enumerate(videos_to_process):
                # Dynamically assign device: 'cpu' if requested, else balance between 'cuda:0' and 'cuda:1'
                device = "cpu" if use_cpu else f"cuda:{i % 2}"
                future = executor.submit(run_model, vid, OUTPUT_DIR, job_id, vtype, device, model_complexity)
                future_to_vid[future] = vid
                
            for future in concurrent.futures.as_completed(future_to_vid):
                vid = future_to_vid[future]
                res_json, res_mp4 = future.result()
                results[vid] = (res_json, res_mp4)
                
        # Extract Reference
        ref_json, _ = results[ref_video]
        
        # Extract Exam (using first video for the visualization by default)
        exam_vid = exam_videos[0] if exam_videos else None
        if not exam_vid:
            raise ValueError("No exam video provided.")
            
        exam_json, _ = results[exam_vid]
        
        # PASS 2: Save metadata for frontend computation
        jobs[job_id]["status"] = "completed"
        jobs[job_id]["ref_json_path"] = ref_json
        jobs[job_id]["exam_json_path"] = exam_json
        jobs[job_id]["overlay_video"] = None  # Not ready yet
        jobs[job_id]["output_video"] = None   # Not ready yet
        
        # PASS 3: Launch Background Rendering
        render_thread = threading.Thread(
            target=run_delayed_rendering, 
            args=(job_id, ref_json, exam_json, ref_video, exam_vid, OUTPUT_DIR)
        )
        render_thread.start()
        
    except Exception as e:
        jobs[job_id]["status"] = "failed"
        jobs[job_id]["error"] = str(e)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "state": "upload"})


@app.post("/upload", response_class=HTMLResponse)
async def upload(
    request: Request,
    reference_video: UploadFile = File(...),
    camera_mode: str = Form(...),
    model_complexity: int = Form(3),
    exam_video_single: Optional[UploadFile] = File(None),
    exam_video_multi: Optional[List[UploadFile]] = File(None)
):
    job_id = str(uuid.uuid4())
    
    # Save reference
    ref_path = os.path.join(UPLOAD_DIR, f"{job_id}_ref.mp4")
    with open(ref_path, "wb") as f:
        f.write(await reference_video.read())
        
    exam_paths = []
    if camera_mode == "single" and exam_video_single is not None:
        p = os.path.join(UPLOAD_DIR, f"{job_id}_exam_1.mp4")
        with open(p, "wb") as f:
            f.write(await exam_video_single.read())
        exam_paths.append(p)
    elif camera_mode == "multi" and exam_video_multi is not None:
        for i, ev in enumerate(exam_video_multi):
            p = os.path.join(UPLOAD_DIR, f"{job_id}_exam_{i}.mp4")
            with open(p, "wb") as f:
                f.write(await ev.read())
            exam_paths.append(p)
            
    ref_url = f"/uploads/{os.path.basename(ref_path)}"
    exam_urls = [f"/uploads/{os.path.basename(p)}" for p in exam_paths]
            
    # Check if user requested CPU mode
    use_cpu = request.query_params.get("cpu", "false").lower() == "true"
    
    jobs[job_id] = {
        "status": "processing",
        "progress": 0,
        "ref_url": ref_url,
        "exam_urls": exam_urls,
        "mode": camera_mode,
        "use_cpu": use_cpu,
        "model_complexity": model_complexity
    }
    
    # Run long running task in thread (Parallel enabled)
    thread = threading.Thread(target=run_inference, args=(job_id, ref_path, exam_paths, use_cpu))
    thread.start()
    
    # Render loading state
    return templates.TemplateResponse("index.html", {
        "request": request, 
        "state": "loading",
        "job_id": job_id,
        "ref_url": ref_url,
        "exam_urls": exam_urls,
        "mode": camera_mode
    })

@app.get("/status/{job_id}", response_class=HTMLResponse)
async def status(request: Request, job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
        
    if job["status"] == "processing":
        # Calculate total progress
        detail = job.get("progress_detail", {})
        if len(detail) > 0:
            avg_progress = sum(detail.values()) // len(detail)
        else:
            avg_progress = 0
        return templates.TemplateResponse("index.html", {
            "request": request, 
            "state": "loading",
            "job_id": job_id, 
            "progress": avg_progress, 
            "detail": detail,
            "ref_url": job["ref_url"],
            "exam_urls": job["exam_urls"],
            "mode": job["mode"]
        })
    elif job["status"] == "completed":
        return templates.TemplateResponse("index.html", {
            "request": request,
            "state": "result",
            "job_id": job_id,
            "ref_url": job["ref_url"],
            "exam_urls": job["exam_urls"],
            "mode": job["mode"],
            "overlay_video": job.get("overlay_video"),
            "output_video": job.get("output_video")
        })
    else:
        return HTMLResponse(f"<h2>Error processing job</h2><p>{job.get('error', 'Unknown Error')}</p>")

@app.get("/status_v2/{job_id}", response_class=HTMLResponse)
async def status_v2(request: Request, job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
        
    if job["status"] == "processing":
        # reuse existing loading logic for simplicity, or just redirect
        return await status(request, job_id)
    elif job["status"] == "completed":
        return templates.TemplateResponse("index_optimized.html", {
            "request": request,
            "state": "result",
            "job_id": job_id,
            "ref_url": job["ref_url"],
            "exam_urls": job["exam_urls"],
            "mode": job["mode"],
            "overlay_video": job.get("overlay_video"),
            "output_video": job.get("output_video")
        })
    else:
        return HTMLResponse(f"<h2>Error processing job</h2><p>{job.get('error', 'Unknown Error')}</p>")

from pose_app.pose_utils import preprocess_poses

RTM_LINKS = [
    (15, 13), (13, 11), (16, 14), (14, 12), (11, 12), (5, 11), (6, 12), (5, 6), (5, 7), (6, 8),
    (7, 9), (8, 10), (1, 2), (0, 1), (0, 2), (1, 3), (2, 4), (3, 5), (4, 6), (15, 17),
    (15, 18), (15, 19), (16, 20), (16, 21), (16, 22), (91, 92), (92, 93), (93, 94), (94, 95), (91, 96),
    (96, 97), (97, 98), (98, 99), (91, 100), (100, 101), (101, 102), (102, 103), (91, 104), (104, 105), (105, 106),
    (106, 107), (91, 108), (108, 109), (109, 110), (110, 111), (112, 113), (113, 114), (114, 115), (115, 116), (112, 117),
    (117, 118), (118, 119), (119, 120), (112, 121), (121, 122), (122, 123), (123, 124), (112, 125), (125, 126), (126, 127),
    (127, 128), (112, 129), (129, 130), (130, 131), (131, 132)
]
MP_LINKS = [
    (11, 13), (13, 15), (15, 17), (15, 19), (15, 21), (12, 14), (14, 16), (16, 18), (16, 20), (16, 22), (11, 12), (23, 24), (11, 23), (12, 24), (23, 25), (25, 27), (27, 29), (29, 31), (24, 26), (26, 28), (28, 30), (30, 32), (0, 1), (1, 2), (2, 3), (0, 4), (4, 5), (5, 6)
]

@app.get("/api/results/{job_id}", response_class=JSONResponse)
async def api_results(job_id: str):
    job = jobs.get(job_id)
    if not job or job.get("status") != "completed":
        raise HTTPException(status_code=404, detail="Job not ready or not found")
        
    try:
        ref_kpts = load_keypoints_from_json(job["ref_json_path"])
        exam_kpts = load_keypoints_from_json(job["exam_json_path"])
        
        is_mp = len(ref_kpts[0]) < 50
        links = MP_LINKS if is_mp else RTM_LINKS
        
        # Preprocess everything in the backend: alignment, errors, and list conversion
        results = preprocess_poses(ref_kpts, exam_kpts, links)
        return results
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/status/{job_id}", response_class=JSONResponse)
async def api_status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    # Return minimal data for polling
    data = {
        "status": job["status"],
        "progress_detail": job.get("progress_detail", {})
    }
    
    if job["status"] == "completed":
        data.update({
            "overlay_video": job.get("overlay_video"),
            "output_video": job.get("output_video")
        })
        
    return data
