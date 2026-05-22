import cv2
import mediapipe as mp
from clientUDP import ClientUDP
import time
from upose import UPose
import sys
import argparse

def main():
    parser = argparse.ArgumentParser(description="Stream BlazePose to Unity via UDP")
    parser.add_argument("--video", type=str, default="data/ngang.mp4", help="Path to video file or '0' for webcam")
    parser.add_argument("--port", type=int, default=52733, help="UDP port to stream to")
    parser.add_argument("--ip", type=str, default="127.0.0.1", help="UDP IP to stream to")
    args = parser.parse_args()

    pose_tracker = UPose(source="mediapipe", flipped=True)
    mp_pose = mp.solutions.pose
    mp_drawing = mp.solutions.drawing_utils
    timeSincePostStatistics = 0

    client = ClientUDP(args.ip, args.port)
    client.start()

    # Parse video argument (number for webcam, string for file)
    video_source = 0 if args.video == "0" else args.video
    cap = cv2.VideoCapture(video_source)

    if not cap.isOpened():
        print(f"Error: Could not open video source {video_source}.")
        sys.exit(1)

    # Get FPS for throttling if reading from a file
    is_webcam = (video_source == 0)
    video_fps = cap.get(cv2.CAP_PROP_FPS)
    if video_fps == 0 or is_webcam:
        video_fps = 30  # fallback
    
    frame_delay = 1.0 / video_fps

    print(f"Starting BlazePose Stream from {video_source}. Press ESC to stop.")

    with mp_pose.Pose(min_detection_confidence=0.80, min_tracking_confidence=0.5, model_complexity=2, static_image_mode=False, enable_segmentation=True) as pose: 
        while cap.isOpened():
            start_time = time.time()
            success, image = cap.read()
            if not success:
                print("End of video or failed to grab frame. Looping video...")
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue

            image = cv2.flip(image, 1)
            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            results = pose.process(image)
            
            image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
            if results.pose_landmarks:
                if time.time() - timeSincePostStatistics >= 1:
                    fps_actual = 1 / (time.time() - start_time) if (time.time() - start_time) > 0 else 0
                    print(f"Streaming FPS: {fps_actual:.2f}")
                    timeSincePostStatistics = time.time()

                mp_drawing.draw_landmarks(image, results.pose_landmarks, mp_pose.POSE_CONNECTIONS, 
                    mp_drawing.DrawingSpec(color=(255, 100, 0), thickness=2, circle_radius=4),
                    mp_drawing.DrawingSpec(color=(255, 255, 255), thickness=2, circle_radius=2))

            cv2.imshow('MediaPipe BlazePose Tracker', image)
            if cv2.waitKey(1) & 0xFF == 27: # ESC key
                break

            data = "mprot\n"
            if results.pose_world_landmarks:
                # Calculate rotations
                pose_tracker.newFrame(results)
                pose_tracker.computeRotations()
                
                pelvis_rotation = pose_tracker.getPelvisRotation()["local"].as_quat()
                pelvis_visibility = pose_tracker.getPelvisRotation()["visibility"]
                torso_rotation = pose_tracker.getTorsoRotation()["local"].as_quat()
                torso_visibility = pose_tracker.getTorsoRotation()["visibility"]
                left_shoulder_rotation = pose_tracker.getLeftShoulderRotation()["local"].as_quat()
                left_shoulder_visibility = pose_tracker.getLeftShoulderRotation()["visibility"]
                right_shoulder_rotation = pose_tracker.getRightShoulderRotation()["local"].as_quat()
                right_shoulder_visibility = pose_tracker.getRightShoulderRotation()["visibility"]
                left_elbow_rotation = pose_tracker.getLeftElbowRotation()["local"].as_quat()
                left_elbow_visibility = pose_tracker.getLeftElbowRotation()["visibility"]
                right_elbow_rotation = pose_tracker.getRightElbowRotation()["local"].as_quat()
                right_elbow_visibility = pose_tracker.getRightElbowRotation()["visibility"]
                left_hip_rotation = pose_tracker.getLeftHipRotation()["local"].as_quat()
                left_hip_visibility = pose_tracker.getLeftHipRotation()["visibility"]
                right_hip_rotation = pose_tracker.getRightHipRotation()["local"].as_quat()
                right_hip_visibility = pose_tracker.getRightHipRotation()["visibility"]
                left_knee_rotation = pose_tracker.getLeftKneeRotation()["local"].as_quat()
                left_knee_visibility = pose_tracker.getLeftKneeRotation()["visibility"]
                right_knee_rotation = pose_tracker.getRightKneeRotation()["local"].as_quat()
                right_knee_visibility = pose_tracker.getRightKneeRotation()["visibility"]
                
                data += "{}|{}|{}|{}|{}|{}\n".format(0,pelvis_rotation[0],pelvis_rotation[1],pelvis_rotation[2],pelvis_rotation[3],pelvis_visibility)
                data += "{}|{}|{}|{}|{}|{}\n".format(1,torso_rotation[0],torso_rotation[1],torso_rotation[2],torso_rotation[3],torso_visibility)
                data += "{}|{}|{}|{}|{}|{}\n".format(2,left_shoulder_rotation[0],left_shoulder_rotation[1],left_shoulder_rotation[2],left_shoulder_rotation[3],left_shoulder_visibility)
                data += "{}|{}|{}|{}|{}|{}\n".format(3,right_shoulder_rotation[0],right_shoulder_rotation[1],right_shoulder_rotation[2],right_shoulder_rotation[3],right_shoulder_visibility)
                data += "{}|{}|{}|{}|{}|{}\n".format(4,left_elbow_rotation[0],left_elbow_rotation[1],left_elbow_rotation[2],left_elbow_rotation[3],left_elbow_visibility)
                data += "{}|{}|{}|{}|{}|{}\n".format(5,right_elbow_rotation[0],right_elbow_rotation[1],right_elbow_rotation[2],right_elbow_rotation[3],right_elbow_visibility)
                data += "{}|{}|{}|{}|{}|{}\n".format(6,left_hip_rotation[0],left_hip_rotation[1],left_hip_rotation[2],left_hip_rotation[3],left_hip_visibility)
                data += "{}|{}|{}|{}|{}|{}\n".format(7,right_hip_rotation[0],right_hip_rotation[1],right_hip_rotation[2],right_hip_rotation[3],right_hip_visibility)
                data += "{}|{}|{}|{}|{}|{}\n".format(8,left_knee_rotation[0],left_knee_rotation[1],left_knee_rotation[2],left_knee_rotation[3],left_knee_visibility)
                data += "{}|{}|{}|{}|{}|{}\n".format(9,right_knee_rotation[0],right_knee_rotation[1],right_knee_rotation[2],right_knee_rotation[3],right_knee_visibility)
                
                client.sendMessage(data)
                
            # Throttle to match video FPS if not webcam
            if not is_webcam:
                elapsed = time.time() - start_time
                if elapsed < frame_delay:
                    time.sleep(frame_delay - elapsed)

    cap.release()
    cv2.destroyAllWindows()
    print("Streaming stopped.")

if __name__ == "__main__":
    main()
