extends SceneTree

func _init() -> void:
    call_deferred("_run")

func _run() -> void:
    var packed: PackedScene = load("res://PostTown.tscn")
    var demo: Variant = packed.instantiate()
    root.add_child(demo)
    var folder := ProjectSettings.globalize_path("res://../town_frames").simplify_path()
    DirAccess.make_dir_recursive_absolute(folder)
    for _i in range(10):
        await process_frame
    demo.set_process(false)
    for actor in [demo.get_node("QiaoBoNight"),demo.get_node("MuheLampwright"),demo.get_node("AduWindCourierNight")]:
        assert(actor.playhead>0 and actor.playing)
        actor.set_process(false)
    for i in range(3):
        var t := [0.0, 2.0, 5.0][i] as float
        demo.set_time(t)
        for actor in [demo.get_node("QiaoBoNight"),demo.get_node("MuheLampwright"),demo.get_node("AduWindCourierNight")]:
            actor.play("alive", 1)
            actor._process(t)
        for mode in range(2):
            for actor in [demo.get_node("QiaoBoNight"),demo.get_node("MuheLampwright"),demo.get_node("AduWindCourierNight")]:
                actor.visible = mode == 0
            await RenderingServer.frame_post_draw
            var image := root.get_texture().get_image()
            var prefix := "gd-" if mode == 0 else "base-gd-"
            var err := image.save_png(folder.path_join(prefix + str(i) + ".png"))
            assert(err == OK)
    print("MW_TOWN_DEMO actors=3 frames=3")
    quit()
