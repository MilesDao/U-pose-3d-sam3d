using UnityEngine;
using System.IO;

public class ExportCameraParams : MonoBehaviour
{
    public string outputFileName = "unity_cameras.json";
    public int videoWidth = 1920; 
    public int videoHeight = 1080;

    [System.Serializable]
    public class CameraData
    {
        public string camera_name;
        public float[] position;     // World space x, y, z
        public float[] rotation;     // Euler angles x, y, z
        public float fov;
        public int width;
        public int height;
        
        // 3x3 Intrinsic matrix (flattened row-major)
        public float[] intrinsic; 
        
        // 4x4 Extrinsic Matrix (World-to-Camera, flattened row-major)
        public float[] extrinsic;
    }

    [System.Serializable]
    public class CameraList
    {
        public CameraData[] cameras;
    }

    void Start()
    {
        ExportCameras();
    }

    void ExportCameras()
    {
        Camera[] allCameras = Camera.allCameras;
        CameraList camList = new CameraList();
        camList.cameras = new CameraData[allCameras.Length];

        for (int i = 0; i < allCameras.Length; i++)
        {
            Camera cam = allCameras[i];
            CameraData data = new CameraData();
            data.camera_name = cam.gameObject.name;

            Transform t = cam.transform;
            data.position = new float[] { t.position.x, t.position.y, t.position.z };
            data.rotation = new float[] { t.eulerAngles.x, t.eulerAngles.y, t.eulerAngles.z };
            data.fov = cam.fieldOfView;
            
            // To ensure matching with the recorded video, use manual dimensions rather than Screen 
            // since Screen dimensions can change if the editor window is resized.
            data.width = videoWidth;
            data.height = videoHeight;

            // --- 1. Extrinsic Matrix (World-to-Camera) ---
            // Unity's worldToCameraMatrix converts points from World space to Camera space.
            // Note: Unity uses a left-handed coordinate system.
            Matrix4x4 ext = cam.worldToCameraMatrix;
            data.extrinsic = new float[] {
                ext.m00, ext.m01, ext.m02, ext.m03,
                ext.m10, ext.m11, ext.m12, ext.m13,
                ext.m20, ext.m21, ext.m22, ext.m23,
                ext.m30, ext.m31, ext.m32, ext.m33
            };

            // --- 2. Intrinsic Matrix ---
            // Calculate focal length from vertical Field of View (FOV)
            float fovY = cam.fieldOfView * Mathf.Deg2Rad;
            float focalLengthY = videoHeight / (2f * Mathf.Tan(fovY / 2f));
            // Assuming square pixels
            float focalLengthX = focalLengthY; 
            
            float cx = videoWidth / 2f;
            float cy = videoHeight / 2f;

            // 3x3 Intrinsic matrix K
            data.intrinsic = new float[] {
                focalLengthX, 0, cx,
                0, focalLengthY, cy,
                0, 0, 1
            };

            camList.cameras[i] = data;
        }

        string json = JsonUtility.ToJson(camList, true);
        
        // This will save next to your Assets folder in the root Unity Project directory
        string path = Path.Combine(Directory.GetCurrentDirectory(), outputFileName);
        File.WriteAllText(path, json);
        Debug.Log("✅ Multi-View Cameras exported to: " + path);
    }
}
