"""Minimal JSON transports. Prompts never become commands. No paid fallback."""
import atexit
from functools import lru_cache
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from .rig import InputError, ROOT, require

HOME = Path(sys.executable).parent if getattr(sys, "frozen", False) else ROOT
LOCAL = HOME / "models" / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
LLAMA = HOME / "vendor" / "llama" / "llama-server.exe"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DEFAULTS = {"codex": "gpt-6.3-astra", "gemini": "gemini-3.1-pro-preview", "local": "Qwen3-4B-Instruct-2507"}


@lru_cache(maxsize=1)
def codex_cmd():
    # The Windows Store desktop app prepends its own CLI path only to its child processes.
    found = shutil.which("codex")
    if found and Path(found).suffix.lower() not in (".cmd", ".bat", ".ps1"):
        return [found]
    if found:
        entry = Path(found).parent / "node_modules/@openai/codex/bin/codex.js"
        node = shutil.which("node")
        if node and entry.is_file():
            return [node,str(entry)]
    if sys.platform == "win32":
        ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        try:
            probe = subprocess.run([str(ps),"-NoProfile","-NonInteractive","-Command",
                                    "(Get-AppxPackage -Name OpenAI.Codex).InstallLocation"],
                                   capture_output=True, timeout=10, creationflags=FLAGS)
            root = Path(probe.stdout.decode(errors="replace").strip())
            exe = root / "app/resources/codex.exe"
            if root.is_absolute() and exe.is_file():
                return [str(exe)]
        except (OSError,subprocess.TimeoutExpired):
            pass
    return []


def gemini_cmd():
    binary = shutil.which("gemini")
    if not binary:
        return []
    if Path(binary).suffix.lower() in (".cmd", ".bat", ".ps1"):
        module = Path(binary).parent / "node_modules/@google/gemini-cli/bundle/gemini.js"
        node = shutil.which("node")
        return [node, str(module)] if node and module.is_file() else []
    return [binary]


def status():
    return {"codex": bool(codex_cmd()), "gemini": bool(gemini_cmd()),
            "local": LLAMA.is_file() and LOCAL.is_file() and LOCAL.stat().st_size == 2497281120}


def decode_json(value):
    require(isinstance(value, str) and len(value) < 1_000_000, "模型响应为空或过长")
    try:
        data = json.loads(re.sub(r"^" + chr(96)*3+r"(?:json)?\s*|\s*"+chr(96)*3+"$", "", value.strip()))
    except ValueError as exc:
        raise InputError("模型未返回完整 JSON，请简化动作并重试") from exc
    require(isinstance(data, dict), "模型需要返回一个 JSON 对象")
    return data


def cli_failure(stderr):
    # Do not include raw CLI logs, prompts, authentication headers or file paths in responses.
    msg = stderr.lower()
    for phrases, tip in [
        (("quota", "rate_limit", "resource_exhausted", "usage limit", "429"), "模型额度不足或请求过快，请检查订阅和限额"),
        (("login", "unauthorized", "unauthenticated", "invalid api key", "authentication", "401"), "请在终端检查 CLI 登录和模型权限"),
        (("model_not_found", "not found for api version", "not supported", "unknown model", "model is not available"), "当前账号不可用此模型，请更换模型 ID"),
        (("failed to connect", "stream disconnected", "network", "fetch failed", "connection", "dns"), "模型服务连接失败，请检查网络或代理"),
        (("unexpected argument", "unknown argument"), "当前 CLI 版本不支持所需参数，请核对版本"),
    ]:
        if any(k in msg for k in phrases):
            return tip
    return "模型 CLI 未正常返回，请检查终端中的登录、版本、可用模型和配额"


def require_subscription(binary,env,directory):
    """Check the active CLI login, not just the presence of an executable."""
    try:
        check=subprocess.run([*binary,"login","status"],capture_output=True,timeout=15,
                             cwd=directory,env=env,creationflags=FLAGS)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise InputError("未能确认 Codex 的 ChatGPT 登录方式，已取消生成。") from exc
    text=(check.stdout+b"\n"+check.stderr).decode("utf8",errors="replace")
    require(check.returncode==0 and re.search(r'(?im)^\s*logged in using chatgpt\s*$',text),
            "当前 Codex 未确认使用 ChatGPT 登录，已停止。请先检查 codex login status，避免使用 API 余额。")


def model_environment(provider):
    """Do not pass unrelated service credentials to a model subprocess."""
    env = {}
    for key, value in os.environ.items():
        label = key.upper()
        if provider == "gemini" and label in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
            env[key] = value
            continue
        if (label.endswith(("_API_KEY", "_PASSWORD", "_TOKEN", "_SECRET", "_PRIVATE_KEY", "_ACCESS_KEY_ID", "_SECRET_ACCESS_KEY"))
                or label in ("CODEX_THREAD_ID", "CODEX_INTERNAL_ORIGINATOR_OVERRIDE", "GIT_ASKPASS", "SSH_ASKPASS",
                             "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID")
                or label.startswith(("GIT_CONFIG_", "GH_", "GITHUB_", "GITLAB_"))):
            continue
        env[key] = value
    return env


def run_cli(provider, model, brief, schema, image=None):
    with tempfile.TemporaryDirectory(prefix="mw-infer-") as directory:
        work = Path(directory)
        env = model_environment(provider)
        env.update({"NO_COLOR": "1", "PYTHONUTF8": "1"})
        output = work / "answer.json"
        if provider == "codex":
            binary = codex_cmd()
            require(binary, "未找到 Codex CLI，请安装并登录")
            require_subscription(binary,env,directory)
            path = work / "response.schema.json"
            path.write_text(json.dumps(schema, ensure_ascii=False), encoding="utf-8")
            args = [*binary, "exec", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
                    "--no-subagents", "--sandbox", "read-only", "--color", "never", "--model", model,
                    "-c", 'model_reasoning_effort="low"', "-c", 'web_search="disabled"',
                    "--output-schema", str(path), "--output-last-message", str(output)]
            for feature in ("shell_tool", "apps", "plugins", "unified_exec", "multi_agent_v2"):
                args.extend(["--disable", feature])
            if image:
                picture = work / "subject.png"
                picture.write_bytes(image)
                args.extend(["-i", str(picture)])
            args.append("-")
        else:
            require(not image, "图片切分使用 Codex 的图像输入")
            args = gemini_cmd()
            require(args, "未找到 Gemini CLI，请安装并完成认证")
            policy = work / "text-only.toml"
            policy.write_text('[[rule]]\ntoolName = "*"\ndecision = "deny"\npriority = 999\n', encoding="utf-8")
            # Gemini 0.71 requires an explicit trust decision for unattended CLI use.
            # This per-invocation choice covers only our newly created scratch directory,
            # with an all-tools deny policy. Do not write to the user's trusted folders.
            args += ["--model", model, "--output-format", "json", "--approval-mode", "plan", "--skip-trust",
                     "--policy", str(policy), "--allowed-mcp-server-names", "motionweave_no_servers",
                     "--extensions", "none", "-p", "Return the requested JSON only. Do not call any tools."]
            brief += "\nStrict response schema:\n" + json.dumps(schema, ensure_ascii=False)
        try:
            result = subprocess.run(args, cwd=directory, input=brief.encode("utf-8"), capture_output=True,
                                    timeout=210, env=env, creationflags=FLAGS, check=False)
        except subprocess.TimeoutExpired as exc:
            raise InputError("推理超过 210 秒，已中止本次调用。请检查 CLI 登录或缩短指令") from exc
        except OSError as exc:
            raise InputError(f"{provider} CLI 启动失败，请检查安装和访问权限") from exc
        stdout, stderr = (s.decode("utf-8", errors="replace") for s in (result.stdout, result.stderr))
        if result.returncode:
            raise InputError(cli_failure(stderr + stdout))
        if provider == "codex":
            require(output.is_file(), cli_failure(stderr))
            return decode_json(output.read_text(encoding="utf-8-sig"))
        response = decode_json(stdout)
        if "error" in response:
            raise InputError(cli_failure(str(response["error"])))
        return decode_json(response.get("response"))


class LocalModel:
    def __init__(self):
        self.lock = threading.RLock()
        self.process = None
        self.http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.last = 0
        self.layers = None
        atexit.register(self.close)

    def close(self):
        with self.lock:
            proc, self.process = self.process, None
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

    def request(self, endpoint, body=None, timeout=2):
        req = urllib.request.Request(self.url + endpoint, data=json.dumps(body, ensure_ascii=False).encode() if body else None,
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.secret})
        with self.http.open(req, timeout=timeout) as res:
            return json.loads(res.read(2_000_000))

    def start(self):
        if self.process and self.process.poll() is None:
            return
        require(status()["local"], "本地推理文件缺失，请检查 models 与 vendor/llama")
        gpu = os.getenv("MW_GPU_LAYERS", "16")
        require(gpu.isdigit() and 0 <= int(gpu) <= 99, "MW_GPU_LAYERS 应在 0 到 99 之间")
        for layers in dict.fromkeys([gpu, "0"]):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            self.url, self.secret = f"http://127.0.0.1:{port}", secrets.token_urlsafe(24)
            args = [str(LLAMA), "-m", str(LOCAL), "--host", "127.0.0.1", "--port", str(port),
                    "--api-key", self.secret, "--no-ui", "--offline", "--no-slots", "-c", "8192",
                    "-ngl", layers, "-np", "1", "-t", str(min(8, os.cpu_count() or 4)), "--no-warmup"]
            if layers == "0":
                args.extend(["--device", "none"])
            self.process = subprocess.Popen(args, cwd=LLAMA.parent, env=model_environment('local'), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                            stdin=subprocess.DEVNULL, creationflags=FLAGS)
            for _ in range(360):
                if self.process.poll() is not None:
                    break
                try:
                    if self.request("/health").get("status") == "ok":
                        self.layers = int(layers)
                        return
                except (OSError, ValueError):
                    pass
                time.sleep(.2)
            self.close()
        raise InputError("本地模型未能加载，请关闭显存占用程序或用 MW_GPU_LAYERS=0 切换 CPU")

    def generate(self, instructions, text, schema):
        with self.lock:
            self.start()
            self.last = time.monotonic()
            try:
                body = dict(messages=[dict(role="system", content=instructions), dict(role="user", content=text)],
                            temperature=0, seed=42, max_tokens=2400, cache_prompt=True,
                            response_format={"type": "json_object", "schema": schema})
                reply = self.request("/v1/chat/completions", body, 300)
                return decode_json(reply["choices"][0]["message"]["content"])
            except (OSError, KeyError, IndexError) as exc:
                self.close()
                raise InputError("本地推理失败，未使用其他模型。请缩短描述后重试") from exc
            finally:
                self.last = time.monotonic()


local = LocalModel()


def infer(provider, model, instructions, prompt, schema, image=None):
    require(provider in tuple(DEFAULTS), "没有这个模型提供方")
    require(isinstance(prompt, str) and 0 < len(prompt.strip()) <= 900, "指令应为 1 到 900 字")
    model = DEFAULTS[provider] if not model or provider == "local" else model
    require(isinstance(model, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,69}", model), "请填写模型 ID")
    start = time.monotonic()
    if provider == "local":
        require(not image, "本地文本模型不接收图片")
        if "steps" in schema.get("properties",{}):
            instructions += """
中文规范：只输出指令需要的动作，没有提及的动作不要添加。除非明确提出先后顺序，否则仅一个 step。
呼吸待机 idle，抬手打招呼 wave，跳起来 jump，慢走 walk，跑步 run，鞠躬 bow，点头赞同 nod，
摇头拒绝 shake，拳击斩击 attack，踢 kick，欢呼 cheer，舞蹈 dance，蹲 squat，受创 hurt，
打盹 sleep，旋转转圈 spin，指向 point，悬浮 float。注意次数 times 和时长 seconds 分开。
动作都能表达且未指定数值关键帧时，accents 输出空数组。"""
        result = local.generate(instructions, prompt, schema)
    else:
        brief = instructions + "\nUse only the following data. No filesystem or tool access.\nINPUT JSON:\n" + json.dumps(prompt, ensure_ascii=False)
        result = run_cli(provider, model, brief, schema, image)
    return result, {"provider": provider, "model": model, "elapsed": round(time.monotonic()-start, 2)}
