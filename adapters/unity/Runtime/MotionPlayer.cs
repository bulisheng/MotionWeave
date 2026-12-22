using System;
using UnityEngine;

namespace MotionWeave
{
    [DisallowMultipleComponent]
    public sealed class MotionPlayer : MonoBehaviour
    {
        [Serializable] public class Key
        {
            public float t, x, y, r, sx, sy;
        }

        [Serializable] public sealed class Joint : Key
        {
            public string id;
            public int parent;
        }

        [Serializable] public sealed class Part
        {
            public string id;
            public int bone, ax, ay, aw, ah;
            public float x, y, r, w, h;
        }

        [Serializable] public sealed class Track
        {
            public int bone;
            public Key[] keys_;
        }

        [Serializable] public sealed class Clip
        {
            public string name;
            public bool loop;
            public float duration;
            public Track[] tracks;
        }

        [Serializable] public sealed class Rig
        {
            public Joint[] bones;
            public Part[] parts;
            public Clip[] clips;
        }

        public const float PixelsPerUnit = 100f;
        [SerializeField, HideInInspector] private Transform[] joints;
        [SerializeField, HideInInspector] private Joint[] setup;
        [SerializeField, HideInInspector] private Clip[] clips;
        public string startClip;
        public bool autoPlay = true;
        [Min(0f)] public float speed = 1f;
        public bool Playing { get; private set; }
        public bool Looping { get; private set; }
        public float Playhead { get; private set; }
        public string CurrentClip => active == null ? "" : active.name;
        public string[] AnimationNames => Array.ConvertAll(clips, c => c.name);
        public event Action<string> AnimationFinished;
        private Clip active;
        private Key[][] channels;

        private void Awake()
        {
            if (clips == null || clips.Length == 0) return;
            if (!Play(startClip)) Play();
            Playing = autoPlay;
        }

        private void Update()
        {
            if (Playing) Advance(Time.deltaTime);
        }

        public void Advance(float seconds)
        {
            if (!Playing || active == null || !IsFinite(seconds)) return;
            float time = Playhead + Mathf.Max(0, seconds) * Mathf.Max(0, speed);
            if (time >= active.duration && !Looping)
            {
                Playing = false;
                Seek(active.duration);
                AnimationFinished?.Invoke(CurrentClip);
                return;
            }
            Seek(time % active.duration);
        }

        public Transform Bone(string id)
        {
            int index = Array.FindIndex(setup, b => b.id == id);
            return index < 0 ? null : joints[index];
        }

        public bool Play(string clipName = "", bool? loop = null)
        {
            if (clips == null || clips.Length == 0) return false;
            Clip clip = string.IsNullOrEmpty(clipName) ? clips[0] : Array.Find(clips, c => c.name == clipName);
            if (clip == null) return false;
            active = clip;
            channels = new Key[joints.Length][];
            foreach (Track track in clip.tracks) channels[track.bone] = track.keys_;
            Looping = loop ?? active.loop;
            Playing = true;
            Seek(0f);
            return true;
        }

        public void Pause() => Playing = false;
        public void Resume() => Playing = active != null;

        public void Seek(float seconds)
        {
            if (active == null || !IsFinite(seconds)) return;
            Playhead = Mathf.Clamp(seconds, 0f, active.duration);
            for (int i = 0; i < joints.Length; i++)
            {
                Joint rest = setup[i];
                var pos = new Vector3(rest.x, rest.y, 0);
                var size = new Vector3(rest.sx, rest.sy, 1);
                float rotation = rest.r;
                Key[] keys = channels[i];
                if (keys != null && keys.Length > 0)
                {
                    int left = 0, right = keys.Length - 1;
                    while (right - left > 1)
                    {
                        int mid = (left + right) / 2;
                        if (keys[mid].t <= Playhead) left = mid;
                        else right = mid;
                    }
                    Key a = keys[left], b = keys[right];
                    float u = Mathf.InverseLerp(a.t, b.t, Playhead);
                    pos.x += Mathf.Lerp(a.x, b.x, u);
                    pos.y += Mathf.Lerp(a.y, b.y, u);
                    rotation += Mathf.Lerp(a.r, b.r, u);
                    size.x *= Mathf.Lerp(a.sx, b.sx, u);
                    size.y *= Mathf.Lerp(a.sy, b.sy, u);
                }
                Transform joint = joints[i];
                joint.localPosition = pos / PixelsPerUnit;
                joint.localRotation = Quaternion.Euler(0f, 0f, rotation);
                joint.localScale = size;
            }
        }

        private static bool IsFinite(float value) => !float.IsNaN(value) && !float.IsInfinity(value);

#if UNITY_EDITOR
        public void InitializeImportedRig(Rig data, Transform[] nodes)
        {
            joints = nodes;
            setup = data.bones;
            clips = data.clips;
            startClip = clips[0].name;
            Play(startClip);
        }
#endif
    }
}
