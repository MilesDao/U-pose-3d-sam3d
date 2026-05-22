import os
import requests
import json
import glob

data_dir = 'data'
result_dir = 'result'
# Using cuda:3 as tests confirmed it has available memory
url = 'http://10.1.6.52:8127/extract?device=cuda:3'

os.makedirs(result_dir, exist_ok=True)

video_files = glob.glob(os.path.join(data_dir, '*.mp4'))

# Prioritize vid01.mp4 as requested
video_files.sort(key=lambda x: (os.path.basename(x) != 'vid01.mp4', x))

for vid_path in video_files:
    basename = os.path.basename(vid_path)
    print(f"Processing {basename}...")
    try:
        with open(vid_path, 'rb') as f:
            files = {'video': (basename, f, 'video/mp4')}
            response = requests.post(url, files=files)
            
        if response.status_code == 200:
            result_path = os.path.join(result_dir, os.path.splitext(basename)[0] + '.json')
            with open(result_path, 'w', encoding='utf-8') as out_f:
                json.dump(response.json(), out_f, ensure_ascii=False, indent=2)
            print(f"Saved {result_path}")
        else:
            print(f"Error {response.status_code} for {basename}: {response.text}")
    except Exception as e:
        print(f"Exception for {basename}: {e}")
