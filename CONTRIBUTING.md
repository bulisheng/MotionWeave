# 参与织动 · Contributing

感谢你试用织动。可以从一个小问题开始，例如某个关节突然跳了一下，或换了画幅之后原本清楚的按钮变得难点。

[软件问题](https://github.com/bulisheng/MotionWeave/issues/new?template=bug.yml) · [功能建议](https://github.com/bulisheng/MotionWeave/issues/new?template=suggestion.yml) · [美术反馈](https://github.com/bulisheng/MotionWeave/issues/new?template=art.yml) · [安全问题](SECURITY.md)

## 提交反馈

- 先搜一下 [Issues](https://github.com/bulisheng/MotionWeave/issues)。同一个需求可以在现有讨论下补充使用场景，或点 👍 表示你也需要。
- 程序问题请附版本、系统和最短复现步骤。引擎问题再写清 Godot 或 Unity 版本、渲染管线和导入方式。
- 美术反馈可以直接用样例名、动作和时间点描述。请说清楚哪里不自然、哪里值得保留。
- Issues 对所有人可见。请勿贴出密码、令牌、私有工程、完整日志或未获授权的图片。安全问题请私下报告。

## Development

Please keep a pull request focused on a single change. Explain the user-visible behavior, include a small regression test where possible and use assets you have permission to redistribute. Private workspaces, credentials, model weights, build outputs and personal client settings should stay outside Git.

The Windows build was tested with Python 3.14 x64. From a checkout on Windows, use PowerShell.

```powershell
python -m venv .venv
$py = (Resolve-Path -LiteralPath '.\.venv\Scripts\python.exe').Path
& $py -m pip install -r requirements.txt
& $py -B -m unittest -v checks2.test_toolbox checks3.test_creative checks3.test_delivery checks3.test_public checks3.test_playtest
& $py -B mw.py studio
```

The unit tests and the bundled examples do not need a cloud subscription. Store test outputs outside the source tree or under an ignored `out` directory. Build and smoke-test the native Windows launcher with the following optional tools.

```powershell
& $py -m pip install pyinstaller==6.21.0 playwright
& $py -m playwright install chromium
New-Item -ItemType Directory -Force -Path .\out | Out-Null
& $py -B -m checks3.spine_probe .\out\roundtrip.json
& $py -B -m checks3.web_probe .\out\web
& $py -B -m checks3.gallery .\out\gallery
& $py -B tools\build_toolbox.py .\out\build
```

Use a fresh build destination. PyInstaller produces both executables under `out/build/dist/Windows`. The compatibility checks with an independent MCP client additionally require Node.js and the official SDK. Install it locally or set `MW_SDK` to the absolute path of its `dist/cjs` directory.

```powershell
npm install --no-save --package-lock=false --ignore-scripts @modelcontextprotocol/sdk@1.32.2
$cli = (Resolve-Path -LiteralPath '.\out\build\dist\Windows\mw.exe').Path
node checks3/standard.cjs game $cli --root .\out\mcp-work mcp
node checks3/standard.cjs offline $cli --root .\out\extended mcp --all-tools
& $py -B -m checks3.binary .\out\build\dist\Windows .\out\game-tests --games
& $py -B -m checks3.binary .\out\build\dist\Windows .\out\desktop
```

## Where to work

| Directory | Responsibility |
| --- | --- |
| studio, adapters | Part-based rig, actions, atlas import/export and native character players |
| toolkit, engine2 | Project history, mesh import, layered maps, design boards, engine exporters, local API and MCP |
| artroom | Art direction, editing scope, contact checks, reviews, feedback and handoff |
| workbench, web | Studio shell and rig editor |
| checks2, checks3 | Unit tests, DOM checks, engine fixtures, SDK clients and release probes |
| samples, engines, examples | Redistributable examples and integration projects |

Changes to a shared format should include a round trip. Changes to a player should be checked with a real scene and the other supported player when applicable. The included engine probes operate on isolated fixtures. Avoid opening a production project for a smoke test.

Contributions are accepted under this repository's MIT license, with separate notices for third-party materials. Please list the source and license of every new sample, and note any model assistance in its creation.
