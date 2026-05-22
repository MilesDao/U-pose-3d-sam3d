# How to apply UPose in Unity (Port 52733)

Follow these steps to set up the 3D Pose receiver in your Unity project:

> [!TIP]
> This system is designed for real-time performance. For the best experience, ensure your Python environment and Unity are running on the same machine or a high-speed local network.

## Architecture Overview
```mermaid
graph LR
    subgraph "Python (The Brain)"
    A[Webcam/Video] --> B[Pose Estimation]
    B --> C[UDP Streamer]
    end

    subgraph "Unity (The Visualizer)"
    C -- "Port: 52733" ---> D[UPose Manager]
    D --> E[Landmark Visualizer]
    D --> F[Pose Mapper]
    F --> G[3D Character]
    end

    style subgraph fill:#f9f,stroke:#333,stroke-width:2px
```

### 1. Import Scripts
- Copy the entire `for-unity` folder into your Unity project's `Assets` directory.
- Ensure there are no compilation errors in the Console.

### 2. Set Up the Scene
- Create a new **Empty GameObject** in your scene (Right-click in Hierarchy -> Create Empty).
- Name it `UPoseManager`.
- Drag the `UPose.cs` script onto this `UPoseManager` object.

### 3. Configure the Component
- In the Inspector for `UPoseManager`:
    - **Host**: Set to `127.0.0.1` (if running Python on the same PC).
    - **Port**: Set to `52733`.
    - **Multiplier**: Set to `10` (adjust this to scale the skeleton size).
    - **Landmark Scale**: Set to `1` (size of the joint spheres).

> [!IMPORTANT]
> Keep the **Run In Background** setting enabled in Unity Project Settings so the stream doesn't pause when Unity loses focus.

### 4. Run the Streamer
- Open your terminal and run the Python streaming script:
  ```bash
  python pose_app/stream_motionbert_udp.py --port 52733
  ```

### 5. Play the Scene
- Press the **Play** button in Unity.
- You should see a "Landmarks" child object created under `UPoseManager`.
- A skeleton made of spheres and lines should appear and animate based on the Python stream.

---

## Applying Animation to your Player/Character
If you have a 3D character (like a Humanoid model) and want it to follow the pose:

1. Assets preparation:
   - Ensure your character is in the scene.
2. Add Mapping Script:
   - Drag the `PoseMapper.cs` script onto your **Player/Character** object.
3. Assign Bones:
   - In the `PoseMapper` inspector, you will see slots for `Hips`, `Spine`, `LeftArm`, etc.
   - Drag the corresponding bones from your character's hierarchy into these slots.
   - **UPose Slot**: Drag the `UPoseManager` object into the `uPose` slot.
4. Adjust Offsets:
   - Different models have different default T-poses.
   - **RootRotationCorrection**: Defaulted to `(0, 0, 180)` to fix the upside-down issue.
   - **Arm/Leg Offsets**: Adjust these until your character is in a "T-Pose" that matches the initial state of the input.

5. **Fine-Tuning Mirror/Reverse Movements**:
   - If arms or legs swing **backward** instead of forward, check the **Invert Arms Swing** or **Invert Legs Swing** boxes in the `PoseMapper` component.
   - If the entire body rotation feels wrong, change the **Conversion Mode** on the `UPose` manager (options like `ScipyToUnity`, `InvertYZ`, etc.).

---

## Troubleshooting: "I don't see anything"
If no skeleton appears:

1. **Check Python**: Ensure the Python script is running and says "Streamed frame X/Y".
   ```bash
   python pose_app/stream_motionbert_udp.py --port 52733
   ```
2. **Unity "Run In Background"**: Go to `Edit -> Project Settings -> Player -> Resolution and Presentation` and check **Run In Background**. If unchecked, Unity stops receiving data when you click away from it.
3. **Firewall**: Ensure your Windows Firewall isn't blocking port 52733.
4. **Console**: Check the Unity Console for any red error messages.

> [!CAUTION]
> If you are using a VPN or strict Corporate Firewall, UDP packets may be dropped unexpectedly. Try disabling it or adding an exception for Unity.

### Specific Error: "Only one usage of each socket address is normally permitted"
This means the port `52733` is already being used by something else.
- **Duplicate UPose**: In the Unity Hierarchy, search for "UPose" and ensure you only have **ONE** object with the `UPose` component.
- **Hanging Process**: Restart Unity. Sometimes a previous session didn't close the port correctly.
- **Port Conflict**: Try changing the port to `52734` in the `UPose` component AND in your Python command:
  ```bash
  python pose_app/stream_motionbert_udp.py --port 52734
  ```

If it says "Wait for messages @Port:52733", it's listening but hasn't received anything yet.
