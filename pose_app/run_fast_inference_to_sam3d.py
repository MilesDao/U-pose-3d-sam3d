import argparse
import sys
import os
import json
import numpy as np

# Load local mmpose
sys.path.insert(0, os.path.abspath('mmpose'))
from mmpose.apis import MMPoseInferencer

def main():
    parser = argparse.ArgumentParser(description="Run Fast 3D Inference & Export as SAM3D mapped JSON")
    parser.add_argument('--video', type=str, default='data/vid01.mp4', help='Path to input video')
    parser.add_argument('--out_dir', type=str, default='results_sam3d', help='Output directory')
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    out_json = os.path.join(args.out_dir, os.path.basename(args.video).split('.')[0] + "_sam3d_landmarks.json")

    print("Initializing MMPose Inferencer (human3d) - No gated access needed!")
    inferencer = MMPoseInferencer(pose3d='human3d')

    print(f"Running inference on {args.video}...")
    
    # H36M (17 kpts) -> SAM3D (70 kpts) index mapping
    # Note: Using standard Human3.6M skeleton indices in MMPose
    H36M_TO_SAM3D = {
        11: 5,  # Left Shoulder -> 5
        14: 6,  # Right Shoulder -> 6
        12: 7,  # Left Elbow -> 7
        15: 8,  # Right Elbow -> 8
        13: 62, # Left Wrist -> 62
        16: 41, # Right Wrist -> 41
        4: 9,   # Left Hip -> 9
        1: 10,  # Right Hip -> 10
        5: 11,  # Left Knee -> 11
        2: 12,  # Right Knee -> 12
        6: 13,  # Left Ankle -> 13
        3: 14   # Right Ankle -> 14
    }

    output_dict = {
        "metadata": {
            "video_path": os.path.abspath(args.video),
            "note": "Fast inference mapped to SAM3D 70 point structure."
        },
        "frames": {}
    }

    result_generator = inferencer(
        args.video, 
        return_vis=False,
        show=False,
        disable_rebase_keypoint=False 
    )

    frame_idx = 0
    for result in result_generator:
        # Extract 3D keypoints for the first prediction
        predictions = result['predictions']
        if len(predictions) > 0 and len(predictions[0]) > 0:
            person = predictions[0][0]
            if 'keypoints' in person or 'keypoints_3d' in person:
                kpts_3d = person.get('keypoints_3d') or person.get('keypoints') # Array of [x, y, z] for 17 points
                
                # Create a fake 70-point array filled with zeros
                sam3d_frame = np.zeros((70, 3)).tolist()
                
                # Map the available 17 points into the 70 point skeleton 
                # (since stream_sam3d_udp only interrogates these 12 anyway)
                for h36_idx, sam_idx in H36M_TO_SAM3D.items():
                    if h36_idx < len(kpts_3d):
                        pt = kpts_3d[h36_idx]
                        sam3d_frame[sam_idx] = [pt[0], pt[1], pt[2]]
                
                output_dict["frames"][str(frame_idx)] = {
                    "pred_keypoints_3d": sam3d_frame
                }
        
        frame_idx += 1
        sys.stdout.write(f"\rProcessed {frame_idx} frames...")
        sys.stdout.flush()

    print(f"\nSaving JSON mapped output to {out_json}...")
    with open(out_json, "w") as f:
        json.dump(output_dict, f)

    print(f"Done! You can now immediately stream this using:")
    print(f"venv310\\Scripts\\python pose_app/stream_sam3d_udp.py --input {out_json}")

if __name__ == '__main__':
    main()
