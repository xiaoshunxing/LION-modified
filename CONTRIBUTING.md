# Contributing

欢迎提交 issue 和 pull request。提交代码即表示同意以我们的 **GPL-2.0-or-later** 许可发布你的贡献。

开始修改前请先读 [AGENTS.md](AGENTS.md)：固定维护流程、硬性约束、打包/测试顺序与发布边界都在那里。

## 开发环境

- Windows + PowerShell 7（`pwsh`）；
- Python 3.12 或更高；
- NVDA 2026.3（做安装/面板冒烟测试时需要；插件最低支持 2026.1；内置 RapidOCR 模式需要 2026.3+）；
- 外部 PaddleOCR 模式：推荐在本机部署 PaddleOCR HTTP 服务；在线测试示例地址 `http://127.0.0.1:23353`，请按实际部署修改；
- 内置 RapidOCR 模式（可选）：另装 **[rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)**（开源项目，当前 0.5.0，服务 API v1）。它不纳入本仓库，也不随包分发；
  只通过其公开服务 API 调用，不改对方配置、不改对方代码。

## 测试

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
python -m unittest discover -s tests -p 'test_*.py'
```

- 完全离线：`$env:LION_SKIP_SERVICE_PROBE = '1'`、`$env:LION_TEST_LIVE = '0'`；
- 在线测试令牌：`LION_TEST_TOKEN` 或 `LION_TEST_TOKEN_FILE`；
- 令牌、个人路径、`tests/artifacts/` 和 `dist/` 不要提交；
- **包级用例需要先打包**（`dist/` 里有产物时才运行）：先执行下面的“打包”，再跑一次全量测试，
  版本号、条目清单、体积预算和“产物与 `src/` 一致”的断言才会生效。

## 打包

```powershell
pwsh -File scripts\build_addon.ps1 -Variant full -Python python
pwsh -File scripts\build_addon.ps1 -Variant lite -Python python
```

也可以用 `$env:LION_PYTHON` 指定解释器。产物写入 `dist/`，不进入 git。
如果系统执行策略阻止运行未签名脚本，改用 `pwsh -ExecutionPolicy Bypass -File scripts\build_addon.ps1 ...`。
打包会重新生成 `src/doc/*/readme.html` 并创建 `build/lite/`（lite 的 staging 目录），属于正常行为。

## 代码风格

- Python 使用 **tab** 缩进，与现有文件一致；
- 注释与界面文案以中文为主，英文文档同步更新；
- 不引入新的运行时依赖；插件只依赖 Python 标准库和 NVDA 自带库；
- 修改 `src/` 时，同步检查 `variants/lite/src/`：lite 的 `ocrClient.py`、`builtinParams.py`、`advancedDialog.py`
  在打包时从完整版复制，源码树里**不存副本**，共享实现只改完整版；
- 修改界面字符串时，同步更新 `.po`，并重新编译 `.mo`；
- 界面改动遵守无障碍规则：设置面板与高级参数页用 `wx.StaticBoxSizer` 命名分组，每个输入控件前置
  `wx.StaticText` 标签（`addLabeledControl` / `associateElements`），对话框用标准 OK/Cancel 按钮并设置
  Esc/Enter 与初始焦点；禁止 `wx.SpinCtrlDouble`、`wx.DirPickerCtrl` 和用 `SetName()` 当标签。
  `tests/test_accessibility.py` 会做静态检查。

## 翻译

1. 编辑 `src/locale/zh_CN/LC_MESSAGES/nvda.po`（lite 对应 `variants/lite/src/locale/...`）；
2. 用 `Tools/i18n/msgfmt.py` 重新生成 `nvda.mo`；
3. 运行测试，确认 `test_manifest_and_config` / `test_lite_variant` 的翻译覆盖用例通过。

## 版本号

- 主版本沿用上游 **3.3**；
- 修改版用 **3.3.N** 递增，当前 **3.3.9**；
- 版本变更要同步 `manifest.ini`、locale manifest、readme、docs 与 `test_package.EXPECTED_VERSION`。

发布步骤见 [docs/发布流程.md](docs/发布流程.md)。

## Pull request

- 先开 issue 说明问题/需求，再提交 PR；
- PR 描述写清改了什么、怎么验证、是否影响打包或翻译；
- 确保本地测试通过；
- 不要提交令牌、个人绝对路径、`dist/`、`tests/artifacts/`、`build/` 或 `__pycache__/`；
- 不要改变插件 ID、配置节、上游作者署名与 GPL 许可。

## 安全问题

请不要在公开 issue 里贴令牌或敏感日志，按 [SECURITY.md](SECURITY.md) 私下报告。

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
