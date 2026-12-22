using System;
using UnityEngine;

namespace MotionWeave.Worlds
{
    [DisallowMultipleComponent]
    public sealed class WorldMap : MonoBehaviour
    {
        [Serializable] public class Layer
        {
            public string id;
            public bool visible;
            public float alpha, depth;
        }

        [Serializable] public class Cell
        {
            public int i, j, z;
            public float x, y;
        }

        [Serializable] public class Picture
        {
            public string id, key;
            public float x, y, w, h;
            public int group, order;
        }

        [Serializable] public class SortKey
        {
            public float y;
            public int order;
        }

        [Serializable] public class Data
        {
            public string name;
            public int actorBase;
            public Cell[] nodes, route, blocks, markers;
            public SortKey[] props;
            public Layer[] layers;
            public Picture[] pictures;
            public string[] textures;
        }

        public const float Ppu = 100f;
        [SerializeField, HideInInspector] private Data layout;
        [SerializeField, HideInInspector] private Transform[] groups;
        public Camera trackingCamera;
        public bool followCamera, previewPan;
        public float panSpeed = .56f;
        private float clock;

        public static Vector3 Local(float x, float y) => new Vector3(x/Ppu,-y/Ppu,0f);
        public static Vector3 Position(Cell node) => Local(node.x,node.y);
        public int RouteLength => layout.route.Length;
        public Vector3 RoutePoint(int index) => Position(layout.route[index]);
        public int GroupCount => groups.Length;
        public float Depth(int index) => layout.layers[index].depth;
        public Transform Group(int index) => groups[index];

        public bool CanEnter(int i, int j) => Find(i,j)!=null;
        public Cell Find(int i, int j)
        {
            foreach (var node in layout.nodes)
                if (node.i==i && node.j==j) return node;
            return null;
        }

        public bool CanStep(Vector2Int src, Vector2Int dst)
        {
            Cell a = Find(src.x,src.y);
            Cell b = Find(dst.x,dst.y);
            return a!=null && b!=null && Math.Abs(a.i-b.i)+Math.Abs(a.j-b.j)==1 && Math.Abs(a.z-b.z)<=1;
        }

        public int ActorOrder(float footYInPixels)
        {
            int z = layout.actorBase;
            foreach (var item in layout.props)
                if (item.y <= footYInPixels) z=item.order+1;
            return z;
        }

        public void SetLook(Vector2 pixelOffset)
        {
            var local=Local(pixelOffset.x,pixelOffset.y);
            for (int n=0;n<groups.Length;n++) groups[n].localPosition=-local*layout.layers[n].depth;
        }

        private void LateUpdate()
        {
            if (groups == null) return;
            if (previewPan)
            {
                clock+=Time.deltaTime*panSpeed;
                SetLook(new Vector2(Mathf.Sin(clock)*75f,Mathf.Sin(clock*1.7f)*29f));
            }
            else if (followCamera)
            {
                var cam=trackingCamera ? trackingCamera : Camera.main;
                if (!cam) return;
                Vector3 offset=transform.InverseTransformPoint(cam.transform.position)-Local(640,410);
                offset.z=0f;
                for (int n=0;n<groups.Length;n++) groups[n].localPosition=offset*(1-layout.layers[n].depth);
            }
        }

#if UNITY_EDITOR
        public void Initialize(Data data,Transform[] nodes)
        {
            layout=data;
            groups=nodes;
        }
#endif
    }
}
