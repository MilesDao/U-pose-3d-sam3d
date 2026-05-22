# Unity 3D Model Setup Guide for UPose

This guide explains how to prepare and configure a 3D character model **entirely within Unity** to work with the UPose motion tracking system.

## 🏗️ System Architecture
The following diagram shows how the external Python stream connects to your Unity character:

```mermaid
graph TD
    A[Python Pose Streamer] -- "UDP Port 52733" --> B[UPose Manager]
    B -- "Calculated Rotations" --> C[ReadyPlayerAvatar Script]
    C -- "Apply to Humanoid Rig" --> D[3D Character Model]
    D -- "Real-time Movement" --> E[Final Animation]

    style B fill:#e1f5fe,stroke:#01579b
    style C fill:#fce4ec,stroke:#880e4f
    style D fill:#c8e6c9,stroke:#2e7d32
```

---

## 🛠️ Step 1: Importing your FBX
When you bring a 3D model into Unity, ensure the following import settings are consistent:

1. Drag your `.fbx` file into the **Project** window.
2. Select the model and go to the **Inspector**.
3. Under the **Model** tab:
   - **Scale Factor**: Usually `1` (or `0.01` depending on export).
   - **Preserve Hierarchy**: Checked.
   - **Read/Write**: Checked (required for some IK systems).

---

## 🦴 Step 2: Humanoid Rig Configuration
UPose relies on Unity's **Humanoid** animation system to map bone rotations correctly.

1. In the Inspector, switch to the **Rig** tab.
2. Change **Animation Type** to `Humanoid`.
3. Click **Apply**.
4. Click **Configure...** to check the bone mapping.
   - > [!IMPORTANT]
   - > Ensure all required bones (Hips, Spine, Shoulders, Arms, Legs) are highlighted in **Green**. 
   - > If bones are red, manual assignment is required by dragging bones from the hierarchy into the slots.
5. Click **Done**.

---

## 🎮 Step 3: Scene Setup & Automatic Mapping
ReadyPlayerAvatar automates the bone assignment process by looking for standard bone names.

1. Drag your character model into the **Hierarchy**.
2. Add the `ReadyPlayerAvatar.cs` script to your character object.
3. The script will automatically:
   - Find the **UPose Manager** (or PoseMemory) in the scene.
   - Scan your character's skeleton for standard names like `Hips`, `Spine`, `LeftArm`, `RightUpLeg`, etc.

> [!TIP]
> This script is optimized for "Ready Player Me" avatars and models following the standard Humanoid hierarchy. If your model uses non-standard names, ensure the internal bone names match or use `PoseMapper.cs` as a manual fallback.

---

## 🧪 Step 4: Fine-Tuning
`ReadyPlayerAvatar` includes built-in features for grounding and synchronization:

| Feature | Description |
| :--- | :--- |
| **Delay** | Add a frame delay (int) to sync with other systems if needed. |
| **Move To Floor** | If checked, the script will dynamically snap the character's lowest foot to the `Floor Level`. |
| **Automatic Correction** | Arms and shoulders are automatically corrected with standard offsets (`+/-90` degrees) to fix T-Pose mismatches. |

---

## 🚀 Ready to Play!
1. Start your Python streamer (e.g., `python pose_app/stream_motionbert_udp.py`).
2. Press **Play** in Unity.
3. Your character should now mirror the movements detected in the video stream.
