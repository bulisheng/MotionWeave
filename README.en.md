# MotionWeave 织动

A local-first studio for 2D game art, skeletal animation and playable parallax maps. Preview your own rig or mesh on the map and export the scene to Godot and Unity.

[Windows x64 release](https://github.com/bulisheng/MotionWeave/releases/latest) · [简体中文](README.md) · [Report a bug](https://github.com/bulisheng/MotionWeave/issues/new?template=bug.yml) · [Suggest a feature](https://github.com/bulisheng/MotionWeave/issues/new?template=suggestion.yml)

<table><tr>
<td width="33%"><img src="samples/AduSeal/look.gif" alt="Adu, a swift carrying a sealed letter"></td>
<td width="33%"><img src="samples/Qiaobo/alive.gif" alt="Qiaobo, the heron on watch"></td>
<td width="33%"><img src="samples/Muhe/alive.gif" alt="Muhe turning a wrench on a lantern"></td>
</tr></table>

## Try it without a model

The UI is primarily in Simplified Chinese. The labels below match the app.

1. Download the **Windows-x64.zip** asset from [Releases](https://github.com/bulisheng/MotionWeave/releases/latest). Extract the full folder to a writable location. Start `Windows\MotionWeave.exe` and keep its `_internal` directory. The editor runs on your computer and opens in a local browser window. The Windows build is unsigned. Check the SHA-256 against the accompanying checksums before running it.
2. Choose **阿渡** (Adu), select **角色原画** (character art), then **试一次信封返修** (try a letter revision). This replays a recorded model edit. It adds two marks to the envelope while keeping the other eight parts, ten bones and existing animations unchanged.
3. Try **放弃候选** (discard), **只存到作品库** (keep a copy), or **采用并继续** (apply). Use **新建** to start your own project and **保存** for a new local revision.
4. Choose **放进地图** (place on map). Select **风车驿站** (Windmill Post). Use WASD for grid steps, Space for route playback and R to reset. Open **设计与心理学** for design notes and sources.

![Detail and full-character comparison](review/after/13-repair.png)

## What's inside

- **Art direction.** Keep color choices, silhouettes, signature objects, voice and exclusions together. Five working roles guide game production. Up to sixteen character profiles can share a project.
- **Animation.** Import layered art, set up joints, add keyframes, check attachment drift and export a copy. Save an existing pose for a new illustration without repainting the character.
- **Maps.** Build layered isometric maps with paths, blocking shapes, height differences, prop placement and parallax. The scene is 2D.
- **Playtest.** Switch to grayscale or a silhouette, check occlusion at nine route positions and try locating the character after a brief glimpse. These are diagnostic aids, not measures of player preference.
- **Review.** Check the silhouette at 48 px, inspect light and dark backdrops, hand off a review packet or export assets without project notes. Create a randomized A/B sheet that collects feedback in local JSON files.
- **Automation.** The CLI and MCP server share a registry of [41 game tools](review/checks/tools-game.json). You can preview task inputs, create variants, compare clips, control the open editor and check receipts. There is no automated approval tool.

![Godot playback with the three characters and a six-layer town](review/engines/gd/town0.png)

[Watch the 8-second preview](engines/PostTown.webm) · [Godot project](engines/WeaveTown-Godot.zip) · [Unity package](engines/WeaveTown.unitypackage)

For Godot import `project.godot` and run `PostTown.tscn`. For Unity first use a blank project, import the package and open `Assets/WeaveTown/PostTown.unity`. The demo was tested on Windows with Godot 4.8, Unity 2022.3 and Unity 6. You should verify your own renderer, scale, layering and build target.

MotionWeave exports a subset of **Spine 4.2 JSON** for single-skin region attachments. It can sample selected single-page 3.8, 4.2 and 4.3 JSON animations into mesh tracks. Proprietary .spine projects, .skel binaries, multiple atlas pages and the full constraint, deformation, clipping and dynamic draw-order systems are outside the supported subset. This independent implementation ships its own players. No official Spine software or runtimes are bundled.

### New in 3.1

![Windmill route with the navigation overlay turned off](review/game/09-windmill.png)

Try the [Godot route sample](engines/Playtest-Godot.zip) or [Unity route sample](engines/Playtest.unitypackage). Godot runs Preview.tscn or Mesh.tscn. In the supplied Unity package open RigPlaytest.unity or MeshPlaytest.unity in Assets/MotionWeavePlay. For fresh exports import the Assets folders, then select Tools → MotionWeave → Create Rig Playtest or Create Mesh Playtest. Open the generated scene alone.

Legacy design boards are still available with `mw.exe studio --all-tools`. Pass the same flag after `mcp` to discover all 47 tools. No existing work is deleted.

## From source

Tested with Windows 11 and Python 3.14 x64. Use PowerShell from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B mw.py studio
```

Use `python -B mw.py tools` to list commands in an activated environment. For a local smoke test try `python -B mw.py call mw_art_sample --json -` and pass `{"preset":"muhe"}` on stdin. The installed CLI supports the same commands. See [CONTRIBUTING.md](CONTRIBUTING.md) for build and test commands.

### MCP setup

Use the client’s standard stdio configuration with an absolute path to the executable. Adapt the example to your own location.

```json
{
  "mcpServers": {
    "motionweave": {
      "command": "C:\\MotionWeave-Studio3\\Windows\\mw.exe",
      "args": ["mcp"]
    }
  }
}
```

Start with `mw_status`, `mw_roles` and `mw_list`. Use the latest revision as `base` for edits. Both processes must point to the same workspace to control an open studio. Try `mw_focus` with `action: "role"` and `role: "animator"`, then query `mw_receipt`. A queued command may still be refused if you have unsaved edits.

### Privacy and optional models

Core editing, sample playback, rendering, local comparisons and exports work without a cloud account. Projects stay in the local workspace. Cloud AI requests need separate model access and may use your subscription or incur fees. The CLI and MCP server default to cloud access off. The Codex path checks that the CLI is signed in with ChatGPT. Select a model your account can use. A metered Gemini CLI option is available in the character editor with separate consent.

For local Qwen3 4B inference on Windows, point `MW_MODEL_HOME` at a trusted folder containing `models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf` and the matching `vendor/llama/llama-server.exe` with its dependencies. [Sources and license details](第三方资料.md) list the tested builds. Weights and the server are separate downloads.

Do not share your workspace, credentials or unpublished art when asking for help. Read the [security guide](SECURITY.md). Your feedback is welcome, especially a concrete example of what should have stayed unchanged. [Send an art note](https://github.com/bulisheng/MotionWeave/issues/new?template=art.yml).

## License

[MIT](LICENSE) for original project code and documentation. First-party demo assets are available on the same terms to the extent the contributors hold rights in them. [Third-party notices](第三方资料.md) apply separately, including the Kenney CC0 examples. Please check the rights to any assets or model outputs you use.
