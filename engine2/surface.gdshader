shader_type canvas_item;
render_mode unshaded, blend_premul_alpha;
uniform bool add_light;
uniform vec4 tint_color = vec4(1.0);
void fragment() {
    vec4 texel = texture(TEXTURE,UV);
    COLOR = vec4(texel.rgb*tint_color.rgb*tint_color.a,add_light ? 0.0 : texel.a*tint_color.a);
}
