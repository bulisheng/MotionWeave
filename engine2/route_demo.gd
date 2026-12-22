## Generated scene's shared player. Map coordinates are pixels, Y down.
extends Node2D

@export_multiline var settings: String
@onready var world: Variant = $World
@onready var actor: Variant = $Actor
var info: Dictionary
var route: PackedVector2Array
var running := true
var phase := 0.0
var orders: Dictionary = {}
var manual := false
var cell := Vector2i.ZERO
var local_clock := 0.0

func _ready() -> void:
    info = JSON.parse_string(settings)
    route = world.route()
    for group: Node in world._groups:
        for child: Node in group.get_children():
            if child is Sprite2D:
                orders[child] = child.z_index
    if not info.surface:
        actor.play(info.clip)
    actor.pause()
    actor.scale = Vector2.ONE * float(info.scale)
    seek_route(0.0)

func _place(q: Vector2, seconds: float) -> void:
    var look := ((q - Vector2(640,410)) * float(info.follow)).clamp(Vector2(-78,-46),Vector2(78,46))
    world.set_look(look)
    actor.position = q - look * float(info.land) + Vector2(info.ox,info.oy)
    var cut: int = world.actor_order(q.y + look.y * (float(info.props) - float(info.land)))
    actor.z_index = cut
    for sprite: Sprite2D in orders:
        var initial: int = orders[sprite]
        sprite.z_index = initial + (int(info.span) if initial > cut else 0)
    actor.seek(fposmod(seconds,float(info.duration)) if info.loop else minf(seconds,float(info.duration)))

func seek_route(value: float) -> void:
    manual = false
    phase = clampf(value,0,1)
    var f := phase * (route.size()-1)
    var i := mini(int(f),route.size()-2)
    var target: Dictionary = info.route[floori(f+0.5)]
    cell = Vector2i(target.i,target.j)
    local_clock = phase * float(info.length)
    _place(route[i].lerp(route[i+1],f-i),local_clock)

func step(direction: Vector2i) -> bool:
    if not world.can_step(cell,cell+direction):
        return false
    cell += direction
    running = false
    manual = true
    _place(world.cell_position(cell),local_clock)
    return true

func _process(delta: float) -> void:
    if manual:
        local_clock += delta
        _place(world.cell_position(cell),local_clock)
    elif running:
        seek_route(phase+delta/float(info.length))
        if phase >= 1.0:
            running = false

func _unhandled_key_input(event: InputEvent) -> void:
    if not event is InputEventKey or not event.pressed or event.echo:
        return
    match event.physical_keycode:
        KEY_SPACE:
            if manual or phase >= 1.0:
                seek_route(0.0)
                running = true
            else:
                running = not running
        KEY_R:
            seek_route(0.0)
            running = false
        KEY_W: step(Vector2i.UP)
        KEY_S: step(Vector2i.DOWN)
        KEY_D: step(Vector2i.RIGHT)
        KEY_A: step(Vector2i.LEFT)
