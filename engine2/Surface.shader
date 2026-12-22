Shader "MotionWeave/DeformedLayer"
{
    Properties { _MainTex("Atlas",2D)="white" {} }
    SubShader
    {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" "IgnoreProjector"="True" }
        Cull Off ZWrite Off Blend One OneMinusSrcAlpha
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            struct Input { float4 pos:POSITION; float2 uv:TEXCOORD0; float2 glow:TEXCOORD1; float4 tint:COLOR; };
            struct Output { float4 pos:SV_POSITION; float2 uv:TEXCOORD0; float glow:TEXCOORD1; float4 tint:COLOR; };
            sampler2D _MainTex;
            Output vert(Input v)
            {
                Output o;
                o.pos=UnityObjectToClipPos(v.pos);
                o.uv=v.uv;
                o.tint=v.tint;
                o.glow=v.glow.x;
                return o;
            }
            float4 frag(Output i):SV_Target
            {
                float4 c=tex2D(_MainTex,i.uv);
                return float4(c.rgb*i.tint.rgb*i.tint.a,c.a*i.tint.a*(1.0-i.glow));
            }
            ENDCG
        }
    }
}
