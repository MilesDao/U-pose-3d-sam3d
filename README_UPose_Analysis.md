# UPose System Analysis

## Overview
UPose is an AI motion tracking framework for Unity. It supports extracting 3D pose data using Python-based ML models and streaming this data to Unity in real-time over UDP. The Unity side then applies this data to a standard human IK skeleton to animate avatars.

## Models Used
UPose currently supports two distinct tracking backends:
1. **MediaPipe Pose** (`mediapipe` tracker):
   - **Model:** MediaPipe Pose (BlazePose variant).
   - **How it works:** Identifies 33 3D landmarks. 
   - **Data Processing:** It uses the `upose` Python library to translate these raw 3D world coordinates into local joint rotations (Quaternions).
   - **Streaming Style:** Sends a header `mprot\n` followed by 10 specific joint rotations (Pelvis, Torso, Shoulders, Elbows, Hips, Knees).
2. **MMPose** (`mmpose` tracker):
   - **Model:** `MMPoseInferencer(pose3d='human3d')` using an openmmlab 3D model.
   - **How it works:** Identifies 3D keypoints from the input frame.
   - **Data Processing:** In the provided `body.py`, it doesn't compute rotations in Python. Instead, it directly streams the raw 3D keypoint coordinates (`x`, `y`, `z`) and their confidence scores.
   - **Streaming Style:** Sends raw data strings in the format `index|x|y|z|score\n`.

## What they do
1. **Capture:** A separate background thread captures WebCam images to maintain high FPS.
2. **Inference:** The main loop pushes frames through either MediaPipe or MMPose to get 3D coordinates.
3. **Translation (MediaPipe only):** Converts 3D positional coordinates into local hierarchical joint rotations.
4. **Streaming:** Streams the data per frame to Unity over UDP on `127.0.0.1:52733`.

## Recommendation for `dieu-lenh-win`
Since `dieu-lenh-win` is transitioning to **RTMPose3D** (a top-down mmpose model), we have two options to mirror UPose:
1. **Stream Raw Coordinates:** Similar to `UPose/MotionCapture/mmpose/body.py`, we can natively stream RTMPose3D 17-keypoint outputs to Unity.
2. **Stream Calculated Rotations:** Just like `pose_app/stream_motionbert_udp.py`, we can map RTMPose3D's keypoints to MediaPipe's indices, feed them into the `upose` Python library to calculate Quaternions, and stream those to Unity. *This is likely the preferred method as it ensures avatar limb rotations are exact and fixes inverted movement problems.*
