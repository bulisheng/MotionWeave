extends SceneTree

const TIMES := [0.0, 0.137, 0.25, 0.42, 0.5, 0.75, 0.917, 1.0]
var done := 0

func _init() -> void:
    call_deferred("_check")

func _ended(_key: String) -> void:
    done += 1

func _check() -> void:
    var folder: String = ProjectSettings.globalize_path("res://").path_join("../godot_results").simplify_path()
    DirAccess.make_dir_recursive_absolute(folder)
    var file := FileAccess.open(folder.path_join("poses.csv"), FileAccess.WRITE)
    var render := DisplayServer.get_name() != "headless"
    var surface := SubViewport.new()
    surface.size = Vector2i(512,512)
    surface.render_target_update_mode = SubViewport.UPDATE_ALWAYS
    root.add_child(surface)
    for id: String in ["AduWindCourier", "QiaoBo", "AduWindCourierNight", "QiaoBoNight", "AduSeal", "MuheLampwright"]:
        assert(ResourceLoader.exists("res://MotionWeave/"+id+".tscn"))
        RenderingServer.set_default_clear_color(Color("#17222D") if id.ends_with("Night") else Color("#F3EBD6"))
        var scene: PackedScene = load("res://MotionWeave/"+id+".tscn")
        var actor: Variant = scene.instantiate()
        surface.add_child(actor)
        actor.set_process(false)
        actor.animation_finished.connect(_ended)
        assert(actor.playing)
        assert(not actor.play("missing_clip"))
        for clip: String in actor.animation_names():
            done = 0
            var valid: bool = actor.play(clip, 0)
            assert(valid)
            actor.pause()
            actor._process(5.0)
            assert(actor.playhead == 0.0)
            actor.resume()
            actor._process(90.0)
            actor._process(1.0)
            assert(done == 1 and not actor.playing)
            var duration: float = actor.playhead
            actor.play(clip, 1)
            actor._process(duration*2.25)
            assert(actor.playing and absf(actor.playhead-duration*.25) < .0002)
            for index: int in TIMES.size():
                actor.seek(duration*float(TIMES[index]))
                for joint: Node2D in actor._bones:
                    var m: Transform2D = joint.global_transform
                    file.store_line(("%s,%s,%d,%s,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f") % [
                        id, clip, index, str(joint.name), m.x.x, -m.x.y, -m.y.x, m.y.y, m.origin.x, -m.origin.y])
                if render and clip in ["alive","look"] and index in [0,3,5]:
                    var height := 620.0
                    actor.position = Vector2(256.0, 256.0+220.0*512.0/height)
                    actor.scale = Vector2.ONE*512.0/height
                    await RenderingServer.frame_post_draw
                    var im := surface.get_texture().get_image()
                    var err := im.save_png(folder.path_join(id+"_"+clip+"_"+str(index)+".png"))
                    assert(err == OK)
                    actor.position = Vector2.ZERO
                    actor.scale = Vector2.ONE
        print("MW_RIG_OK ", id, " clips=", actor.animation_names().size(), " bones=", actor._bones.size())
        actor.free()
    file.close()
    print("MW_GODOT_OK ", Engine.get_version_info().string, " render=", render)
    quit()
