import requests
import os
import argparse
import sys
import json

def process_video_via_api(video_path, api_url, output_dir):
    if not os.path.exists(video_path):
        print(f"Error: Video file {video_path} not found.")
        return

    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        print(f"Created output directory: {output_dir}")

    # Prepare file for upload
    filename = os.path.basename(video_path)
    output_filename = os.path.splitext(filename)[0] + ".json"
    output_path = os.path.join(output_dir, output_filename)

    print(f"📤 Uploading {video_path} to API...")
    
    try:
        with open(video_path, 'rb') as f:
            files = {'file': (filename, f, 'video/mp4')}
            data = {'return_json': 'true'}
            
            response = requests.post(api_url, files=files, data=data)
            
        if response.status_code == 200:
            print("Successfully processed video.")
            try:
                # API might return JSON directly or a binary file if not requested correctly
                result_json = response.json()
                with open(output_path, 'w') as out_f:
                    json.dump(result_json, out_f, indent=4)
                print(f"Result saved to {output_path}")
            except json.JSONDecodeError:
                print("Error: API response is not valid JSON.")
                print(f"Response preview: {response.text[:200]}")
        else:
            print(f"Error: API returned status code {response.status_code}")
            print(f"Response: {response.text}")

    except requests.exceptions.RequestException:
        print("❌ Cannot connect to API. Check IP/port or server status.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Process video via RTMPose3D API")
    parser.add_argument("--input", default="data/ngang.mp4", help="Path to input video")
    parser.add_argument("--api", default="http://10.1.6.52:8000/predict", help="API URL")
    parser.add_argument("--output_dir", default="results_rtm3d", help="Directory to save JSON results")
    
    args = parser.parse_args()
    
    process_video_via_api(args.input, args.api, args.output_dir)
