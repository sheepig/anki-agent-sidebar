# Anki Agent Sidder (ACP)

Anki Desktop 多 Agent 伴学侧边栏插件，基于 **Agent Client Protocol (ACP)** 统一接入主流本地 AI Agent，在复习卡片时提供卡片上下文同步、可定义做题模式与安全笔记补充能力。

## 文档索引

- [项目工程规范 (AGENTS.md)](AGENTS.md)
- [技术栈与 ACP 生态调研](docs/tech-stack-research.md)
- [Anki 插件开发规范与调试指南](docs/anki-addon-guide.md)
- [总体技术方案与架构设计图](docs/technical-design.md)

## 核心能力规划

1. **多 Agent 统一接入（ACP + Official Registry）**：内置热门 ACP Agent 预设（Claude Code、Codex、Gemini CLI、OpenCode、GitHub Copilot、Cursor Agent、Qwen Code、Kimi CLI、Kiro CLI、Goose、Mistral Vibe、Cline、Factory Droid、Pi 等），同时支持拉取官方 `registry.json` 与自定义启动命令。
2. **复习上下文实时同步**：自动监听翻卡与切卡事件，按当前模板配置的卡片面（正面 / 背面 / 正反面）或 `{{field}}` 模板、基础统计信息与复习历史向 Agent 提供上下文。
3. **可定义学习/做题模式**：内置伴学答疑、变式选择题、场景改写填空、费曼输出、笔记补充五种模式，并支持在 `user_files/modes/` 中自定义模式。
4. **安全笔记写回**：通过本地 Anki MCP 工具提交笔记修改提案，经侧边栏 Diff 预览与用户确认后通过 `CollectionOp` 写入，完整支持 Anki 原生 Undo。

## 本地开发、测试与调试

```bash
# 构建前端侧边栏（TypeScript + Preact + Tailwind CSS v4 -> src/anki_agent_sidder/web/）
pnpm --dir frontend install
pnpm --dir frontend typecheck && pnpm --dir frontend build

# 准备 Python 3.13 测试与 E2E 环境
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev,e2e]"

# 运行单元测试 + 真实 Anki Collection 后端集成测试
.venv/bin/pytest -v -m "not e2e"

# 运行真实 Anki Desktop GUI + QtWebEngine CDP 端到端测试（完全隔离，不影响本机正在使用的 Anki）
.venv/bin/pytest -v -s tests/e2e/test_anki_e2e.py

# 校验 manifest/config 并构建 .ankiaddon
python3.13 scripts/package_addon.py

# 将插件软链接到本机 Anki addons21 目录（先 --dry-run 检查路径）
python3.13 scripts/link_addon.py --dry-run
python3.13 scripts/link_addon.py

# 一键启动独立预览窗口（不影响正在使用的个人 Anki，预置示例卡组并自动打开侧边栏）
./scripts/preview_anki.sh          # 默认使用真实 ACP Agent（下拉可切换）
./scripts/preview_anki.sh --mock   # 默认使用本地 Mock Agent，开箱体验流式对话

# macOS 启动系统 Anki.app 并开启 QtWebEngine 远程调试 (http://localhost:8080)
./scripts/debug_anki.sh
```
