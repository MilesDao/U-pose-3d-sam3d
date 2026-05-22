using UnityEditor;
using UnityEngine;

public class ModelImporterAuto : AssetPostprocessor
{
    void OnPreprocessModel()
    {
        ModelImporter importer = assetImporter as ModelImporter;
        if (importer == null) return;

        // Only auto-configure if it hasn't been set yet (prevents overwriting manual changes)
        if (importer.animationType == ModelImporterAnimationType.None || importer.animationType == ModelImporterAnimationType.Generic)
        {
            Debug.Log($"[ModelImporterAuto] Auto-configuring {importer.assetPath} as Humanoid");
            importer.animationType = ModelImporterAnimationType.Human;
            importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
            
            // Optional: optimization
            importer.optimizeGameObjects = true;
        }
    }
}
