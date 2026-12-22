extends SceneTree

func _init() -> void:
    call_deferred("_capture")

func _capture() -> void:
    var out_path := ProjectSettings.globalize_path("res://../GodotResults").simplify_path()
    DirAccess.make_dir_recursive_absolute(out_path)
    for file: String in DirAccess.get_files_at("res://MotionWeaveWorld"):
        if not file.ends_with(".tscn"):
            continue
        var packed: PackedScene = load("res://MotionWeaveWorld/"+file)
        var world: Variant = packed.instantiate()
        root.add_child(world)
        var route: PackedVector2Array = world.route()
        var blocks: int = world.get_node("Layer_land/Collision").get_child_count()
        assert(route.size()>=2 and world._groups.size()>=6 and blocks>=52)
        assert(world.can_enter(Vector2i(2,10)) and not world.can_enter(Vector2i(-1,1)))
        assert(not world.can_step(Vector2i(2,10),Vector2i(9,2)))
        assert(world.actor_order(819.0)>world.actor_order(0.0))
        for index: int in 3:
            var pos := Vector2(70*index-70,30-30*index)
            world.set_look(pos)
            for i: int in world._groups.size():
                assert(world._groups[i].position.distance_to(-pos*float(world._depths[i]))<0.001)
            await RenderingServer.frame_post_draw
            var image := root.get_texture().get_image()
            var err := image.save_png(out_path.path_join(str(world.name)+"_"+str(index)+".png"))
            assert(err==OK)
        print("MW_WORLD_PASS ",world.name," layers=",world._groups.size()," cells=",route.size()," walls=",blocks)
        world.free()
    quit()
