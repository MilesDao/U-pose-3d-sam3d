using UnityEngine;
using System.Linq;
using System;
using System.IO;
using System.Threading;
using System.Collections.Generic;
using System.Net.Sockets;
using System.Net;
using System.Text;

public enum Landmark
{
    NOSE = 0, LEFT_EYE_INNER = 1, LEFT_EYE = 2, LEFT_EYE_OUTER = 3,
    RIGHT_EYE_INNER = 4, RIGHT_EYE = 5, RIGHT_EYE_OUTER = 6,
    LEFT_EAR = 7, RIGHT_EAR = 8, MOUTH_LEFT = 9, MOUTH_RIGHT = 10,
    LEFT_SHOULDER = 11, RIGHT_SHOULDER = 12, LEFT_ELBOW = 13, RIGHT_ELBOW = 14,
    LEFT_WRIST = 15, RIGHT_WRIST = 16, LEFT_PINKY = 17, RIGHT_PINKY = 18,
    LEFT_INDEX = 19, RIGHT_INDEX = 20, LEFT_THUMB = 21, RIGHT_THUMB = 22,
    LEFT_HIP = 23, RIGHT_HIP = 24, LEFT_KNEE = 25, RIGHT_KNEE = 26,
    LEFT_ANKLE = 27, RIGHT_ANKLE = 28, LEFT_HEEL = 29, RIGHT_HEEL = 30,
    LEFT_FOOT_INDEX = 31, RIGHT_FOOT_INDEX = 32, PELVIS = 33, SPINE = 34,
    SHOULDER_CENTER = 35, NECK = 36, HEAD = 37, NONE = 40
}

class ServerUDP
{
    UdpClient server;
    IPEndPoint endPoint;
    bool open;

    const int BUFFER_SIZE = 1024;
    byte[] buffer = new byte[BUFFER_SIZE];
    string latestResponse;

    string[] eom = new string[] { "<EOM>" };
    Queue<string> messageBuffer = new Queue<string>(); 
    int maxMessageBufferSize;
    bool suppressWarnings;

    int port;

    public ServerUDP(string ip, int port, bool suppressWarnings = true, int maximumMessageBufferSize = 100)
    {
        server = new UdpClient(port, AddressFamily.InterNetwork);
        endPoint = default(IPEndPoint);
        maxMessageBufferSize = maximumMessageBufferSize;
        this.port = port;
        this.suppressWarnings = suppressWarnings;
    }
    public void Connect() { open = true; }
    public void Disconnect() { server.Close(); open = false; }
    public void StartListeningAsync()
    {
        Thread t = new Thread(new ThreadStart(StartListening));
        t.Start();
    }
    public void StartListening()
    {
        Debug.Log("Waiting for messages @Port:" + port);
        messageBuffer.Clear();
        open = true;

        while (open)
        {
            try
            {
                buffer = server.Receive(ref endPoint);
                if (buffer.Length > 0)
                {
                    latestResponse = Encoding.UTF8.GetString(buffer, 0, buffer.Length);
                    string[] sa = latestResponse.Split(eom, StringSplitOptions.None);
                    for (int i = 0; i < sa.Length - 1; ++i)
                    {
                        if (messageBuffer.Count >= maxMessageBufferSize)
                        {
                            messageBuffer.Dequeue();
                            if (!suppressWarnings)
                                Debug.Log("Too slow to keep up with packets being sent (dropping old data). Make sure you are getting messages with GetMessage().");
                        }
                        messageBuffer.Enqueue(sa[i]);
                    }
                }
            }
            catch (ObjectDisposedException) { break; }
            catch (SocketException ex)
            {
                if (open)
                {
                    Debug.Log("Connection lost. Retrying...");
                    System.Threading.Thread.Sleep(1000);
                }
                else break;
            }
            catch (Exception ex)
            {
                if (open) Debug.Log("Error in UDP Receive: " + ex.Message);
                break;
            }
        }
    }
    public bool HasMessage() { return messageBuffer.Count > 0; }
    public string GetMessage() { return messageBuffer.Dequeue(); }
}

[DefaultExecutionOrder(-1)]
public class ReadyPlayerAvatar : MonoBehaviour
{
    [Header("Network Tracking Settings")]
    public string host = "127.0.0.1";
    public int port = 52733; 
    public float multiplier = 10f;
    public float landmarkScale = 1f;
    public bool RestrictMotionRange = true;
    public bool MMPose;
    public int Delay = 0;
    
    [Header("Avatar Settings")]
    public bool moveToFloor = false;
    public float floorLevel = -1;
    public TextAsset mappingJson;
    public bool showDebugLandmarks = false;
    private bool stopRecordingQueued = false;

    // Avatar state
    private bool AVATAR_LOADED = false;
    private Quaternion initialHipsRotation;
    
    // Tracking & Networking State
    private ServerUDP server;
    private Transform bodyParent;
    private GameObject linePrefab;
    private BodyTracker body;
    private long frame_counter = 0;
    private long previous_frame = 0;

    // Unity Bones
    private Transform Hips;
    private Transform Spine;
    private Transform LeftUpLeg;
    private Transform LeftLeg;
    private Transform LeftFoot;
    private Transform RightUpLeg;
    private Transform RightLeg;
    private Transform RightFoot;
    private Transform LeftShoulder;
    private Transform LeftArm;
    private Transform LeftForeArm;
    private Transform LeftHand;
    private Transform LeftPalm;
    private Transform RightShoulder;
    private Transform RightArm;
    private Transform RightForeArm;
    private Transform RightHand;
    private Transform RightPalm;

    // Memory Buffer for delay
    public int BufferSize = 101;
    Quaternion[] PelvisBuf;
    Quaternion[] SpineBuf;
    Quaternion[] RightShoulderBuf;
    Quaternion[] LeftShoulderBuf;
    Quaternion[] LeftForeArmBuf;
    Quaternion[] RightForeArmBuf;
    Quaternion[] RightUpLegBuf;
    Quaternion[] LeftUpLegBuf;
    Quaternion[] LeftLegBuf;
    Quaternion[] RightLegBuf;
    private int bufferI = 0;

    [System.Serializable]
    public class BoneMap
    {
        public string Hips = "Hips";
        public string Spine = "Spine";
        public string Spine1 = "Spine1";
        public string Spine2 = "Spine2";
        public string LeftUpLeg = "LeftUpLeg";
        public string LeftLeg = "LeftLeg";
        public string LeftFoot = "LeftFoot";
        public string RightUpLeg = "RightUpLeg";
        public string RightLeg = "RightLeg";
        public string RightFoot = "RightFoot";
        public string LeftShoulder = "LeftShoulder";
        public string LeftArm = "LeftArm";
        public string LeftForeArm = "LeftForeArm";
        public string LeftHand = "LeftHand";
        public string RightShoulder = "RightShoulder";
        public string RightArm = "RightArm";
        public string RightForeArm = "RightForeArm";
        public string RightHand = "RightHand";
    }
    private BoneMap currentMap = new BoneMap();

    private void Awake()
    {
        // Forcefully kill all audio listeners to prevent console spam in headless mode
        AudioListener[] listeners = UnityEngine.Object.FindObjectsByType<AudioListener>(FindObjectsSortMode.None);
        foreach(var l in listeners) {
            Debug.Log("[ReadyPlayerAvatar] Cleaning up redundant AudioListener: " + l.gameObject.name);
            UnityEngine.Object.DestroyImmediate(l);
        }
    }

    private void Start()
    {
        // 1. Initialize Unity Avatar and Bone Mappings
        InitializeAvatar();

        // 2. Initialize Memory Buffers
        PelvisBuf = new Quaternion[BufferSize];
        SpineBuf = new Quaternion[BufferSize];
        RightShoulderBuf = new Quaternion[BufferSize];
        LeftShoulderBuf = new Quaternion[BufferSize];
        RightForeArmBuf = new Quaternion[BufferSize];
        LeftForeArmBuf = new Quaternion[BufferSize];
        RightUpLegBuf = new Quaternion[BufferSize];
        LeftUpLegBuf = new Quaternion[BufferSize];
        RightLegBuf = new Quaternion[BufferSize];
        LeftLegBuf = new Quaternion[BufferSize];
        for (int i = 0; i < BufferSize; i++)
        {
            RightUpLegBuf[i] = Quaternion.Euler(0, 0, 180);
            LeftUpLegBuf[i] = Quaternion.Euler(0, 0, 180);
        }

        // 3. Initialize Tracking Skeletons 
        System.Globalization.CultureInfo.DefaultThreadCurrentCulture = System.Globalization.CultureInfo.InvariantCulture;

        GameObject child = new GameObject("Landmarks");
        child.transform.SetParent(transform);
        child.transform.localPosition = new Vector3(0, -5, 20);
        child.SetActive(showDebugLandmarks);
        bodyParent = child.transform;

        linePrefab = new GameObject("linePrefab");
        LineRenderer lineRenderer = linePrefab.AddComponent<LineRenderer>();
        lineRenderer.startWidth = 0.1f;
        lineRenderer.endWidth = 0.1f;
        lineRenderer.material = new Material(Shader.Find("Sprites/Default"));
        lineRenderer.startColor = Color.cyan;
        lineRenderer.endColor = Color.cyan;

        body = new BodyTracker(bodyParent, linePrefab, landmarkScale);

        // 4. Start Network 
        Debug.Log("Starting Network...");
        server = new ServerUDP(host, port, true, 999999);
        server.Connect();
        server.StartListeningAsync();
    }

    private void InitializeAvatar()
    {
        if (mappingJson != null)
        {
            try
            {
                currentMap = JsonUtility.FromJson<BoneMap>(mappingJson.text);
                Debug.Log($"[ReadyPlayerAvatar] Loaded bone mapping from {mappingJson.name}");
            }
            catch (System.Exception e) { Debug.LogError($"[ReadyPlayerAvatar] Failed to parse JSON mapping: {e.Message}"); }
        }

        Hips = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.Hips);
        if (Hips != null) initialHipsRotation = Hips.localRotation;
        Spine = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.Spine);
        Transform Spine1 = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.Spine1);
        if (Spine1 != null) Spine1.localRotation = Quaternion.Euler(0, 0, 0);
        Transform Spine2 = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.Spine2);
        if (Spine2 != null) Spine2.localRotation = Quaternion.Euler(0, 0, 0);

        LeftUpLeg = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.LeftUpLeg);
        LeftLeg = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.LeftLeg);
        RightUpLeg = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.RightUpLeg);
        RightLeg = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.RightLeg);
        
        LeftFoot = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.LeftFoot);
        if (LeftFoot != null)
        {
            GameObject colliderHolder = new GameObject("LeftFootCollider");
            colliderHolder.transform.SetParent(LeftFoot);
            colliderHolder.transform.localPosition = new Vector3(0, 0.125f, 0);
            colliderHolder.transform.localRotation = Quaternion.Euler(-55, 0, 0);
            Rigidbody rb = colliderHolder.AddComponent<Rigidbody>();
            rb.isKinematic = true;
            rb.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
            BoxCollider footCollider = colliderHolder.AddComponent<BoxCollider>();
            footCollider.size = new Vector3(0.15f, 0.1f, 0.3f);
            colliderHolder.AddComponent<KickForce>();
        }

        RightFoot = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.RightFoot);
        if (RightFoot != null)
        {
            GameObject colliderHolder = new GameObject("RightFootCollider");
            colliderHolder.transform.SetParent(RightFoot);
            colliderHolder.transform.localPosition = new Vector3(0, 0.125f, 0);
            colliderHolder.transform.localRotation = Quaternion.Euler(-55, 0, 0);
            Rigidbody rb = colliderHolder.AddComponent<Rigidbody>();
            rb.isKinematic = true;
            rb.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
            BoxCollider footCollider = colliderHolder.AddComponent<BoxCollider>();
            footCollider.size = new Vector3(0.15f, 0.1f, 0.3f);
            colliderHolder.AddComponent<KickForce>();
        }

        LeftShoulder = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.LeftShoulder);
        if (LeftShoulder != null) LeftShoulder.localRotation = Quaternion.Euler(0, 0, 90);
        LeftArm = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.LeftArm);
        LeftForeArm = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.LeftForeArm);
        LeftHand = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.LeftHand);
        if (LeftHand != null)
        {
            GameObject leftPalm = new GameObject("LeftPalm");
            leftPalm.transform.parent = LeftHand;
            leftPalm.transform.localPosition = new Vector3(0, 0.07f, 0.04f);
            leftPalm.transform.localRotation = Quaternion.Euler(0, 0, 0);
            LeftPalm = leftPalm.transform;

            GameObject colliderHolder = new GameObject("LeftHandCollider");
            colliderHolder.transform.SetParent(LeftHand);
            colliderHolder.transform.localPosition = new Vector3(0, 0.1f, 0);
            colliderHolder.transform.localRotation = Quaternion.Euler(-90, 0, 0);
            Rigidbody rb = colliderHolder.AddComponent<Rigidbody>();
            rb.isKinematic = true;
            rb.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
            BoxCollider footCollider = colliderHolder.AddComponent<BoxCollider>();
            footCollider.size = new Vector3(0.15f, 0.1f, 0.2f);
            colliderHolder.AddComponent<KickForce>();
        }

        RightShoulder = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.RightShoulder);
        if (RightShoulder != null) RightShoulder.localRotation = Quaternion.Euler(0, 0, -90);
        RightArm = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.RightArm);
        RightForeArm = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.RightForeArm);
        RightHand = GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name == currentMap.RightHand);
        if (RightHand != null)
        {
            GameObject rightPalm = new GameObject("RightPalm");
            rightPalm.transform.parent = RightHand;
            rightPalm.transform.localPosition = new Vector3(0, 0.07f, 0.04f);
            rightPalm.transform.localRotation = Quaternion.Euler(0, 0, 0);
            RightPalm = rightPalm.transform;

            GameObject colliderHolder = new GameObject("RightHandCollider");
            colliderHolder.transform.SetParent(RightHand);
            colliderHolder.transform.localPosition = new Vector3(0, 0.1f, 0);
            colliderHolder.transform.localRotation = Quaternion.Euler(-90, 0, 0);
            Rigidbody rb = colliderHolder.AddComponent<Rigidbody>();
            rb.isKinematic = true;
            rb.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
            BoxCollider footCollider = colliderHolder.AddComponent<BoxCollider>();
            footCollider.size = new Vector3(0.15f, 0.1f, 0.2f);
            colliderHolder.AddComponent<KickForce>();
        }

        AVATAR_LOADED = true;
    }

    private void Update()
    {
        if (stopRecordingQueued)
        {
            stopRecordingQueued = false;
#if UNITY_EDITOR
            System.Type type = System.Type.GetType("AutoRecorder, Assembly-CSharp-Editor");
            if (type != null) {
                System.Reflection.MethodInfo method = type.GetMethod("HeadlessStop", System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Static);
                if (method != null) method.Invoke(null, null);
            } else {
                UnityEditor.EditorApplication.isPlaying = false;
                UnityEditor.EditorApplication.Exit(0);
            }
#endif
        }

        ProcessNetworkMessages();

        if (!AVATAR_LOADED || body == null) return;

        UpdateBodyMath(body);

        long current_frame = frame_counter;
        if (current_frame > previous_frame)
        {
            // Update memory buffers
            PelvisBuf[bufferI] = body.rotations[(int)Landmark.PELVIS];
            SpineBuf[bufferI] = body.rotations[(int)Landmark.SHOULDER_CENTER];
            RightShoulderBuf[bufferI] = body.rotations[(int)Landmark.RIGHT_SHOULDER];
            LeftShoulderBuf[bufferI] = body.rotations[(int)Landmark.LEFT_SHOULDER];
            LeftForeArmBuf[bufferI] = body.rotations[(int)Landmark.LEFT_ELBOW];
            RightForeArmBuf[bufferI] = body.rotations[(int)Landmark.RIGHT_ELBOW];
            RightUpLegBuf[bufferI] = body.rotations[(int)Landmark.RIGHT_HIP];
            LeftUpLegBuf[bufferI] = body.rotations[(int)Landmark.LEFT_HIP];
            LeftLegBuf[bufferI] = body.rotations[(int)Landmark.LEFT_KNEE];
            RightLegBuf[bufferI] = body.rotations[(int)Landmark.RIGHT_KNEE];
            
            bufferI += 1;
            if (bufferI >= BufferSize) bufferI = 0;
            previous_frame = current_frame;
        }

        // Apply Rotations to Character
        if (Hips)
        {
            Quaternion targetRotation = GetRotation(Landmark.PELVIS, Delay);
            Vector3 euler = targetRotation.eulerAngles;
            // Strike Y-axis rotation constraint to maintain relative orientation
            targetRotation = Quaternion.Euler(euler.x, 0, euler.z);
            Hips.localRotation = initialHipsRotation * targetRotation;
        }
        if (Spine) Spine.localRotation = GetRotation(Landmark.SHOULDER_CENTER, Delay);
        if (RightArm) RightArm.localRotation = Quaternion.Euler(0, 0, 90) * GetRotation(Landmark.RIGHT_SHOULDER, Delay);
        if (LeftArm) LeftArm.localRotation = Quaternion.Euler(0, 0, -90) * GetRotation(Landmark.LEFT_SHOULDER, Delay);
        
        if (LeftForeArm) LeftForeArm.localRotation = GetRotation(Landmark.LEFT_ELBOW, Delay);
        if (RightForeArm) RightForeArm.localRotation = GetRotation(Landmark.RIGHT_ELBOW, Delay);
        if (RightUpLeg) RightUpLeg.localRotation = GetRotation(Landmark.RIGHT_HIP, Delay);
        if (LeftUpLeg) LeftUpLeg.localRotation = GetRotation(Landmark.LEFT_HIP, Delay);
        if (LeftLeg) LeftLeg.localRotation = GetRotation(Landmark.LEFT_KNEE, Delay);
        if (RightLeg) RightLeg.localRotation = GetRotation(Landmark.RIGHT_KNEE, Delay);

        if (moveToFloor) MoveToFloor(floorLevel);
    }

    public Quaternion GetRotation(Landmark landmark, int back_in_time = 0)
    {
        int j = bufferI - 1 + back_in_time;
        while (j < 0) j += BufferSize;
        j = j % BufferSize;

        switch (landmark)
        {
            case Landmark.PELVIS: return PelvisBuf[j];
            case Landmark.SHOULDER_CENTER: return SpineBuf[j];
            case Landmark.RIGHT_SHOULDER: return RightShoulderBuf[j];
            case Landmark.LEFT_SHOULDER: return LeftShoulderBuf[j];
            case Landmark.RIGHT_ELBOW: return RightForeArmBuf[j];
            case Landmark.LEFT_ELBOW: return LeftForeArmBuf[j];
            case Landmark.RIGHT_HIP: return RightUpLegBuf[j];
            case Landmark.LEFT_HIP: return LeftUpLegBuf[j];
            case Landmark.RIGHT_KNEE: return RightLegBuf[j];
            case Landmark.LEFT_KNEE: return LeftLegBuf[j];
            default: return Quaternion.identity;
        }
    }

    private void MoveToFloor(float floorY)
    {
        if (LeftFoot == null || RightFoot == null) return;
        Vector3 pos = transform.position;
        float min = Mathf.Min(LeftFoot.position.y, RightFoot.position.y);
        transform.position = new Vector3(pos.x, pos.y + (floorY - min), pos.z);
    }

    public bool isLoaded() { return AVATAR_LOADED; }
    public GameObject getLeftHand() { return LeftHand != null ? LeftHand.gameObject : null; }
    public GameObject getRightHand() { return RightHand != null ? RightHand.gameObject : null; }
    public GameObject getLeftFoot() { return LeftFoot != null ? LeftFoot.gameObject : null; }
    public GameObject getRightFoot() { return RightFoot != null ? RightFoot.gameObject : null; }
    public GameObject getLeftForeArm() { return LeftForeArm != null ? LeftForeArm.gameObject : null; }
    public GameObject getRightForeArm() { return RightForeArm != null ? RightForeArm.gameObject : null; }
    public GameObject getLeftLeg() { return LeftLeg != null ? LeftLeg.gameObject : null; }
    public GameObject getRightLeg() { return RightLeg != null ? RightLeg.gameObject : null; }
    public GameObject getLeftShoulder() { return LeftShoulder != null ? LeftShoulder.gameObject : null; }
    public GameObject getRightShoulder() { return RightShoulder != null ? RightShoulder.gameObject : null; }
    public GameObject getLeftUpLeg() { return LeftUpLeg != null ? LeftUpLeg.gameObject : null; }
    public GameObject getRightUpLeg() { return RightUpLeg != null ? RightUpLeg.gameObject : null; }
    public GameObject getLeftPalm() { return LeftPalm != null ? LeftPalm.gameObject : null; }
    public GameObject getRightPalm() { return RightPalm != null ? RightPalm.gameObject : null; }

    public long getFrameCounter()
    {
        return frame_counter;
    }

    private void OnDisable()
    {
        if (server != null)
        {
            Debug.Log("Server disconnected.");
            server.Disconnect();
        }
    }

    // ============================================
    // IK MATH FUNCTIONS FROM UPose
    // ============================================
    private Transform GetLandmark(Landmark mark) { return body.instances[(int)mark].transform; }

    private void CalculatePelvisRotation(BodyTracker b)
    {
        Vector3 p1 = b.instances[(int)Landmark.LEFT_HIP].transform.localPosition;
        Vector3 p2 = b.instances[(int)Landmark.RIGHT_HIP].transform.localPosition;
        Vector3 direction = (p2 - p1).normalized;
        Vector3 directionXZ = new Vector3(direction.x, 0, direction.z).normalized;
        float signedAngle = Vector3.SignedAngle(directionXZ, Vector3.right, Vector3.up);
        b.instances[(int)Landmark.PELVIS].transform.localRotation = Quaternion.Euler(0, -signedAngle, 0);
    }

    private void CalculateTorsoRotation(BodyTracker b)
    {
        Vector3 p1 = b.instances[(int)Landmark.PELVIS].transform.localPosition;
        Vector3 p2 = b.instances[(int)Landmark.SHOULDER_CENTER].transform.localPosition;
        Quaternion base_rotation = b.instances[(int)Landmark.PELVIS].transform.localRotation;

        Vector3 direction = (p2 - p1).normalized;
        Vector3 localDirection = Quaternion.Inverse(base_rotation) * direction;
        float rotZ = Mathf.Asin(-localDirection.x) * Mathf.Rad2Deg;
        float rotX = Mathf.Atan2(localDirection.z, localDirection.y) * Mathf.Rad2Deg;
        b.instances[(int)Landmark.SHOULDER_CENTER].transform.localRotation = base_rotation * Quaternion.Euler(rotX, 0, rotZ);
    }

    private void CalculateRotationShoulder(BodyTracker b, int bone1, int bone2, int base_bone, bool left)
    {
        Vector3 p1 = b.instances[bone1].transform.localPosition;
        Vector3 p2 = b.instances[bone2].transform.localPosition;
        Quaternion base_rotation = b.instances[base_bone].transform.localRotation;
        Vector3 direction = (p2 - p1).normalized;
        
        if (left)
        {
            Vector3 localDirection = Quaternion.Inverse(base_rotation * Quaternion.Euler(0, 0, 90)) * direction;
            float rotZ = Mathf.Asin(-localDirection.x) * Mathf.Rad2Deg;
            float rotX = Mathf.Atan2(localDirection.z, localDirection.y) * Mathf.Rad2Deg;
            b.instances[bone1].transform.localRotation = base_rotation * Quaternion.Euler(0, 0, 90) * Quaternion.Euler(rotX, 0, rotZ);
        }
        else
        {
            Vector3 localDirection = Quaternion.Inverse(base_rotation * Quaternion.Euler(0, 0, -90)) * direction;
            float rotZ = Mathf.Asin(-localDirection.x) * Mathf.Rad2Deg;
            float rotX = Mathf.Atan2(localDirection.z, localDirection.y) * Mathf.Rad2Deg;
            b.instances[bone1].transform.localRotation = base_rotation * Quaternion.Euler(0, 0, -90) * Quaternion.Euler(rotX, 0, rotZ);
        }
    }

    private void CalculateRotationElbow(BodyTracker b, int bone1, int bone2, int base_bone, bool left)
    {
        Vector3 p1 = b.instances[bone1].transform.localPosition;
        Vector3 p2 = b.instances[bone2].transform.localPosition;
        Quaternion base_rotation = b.instances[base_bone].transform.localRotation;
        Vector3 direction = (p2 - p1).normalized;
        Vector3 localDirection = Quaternion.Inverse(base_rotation) * direction;
        
        float rotZ;
        float rotY;
        if (left)
        {
            rotZ = -Mathf.Acos(localDirection.y) * Mathf.Rad2Deg;
            rotY = Mathf.Atan2(-localDirection.z, localDirection.x) * Mathf.Rad2Deg;
        }
        else
        {
            rotZ = Mathf.Acos(localDirection.y) * Mathf.Rad2Deg;
            rotY = Mathf.Atan2(localDirection.z, -localDirection.x) * Mathf.Rad2Deg;
        }

        float w = Mathf.Abs(rotZ);
        if (w < 20)
        {
            if (w < 10) rotY = 0;
            else rotY = rotY * (w - 10) / 10;
        }

        b.instances[base_bone].transform.localRotation = base_rotation * Quaternion.Euler(0, rotY, 0);
        b.instances[bone1].transform.localRotation = base_rotation * Quaternion.Euler(0, rotY, rotZ);
    }

    private void CalculateRotationThigh(BodyTracker b, int bone1, int bone2, int base_bone, bool left)
    {
        Vector3 p1 = b.instances[bone1].transform.localPosition;
        Vector3 p2 = b.instances[bone2].transform.localPosition;
        Quaternion base_rotation = b.instances[base_bone].transform.localRotation;
        Vector3 direction = (p2 - p1).normalized;
        Vector3 localDirection = Quaternion.Inverse(base_rotation) * direction;
        
        float rotZ = Mathf.Asin(localDirection.x) * Mathf.Rad2Deg;
        float rotX = Mathf.Atan2(-localDirection.z, -localDirection.y) * Mathf.Rad2Deg;

        if (rotX == -180) rotX = 0;

        if (RestrictMotionRange)
        {
            if (left && rotZ > 0) rotZ = 0;
            else if (!left && rotZ < 0) rotZ = 0;
        }
        b.instances[bone1].transform.localRotation = base_rotation * Quaternion.Euler(rotX, 0, rotZ + 180);
    }

    private void CalculateRotationKnee(BodyTracker b, int bone1, int bone2, int base_bone)
    {
        Vector3 p1 = b.instances[bone1].transform.localPosition;
        Vector3 p2 = b.instances[bone2].transform.localPosition;
        Quaternion base_rotation = b.instances[base_bone].transform.localRotation;
        Vector3 direction = (p2 - p1).normalized;
        Vector3 localDirection = Quaternion.Inverse(base_rotation) * direction;
        
        float rotZ = Mathf.Asin(-localDirection.x) * Mathf.Rad2Deg;
        float rotX = Mathf.Atan2(localDirection.z, localDirection.y) * Mathf.Rad2Deg;
        b.instances[bone1].transform.localRotation = base_rotation * Quaternion.Euler(rotX, 0, rotZ);
    }

    private void UpdateBodyMath(BodyTracker b)
    {
        if (b.format == 1)
        {
            for (int i = 0; i < BodyTracker.LANDMARK_COUNT; ++i)
            {
                b.positions[i] = b.positionsBuffer[i].value * multiplier;
                b.instances[i].transform.localPosition = b.positions[i];
                if (b.positionsBuffer[i].visible)
                    b.instances[i].GetComponent<Renderer>().enabled = true;
                else b.instances[i].GetComponent<Renderer>().enabled = false;
            }

            CalculatePelvisRotation(b);
            CalculateTorsoRotation(b);        
            
            CalculateRotationShoulder(b, (int)Landmark.RIGHT_SHOULDER, (int)Landmark.RIGHT_ELBOW, (int)Landmark.SHOULDER_CENTER, false);
            CalculateRotationShoulder(b, (int)Landmark.LEFT_SHOULDER, (int)Landmark.LEFT_ELBOW, (int)Landmark.SHOULDER_CENTER, true);
            
            CalculateRotationElbow(b, (int)Landmark.RIGHT_ELBOW, (int)Landmark.RIGHT_WRIST, (int)Landmark.RIGHT_SHOULDER, false);        
            CalculateRotationElbow(b, (int)Landmark.LEFT_ELBOW, (int)Landmark.LEFT_WRIST, (int)Landmark.LEFT_SHOULDER, true); 

            CalculateRotationThigh(b, (int)Landmark.LEFT_HIP, (int)Landmark.LEFT_KNEE, (int)Landmark.PELVIS, true);        
            CalculateRotationThigh(b, (int)Landmark.RIGHT_HIP, (int)Landmark.RIGHT_KNEE, (int)Landmark.PELVIS, false); 

            CalculateRotationKnee(b, (int)Landmark.RIGHT_KNEE, (int)Landmark.RIGHT_ANKLE, (int)Landmark.RIGHT_HIP);        
            CalculateRotationKnee(b, (int)Landmark.LEFT_KNEE, (int)Landmark.LEFT_ANKLE, (int)Landmark.LEFT_HIP); 
            
            b.UpdateLines();

            b.rotations[(int)Landmark.PELVIS] = GetLandmark(Landmark.PELVIS).localRotation;
            b.rotations[(int)Landmark.SHOULDER_CENTER] = Quaternion.Inverse(GetLandmark(Landmark.PELVIS).localRotation) * GetLandmark(Landmark.SHOULDER_CENTER).localRotation;
            b.rotations[(int)Landmark.LEFT_SHOULDER] = Quaternion.Inverse(GetLandmark(Landmark.SHOULDER_CENTER).localRotation) * GetLandmark(Landmark.LEFT_SHOULDER).localRotation;
            b.rotations[(int)Landmark.RIGHT_SHOULDER] = Quaternion.Inverse(GetLandmark(Landmark.SHOULDER_CENTER).localRotation) * GetLandmark(Landmark.RIGHT_SHOULDER).localRotation;
            b.rotations[(int)Landmark.LEFT_ELBOW] = Quaternion.Inverse(GetLandmark(Landmark.LEFT_SHOULDER).localRotation) * GetLandmark(Landmark.LEFT_ELBOW).localRotation;
            b.rotations[(int)Landmark.RIGHT_ELBOW] = Quaternion.Inverse(GetLandmark(Landmark.RIGHT_SHOULDER).localRotation) * GetLandmark(Landmark.RIGHT_ELBOW).localRotation;
            b.rotations[(int)Landmark.LEFT_HIP] = Quaternion.Inverse(GetLandmark(Landmark.PELVIS).localRotation) * GetLandmark(Landmark.LEFT_HIP).localRotation;
            b.rotations[(int)Landmark.RIGHT_HIP] = Quaternion.Inverse(GetLandmark(Landmark.PELVIS).localRotation) * GetLandmark(Landmark.RIGHT_HIP).localRotation;
            b.rotations[(int)Landmark.LEFT_KNEE] = Quaternion.Inverse(GetLandmark(Landmark.LEFT_HIP).localRotation) * GetLandmark(Landmark.LEFT_KNEE).localRotation;
            b.rotations[(int)Landmark.RIGHT_KNEE] = Quaternion.Inverse(GetLandmark(Landmark.RIGHT_HIP).localRotation) * GetLandmark(Landmark.RIGHT_KNEE).localRotation;
        }
    }

    // ============================================
    // SYNCHRONOUS NETWORK PROCESSING 
    // ============================================
    private bool recordingStarted = false;

    private void ProcessNetworkMessages()
    {
        if (server == null || !server.HasMessage()) return;

        Landmark[] mr = new Landmark[10] { Landmark.PELVIS, Landmark.SHOULDER_CENTER, Landmark.LEFT_SHOULDER, Landmark.RIGHT_SHOULDER, Landmark.LEFT_ELBOW, Landmark.RIGHT_ELBOW, Landmark.LEFT_HIP, Landmark.RIGHT_HIP, Landmark.LEFT_KNEE, Landmark.RIGHT_KNEE };
        Landmark[] m = new Landmark[17] { Landmark.PELVIS, Landmark.LEFT_HIP, Landmark.LEFT_KNEE, Landmark.LEFT_ANKLE, Landmark.RIGHT_HIP, Landmark.RIGHT_KNEE, Landmark.RIGHT_ANKLE, Landmark.SPINE, Landmark.SHOULDER_CENTER, Landmark.NECK, Landmark.HEAD, Landmark.RIGHT_SHOULDER, Landmark.RIGHT_ELBOW, Landmark.RIGHT_WRIST, Landmark.LEFT_SHOULDER, Landmark.LEFT_ELBOW, Landmark.LEFT_WRIST };

        BodyTracker h = body;
        string str = server.GetMessage();
        string[] lines = str.Split('\n');

        if (lines[0].CompareTo("EOF") == 0)
        {
            Debug.Log("[ReadyPlayerAvatar] End of File signal received! Total frames processed: " + frame_counter);
            stopRecordingQueued = true;
            return;
        }

        if (!recordingStarted)
        {
            recordingStarted = true;
#if UNITY_EDITOR
            System.Type type = System.Type.GetType("AutoRecorder, Assembly-CSharp-Editor");
            if (type != null) {
                System.Reflection.MethodInfo method = type.GetMethod("HeadlessStartNow", System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Static);
                if (method != null) method.Invoke(null, null);
            }
#endif
        }

        if (lines[0].CompareTo("mprot") == 0)
        {
            h.format = 0;
            for (int j = 1; j < lines.Length; j++)
            {
                string[] s = lines[j].Split('|');
                if (s.Length < 4) continue;
                if (!int.TryParse(s[0], out int i)) continue;
                h.rotations[(int)mr[i]] = new Quaternion(float.Parse(s[1]), float.Parse(s[2]), float.Parse(s[3]), float.Parse(s[4]));
                if (s.Length == 6 && float.Parse(s[5]) > 0.5) h.positionsBuffer[(int)mr[i]].visible = true;
            }
        }
        else if (lines[0].CompareTo("mpxyz") == 0)
        {
            h.format = 1;
            foreach (string l in lines)
            {
                if (string.IsNullOrWhiteSpace(l)) continue;
                string[] s = l.Split('|');
                if (s.Length < 4) continue;
                if (!int.TryParse(s[0], out int i)) continue;
                
                if (MMPose)
                {
                    i = (int)m[i];
                    h.positionsBuffer[i].value = new Vector3(float.Parse(s[1]), -float.Parse(s[2]), float.Parse(s[3]));
                    h.positionsBuffer[i].visible = s.Length == 5 && float.Parse(s[4]) > 0.5;
                }
                else
                {
                    h.positionsBuffer[i].value = new Vector3(float.Parse(s[1]), -float.Parse(s[2]), -float.Parse(s[3]));
                    h.positionsBuffer[i].visible = s.Length == 5 && float.Parse(s[4]) > 0.5;
                }
                h.positionsBuffer[i].accumulatedValuesCount = 1;
                h.active = true;
            }

            if (!MMPose)
            {
                if (h.positionsBuffer[(int)Landmark.LEFT_HIP].visible && h.positionsBuffer[(int)Landmark.RIGHT_HIP].visible)
                {
                    h.positionsBuffer[(int)Landmark.PELVIS].value = (h.positionsBuffer[(int)Landmark.LEFT_HIP].value + h.positionsBuffer[(int)Landmark.RIGHT_HIP].value) / 2;
                    h.positionsBuffer[(int)Landmark.PELVIS].visible = true;
                } else h.positionsBuffer[(int)Landmark.PELVIS].visible = false;

                if (h.positionsBuffer[(int)Landmark.LEFT_SHOULDER].visible && h.positionsBuffer[(int)Landmark.RIGHT_SHOULDER].visible)
                {
                    h.positionsBuffer[(int)Landmark.SHOULDER_CENTER].value = (h.positionsBuffer[(int)Landmark.LEFT_SHOULDER].value + h.positionsBuffer[(int)Landmark.RIGHT_SHOULDER].value) / 2;
                    h.positionsBuffer[(int)Landmark.SHOULDER_CENTER].visible = true;
                } else h.positionsBuffer[(int)Landmark.SHOULDER_CENTER].visible = false;
            }
        }
        frame_counter += 1;
        if (frame_counter % 10 == 0) {
            Debug.Log("[ReadyPlayerAvatar] Processing Frame: " + frame_counter);
        }
    }

    // ============================================
    // INTERNAL STRUCTS
    // ============================================
    public struct AccumulatedBuffer
    {
        public Vector3 value;
        public int accumulatedValuesCount;
        public bool visible;
    }

    public class BodyTracker
    {
        public const int LANDMARK_COUNT = 38;
        public const int LINES_COUNT = 11;
        public int format = 0;
        public AccumulatedBuffer[] positionsBuffer = new AccumulatedBuffer[LANDMARK_COUNT];
        public Vector3[] positions = new Vector3[LANDMARK_COUNT];
        public Quaternion[] rotations = new Quaternion[LANDMARK_COUNT];
        public GameObject[] instances = new GameObject[LANDMARK_COUNT];
        public LineRenderer[] lines = new LineRenderer[LINES_COUNT];
        public bool active;

        public BodyTracker(Transform parent, GameObject linePrefab, float s)
        {
            for (int i = 0; i < instances.Length; ++i)
            {
                string name = ((Landmark)i).ToString();
                if (name.Contains("SHOULDER") || name.Contains("ELBOW") || name.Contains("HIP") || name.Contains("KNEE") || name.Contains("PELVIS"))
                {
                    instances[i] = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    instances[i].transform.localScale = Vector3.one * s;
                }
                else
                {
                    instances[i] = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                    instances[i].transform.localScale = Vector3.one * s * 1.0f;
                }
                instances[i].transform.parent = parent;
                instances[i].name = name;
                instances[i].GetComponent<Renderer>().enabled = false;
            }

            for (int i = 0; i < lines.Length; ++i)
            {
                lines[i] = Instantiate(linePrefab).GetComponent<LineRenderer>();
                lines[i].transform.parent = parent;
            }
            rotations[(int)Landmark.RIGHT_HIP] = Quaternion.Euler(0, 0, 180);
            rotations[(int)Landmark.LEFT_HIP] = Quaternion.Euler(0, 0, 180);
        }

        public void UpdateLines()
        {
            lines[2].positionCount = 4; lines[2].SetPosition(0, instances[(int)Landmark.LEFT_ANKLE].transform.position); lines[2].SetPosition(1, instances[(int)Landmark.LEFT_KNEE].transform.position); lines[2].SetPosition(2, instances[(int)Landmark.LEFT_HIP].transform.position); lines[2].SetPosition(3, instances[(int)Landmark.PELVIS].transform.position);
            lines[3].positionCount = 4; lines[3].SetPosition(0, instances[(int)Landmark.RIGHT_ANKLE].transform.position); lines[3].SetPosition(1, instances[(int)Landmark.RIGHT_KNEE].transform.position); lines[3].SetPosition(2, instances[(int)Landmark.RIGHT_HIP].transform.position); lines[3].SetPosition(3, instances[(int)Landmark.PELVIS].transform.position);
            lines[4].positionCount = 5; lines[4].SetPosition(0, instances[(int)Landmark.PELVIS].transform.position); lines[4].SetPosition(1, instances[(int)Landmark.SPINE].transform.position); lines[4].SetPosition(2, instances[(int)Landmark.SHOULDER_CENTER].transform.position); lines[4].SetPosition(3, instances[(int)Landmark.NECK].transform.position); lines[4].SetPosition(4, instances[(int)Landmark.HEAD].transform.position);
            lines[5].positionCount = 4; lines[5].SetPosition(0, instances[(int)Landmark.LEFT_WRIST].transform.position); lines[5].SetPosition(1, instances[(int)Landmark.LEFT_ELBOW].transform.position); lines[5].SetPosition(2, instances[(int)Landmark.LEFT_SHOULDER].transform.position); lines[5].SetPosition(3, instances[(int)Landmark.SHOULDER_CENTER].transform.position);
            lines[6].positionCount = 4; lines[6].SetPosition(0, instances[(int)Landmark.RIGHT_WRIST].transform.position); lines[6].SetPosition(1, instances[(int)Landmark.RIGHT_ELBOW].transform.position); lines[6].SetPosition(2, instances[(int)Landmark.RIGHT_SHOULDER].transform.position); lines[6].SetPosition(3, instances[(int)Landmark.SHOULDER_CENTER].transform.position);
        }
    }
}
