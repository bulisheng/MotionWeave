using MotionWeave.Worlds;
using UnityEngine;

namespace MotionWeave.ArtDemo
{
    public sealed class TownMotion : MonoBehaviour
    {
        public WorldMap map;
        public MotionPlayer courier, keeper, maker;
        private float elapsed;

        private void Update()
        {
            elapsed += Time.deltaTime;
            SetTime(elapsed);
        }

        public void SetTime(float t)
        {
            var look = new Vector2(55f * Mathf.Sin(t * .55f), 22f * Mathf.Sin(t * .8f));
            map.SetLook(look);
            keeper.transform.position = WorldMap.Local(804f - look.x, 432f - look.y);
            maker.transform.position = WorldMap.Local(603f - look.x, 595f - look.y);
            float flight = Mathf.Repeat(467f + t * 120f, 1620f) - 170f;
            courier.transform.position = WorldMap.Local(flight - look.x * .70f, 240f + Mathf.Sin(t * 1.47f) * 23f - look.y * .70f);
        }
    }
}
