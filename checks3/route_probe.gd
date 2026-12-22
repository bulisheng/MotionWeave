extends SceneTree

func _init() -> void:
    call_deferred("_verify")

func _verify() -> void:
    var folder := ProjectSettings.globalize_path("res://../").simplify_path()
    for key: String in ["Rig","Mesh"]:
        var scene: Variant = load("res://Preview.tscn" if key=="Rig" else "res://Mesh.tscn").instantiate()
        root.add_child(scene)
        await process_frame
        assert(scene.route.size()==16)
        scene.set_process(false)
        scene.seek_route(0)
        var origin: Vector2i=scene.cell
        assert(not scene.step(Vector2i(3,-2)))
        assert(scene.cell==origin)
        var q: Dictionary=scene.info.route[1]
        assert(scene.step(Vector2i(q.i,q.j)-origin))
        assert(scene.cell==Vector2i(q.i,q.j) and scene.manual)
        for i in range(5):
            scene.seek_route(i/4.0)
            for mode in range(2):
                scene.actor.visible=mode==0
                await RenderingServer.frame_post_draw
                var s: String = "-gd-" if mode==0 else "-blankgd-"
                var err := root.get_texture().get_image().save_png(folder.path_join(key+s+str(i)+".png"))
                assert(err==OK)
        assert(scene.cell==Vector2i(9,2))
        print("MW_PLAYTEST_OK ", key," samples=5")
        scene.free()
    quit()
