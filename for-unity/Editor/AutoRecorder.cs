using UnityEngine;
#if UNITY_EDITOR
using UnityEditor;
using UnityEditor.Recorder;
using UnityEditor.Recorder.Input;

public static class AutoRecorder
{
    static RecorderController m_RecorderController;

    [MenuItem("Tools/Auto Record/Headless Start")]
    public static void HeadlessStart()
    {
        Debug.Log("[AutoRecorder] CLI Trigger received.");

        // Batchmode opens an empty scene by default, so we MUST manually load the correct scene.
        string sceneToLoad = "Assets/Scenes/SampleScene.unity";
        string[] args = System.Environment.GetCommandLineArgs();
        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == "-scenePath" && i + 1 < args.Length)
            {
                sceneToLoad = args[i + 1];
            }
        }

        if (System.IO.File.Exists(sceneToLoad))
        {
            Debug.Log("[AutoRecorder] Opening Scene: " + sceneToLoad);
            UnityEditor.SceneManagement.EditorSceneManager.OpenScene(sceneToLoad);
        }
        else if (EditorBuildSettings.scenes.Length > 0)
        {
            string buildScene = EditorBuildSettings.scenes[0].path;
            Debug.LogWarning("[AutoRecorder] Provided scene missing, falling back to build settings: " + buildScene);
            UnityEditor.SceneManagement.EditorSceneManager.OpenScene(buildScene);
        }

        Debug.Log("[AutoRecorder] Setting EditorPrefs and entering Play Mode...");
        EditorPrefs.SetBool("AutoRecord_Pending", true);
        EditorApplication.isPlaying = true;
    }

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void OnPlayModeStart()
    {
        // Do not call InitializeAndStartRecording here. We will wait for the first UDP stream!
        if (EditorPrefs.GetBool("AutoRecord_Pending", false))
        {
            Debug.Log("[AutoRecorder] Play Mode loaded. Waiting for first Python frame before starting camera...");
        }
    }

    public static void HeadlessStartNow()
    {
        if (EditorPrefs.GetBool("AutoRecord_Pending", false))
        {
            EditorPrefs.SetBool("AutoRecord_Pending", false);
            InitializeAndStartRecording();
        }
    }

    private static void InitializeAndStartRecording()
    {
        Debug.Log("[AutoRecorder] Play Mode active. Generating Recorder Controller...");

        string timestamp = System.DateTime.Now.ToString("yyyyMMdd_HHmmss");
        string outDir = @"C:\Users\Acer\dieu-lenh-win\Recordings";
        System.IO.Directory.CreateDirectory(outDir);

        // Randomize Camera Rig Angle and Save
        CameraManager camManager = UnityEngine.Object.FindAnyObjectByType<CameraManager>();
        if (camManager != null)
        {
            float randomAngle = UnityEngine.Random.Range(0f, 360f);
            camManager.rigAngleDeg = randomAngle;
            
            // Save parameters to JSON file
            string paramFilePath = System.IO.Path.Combine(outDir, $"camera_parameters_{timestamp}.json");
            
            string jsonContent = $"{{\n" +
                                 $"  \"timestamp\": \"{timestamp}\",\n" +
                                 $"  \"rigAngleDeg\": {randomAngle.ToString("F2", System.Globalization.CultureInfo.InvariantCulture)},\n" +
                                 $"  \"distance\": {camManager.distance.ToString("F2", System.Globalization.CultureInfo.InvariantCulture)},\n" +
                                 $"  \"height\": {camManager.height.ToString("F2", System.Globalization.CultureInfo.InvariantCulture)},\n" +
                                 $"  \"sideCameraAngleDeg\": {camManager.angleDeg.ToString("F2", System.Globalization.CultureInfo.InvariantCulture)}\n" +
                                 $"}}";
            
            System.IO.File.WriteAllText(paramFilePath, jsonContent);
            Debug.Log("[AutoRecorder] Random camera angle applied and saved to JSON: " + randomAngle);
        }

        // FIX: Destroy all AudioListeners again just in case, to prevent severe log spam
        AudioListener[] listeners = UnityEngine.Object.FindObjectsByType<AudioListener>(FindObjectsSortMode.None);
        foreach(var listener in listeners)
        {
            UnityEngine.Object.DestroyImmediate(listener);
        }

        // FIX: Destroy any existing recorder components in the scene to prevent 'Concurrent Recorders' slowdown
        // Since RecorderComponent is internal, we use reflection to find it safely.
        System.Type recorderComponentType = System.Type.GetType("UnityEditor.Recorder.RecorderComponent, Unity.Recorder.Editor");
        if (recorderComponentType != null)
        {
            var existingRecorders = UnityEngine.Object.FindObjectsByType(recorderComponentType, FindObjectsSortMode.None);
            foreach (var r in existingRecorders)
            {
                Debug.Log("[AutoRecorder] Cleaning up ghost RecorderComponent: " + r.name);
                if (r is Component comp) UnityEngine.Object.DestroyImmediate(comp.gameObject);
                else UnityEngine.Object.DestroyImmediate(r);
            }
        }

        // FIX: Force Unity to render exactly at 30fps regardless of real-time speed (Essential for Batchmode)
        Time.captureFramerate = 30;

        var controllerSettings = ScriptableObject.CreateInstance<RecorderControllerSettings>();
        m_RecorderController = new RecorderController(controllerSettings);

        // The user already correctly setup custom tags in the Project for their multiple cameras!
        // We can just pipe the Recorder directly into them.

        AddRecorder(controllerSettings, $"{outDir}/output_front_{timestamp}", "CamFront");
        AddRecorder(controllerSettings, $"{outDir}/output_left_{timestamp}", "CamLeft");
        AddRecorder(controllerSettings, $"{outDir}/output_right_{timestamp}", "CamRight");

        controllerSettings.SetRecordModeToManual();

        controllerSettings.FrameRate = 30;

        m_RecorderController.PrepareRecording();
        m_RecorderController.StartRecording();
        Debug.Log("[AutoRecorder] Triple Recording Successfully Started!");
    }

    private static void AddRecorder(RecorderControllerSettings controllerSettings, string outputName, string cameraTag)
    {
        var videoRecorder = ScriptableObject.CreateInstance<MovieRecorderSettings>();
        videoRecorder.name = "Pose Recorder - " + outputName;
        videoRecorder.Enabled = true;

#pragma warning disable 0618
        videoRecorder.OutputFormat = MovieRecorderSettings.VideoRecorderOutputFormat.MP4;
        videoRecorder.VideoBitRateMode = VideoBitrateMode.High;
#pragma warning restore 0618

        videoRecorder.AudioInputSettings.PreserveAudio = false;

        videoRecorder.OutputFile = outputName;
        videoRecorder.ImageInputSettings = new CameraInputSettings
        {
            Source = ImageSource.TaggedCamera,
            CameraTag = cameraTag,
            OutputWidth = 1920,
            OutputHeight = 1080
        };

        controllerSettings.AddRecorderSettings(videoRecorder);
    }

    [MenuItem("Tools/Auto Record/Headless Stop")]
    public static void HeadlessStop()
    {
        if (m_RecorderController != null)
        {
            Debug.Log("[AutoRecorder] Stopping recording and saving 3x MP4 files...");
            m_RecorderController.StopRecording();
        }
        else
        {
            Debug.LogWarning("[AutoRecorder] Recorder Controller is null, cannot call StopRecording directly.");
        }
        
        Debug.Log("[AutoRecorder] Exiting Unity Batchmode.");
        EditorApplication.isPlaying = false;
        EditorApplication.Exit(0);
    }
}

#endif
