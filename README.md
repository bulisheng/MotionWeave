# 织动 MotionWeave

**本机制作 2D 游戏角色、骨骼动画和视差地图。** 从原画到关卡预演，在同一个工作区查遮挡、试路线，再导入 Godot 或 Unity。

[Windows x64 下载](https://github.com/bulisheng/MotionWeave/releases/latest) · [English](README.en.md) · [游戏设计手册](游戏设计手册.md) · [使用说明](使用说明.md) · [CLI 与 MCP](自动化接口.md) · [提建议](https://github.com/bulisheng/MotionWeave/issues/new?template=suggestion.yml)

<table>
<tr>
<td width="33%"><img src="samples/AduSeal/look.gif" alt="雨燕阿渡衔着一封带铜印的信，低头探路"></td>
<td width="33%"><img src="samples/Qiaobo/alive.gif" alt="海鹭桥伯单足站立，慢慢打开翅膀"></td>
<td width="33%"><img src="samples/Muhe/alive.gif" alt="修灯匠木禾用扳手拧紧灯座"></td>
</tr>
<tr><td align="center">阿渡 · 逆风送信</td><td align="center">桥伯 · 守桥等信</td><td align="center">木禾 · 修好一盏灯</td></tr>
</table>

画好一只送信的雨燕后，如果只想给信封加一枚印章，怎样才能让鸟的脸、翅膀和飞行姿态都保持原样？

现在你可以只选信封，先看局部，再看全身，最后决定要不要用。在上面的阿渡样例中，给信封加铜印只新增了两条笔画，其他八件贴图和两段动作都保留了。

## 3.1 · 把自己的角色带进地图

点「放进地图」，选择「风车驿站」。试试在关闭路线提示时找到角色与风车，再打开路线检查。用 WASD 按格移动，空格播放或暂停，R 回起点。可以保存组合，也可以把分件或网格角色和地图一起导出。

![雨燕进入风车驿站，关闭路线提示的关卡联调画面](review/game/09-windmill.png)

[直接下载本版](https://github.com/bulisheng/MotionWeave/releases/tag/v3.1.0) · [风车驿站工程](samples/Windmill.mwlevel.json) · [Godot 试走包](engines/Playtest-Godot.zip) · [Unity 试走包](engines/Playtest.unitypackage)

## 第一次打开，先试试这封信

1. 到 [Releases](https://github.com/bulisheng/MotionWeave/releases/latest) 下载文件名以 **Windows-x64.zip** 结尾的便携包。GitHub 自动生成的 Source code 是源码包。
2. 解压到可写目录，双击 `启动AI工具箱.cmd` 或 `Windows\MotionWeave.exe`，保留旁边的 `_internal` 文件夹。程序会在本机启动编辑器。
3. 选底部「阿渡」和左侧「角色原画」，点「试一次信封返修」。可以放弃、另存或采用候选稿。这里回放已保存的生成记录，**不需要登录、模型或 API 密钥**。
4. 想动手做新作品，请点左上角「新建」。第一次写要求时，可以从「谁，在哪里，用什么东西，做什么动作」开始。

![织动工作台中对比信封返修前后](review/after/13-repair.png)

软件为 Windows x64 便携版，界面以简体中文为主。发布文件未做商业代码签名。请从本仓库 Releases 下载，并核对同一版本的 `SHA256SUMS.txt`。

## 能做什么

| 我想做的事 | 从哪里开始 |
| --- | --- |
| 保持一个系列的画风 | 「美术指导」里设色板、媒介、剪影、道具、动作习惯与禁项。可保存 16 个角色档案 |
| 做一个角色或追加动作 | 「角色原画」制作分件，「动作设计」编辑骨骼和关键帧。「查接触」可测脚底、手或工具的相对漂移 |
| 把已有动作带进游戏 | [分件角色样例](samples/Adu/Adu.zip) 支持两套原生播放器。已有单页 Spine JSON 图集可以按受支持的网格子集采样 |
| 做有纵深的 2D 地图 | 「分层地图」绘制地形、布置物件、试走并调整视差。附 [Godot 工程](engines/Godot) 和 [Unity 包](engines/WeaveTown.unitypackage) |
| 检查玩家是否能看懂 | 打开「设计与心理学」，给岗位加入一条要求。在关卡里用灰阶、剪影、短看和九帧检查找出需要复查的位置 |
| 收集修改意见 | 「审稿交付」可以生成离线盲选页、记录退修意见、导出内部审稿包或去掉工作记录的交付包 |
| 让其他 AI 客户端操作 | [41 个游戏 CLI / MCP 工具](自动化接口.md) 共用本机作品库，支持预检、候选、导出与桌面回执 |

### 从角色到场景

![三名角色在六层视差地图夜灯镇中的 Godot 实际画面](review/engines/gd/town0.png)

[8 秒运行视频](engines/PostTown.webm) · [Godot 工程包](engines/WeaveTown-Godot.zip) · [Unity 示例包](engines/WeaveTown.unitypackage) · [验证方法和限制](验收记录.md)

Godot 导入 `project.godot`，运行 `PostTown.tscn`。Unity 建议先在空白项目导入组合包，打开 `Assets/WeaveTown/PostTown.unity`。地图利用 2D 分层与镜头位移制造纵深。示例在 Godot 4.8、Unity 2022.3 和 Unity 6 的 Windows 环境中验证过。

### 用自己的素材做关卡

1. 打开分件角色，或在「网格对照」中选中待用动作。在「分层地图」编辑地图，选择「带角色试走」。
2. 选片段、比例、离地高度与速度。九帧抽查里点一帧，就能回到对应位置。检查完成后单独保存关卡快照。
3. 在「导出关卡」选择 Godot、Unity 或两者一起。Godot 运行 Preview.tscn。Unity 导入 Assets 后选 Tools → MotionWeave → Create Rig Playtest 或 Create Mesh Playtest，单独打开新场景后播放。

默认工作台只显示游戏相关入口。要打开旧画板，请从程序目录使用 `Windows\mw.exe studio --all-tools`。完整模式包含原有素材用途。旧工程不需要迁移。

## 模型、隐私与费用

- 编辑、示例、排版、复用、接触检查与导出可以离线使用。作品默认保存在本机的 `Workspace`。程序没有自动向 GitHub 上传作品或诊断日志的功能。
- 高精度分件、长矢量绘制可使用自行安装的 Codex CLI。需使用 ChatGPT 登录，实际模型权限和费用取决于自己的账户。模型编号可以在编辑器里修改。旧角色编辑器的 Gemini CLI 入口默认关闭按量调用。
- 支持自行准备 [Qwen3 4B 与 llama.cpp](第三方资料.md)。下载包不含权重、模型运行程序、登录信息或任何订阅。可用 `MW_MODEL_HOME` 指定包含 `models` 和 `vendor/llama` 的可信目录。
- 云端生成会把相关文字、必要的结构数据或选中图层的矢量笔画发给提供商。单图拆分会发送你明确选中的图片。先看「发送前核对」，避免使用无权外发的素材。命令行和 MCP 默认关闭云调用。
- 只在受信任的电脑上运行。请勿把回环服务转发到公网。分享前先查看[隐私说明](SECURITY.md)。

## 从源码运行

已在 Windows 11、Python 3.14 x64 测试。在项目根目录使用 PowerShell。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B mw.py studio
```

手动操作和自动化使用相同的数据结构。通过 `mw.py tools` 查看参数。MCP 客户端的命令是 `Windows\mw.exe`，参数为 `["mcp"]`。源码方式则以 Python 启动 `mw.py mcp`。详见 [配置样例](examples/mcp.example.json) 与 [开发指南](CONTRIBUTING.md)。

## 有想法，欢迎告诉我

最有帮助的反馈是一个具体场景。比如「我想改斗篷，结果手里的灯也变了」，或「第 1.3 秒扳手离开了螺母」。哪怕只告诉我哪个地方想保留，也很有价值。

[提功能建议](https://github.com/bulisheng/MotionWeave/issues/new?template=suggestion.yml) · [反馈画面和动作](https://github.com/bulisheng/MotionWeave/issues/new?template=art.yml) · [报告问题](https://github.com/bulisheng/MotionWeave/issues/new?template=bug.yml) · [看看大家的建议](https://github.com/bulisheng/MotionWeave/issues?q=is%3Aissue%20is%3Aopen%20label%3Aenhancement)

GitHub Issues 是公开的。请先去掉密钥、个人信息和未公开的工程。安全问题请走[私下报告渠道](SECURITY.md)。

## 许可和兼容范围

本项目采用 [MIT 许可](LICENSE)，欢迎使用、修改、分发和商用。请保留相应的版权声明与许可文本。第三方组件和素材遵循[各自的许可](第三方资料.md)。请确认自己对输入素材和模型输出拥有所需权利。

织动是独立工具。支持导出 Spine 4.2 区域附件 JSON 子集，支持部分 3.8、4.2、4.3 单页网格的导入与采样。未附带官方 Spine 编辑器或运行库，不支持直接编辑 `.spine`、`.skel` 或所有约束、变形、换肤及动态绘制顺序。使用官方产品时请遵守其许可与版本要求。
