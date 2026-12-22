using System;
using System.IO;
using System.Text;
using UnityEditor.AssetImporters;
using UnityEngine;

namespace MotionWeave.Editor
{
    [ScriptedImporter(1, "mwrig")]
    public sealed class MotionRigImporter : ScriptedImporter
    {
        public override void OnImportAsset(AssetImportContext ctx)
        {
            using var reader = new BinaryReader(File.OpenRead(ctx.assetPath));
            if (reader.ReadUInt32() != 0x3152574D) throw new InvalidDataException("Invalid MWR1 header");
            int length = reader.ReadInt32();
            if (length <= 0 || length > 32_000_000) throw new InvalidDataException("Invalid rig size");
            string json = Encoding.UTF8.GetString(reader.ReadBytes(length));
            var rig = JsonUtility.FromJson<MotionPlayer.Rig>(json);
            long bytes = reader.BaseStream.Length - reader.BaseStream.Position;
            if (bytes < 24 || bytes > 80_000_000 || rig.bones.Length > 81 || rig.parts.Length > 80 ||
                rig.clips.Length == 0) throw new InvalidDataException("Invalid rig payload");
            var atlas = new Texture2D(2, 2, TextureFormat.RGBA32, false, false)
            {
                name = "Atlas", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear
            };
            if (!ImageConversion.LoadImage(atlas, reader.ReadBytes((int)bytes), false))
                throw new InvalidDataException("Invalid atlas");
            ctx.AddObjectToAsset("atlas", atlas);
            var root = new GameObject(Path.GetFileNameWithoutExtension(ctx.assetPath));
            var joints = new Transform[rig.bones.Length];
            for (int i = 0; i < rig.bones.Length; ++i)
            {
                MotionPlayer.Joint bone = rig.bones[i];
                if (bone.parent >= i || bone.parent < -1) throw new InvalidDataException("Invalid parent");
                joints[i] = new GameObject(bone.id).transform;
                joints[i].SetParent(bone.parent < 0 ? root.transform : joints[bone.parent], false);
            }
            const float unit = MotionPlayer.PixelsPerUnit;
            for (int i = 0; i < rig.parts.Length; i++)
            {
                MotionPlayer.Part layer = rig.parts[i];
                var rect = new Rect(layer.ax, atlas.height - layer.ay - layer.ah, layer.aw, layer.ah);
                var sprite = Sprite.Create(atlas, rect, new Vector2(.5f, .5f), unit, 0, SpriteMeshType.FullRect);
                sprite.name = layer.id;
                ctx.AddObjectToAsset("sprite_" + layer.id, sprite);
                var renderer = new GameObject("mw_" + layer.id).AddComponent<SpriteRenderer>();
                renderer.transform.SetParent(joints[layer.bone], false);
                renderer.transform.localPosition = new Vector3(layer.x / unit, layer.y / unit, 0f);
                renderer.transform.localRotation = Quaternion.Euler(0f, 0f, layer.r);
                renderer.transform.localScale = new Vector3(layer.w / layer.aw, layer.h / layer.ah, 1f);
                renderer.sprite = sprite;
                renderer.sortingOrder = i;
            }
            root.AddComponent<MotionPlayer>().InitializeImportedRig(rig, joints);
            ctx.AddObjectToAsset("rig", root);
            ctx.SetMainObject(root);
        }
    }
}
