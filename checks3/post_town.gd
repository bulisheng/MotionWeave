## Plain Node2D script. Camera offsets are in design pixels on a 1280 x 820 stage.
extends Node2D

var elapsed := 0.0

func _ready() -> void:
    set_time(0.0)

func _process(delta: float) -> void:
    elapsed += delta
    set_time(elapsed)

func set_time(t: float) -> void:
    var look := Vector2(55.0*sin(t*0.55), 22.0*sin(t*0.8))
    $Valley37281.set_look(look)
    $QiaoBoNight.position = Vector2(804.0, 432.0) - look
    $MuheLampwright.position = Vector2(603.0, 595.0) - look
    var flight := fposmod(467.0 + t*120.0, 1620.0) - 170.0
    $AduWindCourierNight.position = Vector2(flight, 240.0+sin(t*1.47)*23.0) - look*0.70
