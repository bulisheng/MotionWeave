using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using UnityEditor.AssetImporters;
using UnityEngine;

namespace MotionWeave.Worlds.Editor
{
    [ScriptedImporter(1,"mwmap")]
    public sealed class WorldMapImporter : ScriptedImporter
    {
        private static byte[] ReadBlock(BinaryReader input, int limit)
        {
            int size=input.ReadInt32();
            if (size<1 || size>limit || size>input.BaseStream.Length-input.BaseStream.Position)
                throw new InvalidDataException("Invalid MotionWeave block");
            return input.ReadBytes(size);
        }
        private static Transform Node(string id,Transform parent,Vector3 position)
        {
            var t=new GameObject(id).transform;
            t.SetParent(parent,false);
            t.localPosition=position;
            return t;
        }

        public override void OnImportAsset(AssetImportContext ctx)
        {
            using var reader = new BinaryReader(File.OpenRead(ctx.assetPath));
            if (Encoding.ASCII.GetString(reader.ReadBytes(4))!="MWM2") throw new InvalidDataException("Expected MWM2");
            var data=JsonUtility.FromJson<WorldMap.Data>(Encoding.UTF8.GetString(ReadBlock(reader,4000000)));
            if (data.layers.Length>18 || data.textures.Length>70 || data.pictures.Length>225 ||
                data.blocks.Length>240) throw new InvalidDataException("Map dimensions");
            var root=new GameObject(data.name);
            var groups=new Transform[data.layers.Length];
            Transform land=null;
            for (int i=0;i<groups.Length;i++)
            {
                var info=data.layers[i];
                var group=Node("Layer_"+info.id,root.transform,Vector3.zero);
                groups[i]=group;
                if (info.id=="land") land=group;
            }
            if (!land) throw new InvalidDataException("No terrain layer");
            var art=new Dictionary<string,Sprite>();
            foreach (string name in data.textures)
            {
                var t=new Texture2D(2,2,TextureFormat.RGBA32,false,false)
                    {name=name,filterMode=FilterMode.Bilinear,wrapMode=TextureWrapMode.Clamp};
                if (!ImageConversion.LoadImage(t,ReadBlock(reader,16000000),false)) throw new InvalidDataException("Invalid map PNG");
                ctx.AddObjectToAsset("image_"+name,t);
                var sprite=Sprite.Create(t,new Rect(0,0,t.width,t.height),new Vector2(0,1),WorldMap.Ppu,0,SpriteMeshType.FullRect);
                sprite.name=name;
                ctx.AddObjectToAsset("sprite_"+name,sprite);
                art.Add(name,sprite);
            }
            foreach (var entry in data.pictures)
            {
                var group=groups[entry.group];
                var t=Node("Prop_"+entry.id,group,WorldMap.Local(entry.x,entry.y));
                var sr=t.gameObject.AddComponent<SpriteRenderer>();
                sr.sprite=art[entry.key];
                sr.sortingOrder=entry.order;
                var layer=data.layers[entry.group];
                sr.enabled=layer.visible;
                sr.color=new Color(1,1,1,layer.alpha);
                t.localScale=new Vector3(entry.w/sr.sprite.texture.width,entry.h/sr.sprite.texture.height,1f);
            }
            var solids=Node("Collision",land,Vector3.zero);
            Vector2[] diamond={new Vector2(0,.20f),new Vector2(.4f,0),new Vector2(0,-.20f),new Vector2(-.4f,0)};
            foreach (var cell in data.blocks)
            {
                var obstacle=Node($"Wall_{cell.i}_{cell.j}",solids,WorldMap.Position(cell));
                var collider=obstacle.gameObject.AddComponent<PolygonCollider2D>();
                collider.points=diamond;
            }
            Node("Spawn",land,WorldMap.Position(data.markers[0]));
            Node("Exit",land,WorldMap.Position(data.markers[1]));
            root.AddComponent<WorldMap>().Initialize(data,groups);
            ctx.AddObjectToAsset("map",root);
            ctx.SetMainObject(root);
        }
    }
}
