// NOT compiled and not run: no Unity here. Written against the Cesium for Unity API as published.
// To use it: put it next to a Cesium3DTileset that is a child of a CesiumGeoreference, with "Create Physics Meshes" on, fill the
// probes from a pick receipt (receipts/pick-*.json), press "Run probes" in Play mode.
// Open question for the first run: whether a hit on one copy of an EXT_mesh_gpu_instancing node reports that copy's feature id.
// If it does not, build the tileset with --instance-min 1000000, which writes every copy out.
using System.Collections.Generic;
using CesiumForUnity;
using Unity.Mathematics;
using UnityEngine;

public class CesiumIdentityWitness : MonoBehaviour
{
    [System.Serializable]
    public struct Probe
    {
        public double3 fromLonLatHeight;   // degrees, degrees, ellipsoidal metres
        public double3 toLonLatHeight;
        public string expected;            // "defPath|def|occurrence"
    }

    public Cesium3DTileset tileset;
    public CesiumGeoreference georeference;
    public Probe[] probes;

    Vector3 ToWorld(double3 llh)
    {
        double3 ecef = georeference.ellipsoid.LongitudeLatitudeHeightToCenteredFixed(llh);
        double3 local = math.mul(georeference.ecefToLocalMatrix, new double4(ecef, 1.0)).xyz;
        return georeference.transform.TransformPoint((float3)local);
    }

    static string Identity(RaycastHit hit)
    {
        var features = hit.collider.GetComponent<CesiumPrimitiveFeatures>();
        var model = hit.collider.GetComponentInParent<CesiumModelMetadata>();
        if (features == null || model == null || features.featureIdSets.Length == 0) return "no-metadata";

        long id = features.GetFeatureIdFromRaycastHit(hit);
        long table = features.featureIdSets[0].propertyTableIndex;
        if (id < 0 || table < 0 || table >= model.propertyTables.Length) return "no-feature";

        Dictionary<string, CesiumMetadataValue> row = model.propertyTables[table].GetMetadataValuesForFeature(id);
        string Get(string key) => row.TryGetValue(key, out var v) ? v.GetString() : "";
        return $"{Get("defPath")}|{Get("def")}|{Get("occurrence")}";
    }

    [ContextMenu("Run probes")]  // run in Play mode, after the tiles in view have loaded
    public void Run()
    {
        float progress = tileset.ComputeLoadProgress();
        if (progress < 100f) { Debug.LogError($"Not loaded: {progress:F1}%"); return; }

        int failed = 0;
        for (int i = 0; i < probes.Length; i++)
        {
            Vector3 a = ToWorld(probes[i].fromLonLatHeight), b = ToWorld(probes[i].toLonLatHeight);
            string got = Physics.Raycast(a, (b - a).normalized, out var hit, Vector3.Distance(a, b))
                ? Identity(hit) : "miss";
            if (got != probes[i].expected) { failed++; Debug.LogWarning($"probe {i}: expected {probes[i].expected}, got {got}"); }
        }
        if (probes.Length == 0) Debug.LogError("No probes: nothing was checked");
        else Debug.Log($"checked {probes.Length}, failed {failed}");
    }
}
