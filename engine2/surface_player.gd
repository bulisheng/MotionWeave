## Each child owns one contiguous triangle layer and deforms in actor-local coordinates.
extends Node2D

signal animation_finished
signal motion_event(event_name: String)
@export_multiline var atlas_png: String
var atlas: Texture2D
@export_multiline var clip_json: String
@export var auto_play := true
@export var speed := 1.0
var playing := false
var duration := 0.0
var playhead := 0.0
var looping := false
var _clip: Dictionary
var _pieces: Array[Polygon2D] = []
var _materials: Array[ShaderMaterial] = []

func _ready() -> void:
    # The default Godot texture importer bleeds straight RGB into zero alpha pixels.
    # Preserve the source's premultiplied edge samples without changing project import defaults.
    var image := Image.new()
    if image.load_png_from_buffer(Marshalls.base64_to_raw(atlas_png)) != OK:
        push_error("Invalid premultiplied surface atlas")
        return
    atlas = ImageTexture.create_from_image(image)
    var raw: Variant = JSON.parse_string(clip_json)
    if not raw is Dictionary or atlas == null:
        push_error("Invalid Surface asset")
        return
    _clip = raw
    duration = float(_clip.duration)
    looping = bool(_clip.loop)
    for item: Dictionary in _clip.parts:
        var node := Polygon2D.new()
        node.name = "Piece_" + str(_pieces.size())
        var mat := ShaderMaterial.new()
        mat.shader = preload("res://MotionWeaveSurface/surface.gdshader")
        mat.set_shader_parameter("add_light", bool(item.add))
        node.material = mat
        node.texture = atlas
        var uv := PackedVector2Array()
        for i in range(0,item.uv.size(),2):
            uv.append(Vector2(float(item.uv[i]),float(item.uv[i+1]))*atlas.get_size())
        node.uv = uv
        var triangles: Array[PackedInt32Array] = []
        for i in range(0,item.tris.size(),3):
            triangles.append(PackedInt32Array([int(item.tris[i]),int(item.tris[i+1]),int(item.tris[i+2])]))
        node.polygons = triangles
        add_child(node)
        _pieces.append(node)
        _materials.append(mat)
    seek(0)
    playing = auto_play

func play() -> void:
    seek(0)
    playing = true

func pause() -> void:
    playing = false

func seek(seconds: float) -> void:
    if _clip.is_empty(): return
    playhead = clampf(seconds,0.0,duration)
    var index := 0
    var frames: Array = _clip.frames
    while index+1 < frames.size()-1 and float(frames[index+1].t)<=playhead:
        index+=1
    var a: Dictionary = frames[index]
    var b: Dictionary = frames[index+1]
    var u := clampf((playhead-float(a.t))/(float(b.t)-float(a.t)),0,1)
    var k := 0
    for n in _pieces.size():
        var verts := PackedVector2Array()
        var count: int = _clip.parts[n].uv.size()
        for j in range(0,count,2):
            var x := lerpf(float(a.xy[k]),float(b.xy[k]),u)
            var y := lerpf(float(a.xy[k+1]),float(b.xy[k+1]),u)
            verts.append(Vector2(x,-y))
            k+=2
        _pieces[n].polygon = verts
        var c := Vector4.ZERO
        for j in 4:
            c[j] = lerpf(float(a.rgba[n*4+j]),float(b.rgba[n*4+j]),u)
        _pieces[n].visible = c.w>.0001
        _materials[n].set_shader_parameter("tint_color",c)

func _emit_between(start: float, stop: float) -> void:
    for e: Dictionary in _clip.events:
        if float(e.time)>start and float(e.time)<=stop:
            motion_event.emit(str(e.name))

func _process(delta: float) -> void:
    if not playing or duration<=0:return
    var t := playhead+delta*maxf(0,speed)
    if t>=duration and not looping:
        _emit_between(playhead,duration)
        playing=false
        seek(duration)
        animation_finished.emit()
        return
    if t>=duration:
        _emit_between(playhead,duration)
        t=fposmod(t,duration)
        _emit_between(-0.001,t)
    else:
        _emit_between(playhead,t)
    seek(t)
