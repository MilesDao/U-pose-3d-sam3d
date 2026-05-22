import os
import sys
import json
import time
import argparse
import numpy as np
import matplotlib.pyplot as plt
from scipy.signal import savgol_filter

# Mock Classes for MediaPipe so UPose Python Tracker works
class MockEnum:
    def __init__(self, value):
        self.value = value
    def __int__(self):
        return self.value

class MockSolutions:
    pass

class MockPose:
    class PoseLandmark:
        LEFT_SHOULDER = MockEnum(11)
        RIGHT_SHOULDER = MockEnum(12)
        LEFT_ELBOW = MockEnum(13)
        RIGHT_ELBOW = MockEnum(14)
        LEFT_WRIST = MockEnum(15)
        RIGHT_WRIST = MockEnum(16)
        LEFT_HIP = MockEnum(23)
        RIGHT_HIP = MockEnum(24)
        LEFT_KNEE = MockEnum(25)
        RIGHT_KNEE = MockEnum(26)
        LEFT_ANKLE = MockEnum(27)
        RIGHT_ANKLE = MockEnum(28)

import mediapipe as mp
mp.solutions = MockSolutions()
mp.solutions.pose = MockPose()

from upose import UPose
from clientUDP import ClientUDP

# MP_LM indices
LEFT_SHOULDER = 11
RIGHT_SHOULDER = 12
LEFT_ELBOW = 13
RIGHT_ELBOW = 14
LEFT_WRIST = 15
RIGHT_WRIST = 16
LEFT_HIP = 23
RIGHT_HIP = 24
LEFT_KNEE = 25
RIGHT_KNEE = 26
LEFT_ANKLE = 27
RIGHT_ANKLE = 28

# Map MediaPipe Index Requirement -> Exact SAM 3D Body (MHR) Index
MP_TO_SAM3D = {
    LEFT_SHOULDER: 5,
    RIGHT_SHOULDER: 6,
    LEFT_ELBOW: 7,
    RIGHT_ELBOW: 8,
    LEFT_WRIST: 62,
    RIGHT_WRIST: 41,
    LEFT_HIP: 9,
    RIGHT_HIP: 10,
    LEFT_KNEE: 11,
    RIGHT_KNEE: 12,
    LEFT_ANKLE: 13,
    RIGHT_ANKLE: 14,
}

# The 12 perfect connection pairs identified by the user
SAM3D_EDGES = [
    (13, 11), (11, 9), (14, 12), (12, 10), (9, 10),  # Legs and hips
    (5, 9), (6, 10), (5, 6),                         # Torso and shoulders
    (5, 7), (6, 8), (7, 62), (8, 41)                 # Arms and Wrists
]

class FakeLandmark:
    def __init__(self, x, y, z, visibility=1.0):
        self.x = x
        self.y = y
        self.z = z
        self.visibility = visibility

class FakePoseWorldLandmarks:
    def __init__(self):
        self.landmark = [FakeLandmark(0, 0, 0, 0.0) for _ in range(33)]

class FakeResults:
    def __init__(self):
        self.pose_world_landmarks = FakePoseWorldLandmarks()

def load_sam3d_predictions(json_path):
    with open(json_path, 'r') as f:
        data = json.load(f)
    
    kpts_3d_frames = []
    
    if 'frames' in data and isinstance(data['frames'], dict):
        frames_dict = data['frames']
        sorted_keys = sorted(frames_dict.keys(), key=lambda x: int(x))
        for k in sorted_keys:
            frame = frames_dict[k]
            kpts = frame.get('pred_keypoints_3d') or frame.get('pred_joint_coords') or frame.get('keypoints')
            if kpts: kpts_3d_frames.append(kpts)
            
    return kpts_3d_frames

def smooth_frames(frames_list, window=11, poly=3):
    frames_np = np.array(frames_list)
    if window >= frames_np.shape[0]:
        window = frames_np.shape[0] - 1
        if window % 2 == 0:
            window -= 1
    if window > poly:
        frames_np = savgol_filter(frames_np, window_length=window, polyorder=poly, axis=0)
    return frames_np

def normalize_bone_lengths(landmarks):
    def get_pt(idx):
        lm = landmarks[idx]
        return np.array([lm.x, lm.y, lm.z])

    def set_pt(idx, pt):
        landmarks[idx].x = pt[0]
        landmarks[idx].y = pt[1]
        landmarks[idx].z = pt[2]

    def get_dir(p1, p2):
        d = p2 - p1
        n = np.linalg.norm(d)
        return d / n if n > 1e-6 else np.array([0, -1.0, 0])

    o_l_hip = get_pt(LEFT_HIP)
    o_r_hip = get_pt(RIGHT_HIP)
    o_l_sh = get_pt(LEFT_SHOULDER)
    o_r_sh = get_pt(RIGHT_SHOULDER)
    
    o_pelvis = (o_l_hip + o_r_hip) / 2.0
    o_sh_center = (o_l_sh + o_r_sh) / 2.0
    
    # Calculate all original directions and lengths for Torso/Hips
    d_spine = get_dir(o_pelvis, o_sh_center)
    spine_len = np.linalg.norm(o_sh_center - o_pelvis)
    
    d_l_hip = get_dir(o_pelvis, o_l_hip)
    l_hip_len = np.linalg.norm(o_l_hip - o_pelvis)
    
    d_r_hip = get_dir(o_pelvis, o_r_hip)
    r_hip_len = np.linalg.norm(o_r_hip - o_pelvis)
    
    d_l_sh = get_dir(o_sh_center, o_l_sh)
    l_sh_len = np.linalg.norm(o_l_sh - o_sh_center)
    
    d_r_sh = get_dir(o_sh_center, o_r_sh)
    r_sh_len = np.linalg.norm(o_r_sh - o_sh_center)
    
    # Maintain root position
    n_pelvis = o_pelvis
    
    # Build upper body using original pose torso proportions, but fixed arm lengths
    n_sh_center = n_pelvis + d_spine * spine_len
    n_l_sh = n_sh_center + d_l_sh * l_sh_len
    n_r_sh = n_sh_center + d_r_sh * r_sh_len
    
    # Build arms (Unity standard arm lengths)
    n_l_el = n_l_sh + get_dir(o_l_sh, get_pt(LEFT_ELBOW)) * 0.28
    n_l_wr = n_l_el + get_dir(get_pt(LEFT_ELBOW), get_pt(LEFT_WRIST)) * 0.25
    n_r_el = n_r_sh + get_dir(o_r_sh, get_pt(RIGHT_ELBOW)) * 0.28
    n_r_wr = n_r_el + get_dir(get_pt(RIGHT_ELBOW), get_pt(RIGHT_WRIST)) * 0.25
    
    # Build lower body
    n_l_hip = n_pelvis + d_l_hip * l_hip_len
    n_r_hip = n_pelvis + d_r_hip * r_hip_len
    n_l_knee = n_l_hip + get_dir(o_l_hip, get_pt(LEFT_KNEE)) * 0.42
    n_l_ankle = n_l_knee + get_dir(get_pt(LEFT_KNEE), get_pt(LEFT_ANKLE)) * 0.40
    n_r_knee = n_r_hip + get_dir(o_r_hip, get_pt(RIGHT_KNEE)) * 0.42
    n_r_ankle = n_r_knee + get_dir(get_pt(RIGHT_KNEE), get_pt(RIGHT_ANKLE)) * 0.40

    # Save mapping
    set_pt(LEFT_HIP, n_l_hip)
    set_pt(RIGHT_HIP, n_r_hip)
    set_pt(LEFT_KNEE, n_l_knee)
    set_pt(LEFT_ANKLE, n_l_ankle)
    set_pt(RIGHT_KNEE, n_r_knee)
    set_pt(RIGHT_ANKLE, n_r_ankle)
    set_pt(LEFT_SHOULDER, n_l_sh)
    set_pt(RIGHT_SHOULDER, n_r_sh)
    set_pt(LEFT_ELBOW, n_l_el)
    set_pt(LEFT_WRIST, n_l_wr)
    set_pt(RIGHT_ELBOW, n_r_el)
    set_pt(RIGHT_WRIST, n_r_wr)

def stream_sam3d(json_path, ip='127.0.0.1', port=52733, fps=30, visualize=False, once=False):
    if not os.path.exists(json_path):
        print(f"Error: {json_path} not found.")
        return

    frames = load_sam3d_predictions(json_path)
    if not frames:
        print("Error: Could not extract frame keypoints from JSON.")
        return
        
    # Apply Temporal Smoothing to remove jitter/shaky movements
    frames = smooth_frames(frames, window=15, poly=3)
        
    T = len(frames)
    print(f"Loaded {T} frames of Exact SAM 3D Body keypoints.")
    
    # Check if first frame has 70 points
    if len(frames[0]) != 70:
        print(f"Warning: Expected 70 points for SAM 3D Body, got {len(frames[0])}. Proceeding anyway...")

    pose_tracker = UPose(source="mediapipe", flipped=False)
    client = ClientUDP(ip, port)
    client.start()
    
    time.sleep(1)
    print(f"Streaming SAM 3D Body pose perfectly to {ip}:{port} at {fps} FPS...")
    
    frame_delay = 1.0 / fps
    
    if visualize:
        plt.ion()
        fig = plt.figure(figsize=(8, 8))
        ax = fig.add_subplot(111, projection='3d')
        plt.show()

    try:
        while True:
            for t in range(T):
                start_time = time.time()
                frame_kpts = frames[t]
                
                results = FakeResults()
                
                # Accurately transport the 12 mapped points from SAM3D space to MediaPipe Space
                for mp_idx, target_idx in MP_TO_SAM3D.items():
                    if target_idx >= len(frame_kpts): continue
                    
                    target_pt = frame_kpts[target_idx]
                    x = target_pt[0]
                    y = target_pt[1]
                    z = target_pt[2]
                    
                    # Rotate 180 degrees around vertical axis (mp_y)
                    # by negating both x and z to preserve chirality (left stays left)
                    mp_x = -x 
                    mp_y = y # y
                    mp_z = -z # -z
                    
                    results.pose_world_landmarks.landmark[mp_idx] = FakeLandmark(mp_x, mp_y, mp_z, visibility=1.0)
                
                # Normalize bone lengths to standard Unity proportions (fixes scaling mismatch)
                normalize_bone_lengths(results.pose_world_landmarks.landmark)
                
                # Execute rigorous rotational inverse kinematics (quaternions) mapping bounds
                pose_tracker.newFrame(results)
                pose_tracker.computeRotations()
                
                quats = [
                    pose_tracker.getPelvisRotation(),
                    pose_tracker.getTorsoRotation(),
                    pose_tracker.getLeftShoulderRotation(),
                    pose_tracker.getRightShoulderRotation(),
                    pose_tracker.getLeftElbowRotation(),
                    pose_tracker.getRightElbowRotation(),
                    pose_tracker.getLeftHipRotation(),
                    pose_tracker.getRightHipRotation(),
                    pose_tracker.getLeftKneeRotation(),
                    pose_tracker.getRightKneeRotation()
                ]
                
                # Unity's ReadyPlayerAvatar.cs strictly hooks into mprot indices 0..9 smoothly
                data = "mprot\n"
                for i, q in enumerate(quats):
                    r = q["local"].as_quat()
                    vis = q["visibility"]
                    data += "{}|{}|{}|{}|{}|{}\n".format(i, r[0], r[1], r[2], r[3], vis)

                client.sendMessage(data)
                
                elapsed = time.time() - start_time
                if not once and elapsed < frame_delay:
                    time.sleep(frame_delay - elapsed)
                elif once:
                    time.sleep(0.005) # Prevent OS UDP Loopback buffer overflow dropping EOF
                
                sys.stdout.write(f"\rStreamed exactly mapped pose: frame {t+1}/{T}")
                sys.stdout.flush()

                if visualize:
                    ax.cla()
                    x_vals = [p[0] for p in frame_kpts]
                    y_vals = [p[1] for p in frame_kpts]
                    z_vals = [p[2] for p in frame_kpts]
                    
                    mp_edges = [
                        (LEFT_SHOULDER, RIGHT_SHOULDER),
                        (LEFT_SHOULDER, LEFT_ELBOW),
                        (LEFT_ELBOW, LEFT_WRIST),
                        (RIGHT_SHOULDER, RIGHT_ELBOW),
                        (RIGHT_ELBOW, RIGHT_WRIST),
                        (LEFT_SHOULDER, LEFT_HIP),
                        (RIGHT_SHOULDER, RIGHT_HIP),
                        (LEFT_HIP, RIGHT_HIP),
                        (LEFT_HIP, LEFT_KNEE),
                        (LEFT_KNEE, LEFT_ANKLE),
                        (RIGHT_HIP, RIGHT_KNEE),
                        (RIGHT_KNEE, RIGHT_ANKLE)
                    ]
                    
                    for edge in mp_edges:
                        p1 = results.pose_world_landmarks.landmark[edge[0]]
                        p2 = results.pose_world_landmarks.landmark[edge[1]]
                        ax.plot([p1.x, p2.x], [p1.z, p2.z], [-p1.y, -p2.y], c='b')
                    
                    ax.set_xlabel('X (Left/Right)')
                    ax.set_ylabel('Z (Depth)')
                    ax.set_zlabel('Y (Up/Down)')
                    ax.set_title(f"Normalized Unity Rig - Frame {t+1}")
                    plt.pause(0.001)

            if once:
                print("\nAutomated run complete. Sending EOF signal to Unity to stop recording...")
                client.sendMessage("EOF\n")
                time.sleep(1) # Allow network transport
                break

            print("\nLooping back from start...")

    except KeyboardInterrupt:
        print("\nStreaming stopped by user.")
    
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stream exact SAM 3D Body bindings to Unity.")
    parser.add_argument("--input", default="results_rtm3d/video6124996150077430413_landmarks.json", help="Path to JSON")
    parser.add_argument("--ip", default="127.0.0.1", help="Target UDP IP (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=52733, help="Target UDP Port (default 52733)")
    parser.add_argument("--fps", type=float, default=30.0, help="Streaming FPS")
    parser.add_argument("--visualize", action="store_true", help="Enable Realtime Matrix Verification")
    parser.add_argument("--once", action="store_true", help="Stream exactly once and terminate Unity (for Pipeline Mode)")
    args = parser.parse_args()
    
    stream_sam3d(args.input, args.ip, args.port, args.fps, args.visualize, args.once)
