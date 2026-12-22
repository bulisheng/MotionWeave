using System;
using System.IO;
using MotionWeave.Worlds;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class MapCheck
{
    public static void Capture()
    {
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
        var camera = new GameObject("Main Camera").AddComponent<Camera>();
        camera.tag="MainCamera";
        camera.orthographic=true;
        camera.orthographicSize=4.1f;
        camera.transform.position=new Vector3(6.4f,-4.1f,-10);
        camera.clearFlags=CameraClearFlags.SolidColor;
        camera.backgroundColor=new Color32(20,24,34,255);
        new GameObject("Key").AddComponent<Light>().type=LightType.Directional;
        string outdir = Path.GetFullPath(Path.Combine(Application.dataPath,"../../UnityResults"));
        Directory.CreateDirectory(outdir);
        foreach (var f in Directory.GetFiles("Assets/MotionWeaveWorld/Maps","*.mwmap"))
        {
            string path=f.Replace('\\','/');
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceSynchronousImport);
            var asset=AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if (!asset) throw new Exception("Map not imported");
            var map=((GameObject)PrefabUtility.InstantiatePrefab(asset)).GetComponent<WorldMap>();
            if (!map || map.RouteLength<2 || map.GroupCount<6) throw new InvalidDataException("Map graph");
            if (!map.CanEnter(2,10) || map.CanEnter(-1,1) || map.CanStep(new Vector2Int(2,10),new Vector2Int(9,2)))
                throw new Exception("Traversal");
            var colliders=map.GetComponentsInChildren<PolygonCollider2D>();
            if (colliders.Length<52 || map.ActorOrder(819)<=map.ActorOrder(0)) throw new Exception("Collision and occlusion");
            for (int pass=0;pass<3;pass++)
            {
                var offset = new Vector2(70f*pass-70f,30f-30f*pass);
                map.SetLook(offset);
                for (int j=0;j<map.GroupCount;j++)
                {
                    var group=map.Group(j);
                    var pos=-WorldMap.Local(offset.x,offset.y)*map.Depth(j);
                    if (Vector3.Distance(group.localPosition,pos)>.00001f) throw new Exception("Depth offset");
                }
                var rt=RenderTexture.GetTemporary(1280,820,24);
                var tex=new Texture2D(1280,820,TextureFormat.RGB24,false);
                camera.targetTexture=rt;
                camera.Render();
                RenderTexture.active=rt;
                tex.ReadPixels(new Rect(0,0,1280,820),0,0);
                tex.Apply();
                File.WriteAllBytes(Path.Combine(outdir,map.name+"_"+pass+".png"),tex.EncodeToPNG());
                UnityEngine.Object.DestroyImmediate(tex);
                RenderTexture.active=null;
                camera.targetTexture=null;
                RenderTexture.ReleaseTemporary(rt);
            }
            map.SetLook(Vector2.zero);
            Debug.Log($"MW_WORLD_PASS {map.name} layers={map.GroupCount} sprites={map.GetComponentsInChildren<SpriteRenderer>().Length} cells={map.RouteLength} walls={colliders.Length}");
            if (!File.Exists("Assets/MotionWeaveWorld/Preview.unity"))
            {
                map.previewPan=true;
                PrefabUtility.RecordPrefabInstancePropertyModifications(map);
                EditorSceneManager.SaveScene(scene,"Assets/MotionWeaveWorld/Preview.unity");
            }
            UnityEngine.Object.DestroyImmediate(map.gameObject);
        }
        AssetDatabase.SaveAssets();
        string package=Path.Combine(outdir,"Worlds.unitypackage");
        if (!File.Exists(package))
            AssetDatabase.ExportPackage("Assets/MotionWeaveWorld",package,ExportPackageOptions.Recurse);
    }
}
