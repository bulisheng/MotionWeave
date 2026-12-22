# 安全与隐私 · Security and privacy

## 报告安全问题

请使用 GitHub 的 [Report a vulnerability](https://github.com/bulisheng/MotionWeave/security/advisories/new) 私下报告安全问题。需要先登录。请说明使用的版本、操作系统、最小复现步骤和影响范围，用虚构值和自制样例演示。如果看不到私下报告入口，请仅在 Issues 留下请求建立私下联系的说明，不要公开问题细节。

**任何渠道都不需要你的密码、API 密钥、登录二维码、Cookie、访问令牌或恢复码。** 如果误发了密钥，请先到对应服务撤销或轮换，再处理公开内容。

- 请只从[本仓库的发布页](https://github.com/bulisheng/MotionWeave/releases)下载程序。Windows 包未做商业代码签名。核对同一发布页提供的 SHA-256，并保留系统的安全检查。
- 本地编辑器使用回环地址。请在可信设备上运行，避免把端口映射到外部。MCP 客户端可以读取你选择的工作区、追加版本和导出文件。只连接你信任的客户端，不要把敏感文件放进 inbox。
- 云端模型请求可能包含本次要求、文案、必要的骨骼数据、选中分件的笔画和退修意见。视觉拆分还会发送明确选择的图片。请先核对授权与内容。CLI 与 MCP 默认禁止云端调用，客户端自身使用的模型服务另有规则。
- 仅从可信渠道安装 Codex CLI、Gemini CLI 和 llama.cpp。选择本地模型时，`MW_MODEL_HOME` 下的服务器会在本机执行。不要把这个目录设置为来历不明的工程目录。
- 分享前检查画面、文件名、项目名、作者信息和素材权限。可编辑工程和内部审稿包可能包含创作指令、参考色、修改意见和图层信息。交付净包会移除工作记录，无法替你识别图像中写着的隐私内容。
- 离线看稿页会把画面嵌进 HTML。意见文件包含填写者写的原文，请征得同意再转发。只有主动点击「帮助」中的反馈链接才会打开 GitHub，不会自动附加工作区文件。

## Reporting privately

Use [GitHub private vulnerability reporting](https://github.com/bulisheng/MotionWeave/security/advisories/new) for security issues. Include a version, operating system, impact and a minimal example using dummy data. If the private form is unavailable, request a private contact channel without disclosing details publicly. Never include secrets, even in a private report. Revoke any exposed credential at its provider.

Use a trusted installation directory and model tools. Keep the local server on loopback. Only allow trusted MCP clients to use the workspace. Review the text, art and references going into a model request. Project files, review packets and exported HTML can contain non-public information.

Current fixes target the latest public version. No response-time guarantee is implied.
