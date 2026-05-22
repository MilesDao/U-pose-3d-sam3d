import os
import sys
import json
import time
import argparse
import numpy as class_numpy # type: ignore, just aliasing
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D


# Define Mock Classes to simulate MediaPipe format for UPose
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

# Map from MediaPipe idx to H36M/RTMPose3D human3d idx (17 points)
MP_TO_H36M = {
    LEFT_SHOULDER: 11,
    RIGHT_SHOULDER: 14,
    LEFT_ELBOW: 12,
    RIGHT_ELBOW: 15,
    LEFT_WRIST: 13,
    RIGHT_WRIST: 16,
    LEFT_HIP: 4,
    RIGHT_HIP: 1,
    LEFT_KNEE: 5,
    RIGHT_KNEE: 2,
    LEFT_ANKLE: 6,
    RIGHT_ANKLE: 3
}

# New map for WholeBody 133 format from API
MP_TO_WHOLEBODY = {
    LEFT_SHOULDER: 5,
    RIGHT_SHOULDER: 6,
    LEFT_ELBOW: 7,
    RIGHT_ELBOW: 8,
    LEFT_WRIST: 9,
    RIGHT_WRIST: 10,
    LEFT_HIP: 11,
    RIGHT_HIP: 12,
    LEFT_KNEE: 13,
    RIGHT_KNEE: 14,
    LEFT_ANKLE: 15,
    RIGHT_ANKLE: 16
}

# New map for SAM 3D Body (MHR) 70-point format
MP_TO_SAM3D = {
    LEFT_SHOULDER: 5,
    RIGHT_SHOULDER: 6,
    LEFT_ELBOW: 7,
    RIGHT_ELBOW: 8,
    LEFT_HIP: 9,
    RIGHT_HIP: 10,
    LEFT_KNEE: 11,
    RIGHT_KNEE: 12,
    LEFT_ANKLE: 13,
    RIGHT_ANKLE: 14,
    LEFT_WRIST: 62,
    RIGHT_WRIST: 41
}

# H36M SKELETON CONNECTIONS for 17 points

SKELETON_EDGES = [
    (0, 1), (1, 2), (2, 3),      # Right leg
    (0, 4), (4, 5), (5, 6),      # Left leg
    (0, 7), (7, 8), (8, 9), (9, 10), # Spine & Head
    (8, 14), (14, 15), (15, 16), # Right arm
    (8, 11), (11, 12), (12, 13)  # Left arm
]

# SAM 3D Body SKELETON CONNECTIONS for 70 points
SAM3D_EDGES = [
    (13, 11), (11, 9), (14, 12), (12, 10), (9, 10),  # Legs and hips
    (5, 9), (6, 10), (5, 6),                         # Torso and shoulders
    (5, 7), (6, 8), (7, 62), (8, 41)                 # Arms and Wrists (62, 41)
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

def load_rtm3d_predictions(json_path):
    with open(json_path, 'r') as f:
        data = json.load(f)
    
    kpts_3d_frames = []
    
    # 1. New API structure predictions/instance_info
    if 'predictions' in data and 'instance_info' in data['predictions']:
        for frame_info in data['predictions']['instance_info']:
            if 'instances' in frame_info and len(frame_info['instances']) > 0:
                kpts = frame_info['instances'][0].get('keypoints')
                if kpts: kpts_3d_frames.append(kpts)
        return kpts_3d_frames

    # 2. test_video_landmark.json structure (dict of frames)
    if 'frames' in data and isinstance(data['frames'], dict):
        frames_dict = data['frames']
        # Sort keys as integers to ensure sequence
        sorted_keys = sorted(frames_dict.keys(), key=lambda x: int(x))
        for k in sorted_keys:
            frame = frames_dict[k]
            # Use 'pred_joint_coords' as priority for 3D
            kpts = frame.get('pred_joint_coords') or frame.get('keypoints') or frame.get('pred_keypoints')
            if kpts: kpts_3d_frames.append(kpts)
        return kpts_3d_frames

    # 3. Older structures

    if isinstance(data, list):
        for frame in data:
            if 'instances' in frame and len(frame['instances']) > 0:
                kpts = frame['instances'][0].get('keypoints')
                if kpts: kpts_3d_frames.append(kpts)
            elif 'keypoints' in frame:
                kpts_3d_frames.append(frame['keypoints'])
    
    return kpts_3d_frames


def stream_rtm3d(json_path, ip='127.0.0.1', port=52733, fps=30, visualize=False):

    if not os.path.exists(json_path):
        print(f"Error: 3D predictions file {json_path} not found.")
        return

    frames = load_rtm3d_predictions(json_path)
    if not frames:
        print("Error: Could not extract frame keypoints from JSON.")
        return
        
    T = len(frames)
    print(f"Loaded {T} frames of 3D keypoints from {json_path}.")

    pose_tracker = UPose(source="mediapipe", flipped=False)
    client = ClientUDP(ip, port)
    client.start()
    
    time.sleep(1) # wait for connection
    print(f"Streaming RTMPose3D to {ip}:{port} at {fps} FPS...")
    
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
                frame_kpts = frames[t] # 17x3 array-like
                
                results = FakeResults()
                
                # Check if it's 127/133, 70 (SAM3D) or 17 keypoints
                is_wholebody = (len(frame_kpts) >= 127)
                is_sam3d = (len(frame_kpts) == 70)
                
                if is_wholebody:
                    mapping = MP_TO_WHOLEBODY
                elif is_sam3d:
                    mapping = MP_TO_SAM3D
                else:
                    mapping = MP_TO_H36M
                
                for mp_idx, target_idx in mapping.items():

                    if target_idx >= len(frame_kpts): continue
                    
                    node = frame_kpts[target_idx]
                    x, y, z = node[0], node[1], node[2]
                    
                    # Coordinate mapping for 3D Pose in MediaPipe format
                    # Common RTMPose3D outputs: x=Right, y=Backward, z=Up (H36M)
                    # For Front facing: y is depth. mp_z = y means y=0 is camera plane.
                    # mp_x = -x mirroring is common for self-view, 
                    # but if we want 'auto-facing' with the camera:
                    mp_x = -x 
                    mp_y = -z
                    mp_z = y


                    
                    results.pose_world_landmarks.landmark[mp_idx] = FakeLandmark(mp_x, mp_y, mp_z, visibility=1.0)

                
                pose_tracker.newFrame(results)
                pose_tracker.computeRotations()
                
                # Fetch quaternions from upose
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
                
                data = "mprot\n"
                for i, q in enumerate(quats):
                    r = q["local"].as_quat()
                    vis = q["visibility"]
                    data += "{}|{}|{}|{}|{}|{}\n".format(i, r[0], r[1], r[2], r[3], vis)

                client.sendMessage(data)
                
                elapsed = time.time() - start_time
                if elapsed < frame_delay:
                    time.sleep(frame_delay - elapsed)
                
                sys.stdout.write(f"\rStreamed frame {t+1}/{T}")
                sys.stdout.flush()

                if visualize:
                    ax.cla()
                    # RTM3D coords: node = [x, y, z]
                    x_vals = [p[0] for p in frame_kpts]
                    y_vals = [p[1] for p in frame_kpts]
                    z_vals = [p[2] for p in frame_kpts]
                    
                    ax.scatter(x_vals, y_vals, z_vals, c='r', marker='o')
                    
                    # Draw only base connections if 133 model to keep it clean
                    if is_wholebody:

                        edges = [
                            (11, 12), (5, 6), (11, 13), (12, 14), (13, 15), (14, 16), # Lower
                            (5, 7), (6, 8), (7, 9), (8, 10), (5, 11), (6, 12) # Upper
                        ]
                    elif is_sam3d:
                        edges = SAM3D_EDGES
                    else:
                        edges = SKELETON_EDGES
                        
                    for edge in edges:
                        if edge[0] < len(frame_kpts) and edge[1] < len(frame_kpts):
                            p1 = frame_kpts[edge[0]]
                            p2 = frame_kpts[edge[1]]
                            ax.plot([p1[0], p2[0]], [p1[1], p2[1]], [p1[2], p2[2]], c='b')

                    
                    ax.set_xlabel('X (Right)')
                    ax.set_ylabel('Y (Backward)')
                    ax.set_zlabel('Z (Up)')
                    ax.set_title(f"RTMPose3D Realtime - Frame {t+1}")
                    
                    # Set fixed limits if possible for better visualization orientation
                    # ax.set_xlim([-1000, 1000])
                    # ax.set_ylim([-1000, 1000])
                    # ax.set_zlim([-1000, 1000])
                    
                    plt.pause(0.001)

            
            print("\nLooping back from start...")

    except KeyboardInterrupt:
        print("\nStreaming stopped by user.")
    
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stream RTMPose3D predictions to Unity")
    parser.add_argument("--input", default="results_rtm3d/predictions.json", help="Path to RTMPose3D JSON output")
    parser.add_argument("--ip", default="127.0.0.1", help="Target UDP IP (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=52733, help="Target UDP Port (default 52733)")
    parser.add_argument("--fps", type=float, default=30.0, help="Streaming FPS")
    parser.add_argument("--visualize", action="store_true", help="Enable Realtime Matplotlib Visualization")
    args = parser.parse_args()
    
    stream_rtm3d(args.input, args.ip, args.port, args.fps, args.visualize)

