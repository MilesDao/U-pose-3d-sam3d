import os
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import argparse
import subprocess
from mpl_toolkits.mplot3d import Axes3D
import cv2

# RTMPose-3D H3WB skeleton links (0-64), converted to python list of tuples
skeleton_links = [
    (15, 13), (13, 11), (16, 14), (14, 12), (11, 12), (5, 11), (6, 12), (5, 6), (5, 7), (6, 8),
    (7, 9), (8, 10), (1, 2), (0, 1), (0, 2), (1, 3), (2, 4), (3, 5), (4, 6), (15, 17),
    (15, 18), (15, 19), (16, 20), (16, 21), (16, 22), (91, 92), (92, 93), (93, 94), (94, 95), (91, 96),
    (96, 97), (97, 98), (98, 99), (91, 100), (100, 101), (101, 102), (102, 103), (91, 104), (104, 105), (105, 106),
    (106, 107), (91, 108), (108, 109), (109, 110), (110, 111), (112, 113), (113, 114), (114, 115), (115, 116), (112, 117),
    (117, 118), (118, 119), (119, 120), (112, 121), (121, 122), (122, 123), (123, 124), (112, 125), (125, 126), (126, 127),
    (127, 128), (112, 129), (129, 130), (130, 131), (131, 132)
]

def load_keypoints_from_json(json_path):
    if not os.path.exists(json_path):
        return np.array([])
    with open(json_path, 'r') as f:
        data = json.load(f)
    frames_kpts = []
    
    # RTMPose3D outputs a dict with 'instance_info', containing frames.
    if isinstance(data, dict) and 'instance_info' in data:
        frames_data = data['instance_info']
    else:
        frames_data = data if isinstance(data, list) else []
        
    for frame in frames_data:
        instances = frame.get('instances', [])
        if instances and len(instances[0].get('keypoints', [])) > 0:
            frames_kpts.append(np.array(instances[0]['keypoints']))
        else:
            if frames_kpts:
                frames_kpts.append(frames_kpts[-1])
            else:
                frames_kpts.append(np.zeros((133, 3)))
    return np.array(frames_kpts)

def align_skeleton(kpts):
    if len(kpts) > 12 and np.any(kpts[11]) and np.any(kpts[12]):
        root = (kpts[11] + kpts[12]) / 2.0
    elif len(kpts) > 0 and np.any(kpts[0]):
        root = kpts[0]
    else:
        root = np.array([0, 0, 0])
    return kpts - root

def render_comparison_video(ref_json, exam_json, output_mp4):
    ref_kpts = load_keypoints_from_json(ref_json)
    exam_kpts = load_keypoints_from_json(exam_json)
    
    if len(ref_kpts) == 0 or len(exam_kpts) == 0:
        print("Missing keypoints data.")
        return
        
    num_frames = min(len(ref_kpts), len(exam_kpts))
    
    ref_aligned = [align_skeleton(k) for k in ref_kpts[:num_frames]]
    exam_aligned = [align_skeleton(k) for k in exam_kpts[:num_frames]]
    
    fig = plt.figure(figsize=(10, 10))
    ax = fig.add_subplot(111, projection='3d')
    ax.view_init(elev=20, azim=45)
    
    # Setup video writer using OpenCV
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out_video = None
    
    # Compute bounds
    all_x = [kpt[:,0] for kpt in ref_aligned + exam_aligned]
    all_y = [kpt[:,1] for kpt in ref_aligned + exam_aligned]
    all_z = [kpt[:,2] for kpt in ref_aligned + exam_aligned]
    
    min_x, max_x = np.min(all_x), np.max(all_x)
    min_y, max_y = np.min(all_y), np.max(all_y)
    min_z, max_z = np.min(all_z), np.max(all_z)
    
    # We want a cubic bounding box so the aspect ratio is 1:1:1
    max_range = np.array([max_x-min_x, max_y-min_y, max_z-min_z]).max() / 2.0
    mid_x = (max_x+min_x) * 0.5
    mid_y = (max_y+min_y) * 0.5
    mid_z = (max_z+min_z) * 0.5
    
    print(f"Rendering {num_frames} frames...")
    
    # Initialize lines
    lines_ref = []
    lines_exam = []
    for _ in skeleton_links:
        line_r, = ax.plot([], [], [], color='blue', linewidth=2, alpha=0.7)
        lines_ref.append(line_r)
        
        line_e, = ax.plot([], [], [], color='red', linewidth=2, alpha=0.8)
        lines_exam.append(line_e)
    
    # Configure axes once
    ax.set_xlim(mid_x - max_range, mid_x + max_range)
    ax.set_ylim(mid_y - max_range, mid_y + max_range)
    ax.set_zlim(mid_z - max_range, mid_z + max_range)
    ax.set_xticklabels([])
    ax.set_yticklabels([])
    ax.set_zticklabels([])
    ax.set_title("3D Pose Comparison", fontsize=16)

    for f in range(num_frames):
        # Update Reference (Blue)
        kpts_ref = ref_aligned[f]
        for idx, (u, v) in enumerate(skeleton_links):
            if u < len(kpts_ref) and v < len(kpts_ref):
                lines_ref[idx].set_data_3d(
                    [kpts_ref[u, 0], kpts_ref[v, 0]],
                    [kpts_ref[u, 1], kpts_ref[v, 1]],
                    [kpts_ref[u, 2], kpts_ref[v, 2]]
                )
            else:
                lines_ref[idx].set_data_3d([], [], [])
                        
        # Update Exam (Red)
        kpts_exam = exam_aligned[f]
        for idx, (u, v) in enumerate(skeleton_links):
            if u < len(kpts_exam) and v < len(kpts_exam):
                lines_exam[idx].set_data_3d(
                    [kpts_exam[u, 0], kpts_exam[v, 0]],
                    [kpts_exam[u, 1], kpts_exam[v, 1]],
                    [kpts_exam[u, 2], kpts_exam[v, 2]]
                )
            else:
                lines_exam[idx].set_data_3d([], [], [])
                        
        fig.canvas.draw()
        img = np.asarray(fig.canvas.buffer_rgba())
        img_bgr = cv2.cvtColor(img[:, :, :3], cv2.COLOR_RGB2BGR)
        
        if out_video is None:
            h, w = img_bgr.shape[:2]
            out_video = cv2.VideoWriter(output_mp4, fourcc, 30.0, (w, h))
            
        out_video.write(img_bgr)
        print(f"Frame {f+1}/{num_frames}", end='\r')
        
    if out_video is not None:
        out_video.release()
    plt.close(fig)
    print(f"\nSaved overlaid video to {output_mp4}")
    
    # Transcode to H264 for web playback
    temp_mp4 = output_mp4.replace(".mp4", "_temp.mp4")
    os.rename(output_mp4, temp_mp4)
    subprocess.run([
        "ffmpeg", "-y", "-i", temp_mp4,
        "-vcodec", "libx264", "-acodec", "aac",
        output_mp4
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.remove(temp_mp4)
    print("Transcoded for web.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ref", required=True)
    parser.add_argument("--exam", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    render_comparison_video(args.ref, args.exam, args.out)
