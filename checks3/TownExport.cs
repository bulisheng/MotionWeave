using System;
using System.IO;
using MotionWeave;
using MotionWeave.ArtDemo;
using MotionWeave.Worlds;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class TownExport
{
    private const string Item = "Assets/WeaveTown/PostTown.unity";

    private static GameObject Add(string path)
    {
        var data = AssetDatabase.LoadAssetAtPath<GameObject>(path);
        if (!data) throw new InvalidDataException("Missing " + path);
        return (GameObject)PrefabUtility.InstantiatePrefab(data);
    }

    private static MotionPlayer Actor(string id, float size, int order)
    {
        var go = Add("Assets/MotionWeave/Rigs/" + id + ".mwrig");
        go.transform.localScale = Vector3.one * size;
        foreach (var sprite in go.GetComponentsInChildren<SpriteRenderer>(true))
        {
            sprite.sortingOrder += order;
            PrefabUtility.RecordPrefabInstancePropertyModifications(sprite);
        }
        return go.GetComponent<MotionPlayer>();
    }

    private static void Ground(MotionPlayer actor, float y, float size, int order)
    {
        const string tex = "Assets/WeaveTown/Footing.png";
        var cfg = (TextureImporter)AssetImporter.GetAtPath(tex);
        if (cfg.textureType != TextureImporterType.Sprite)
        {
            cfg.textureType = TextureImporterType.Sprite;
            cfg.spriteImportMode = SpriteImportMode.Single;
            cfg.spritePixelsPerUnit = 100;
            cfg.mipmapEnabled = false;
            cfg.textureCompression = TextureImporterCompression.Uncompressed;
            cfg.filterMode = FilterMode.Point;
            cfg.SaveAndReimport();
        }
        var o = new GameObject("Contact");
        o.transform.SetParent(actor.transform,false);
        o.transform.localScale = Vector3.one * size;
        o.transform.localPosition = WorldMap.Local(0, y);
        var sprite = o.AddComponent<SpriteRenderer>();
        sprite.sprite = AssetDatabase.LoadAssetAtPath<Sprite>(tex);
        if (!sprite.sprite) throw new Exception("No contact texture");
        sprite.sortingOrder = order;
    }

    public static void Build()
    {
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        var camera = new GameObject("Main Camera").AddComponent<Camera>();
        camera.tag = "MainCamera";
        camera.orthographic = true;
        camera.orthographicSize = 4.1f;
        camera.transform.position = new Vector3(6.4f,-4.1f,-10);
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = new Color32(20,24,34,255);
        new GameObject("Key Light").AddComponent<Light>().type = LightType.Directional;
        var demo = new GameObject("PostTown").AddComponent<TownMotion>();
        demo.map = Add("Assets/MotionWeaveWorld/Maps/Valley37281.mwmap").GetComponent<WorldMap>();
        demo.keeper = Actor("QiaoBoNight",.26f,124);
        demo.maker = Actor("MuheLampwright",.29f,138);
        demo.courier = Actor("AduWindCourierNight",.42f,155);
        Ground(demo.keeper,-12f,1.72f,123);
        Ground(demo.maker,-19f,3.18f,137);
        demo.SetTime(0);
        foreach (var actor in new[] {demo.keeper,demo.maker,demo.courier})
            PrefabUtility.RecordPrefabInstancePropertyModifications(actor.transform);
        if (!EditorSceneManager.SaveScene(scene,Item)) throw new Exception("Cannot save scene");
        AssetDatabase.SaveAssets();
        Verify();
        string path = Path.GetFullPath(Path.Combine(Application.dataPath, "../../WeaveTown.unitypackage"));
        if (File.Exists(path)) throw new IOException("Use an empty destination");
        AssetDatabase.ExportPackage(new[] {"Assets/MotionWeave","Assets/MotionWeaveWorld","Assets/WeaveTown"},path,ExportPackageOptions.Recurse);
        if (!File.Exists(path)) throw new Exception("No unitypackage");
        Debug.Log("MW_TOWN_EXPORT " + new FileInfo(path).Length);
    }

    public static void Verify()
    {
        var sc = EditorSceneManager.OpenScene(Item,OpenSceneMode.Single);
        if (!sc.IsValid()) throw new Exception("Cannot load town");
        var demo = GameObject.Find("PostTown").GetComponent<TownMotion>();
        if (!demo || !demo.map || !demo.maker || !demo.keeper || !demo.courier || demo.map.RouteLength!=16)
            throw new Exception("Broken demo reference");
        foreach (var go in sc.GetRootGameObjects())
        {
            foreach (var tr in go.GetComponentsInChildren<Transform>(true))
                if (GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(tr.gameObject)>0)
                    throw new Exception("Missing script");
            foreach (var sprite in go.GetComponentsInChildren<SpriteRenderer>(true))
                if (!sprite.sprite || !sprite.sprite.texture) throw new Exception("Missing art");
        }
        string folder=Path.GetFullPath(Path.Combine(Application.dataPath,"../../town_frames"));
        Directory.CreateDirectory(folder);
        var cam=Camera.main;
        float[] times = {0f,2f,5f};
        for(int i=0;i<times.Length;i++)
        {
            demo.SetTime(times[i]);
            foreach (var actor in new[] {demo.keeper,demo.maker,demo.courier})
            {
                if (!actor.Play("alive",true)) throw new Exception("No animation");
                actor.Advance(times[i]);
            }
            foreach (var actor in new[] {demo.keeper,demo.maker,demo.courier})
            {
                int count=0;
                foreach (var spr in actor.GetComponentsInChildren<SpriteRenderer>(true))
                {
                    if (spr.sortingOrder<120) throw new Exception("Character below map: " + spr.name);
                    count++;
                }
                if (count<9) throw new Exception("Missing actor layer");
            }
            for (int mode=0; mode<2; mode++)
            {
            foreach (var actor in new[] {demo.keeper,demo.maker,demo.courier}) actor.gameObject.SetActive(mode==0);
            var target=RenderTexture.GetTemporary(1280,820,24,RenderTextureFormat.ARGB32);
            var last=RenderTexture.active;
            var image=new Texture2D(1280,820,TextureFormat.RGB24,false);
            try
            {
                cam.targetTexture=target;
                cam.Render();
                RenderTexture.active=target;
                image.ReadPixels(new Rect(0,0,1280,820),0,0);
                image.Apply();
                File.WriteAllBytes(Path.Combine(folder,(mode==0?"cs-":"base-cs-")+i+".png"),image.EncodeToPNG());
            }
            finally
            {
                cam.targetTexture=null;
                RenderTexture.active=last;
                RenderTexture.ReleaseTemporary(target);
                UnityEngine.Object.DestroyImmediate(image);
            }
            }
            foreach (var actor in new[] {demo.keeper,demo.maker,demo.courier}) actor.gameObject.SetActive(true);
        }
        Debug.Log("MW_TOWN_DEMO version="+Application.unityVersion+" actors=3 frames=3");
    }
}
