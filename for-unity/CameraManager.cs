using UnityEngine;

public class CameraManager : MonoBehaviour
{
    public Transform target;     // Character Root (Pelvis)
    
    [Header("Cameras")]
    public Camera mainCamera;    // Standard/Third-person view
    public Camera camLeft;
    public Camera camRight;

    [Header("Camera Settings")]
    public float distance = 11.0f; // Distance from target
    public float height = 11.0f;   // Horizontal level
    public float angleDeg = 45f;  // Angle for side cameras
    public float rigAngleDeg = 0f; // Random offset for all cameras

    [Header("Controls")]
    public KeyCode switchKey = KeyCode.RightArrow;

    private Camera[] cameras;
    private int currentCameraIndex = 0;

    void Start()
    {
        // Initialize the internal array for easier switching
        cameras = new Camera[] { mainCamera, camLeft, camRight };
        
        // Initial state: Only one camera active
        UpdateCameraStates();
    }

    void Update()
    {
        // Cycle cameras when pressing the Right Arrow key
        if (Input.GetKeyDown(switchKey))
        {
            currentCameraIndex = (currentCameraIndex + 1) % cameras.Length;
            UpdateCameraStates();
            
            if (cameras[currentCameraIndex] != null)
                Debug.Log("Switched to Camera: " + cameras[currentCameraIndex].name);
        }
    }

    void LateUpdate()
    {
        if (target == null) return;

        // Center point to look at (waist/chest area)
        Vector3 lookPosition = target.position + Vector3.up * 1.0f;
        
        UpdateCamerasPositions(lookPosition);
    }

    void UpdateCameraStates()
    {
        for (int i = 0; i < cameras.Length; i++)
        {
            if (cameras[i] != null)
            {
                // Toggle camera enabled state
                cameras[i].enabled = (i == currentCameraIndex);
                
                // Toggle AudioListener to avoid multiple active listeners warning
                AudioListener listener = cameras[i].GetComponent<AudioListener>();
                if (listener != null)
                {
                    listener.enabled = (i == currentCameraIndex);
                }
            }
        }
    }

    void UpdateCamerasPositions(Vector3 lookAtPoint)
    {
        float angleRad = angleDeg * Mathf.Deg2Rad;
        
        // Extract only the Y-axis rotation (yaw) from the target to avoid cameras tilting into the ground
        // when the character bends over (pitch) or leans (roll).
        Quaternion rigRotation = Quaternion.Euler(0, target.rotation.eulerAngles.y + rigAngleDeg, 0);

        // 1. Position Left Camera (45 deg left)
        if (camLeft != null)
        {
            Vector3 localPosLeft = new Vector3(-Mathf.Sin(angleRad) * distance, height, Mathf.Cos(angleRad) * distance);
            camLeft.transform.position = target.position + rigRotation * localPosLeft;
            camLeft.transform.LookAt(lookAtPoint);
        }

        // 2. Position Right Camera (45 deg right)
        if (camRight != null)
        {
            Vector3 localPosRight = new Vector3(Mathf.Sin(angleRad) * distance, height, Mathf.Cos(angleRad) * distance);
            camRight.transform.position = target.position + rigRotation * localPosRight;
            camRight.transform.LookAt(lookAtPoint);
        }

        // 3. Position Main Camera (Default: behind)
        if (mainCamera != null)
        {
            Vector3 localPosMain = new Vector3(0, height, -distance); 
            mainCamera.transform.position = target.position + rigRotation * localPosMain;
            mainCamera.transform.LookAt(lookAtPoint);
        }
    }
}
