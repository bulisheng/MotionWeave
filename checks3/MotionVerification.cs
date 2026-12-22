using System;
using System.Globalization;
using System.IO;
using System.Linq;
using MotionWeave;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class MotionVerification
{
    private static readonly float[] Fractions = {0, .137f, .25f, .42f, .5f, .75f, .917f, 1f};

    private static void Require(bool status, string message)
    {
        if (!status) throw new InvalidDataException(message);
    }

    public static void Run()
    {
        CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        var camera = new GameObject("Camera").AddComponent<Camera>();
        camera.tag = "MainCamera";
        camera.orthographic = true;
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = new Color32(243,235,214,255);
        var light = new GameObject("Directional Light").AddComponent<Light>();
        light.type = LightType.Directional;
        string output = Path.GetFullPath(Path.Combine(Application.dataPath, "../../unity_results"));
        Directory.CreateDirectory(output);
        using (var file = new StreamWriter(Path.Combine(output, "poses.csv")))
        {
            foreach (var id in new[] {"AduWindCourier", "QiaoBo", "AduWindCourierNight", "QiaoBoNight", "AduSeal", "MuheLampwright"})
            {
                var path = "Assets/MotionWeave/Rigs/" + id + ".mwrig";
                Require(File.Exists(path), "Missing source " + id);
                AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path);
                Require(prefab, "Cannot load " + path);
                var player = UnityEngine.Object.Instantiate(prefab).GetComponent<MotionPlayer>();
                var sprites = player.GetComponentsInChildren<SpriteRenderer>();
                Require(sprites.Length > 0 && sprites.All(s => s.sprite && s.sprite.texture), "Missing sprites");
                var children = player.GetComponentsInChildren<Transform>().Where(t => player.Bone(t.name) == t).ToArray();
                Require(!player.Play("missing_clip"), "Invalid clip should be rejected");
                foreach (string name in player.AnimationNames)
                {
                    Require(player.Play(name, false), "Missing animation " + name);
                    int ended = 0;
                    void OnEnd(string key) { Require(key == name, key); ended++; }
                    player.AnimationFinished += OnEnd;
                    player.Pause();
                    player.Advance(5);
                    Require(player.Playhead == 0, "Pause");
                    player.Resume();
                    player.Advance(90);
                    player.Advance(1);
                    Require(ended == 1 && !player.Playing, "One-shot");
                    player.AnimationFinished -= OnEnd;
                    float duration = player.Playhead;
                    Require(player.Play(name, true), name);
                    player.Advance(duration * 2.25f);
                    Require(player.Playing && Mathf.Abs(player.Playhead - duration*.25f) < .0002f, "Looping");
                    for (int i = 0; i < Fractions.Length; i++)
                    {
                        player.Seek(duration * Fractions[i]);
                        foreach (Transform joint in children)
                        {
                            Matrix4x4 m = joint.localToWorldMatrix;
                            file.WriteLine($"{id},{name},{i},{joint.name},{m.m00:R},{m.m10:R},{m.m01:R},{m.m11:R},{m.m03*100:R},{m.m13*100:R}");
                        }
                        if ((name == "alive" || name == "look") && (i == 0 || i == 3 || i == 5))
                        {
                            Render(camera, id, Path.Combine(output, $"{id}_{name}_{i}.png"));
                        }
                    }
                }
                Debug.Log($"MW_RIG_OK {id} clips={player.AnimationNames.Length} bones={children.Length} sprites={sprites.Length}");
                UnityEngine.Object.DestroyImmediate(player.gameObject);
            }
        }
        MapCheck.Capture();
        TownExport.Build();
        Debug.Log("MW_UNITY_OK " + Application.unityVersion);
    }

    private static void Render(Camera cam, string name, string path)
    {
        float height = 620f;
        cam.backgroundColor = name.EndsWith("Night") ? new Color32(23,34,45,255) : new Color32(243,235,214,255);
        cam.orthographicSize = height / 200f;
        cam.transform.position = new Vector3(0, 2.2f, -10);
        var target = RenderTexture.GetTemporary(512, 512, 24, RenderTextureFormat.ARGB32);
        var prev = RenderTexture.active;
        var tex = new Texture2D(512, 512, TextureFormat.RGB24, false);
        try
        {
            cam.targetTexture = target;
            cam.Render();
            RenderTexture.active = target;
            tex.ReadPixels(new Rect(0, 0, 512, 512), 0, 0);
            tex.Apply();
            File.WriteAllBytes(path, tex.EncodeToPNG());
        }
        finally
        {
            RenderTexture.active = prev;
            cam.targetTexture = null;
            RenderTexture.ReleaseTemporary(target);
            UnityEngine.Object.DestroyImmediate(tex);
        }
    }
}
