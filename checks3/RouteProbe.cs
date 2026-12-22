using System;
using System.IO;
using MotionWeave.Playtest;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class RouteProbe
{
    public static void Run()
    {
        RigRouteBuilder.Create();
        MeshRouteBuilder.Create();
        Verify();
    }

    public static void Package()
    {
        Verify();
        var file=Path.GetFullPath(Path.Combine(Application.dataPath,"../../Playtest.unitypackage"));
        if(File.Exists(file)) throw new IOException("Use a fresh destination");
        AssetDatabase.ExportPackage(new[]{"Assets/MotionWeave","Assets/MotionWeaveSurface","Assets/MotionWeaveWorld","Assets/MotionWeavePlay"},file,ExportPackageOptions.Recurse);
        Debug.Log("MW_LEVEL_PACKAGE "+new FileInfo(file).Length);
    }

    public static void Verify()
    {
        EditorSceneManager.OpenScene("Assets/MotionWeavePlay/RigPlaytest.unity",OpenSceneMode.Single);
        var rig=GameObject.Find("Playtest").GetComponent<RigRouteDemo>();
        rig.Initialize();
        if (rig.Step(new Vector2Int(3,-2)) || !rig.Step(Vector2Int.down) || !rig.Manual)
            throw new Exception("Navigation failed");
        Capture("Rig", rig.actor.gameObject, rig.SeekRoute);
        if(rig.Cell!=new Vector2Int(9,2)) throw new Exception("Wrong end");
        EditorSceneManager.OpenScene("Assets/MotionWeavePlay/MeshPlaytest.unity",OpenSceneMode.Single);
        var mesh=GameObject.Find("Playtest").GetComponent<MeshRouteDemo>();
        mesh.Initialize();
        if (mesh.Step(new Vector2Int(3,-2)) || !mesh.Step(Vector2Int.down) || !mesh.Manual)
            throw new Exception("Mesh navigation");
        Capture("Mesh",mesh.actor.gameObject,mesh.SeekRoute);
        if(mesh.Cell!=new Vector2Int(9,2)) throw new Exception("Mesh end");
        Debug.Log("MW_PLAYTEST_OK "+Application.unityVersion);
    }

    private static void Capture(string name,GameObject actor,Action<float> seek)
    {
        string dir=Path.GetFullPath(Path.Combine(Application.dataPath,"../../"));
        var cam=Camera.main;
        var target=RenderTexture.GetTemporary(1280,820,24,RenderTextureFormat.ARGB32);
        var last=RenderTexture.active;
        var image=new Texture2D(1280,820,TextureFormat.RGB24,false);
        try
        {
            cam.targetTexture=target;
            for(int i=0;i<5;i++)
            {
                actor.SetActive(true);
                seek(i/4f);
                for(int mode=0;mode<2;mode++)
                {
                    actor.SetActive(mode==0);
                    cam.Render();
                    RenderTexture.active=target;
                    image.ReadPixels(new Rect(0,0,1280,820),0,0);
                    image.Apply();
                    File.WriteAllBytes(Path.Combine(dir,name+(mode==0?"-cs-":"-blankcs-")+i+".png"),image.EncodeToPNG());
                }
            }
        }
        finally
        {
            actor.SetActive(true);
            cam.targetTexture=null;
            RenderTexture.active=last;
            RenderTexture.ReleaseTemporary(target);
            UnityEngine.Object.DestroyImmediate(image);
        }
    }
}
