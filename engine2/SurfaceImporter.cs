using System;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEditor.AssetImporters;
using UnityEngine;

namespace MotionWeave.Surfaces.Editor
{
    [ScriptedImporter(1,"mwsurf")]
    public sealed class SurfaceImporter : ScriptedImporter
    {
        private const string ShaderPath = "Assets/MotionWeaveSurface/Surface.shader";
        public override void OnImportAsset(AssetImportContext ctx)
        {
            ctx.DependsOnSourceAsset(ShaderPath);
            var shader=AssetDatabase.LoadAssetAtPath<Shader>(ShaderPath);
            if (!shader) throw new InvalidDataException("Missing World Surface shader");
            using var r=new BinaryReader(File.OpenRead(ctx.assetPath));
            if (Encoding.ASCII.GetString(r.ReadBytes(4))!="MWS2") throw new InvalidDataException("Missing MWS2");
            int count=r.ReadInt32();
            if (count<20 || count>48000000) throw new InvalidDataException("Surface data length");
            var src=new TextAsset(Encoding.UTF8.GetString(r.ReadBytes(count))){name="Motion"};
            ctx.AddObjectToAsset("motion",src);
            int bytes=checked((int)(r.BaseStream.Length-r.BaseStream.Position));
            var tex=new Texture2D(2,2,TextureFormat.RGBA32,false,false){name="Atlas",wrapMode=TextureWrapMode.Clamp};
            if (bytes<16 || bytes>64000000 || !ImageConversion.LoadImage(tex,r.ReadBytes(bytes)))
                throw new InvalidDataException("Invalid surface atlas");
            ctx.AddObjectToAsset("texture",tex);
            var material=new Material(shader){name="Premultiplied",mainTexture=tex};
            ctx.AddObjectToAsset("material",material);
            var root=new GameObject(Path.GetFileNameWithoutExtension(ctx.assetPath));
            root.AddComponent<SurfacePlayer>().SetSource(src);
            root.GetComponent<MeshRenderer>().sharedMaterial=material;
            ctx.AddObjectToAsset("actor",root);
            ctx.SetMainObject(root);
        }
    }
}
