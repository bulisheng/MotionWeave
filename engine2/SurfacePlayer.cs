using System;
using System.Collections.Generic;
using UnityEngine;

namespace MotionWeave.Surfaces
{
    [DisallowMultipleComponent,RequireComponent(typeof(MeshRenderer),typeof(MeshFilter))]
    public sealed class SurfacePlayer : MonoBehaviour
    {
        [Serializable] public class Part { public bool add; public float[] uv; public int[] tris; }
        [Serializable] public class Sample { public float t; public float[] xy,rgba; }
        [Serializable] public class Signal { public string name; public float time; }
        [Serializable] public class Clip { public float duration; public bool loop; public Part[] parts; public Sample[] frames; public Signal[] events; }

        [SerializeField,HideInInspector] private TextAsset source;
        public bool autoPlay=true;
        public float speed=1;
        public bool Playing {get; private set;}
        public bool Looping {get; set;}
        public float TimePosition {get; private set;}
        public float Duration => data==null ? 0 : data.duration;
        public event Action<string> MotionEvent;
        public event Action Finished;
        private Clip data;
        private Mesh mesh;
        private Vector3[] pos;
        private Color[] colors;

#if UNITY_EDITOR
        public void SetSource(TextAsset value) => source=value;
#endif
        private void Awake()
        {
            if (!source) return;
            Initialize();
            Playing=autoPlay;
        }

        public void Initialize()
        {
            if (data!=null || !source) return;
            data=JsonUtility.FromJson<Clip>(source.text);
            var uv=new List<Vector2>();
            var mode=new List<Vector2>();
            var tri=new List<int>();
            foreach (Part piece in data.parts)
            {
                int offset=uv.Count;
                foreach (int index in piece.tris) tri.Add(index+offset);
                for (int i=0;i<piece.uv.Length;i+=2)
                {
                    uv.Add(new Vector2(piece.uv[i],1-piece.uv[i+1]));
                    mode.Add(new Vector2(piece.add?1:0,0));
                }
            }
            mesh=new Mesh {name="MotionWeave Surface"};
            mesh.MarkDynamic();
            pos=new Vector3[uv.Count];
            colors=new Color[uv.Count];
            mesh.vertices=pos;
            mesh.SetUVs(0,uv);
            mesh.SetUVs(1,mode);
            mesh.SetTriangles(tri,0);
            GetComponent<MeshFilter>().sharedMesh=mesh;
            Looping=data.loop;
            Seek(0);
        }

        public void Play()
        {
            Initialize();
            Seek(0);
            Playing=true;
        }
        public void Pause() => Playing=false;

        public void Seek(float seconds)
        {
            if (data==null) return;
            TimePosition=Mathf.Clamp(seconds,0,Duration);
            int index=0;
            while (index+1<data.frames.Length-1 && data.frames[index+1].t<=TimePosition) index++;
            var a=data.frames[index];
            var b=data.frames[index+1];
            float u=Mathf.InverseLerp(a.t,b.t,TimePosition);
            int n=0,k=0;
            foreach (var piece in data.parts)
            {
                var color=new Color(Mathf.Lerp(a.rgba[n],b.rgba[n],u),Mathf.Lerp(a.rgba[n+1],b.rgba[n+1],u),
                                    Mathf.Lerp(a.rgba[n+2],b.rgba[n+2],u),Mathf.Lerp(a.rgba[n+3],b.rgba[n+3],u));
                n+=4;
                for (int i=0;i<piece.uv.Length;i+=2)
                {
                    pos[k]=new Vector3(Mathf.Lerp(a.xy[2*k],b.xy[2*k],u),Mathf.Lerp(a.xy[2*k+1],b.xy[2*k+1],u),0)/100f;
                    colors[k]=color;
                    k++;
                }
            }
            mesh.vertices=pos;
            mesh.colors=colors;
            mesh.RecalculateBounds();
        }

        private void Update() => Advance(Time.deltaTime);
        private void Emit(float start,float stop)
        {
            if (data.events==null) return;
            foreach (var e in data.events) if (e.time>start && e.time<=stop) MotionEvent?.Invoke(e.name);
        }
        public void Advance(float delta)
        {
            if (!Playing || Duration<=0) return;
            float next=TimePosition+Mathf.Max(0,speed*delta);
            if (next>=Duration && !Looping)
            {
                Emit(TimePosition,Duration);
                Playing=false;
                Seek(Duration);
                Finished?.Invoke();
                return;
            }
            if (next>=Duration)
            {
                Emit(TimePosition,Duration);
                next%=Duration;
                Emit(-.001f,next);
            }
            else Emit(TimePosition,next);
            Seek(next);
        }

        private void OnDestroy()
        {
            if (!mesh) return;
            if (Application.isPlaying) Destroy(mesh);
            else DestroyImmediate(mesh);
        }
    }
}
