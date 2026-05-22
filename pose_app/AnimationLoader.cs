using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using System.IO;

[System.Serializable]
public class JointData
{
    public float x;
    public float y;
    public float z;
}

[System.Serializable]
public class FrameData
{
    public int frame_index;
    public List<JointData> joints;
}

[System.Serializable]
public class PoseSequence
{
    public int num_frames;
    public int num_joints;
    public List<FrameData> frames;
}

public class AnimationLoader : MonoBehaviour
{
    public string jsonFileName = "unity_keypoints.json";
    public PoseSequence poseSequence;

    public Transform[] jointSpheres; // Array to hold spherical GameObjects representing joints

    private int currentFrame = 0;
    public float frameRate = 30f;
    private float timer = 0f;

    void Start()
    {
        string filePath = Path.Combine(Application.dataPath, jsonFileName);
        
        if (File.Exists(filePath))
        {
            string jsonContent = File.ReadAllText(filePath);
            poseSequence = JsonUtility.FromJson<PoseSequence>(jsonContent);
            Debug.Log($"Loaded {poseSequence.num_frames} frames tracking {poseSequence.num_joints} joints.");
            
            // Create dummy spheres if none provided
            if (jointSpheres == null || jointSpheres.Length == 0)
            {
                jointSpheres = new Transform[poseSequence.num_joints];
                for (int i = 0; i < poseSequence.num_joints; i++)
                {
                    GameObject sphere = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                    sphere.transform.localScale = new Vector3(0.05f, 0.05f, 0.05f);
                    sphere.name = $"Joint_{i}";
                    jointSpheres[i] = sphere.transform;
                }
            }
        }
        else
        {
            Debug.LogError($"JSON File not found at {filePath}");
        }
    }

    void Update()
    {
        if (poseSequence == null || poseSequence.frames.Count == 0) return;

        timer += Time.deltaTime;
        if (timer >= 1f / frameRate)
        {
            timer = 0f;
            currentFrame = (currentFrame + 1) % poseSequence.num_frames;
            UpdateJoints(currentFrame);
        }
    }

    void UpdateJoints(int frameIndex)
    {
        FrameData frameData = poseSequence.frames[frameIndex];
        
        for (int i = 0; i < poseSequence.num_joints; i++)
        {
            // Update physical position, multiplying by an arbitrary scale factor if needed
            Vector3 pos = new Vector3(
                frameData.joints[i].x,
                frameData.joints[i].y,
                frameData.joints[i].z
            );
            
            jointSpheres[i].position = pos;
        }
    }
}
