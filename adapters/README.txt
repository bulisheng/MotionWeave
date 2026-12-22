MotionWeave  •  2D 骨骼动画接入

Godot 4
用 Godot 导入 Godot/project.godot，等待 PNG 导入后按 F6 运行 Preview.tscn 或按 F5。
接入已有项目时只复制 Godot/MotionWeave 到 res://，实例化角色的 .tscn。
用实例的 play("wave")、pause()、resume()、seek(0.5) 控制。可用 animation_names() 查动作名。
项目入口与预览场景只供独立演示，勿替换已有游戏项目设置。

Unity
将 Unity/Assets/MotionWeave 复制到项目的 Assets 下，等脚本编译完。把 Rigs 内的 .mwrig 拖入 2D 场景。
使用正交相机，默认按 100 像素一个世界单位。角色从根骨位置向上生长。运行后自动播放导出时选中的动作。
脚本命名空间 MotionWeave，调用 GetComponent<MotionPlayer>().Play("wave")，也有 Pause、Resume、Seek。
已有相同版本播放器时，后续仅需复制新的 .mwrig。重名资源请先另存，保留已有 .meta。

Spine42
在有相应授权的 Spine 4.2 中用“导入数据”选择 JSON，保留 images 同级目录。另有单页直通透明度图集。
支持默认皮肤、区域附件、父子变换、线性旋转/位移/缩放。循环设置在 playback.json，需由调用方应用。
不含 .spine 工程、二进制 .skel 或官方运行库。官方产品的版本和许可请单独核对。

导出包不含提示词和可继续编辑的 .mw.json 工程，编辑器内请另点“保存工程”。
