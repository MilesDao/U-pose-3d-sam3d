import os
import sys
import cv2
import json
import argparse
import numpy as np
import torch
from tqdm import tqdm

# Safely inject SAM 3D Body module into path
current_dir = os.path.dirname(os.path.abspath(__file__))
sam3d_path = os.path.join(current_dir, "..", "sam-3d-body")
if os.path.exists(sam3d_path):
    sys.path.append(sam3d_path)

from sam_3d_body.build_models import load_sam_3d_body_hf
from sam_3d_body import SAM3DBodyEstimator
from tools.build_detector import HumanDetector
from tools.build_sam import HumanSegmentor
from tools.build_fov_estimator import FOVEstimator

def to_list(obj):
    if hasattr(obj, "tolist"):
        return obj.tolist()
    elif isinstance(obj, list):
        return [to_list(i) for i in obj]
    elif isinstance(obj, dict):
        return {k: to_list(v) for k, v in obj.items()}
    return obj

def main():
    parser = argparse.ArgumentParser(description="Run SAM 3D Body Inference on video to generate prediction JSON matching RTM3D format.")
    parser.add_argument('--video', type=str, default='../data/ngang.mp4', help='Path to input video')
    parser.add_argument('--out_dir', type=str, default='../results_sam3d', help='Output directory for predictions')
    parser.add_argument('--repo_id', type=str, default='facebook/sam-3d-body-dinov3', help='HuggingFace repo ID for SAM3D model')
    parser.add_argument('--detector', type=str, default='vitdet', help='Detector name')
    parser.add_argument('--segmentor', type=str, default='sam2', help='Segmentor name')
    parser.add_argument('--fov', type=str, default='moge2', help='FOV estimator name')
    parser.add_argument('--bbox_thr', type=float, default=0.7, help='Bounding box threshold')
    
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    out_json = os.path.join(args.out_dir, os.path.basename(args.video).split('.')[0] + "_sam3d_landmarks.json")

    device = torch.device("cuda") if torch.cuda.is_available() else torch.device("cpu")
    print(f"Using device: {device}")

    print(f"Loading SAM 3D Body model from HF: {args.repo_id}...")
    model, model_cfg = load_sam_3d_body_hf(args.repo_id, device=device)
    
    print("Loading aux models (Detector, Segmentor, FOV)...")
    human_detector = HumanDetector(name=args.detector, device=device) if args.detector else None
    human_segmentor = HumanSegmentor(name=args.segmentor, device=device) if args.segmentor else None
    fov_estimator = FOVEstimator(name=args.fov, device=device) if args.fov else None

    estimator = SAM3DBodyEstimator(
        sam_3d_body_model=model,
        model_cfg=model_cfg,
        human_detector=human_detector,
        human_segmentor=human_segmentor,
        fov_estimator=fov_estimator
    )

    print(f"Opening video {args.video}...")
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        print(f"Error: Could not open {args.video}")
        return

    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"Video {args.video} has {total_frames} frames at {fps} fps.")

    output_dict = {
        "metadata": {
            "video_path": os.path.abspath(args.video),
            "frame_count": total_frames,
            "fps": fps
        },
        "frames": {}
    }

    for frame_idx in tqdm(range(total_frames), desc="Running Inference"):
        ret, frame_bgr = cap.read()
        if not ret:
            break

        # Convert to RGB as SAM 3D expects RGB input via API directly
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        
        try:
            outputs = estimator.process_one_image(frame_rgb, bbox_thr=args.bbox_thr)
        except Exception as e:
            print(f"Error processing frame {frame_idx}: {e}")
            continue

        if len(outputs) > 0:
            # We take the first person found that ideally is the main subject
            person = outputs[0]
            
            output_dict["frames"][str(frame_idx)] = {}
            if "pred_keypoints_3d" in person:
                output_dict["frames"][str(frame_idx)]["pred_keypoints_3d"] = to_list(person["pred_keypoints_3d"])
            
            if "pred_keypoints_2d" in person:
                output_dict["frames"][str(frame_idx)]["pred_keypoints_2d"] = to_list(person["pred_keypoints_2d"])

            if "pred_joint_coords" in person:
                output_dict["frames"][str(frame_idx)]["pred_joint_coords"] = to_list(person["pred_joint_coords"])
            
            if "bbox" in person:
                output_dict["frames"][str(frame_idx)]["bbox"] = to_list(person["bbox"])

    cap.release()

    print(f"Saving JSON output to {out_json}...")
    with open(out_json, "w") as f:
        json.dump(output_dict, f)
        
    print(f"Done! Pipeline extracted {len(output_dict['frames'])} tracked frames.")

if __name__ == '__main__':
    main()
