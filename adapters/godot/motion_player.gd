## MotionWeave cutout player. No autoload, plugins or external runtime.
extends Node2D

signal animation_finished(clip_name: String)

@export var atlas: Texture2D
@export_multiline var rig_json: String
@export var start_clip: String = ""
@export var auto_play: bool = true
@export_range(0.0, 5.0, 0.01, "or_greater") var speed: float = 1.0
var current_clip: String = ""
var playing: bool = false
var playhead: float = 0
var looping: bool = false
var _data: Dictionary
var _clips: Dictionary
var _bones: Array[Node2D] = []
var _active: Dictionary
var _tracks: Dictionary

func _ready() -> void:
    if not _bones.is_empty():
        return
    var decoded: Variant = JSON.parse_string(rig_json)
    if not decoded is Dictionary or atlas == null:
        push_error("MotionWeave: missing rig or atlas")
        return
    _data = decoded
    for b: Dictionary in _data.bones:
        var joint := Node2D.new()
        joint.name = str(b.id)
        var parent_index := int(b.parent)
        var owner_node: Node2D = self if parent_index < 0 else _bones[parent_index]
        owner_node.add_child(joint)
        _bones.append(joint)
    var index := 0
    for p: Dictionary in _data.parts:
        var layer := Sprite2D.new()
        layer.name = "mw_" + str(p.id)
        layer.texture = atlas
        layer.region_enabled = true
        layer.region_rect = Rect2(float(p.ax), float(p.ay), float(p.aw), float(p.ah))
        layer.region_filter_clip_enabled = true
        layer.position = Vector2(float(p.x), -float(p.y))
        layer.rotation_degrees = -float(p.r)
        layer.scale = Vector2(float(p.w)/float(p.aw), float(p.h)/float(p.ah))
        layer.z_index = index
        _bones[int(p.bone)].add_child(layer)
        index += 1
    for clip: Dictionary in _data.clips:
        _clips[clip.name] = clip
    if not play(start_clip):
        play("")
    playing = auto_play

func animation_names() -> Array:
    return _clips.keys()

func bone_node(id: String) -> Node2D:
    for b in _bones:
        if b.name == id:
            return b
    return null

## loop_mode -1 follows the clip. Use 0 to play once or 1 to repeat.
func play(clip_name: String = "", loop_mode: int = -1) -> bool:
    if _clips.is_empty():
        return false
    if clip_name.is_empty():
        clip_name = str(_data.clips[0].name)
    if not _clips.has(clip_name):
        return false
    current_clip = clip_name
    _active = _clips[clip_name]
    looping = bool(_active.loop) if loop_mode < 0 else loop_mode != 0
    _tracks.clear()
    for track: Dictionary in _active.tracks:
        _tracks[int(track.bone)] = track.keys_
    playing = true
    seek(0.0)
    return true

func pause() -> void:
    playing = false

func resume() -> void:
    playing = not _active.is_empty()

func _process(delta: float) -> void:
    if not playing or _active.is_empty():
        return
    var next := playhead + maxf(0, speed)*delta
    var length := float(_active.duration)
    if next >= length:
        if looping:
            next = fposmod(next, length)
        else:
            playing = false
            seek(length)
            animation_finished.emit(current_clip)
            return
    seek(next)

func seek(seconds: float) -> void:
    if _active.is_empty():
        return
    playhead = clampf(seconds, 0.0, float(_active.duration))
    for i in _bones.size():
        var base: Dictionary = _data.bones[i]
        var joint: Node2D = _bones[i]
        var pos := Vector2(float(base.x), -float(base.y))
        var angle := float(base.r)
        var factor := Vector2(float(base.sx), float(base.sy))
        if _tracks.has(i):
            var frames: Array = _tracks[i]
            var lo := 0
            var hi := frames.size()-1
            while hi - lo > 1:
                var middle := (hi+lo) >> 1
                if float(frames[middle].t) <= playhead:
                    lo = middle
                else:
                    hi = middle
            var a: Dictionary = frames[lo]
            var b: Dictionary = frames[hi]
            var u := 0.0 if lo == hi else clampf((playhead-float(a.t))/(float(b.t)-float(a.t)), 0, 1)
            pos += Vector2(lerpf(float(a.x), float(b.x), u), -lerpf(float(a.y), float(b.y), u))
            angle += lerpf(float(a.r), float(b.r), u)
            factor *= Vector2(lerpf(float(a.sx), float(b.sx), u), lerpf(float(a.sy), float(b.sy), u))
        joint.position = pos
        joint.rotation_degrees = -angle
        joint.scale = factor
