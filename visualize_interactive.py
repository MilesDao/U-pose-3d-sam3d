import json
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from scipy.signal import savgol_filter
import argparse

# SAM 3D Body (MHR 70) main structural connections
SAM_3D_BODY_EDGES = [
    (13, 11), # left_ankle to left_knee
    (11, 9),  # left_knee to left_hip
    (14, 12), # right_ankle to right_knee
    (12, 10), # right_knee to right_hip
    (9, 10),  # left_hip to right_hip
    (5, 9),   # left_shoulder to left_hip
    (6, 10),  # right_shoulder to right_hip
    (5, 6),   # left_shoulder to right_shoulder
    (5, 7),   # left_shoulder to left_elbow
    (6, 8),   # right_shoulder to right_elbow
    (7, 62),  # left_elbow to left_wrist
    (8, 41),  # right_elbow to right_wrist
    
    (0, 1), (0, 2), (1, 3), (2, 4), # Head (nose, eyes, ears)
]

# Mapping array from COCO (0-16) to Unity's MediaPipe / Landmark.cs Format (0-33)
# Allows sending correctly labeled UDP data to PoseMapper.cs
COCO_TO_UNITY_MAP = {
    0: 0,   # Nose
    1: 2,   # L Eye
    2: 5,   # R Eye
    3: 7,   # L Ear
    4: 8,   # R Ear
    5: 11,  # L Shoulder
    6: 12,  # R Shoulder
    7: 13,  # L Elbow
    8: 14,  # R Elbow
    9: 15,  # L Wrist
    10: 16, # R Wrist
    11: 23, # L Hip
    12: 24, # R Hip
    13: 25, # L Knee
    14: 26, # R Knee
    15: 27, # L Ankle
    16: 28  # R Ankle
}

def load_data(filepath):
    print("Loading JSON...")
    with open(filepath, 'r') as f:
        data = json.load(f)
    print("JSON loaded.")
    
    frames_dict = data.get('frames', {})
    frame_keys = sorted(frames_dict.keys(), key=lambda x: int(x))
    
    all_kps = []
    for k in frame_keys:
        kp = frames_dict[k].get('pred_keypoints_3d')
        if kp is not None:
            # We must pass the entire 70 point array so index 62/41 are accessible
            all_kps.append(kp)
            
    kps_array = np.array(all_kps)
    print("Loaded tracked skeleton shape:", kps_array.shape)
    return kps_array

def smooth_data(kps_array, window=11, poly=3):
    print("Applying temporal smoothing...")
    if window >= kps_array.shape[0]:
        window = kps_array.shape[0] - 1
        if window % 2 == 0:
            window -= 1
    if window > poly:
        return savgol_filter(kps_array, window_length=window, polyorder=poly, axis=0)
    return kps_array

def visualize_interactive(kps_array):
    print("Creating interactive visualization (Unity main joints only)...")
    fig = plt.figure(figsize=(10, 8))
    ax = fig.add_subplot(111, projection='3d')
    T, N, D = kps_array.shape
    
    edges = SAM_3D_BODY_EDGES
    
    lines = []
    for _ in edges:
        line, = ax.plot([], [], [], c='blue', linewidth=2)
        lines.append(line)
        
    scatter = ax.scatter([], [], [], c='red', s=30)
    
    x_min, x_max = np.min(kps_array[:, :, 0]), np.max(kps_array[:, :, 0])
    y_min, y_max = np.min(kps_array[:, :, 1]), np.max(kps_array[:, :, 1])
    z_min, z_max = np.min(kps_array[:, :, 2]), np.max(kps_array[:, :, 2])
    
    pad = 0.5
    ax.set_xlim([x_min - pad, x_max + pad])
    ax.set_ylim([z_min - pad, z_max + pad])
    ax.set_zlim([-y_max - pad, -y_min + pad])
    ax.set_xlabel('X')
    ax.set_ylabel('Z')
    ax.set_zlabel('-Y')
    
    def update(frame):
        ax.set_title(f"Unity Skeleton - Frame {frame}/{T}\n(Only mapping {N} core bodily joints)")
        pts = kps_array[frame]
        
        # Plot points (Notice Y and Z axis flip for typical visual representation)
        scatter._offsets3d = (pts[:, 0], pts[:, 2], -pts[:, 1])
        
        # Plot bones
        for line, (i, j) in zip(lines, edges):
            p1 = pts[i]
            p2 = pts[j]
            line.set_data([p1[0], p2[0]], [p1[2], p2[2]])
            line.set_3d_properties([-p1[1], -p2[1]])
            
        return lines + [scatter]

    ani = animation.FuncAnimation(fig, update, frames=T, interval=33, blit=False, repeat=True)
    plt.show()

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, default="results_rtm3d/video6124996150077430413_landmarks.json")
    parser.add_argument("--window", type=int, default=15)
    args = parser.parse_args()
    
    data = load_data(args.json)
    smoothed = smooth_data(data, window=args.window)
    visualize_interactive(smoothed)
