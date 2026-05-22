import argparse
import subprocess
import time
import os
import sys

# User Configurations
UNITY_EXE = r"C:\Program Files\Unity\Hub\Editor\6000.3.11f1\Editor\Unity.exe"
UNITY_PROJ = r"C:\Users\Acer\dieu-lenh-win"

def main():
    parser = argparse.ArgumentParser(description="End-to-End Pose to MP4 Pipeline")
    parser.add_argument("--input", required=True, help="Input JSON pose data")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Error: {args.input} does not exist.")
        return

    print("====================================")
    print("=== STARTING AUTORECORD PIPELINE ===")
    print("====================================")
    
    # 1. Launch Unity in Background
    print(f"\n[1/3] Launching Unity Engine (Headless Mode)...")
    print(f"      Project: {UNITY_PROJ}")

    log_file = "unity_headless_log.txt"
    if os.path.exists(log_file):
        try:
            os.remove(log_file)
        except Exception:
            pass

    try:
        subprocess.run(["taskkill", "/F", "/IM", "Unity.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2) # Give Windows a second to release the file locks
    except Exception:
        pass

    
    unity_cmd = [
        UNITY_EXE,
        "-projectPath", UNITY_PROJ,
        "-batchmode",
        "-executeMethod", "AutoRecorder.HeadlessStart",
        "-logFile", "unity_headless_log.txt" 
    ]
    
    unity_process = subprocess.Popen(unity_cmd)
    
    print("    Waiting for Unity to start and bind to UDP port (this may take 5-30 seconds)...")
    
    # Wait until Unity explicitly logs that it is ready to receive UDP data
    log_file = "unity_headless_log.txt"
    unity_ready = False
    start_wait = time.time()
    status_prefix = "Waiting for Unity to start"

    while not unity_ready:
        if unity_process.poll() is not None:
             print("\n[!] Unity process crashed or exited unexpectedly.")
             return

        if time.time() - start_wait > 90:
             print("\n[!] Timed out waiting for Unity to start.")
             unity_process.kill()
             return

        if os.path.exists(log_file):
            try:
                with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                    if "Waiting for messages @Port" in content:
                        unity_ready = True
                        break
            except Exception:
                pass
        
        time.sleep(1)
        sys.stdout.write(f"\r      {status_prefix}... ({int(time.time() - start_wait)}s)")
        sys.stdout.flush()
    
    print("\n\n[2/3] Streaming Pose Data to Unity via UDP...")
    stream_cmd = [
        sys.executable, os.path.join("pose_app", "stream_sam3d_udp.py"),
        "--input", args.input,
        "--once"
    ]
    
    try:
        subprocess.run(stream_cmd, check=True)
    except subprocess.CalledProcessError:
        print("\n[!] Python Stream interrupted or failed. Attempting to kill Unity...")
        unity_process.kill()
        return
    except KeyboardInterrupt:
        print("\n[!] Pipeline Cancelled by User. Attempting to kill Unity...")
        unity_process.kill()
        return

    # 3. Wait for Unity to detect the EOF signal and flush the video
    print(f"\n[3/3] Finalizing & Saving Videos...")
    print(f"      Please wait while Unity encodes the MP4 files...")
    
    last_frame_logged = 0
    recording_active = False
    try:
        while True:
            if unity_process.poll() is not None:
                break
            
            # Efficiently read the end of the log file (Increased buffer to 64KB to handle spam)
            if os.path.exists(log_file):
                try:
                    with open(log_file, "rb") as f:
                        f_size = os.path.getsize(log_file)
                        if f_size > 64000:
                            f.seek(-64000, 2)
                        content = f.read().decode("utf-8", errors="ignore")
                        
                        # Once recording starts, it stays active
                        if not recording_active:
                            if "[AutoRecorder] Triple Recording Successfully Started!" in content:
                                recording_active = True
                            elif "Processing Frame:" in content:
                                # Fallback: if we see frames, recording MUST be active
                                recording_active = True
                        
                        if "Processing Frame:" in content:
                            # Find the last occurrence
                            parts = content.split("Processing Frame:")
                            last_part = parts[-1].split("\n")[0].strip()
                            try:
                                f_num = int(last_part)
                                if f_num > last_frame_logged:
                                    last_frame_logged = f_num
                            except Exception: pass

                        if recording_active:
                            sys.stdout.write(f"\r      [○ RENDERING BACKLOG] Frame: {last_frame_logged} processed... ")
                        else:
                            sys.stdout.write(f"\r      [○ INITIALIZING] Unity is booting up... ")
                        
                        if "End of File signal received!" in content:
                            sys.stdout.write(f"\r      [✔ FINISHED] All frames rendered. Encoding MP4... ")
                        
                        sys.stdout.flush()
                except Exception:
                    pass
            
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n\n[!] Pipeline Stopped by User. Cleaning up Unity...")
        unity_process.kill()
        return
    
    if unity_process.returncode == 0:
        print("\n====================================")
        print("=== PIPELINE SUCCESS             ===")
        print(f"=== 3 Videos saved to: {os.path.join(UNITY_PROJ, 'Recordings')} ===")
        print("    -> output_front_[timestamp].mp4")
        print("    -> output_left_[timestamp].mp4")
        print("    -> output_right_[timestamp].mp4")
        print("    -> camera_parameters_[timestamp].json (Rotation Parameters)")
        print("====================================")
    else:
        print("\n====================================")
        print("=== PIPELINE WARNING             ===")
        print(f"=== Unity quit with code {unity_process.returncode}. Check unity_headless_log.txt ===")
        print("====================================")

if __name__ == "__main__":
    main()
