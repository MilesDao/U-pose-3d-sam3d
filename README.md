
# Upose3d-sam3d — AI 3D Motion Tracking & Avatar Animation Pipeline

An AI-powered **3D motion tracking system** that extracts poses from video and **streams them to Unity** for real-time avatar animation with multi-angle recording.

## Demo

<video src="demo.mp4" width="100%" controls></video>

## Overview

```
Input video → Pose estimation (MediaPipe / RTMPose3D / SAM 3D Body)
            → Keypoint conversion → joint rotations (quaternion)
            → UDP stream → Unity receives → IK Animation
            → Simultaneous 3-camera recording (left, right, front)
```

## Project Structure

```
Upose3d-sam3d/
├── run_pipeline.py                # Main pipeline: headless Unity + pose stream + recording
├── extract_all.py                 # Batch-sends videos to remote pose extraction API
├── visualize_interactive.py       # Interactive 3D skeleton visualization
├── requirements.txt               # Python dependencies
├── README_UPose_Analysis.md       # UPose architecture docs
│
├── pose_app/                      # Web backend + streamers
│   ├── main.py                    # FastAPI server: video upload, 3D pose comparison
│   ├── clientUDP.py               # Sends rotation data to Unity via UDP
│   ├── pose_utils.py              # Kabsch alignment, per-bone angular error
│   ├── render_3d.py               # Side-by-side skeleton comparison video
│   ├── stream_*_udp.py            # Stream per model (BlazePose / RTMPose3D / SAM 3D Body)
│   └── templates/                 # Web UI (Jinja2 + TailwindCSS)
│
├── for-unity/                     # Unity C# scripts (copy into Assets/)
│   ├── ReadyPlayerAvatar.cs       # Main: UDP receiver + IK solver
│   ├── CameraManager.cs           # 3-camera orbit control around avatar
│   ├── AutoRecorder.cs            # Headless MP4 recording from 3 angles
│   └── Instructions.md            # Unity setup guide
│
├── data/                          # Input videos (vid01-08.mp4, ngang.mp4, truoc.mp4)
├── result/                        # Pose JSON results per video
├── videos/                        # Output recordings from Unity (3 angles)
└── sam-3d-body/                   # SAM 3D Body submodule (Facebook Research)
```

## Output Videos (`videos/`)

| File | Description |
|------|-------------|
| `origin2.mp4` | Original input video |
| `output_animation_front.mp4` | Avatar recording — front camera |
| `output_animation_left.mp4` | Avatar recording — left camera |
| `output_animation_right.mp4` | Avatar recording — right camera |

## Installation

```bash
pip install -r requirements.txt
```

## Usage

### 1. Automated Pipeline (Headless Unity)

```bash
python run_pipeline.py
```

Reads pose JSON → streams SAM 3D Body via UDP → Unity records 3 angles → MP4 output.

### 2. Web App — Pose Comparison

```bash
python pose_app/main.py
```

Open `http://localhost:8000`, upload a reference video and a target video for comparison.

### 3. Real-time Streaming

```bash
python pose_app/stream_sam3d_udp.py --video path/to/video.mp4
```

## Tech Stack

- **Python**: OpenCV, MediaPipe, MMPose, SAM 3D Body, FastAPI, upose, NumPy/SciPy
- **Unity**: C#, UDP networking, Humanoid IK, Recorder framework
- **Protocol**: UDP port 52733, `mprot\n` (quaternion) / `mpxyz\n` (coordinates) formats

## Requirements

- Python 3.10+
- Unity 6000.3.11f1 (for headless recording)
- CUDA-capable GPU (optional, for faster inference)
