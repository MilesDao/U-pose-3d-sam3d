import cv2
import numpy as np
import argparse
import os

def main():
    parser = argparse.ArgumentParser(description="Stereo Camera Calibration using Checkerboard")
    parser.add_argument("--vid1", type=str, default="../data/ngang_calib.mp4", help="Camera 1 (Left/Side) video")
    parser.add_argument("--vid2", type=str, default="../data/truoc_calib.mp4", help="Camera 2 (Right/Front) video")
    parser.add_argument("--board_w", type=int, default=9, help="Number of inner corners horizontally")
    parser.add_argument("--board_h", type=int, default=6, help="Number of inner corners vertically")
    parser.add_argument("--square_size", type=float, default=25.0, help="Square dimension in mm")
    parser.add_argument("--out", type=str, default="../data/stereo_params.npz", help="Output numpy zip file")
    
    args = parser.parse_args()

    # prepare object points, like (0,0,0), (1,0,0), (2,0,0) ....,(6,5,0)
    objp = np.zeros((args.board_w * args.board_h, 3), np.float32)
    objp[:, :2] = np.mgrid[0:args.board_w, 0:args.board_h].T.reshape(-1, 2)
    objp *= args.square_size

    objpoints = [] # 3d point in real world space
    imgpoints1 = [] # 2d points in image plane.
    imgpoints2 = []

    if not os.path.exists(args.vid1) or not os.path.exists(args.vid2):
        print(f"Error: Could not find video files. Expected \n{args.vid1}\n{args.vid2}")
        print("Please record a synchronized checkerboard video from both views.")
        # We will create a dummy parameter file just in case the user wants to test without real calibration immediately
        save_dummy_params(args.out)
        return

    cap1 = cv2.VideoCapture(args.vid1)
    cap2 = cv2.VideoCapture(args.vid2)

    if not cap1.isOpened() or not cap2.isOpened():
        print("Error: Video streams failed to open.")
        return

    print("Extracting chessboard corners from video...")
    frame_count = 0
    saved_pairs = 0
    
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)

    while True:
        ret1, img1 = cap1.read()
        ret2, img2 = cap2.read()

        if not ret1 or not ret2:
            break

        frame_count += 1
        
        # sample 1 frame every 10 frames to avoid redundant frames
        if frame_count % 10 != 0:
            continue

        gray1 = cv2.cvtColor(img1,cv2.COLOR_BGR2GRAY)
        gray2 = cv2.cvtColor(img2,cv2.COLOR_BGR2GRAY)

        ret1, corners1 = cv2.findChessboardCorners(gray1, (args.board_w, args.board_h), None)
        ret2, corners2 = cv2.findChessboardCorners(gray2, (args.board_w, args.board_h), None)

        if ret1 and ret2:
            objpoints.append(objp)
            
            corners2_1 = cv2.cornerSubPix(gray1, corners1, (11,11), (-1,-1), criteria)
            imgpoints1.append(corners2_1)
            
            corners2_2 = cv2.cornerSubPix(gray2, corners2, (11,11), (-1,-1), criteria)
            imgpoints2.append(corners2_2)
            
            saved_pairs += 1
            print(f"Verified pair {saved_pairs}")

            cv2.drawChessboardCorners(img1, (args.board_w, args.board_h), corners2_1, ret1)
            cv2.drawChessboardCorners(img2, (args.board_w, args.board_h), corners2_2, ret2)
            cv2.imshow('Cam 1', img1)
            cv2.imshow('Cam 2', img2)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

    cap1.release()
    cap2.release()
    cv2.destroyAllWindows()

    if saved_pairs < 5:
        print("Not enough pairs found for calibration (need >= 5). Using dummy fallback...")
        save_dummy_params(args.out)
        return

    print(f"\nFound {saved_pairs} valid checkerboard pairs. Running Calibration...")

    imshape = gray1.shape[::-1]
    
    # 1. Individual Calibration
    ret1, mtx1, dist1, rvecs1, tvecs1 = cv2.calibrateCamera(objpoints, imgpoints1, imshape, None, None)
    ret2, mtx2, dist2, rvecs2, tvecs2 = cv2.calibrateCamera(objpoints, imgpoints2, imshape, None, None)

    print("\nCam 1 Matrix:", mtx1)
    print("Cam 2 Matrix:", mtx2)

    # 2. Stereo Calibration
    flags = cv2.CALIB_FIX_INTRINSIC
    retStereo, M1, d1, M2, d2, R, T, E, F = cv2.stereoCalibrate(
        objpoints, imgpoints1, imgpoints2, 
        mtx1, dist1, mtx2, dist2, imshape, 
        criteria=criteria, flags=flags)

    print(f"\nStereo Calibration RMS: {retStereo}")
    print("Rotation between cameras:\n", R)
    print("Translation between cameras:\n", T)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    np.savez(args.out, mtx1=M1, dist1=d1, mtx2=M2, dist2=d2, R=R, T=T)
    print(f"Calibration successfully saved to {args.out}")

def save_dummy_params(out_path):
    print("Saving dummy generic 90-degree stereo parameters for testing.")
    mtx1 = np.array([[1000, 0, 640], [0, 1000, 360], [0, 0, 1]], dtype=np.float32)
    mtx2 = np.array([[1000, 0, 640], [0, 1000, 360], [0, 0, 1]], dtype=np.float32)
    dist1 = np.zeros((5,), dtype=np.float32)
    dist2 = np.zeros((5,), dtype=np.float32)
    
    # 90 degrees around Y axis
    R = np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]], dtype=np.float64)
    # Camera 2 is offset by 2 meters in X
    T = np.array([[2000.0], [0.0], [0.0]], dtype=np.float64)
    
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    np.savez(out_path, mtx1=mtx1, dist1=dist1, mtx2=mtx2, dist2=dist2, R=R, T=T)

if __name__ == '__main__':
    main()
