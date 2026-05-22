import argparse
import sys
import os

# Priority load from local mmpose clone to pick up visualization patches
sys.path.insert(0, os.path.abspath('mmpose'))

def check_dependencies():
    try:
        import mmpose
        import xtcocotools
    except ImportError as e:
        print(f"Dependency missing: {e}")
        print("Please install missing MMPose packages by running:")
        print("pip install openmim")
        print("mim install \"mmengine>=0.7.0\" \"mmcv>=2.0.0\" \"mmdet>=3.0.0\" \"mmpose>=1.0.0\"")
        sys.exit(1)

def main():
    parser = argparse.ArgumentParser(description="Run RTMPose3D Inference to generate predictions.json")
    parser.add_argument('--video', type=str, default='data/ngang.mp4', help='Path to input video')
    parser.add_argument('--out_dir', type=str, default='results_rtm3d', help='Output directory for predictions')
    parser.add_argument('--model', type=str, default='human3d', help='MMPose 3D model preset (e.g. human3d, rtmpose-3d)')
    args = parser.parse_args()

    check_dependencies()

    from mmpose.apis import MMPoseInferencer

    print(f"Initializing MMPoseInferencer with 3D model preset: '{args.model}'...")
    try:
        # Note: If pose2d is omitted, MMPose automatically uses the default 2D detector for the 3D model.
        inferencer = MMPoseInferencer(pose3d=args.model)
    except Exception as e:
        print(f"Error initializing model: {e}")
        print("You may need to clone the mmpose repo and specify the config path directly instead of using aliases.")
        sys.exit(1)

    print(f"Running inference on {args.video}...")
    print(f"JSON outputs will be saved to {args.out_dir}")
    
    # We must iterate the generator to process the whole video
    result_generator = inferencer(
        args.video, 
        pred_out_dir=args.out_dir, 
        return_vis=True,
        show=False,
        vis_out_dir=os.path.join(args.out_dir, "vis"),
        disable_rebase_keypoint=True  # Renders the original camera position at [0,0,0]
    )
    frame_idx = 0
    for result in result_generator:
        frame_idx += 1
        sys.stdout.write(f"\rProcessed {frame_idx} frames...")
        sys.stdout.flush()

    print(f"\nInference complete! Please check {args.out_dir} for the predictions.json file.")
    print("You can now stream these predictions to Unity by running:")
    print(f"python pose_app/stream_rtm3d_udp.py --input {args.out_dir}/predictions.json")

if __name__ == '__main__':
    main()
