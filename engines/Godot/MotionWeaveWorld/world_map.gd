## MotionWeave layered map. Units: pixels, +Y down.
extends Node2D

@export_multiline var map_json: String
@export var follow_camera: bool = false
@export var preview_pan: bool = false
@export var pan_speed: float = 0.56
var _groups: Array[Node2D] = []
var _depths: Array[float] = []
var _clock: float = 0.0
var _look := Vector2.ZERO
var _info: Dictionary
var _cells: Dictionary

func _ready() -> void:
    var data: Variant = JSON.parse_string(map_json)
    if not data is Dictionary:
        push_error("Invalid MotionWeave map")
        return
    _info = data
    for layer: Dictionary in _info.layers:
        _groups.append(get_node(NodePath("Layer_" + str(layer.id))) as Node2D)
        _depths.append(float(layer.depth))
    for row: Dictionary in _info.nodes:
        _cells[Vector2i(int(row.i),int(row.j))] = row
    set_look(_look)

func _process(delta: float) -> void:
    if preview_pan:
        _clock += delta*pan_speed
        set_look(Vector2(sin(_clock)*75.0, sin(_clock*1.7)*29.0))
    elif follow_camera:
        var cam := get_viewport().get_camera_2d()
        if cam:
            var offset := to_local(cam.get_screen_center_position()) - Vector2(640,410)
            for i in _groups.size():
                _groups[i].position = offset*(1.0-_depths[i])

## For UI/preview without a scrolling Camera2D. In gameplay enable follow_camera instead.
func set_look(offset: Vector2) -> void:
    _look = offset
    for i in _groups.size():
        _groups[i].position = -offset*_depths[i]

func can_enter(cell: Vector2i) -> bool:
    return _cells.has(cell)

func can_step(start: Vector2i, dest: Vector2i) -> bool:
    var diff := (start - dest).abs()
    if diff.x + diff.y != 1 or not can_enter(start) or not can_enter(dest):
        return false
    return absi(int(_cells[start].z)-int(_cells[dest].z)) <= 1

func cell_position(cell: Vector2i) -> Vector2:
    if not can_enter(cell):
        return Vector2.INF
    var entry: Dictionary = _cells[cell]
    return Vector2(float(entry.x),float(entry.y))

func route() -> PackedVector2Array:
    var points := PackedVector2Array()
    for cell: Array in _info.path:
        points.append(cell_position(Vector2i(int(cell[0]),int(cell[1]))))
    return points

func actor_order(ground_y: float) -> int:
    var z := int(_info.actorBase)
    for item: Dictionary in _info.props:
        if float(item.y) <= ground_y:
            z = int(item.order)+1
    return z
