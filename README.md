# LION 修改版（LION modified）

[![tests](https://github.com/xiaoshunxing/LION-modified/actions/workflows/tests.yml/badge.svg)](https://github.com/xiaoshunxing/LION-modified/actions/workflows/tests.yml)
[![license: GPL-2.0-or-later](https://img.shields.io/badge/license-GPL--2.0--or--later-blue.svg)](COPYING.txt)

我们基于 [LION](https://github.com/anmi2004/LION) 修改了识别后端：默认使用
**外部 PaddleOCR HTTP 服务**，也可选用 NVDA 进程内的 **内置 RapidOCR**（[rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)，完全离线）；
并加入多区域识别、分区去重、排队朗读、自定义模型/端点。
本插件与 NV Access 及原版作者没有隶属关系；许可为 **GPL-2.0-or-later**。

本仓库首个 GitHub 发布为 **3.3.7**；公开版本迭代为 **3.3.1–3.3.9**，当前版本 **3.3.9**。
完整变更见 [CHANGELOG.md](CHANGELOG.md)，Release 页面附有历史版本摘要。

## 两个版本

| | 完整版 `LION-modified` | lite `LION-modified-lite` |
|---|---|---|
| 识别方式 | 外部 PaddleOCR / 内置 RapidOCR | 相同 |
| 识别区域 | 多区域，可勾选、排序 | 单区域，接近原版 |
| 去重 | 经典 / 稳定后朗读 / 跟读增量 / 关闭 | 经典相似度 |
| 排队朗读 | 有 | 无 |
| 设置项 | 多 | 少，接近原版 |
| 客户端能力 | 相同：模型/端点、模型列表、PaddleOCR-VL 文本提取、内置 RapidOCR 高级参数 | 相同 |

两个插件可以同时安装（ID、包名、配置节都不同）；默认热键相同，给其中一个换键即可。

## 功能

- 定时识别屏幕指定区域，只朗读变化明显的文本；适用于字幕、游戏对话和无法直接读取的界面文字。
- **识别方式二选一**：**外部 PaddleOCR**（HTTP 服务，默认，行为与 3.3.8 相同）/ **内置 RapidOCR**
  （调用 NVDA 进程内的 **[rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)** 插件，服务 API v1，完全离线）。
- 内置 RapidOCR 只读显示当前检测/识别模型与就绪状态；**模型与语言请在 设置 → RapidOCR 中修改**
  （LION 不写对方配置，也不做按次模型选择）。
- 基础项外露：最低识别分数、检测最长边、请求超时；其余 **19 项** rapidocr-nvda 公开调用参数在
  **「高级选项…」** 对话框中（4 个页签；数值 `-1` 或「跟随官方」= 不写入参数）。
- 完整版另有多区域、分区去重和排队朗读，差异见上表。
- 完整版可选「合并区域截图」：一次抓取所有区域再本地裁剪，减少抓屏次数（默认关闭，区域靠近时更划算）。
- 完整版每个区域可单独设置经典相似度阈值（默认跟随全局默认值）。
- 配置节在 NVDA 2026.3 起固定为基础配置，不随配置档案（Profile）与触发器变化。
- 外部服务：服务地址 + 模型/端点，支持常见端点或自定义 URL。
- “测试 / 获取模型”：探活 → 模型列表 → 令牌校验 → 快端点识别测试。

## 相关项目

- [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)：**开源的独立 NVDA 插件**，在 NVDA 进程内提供
  RapidOCR 离线识别服务（服务 API v1）。本插件的「内置 RapidOCR」模式只调用它的公开接口；它不随本插件分发，
  模型与语言在其自己的设置中管理。

## 环境要求

- **LION 本身**：NVDA 2026.1 或更高（2026.3 已测试；配置档案全局化需要 2026.3+）。
- **外部 PaddleOCR 模式**（默认）：NVDA 2026.1+，并自行部署 PaddleOCR HTTP 服务。推荐在本机部署：
  延迟低，令牌不必出本机。下文以 `http://127.0.0.1:23353` 为例；请按实际部署替换地址、端点和令牌。
  - `/ocr`：常见快速端点示例，适合屏幕字幕；
  - `/layout-parsing`：文档解析端点示例，较慢，需要加大请求超时；
  - `/ocr-acc`、自定义端点或完整 URL 也可以。
- **内置 RapidOCR 模式**：NVDA **2026.3+**，并安装启用 **[rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)**
  （开源项目，当前 0.5.0，服务 API v1，其最低要求也是 NVDA 2026.3）。该模式完全离线，模型与语言在 设置 → RapidOCR 中管理；
  出错时提示 906（不可用）/ 907（模型不可用），**不会自动回退**到外部服务。
- 本插件不自带识别引擎、模型或 Pillow；截图与编码使用 NVDA 自带的库。
  [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda) 是**开源的独立插件，不纳入本仓库、不随包分发**。

## 安装

1. 打开 [Releases](https://github.com/xiaoshunxing/LION-modified/releases)，下载最新的 `.nvda-addon`。
2. 在 NVDA 中打开该文件安装，重启 NVDA。
3. 打开 NVDA 菜单 → 选项 → 设置 → **LION 修改版**，在「识别方式」中选择：
   - **外部 PaddleOCR**：填写服务地址、端点与令牌，点“测试 / 获取模型”确认连接；
   - **内置 RapidOCR**：确认已安装并启用 [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)，面板只读显示模型与就绪状态；需要微调时点「高级选项…」。

详细说明见 [中文手册](src/doc/zh_CN/readme.md) / [English guide](src/doc/en/readme.md)。

## 构建与测试

```powershell
# 1. 打包（包级测试需要 dist/ 里的产物才会运行）
#    执行策略默认拒绝未签名脚本时，加 -ExecutionPolicy Bypass
pwsh -File scripts\build_addon.ps1 -Variant full -Python python
pwsh -File scripts\build_addon.ps1 -Variant lite -Python python

# 2. 离线全量测试（含包级用例）
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
python -m unittest discover -s tests -p 'test_*.py'
```

- 指定 Python 解释器：`-Python <路径>`，或设置 `$env:LION_PYTHON`；
- 离线测试：`$env:LION_SKIP_SERVICE_PROBE = '1'`、`$env:LION_TEST_LIVE = '0'`。
- 在线测试令牌：`LION_TEST_TOKEN` 或 `LION_TEST_TOKEN_FILE`；不要把令牌写进仓库。
- 界面无障碍静态检查在 `tests/test_accessibility.py` 中，随全量测试运行。

## 目录

```text
src/                 完整版插件源（manifest、globalPlugins/lion、doc、locale）
variants/lite/src/   清亮版插件源（globalPlugins/lionlite；ocrClient/builtinParams/advancedDialog 打包时从完整版复制）
scripts/             构建与文档生成脚本
tests/               离线测试、NVDA 桩、vendored configobj
docs/                开发文档、维护工作流与发布说明
AGENTS.md            维护工作流与自动化代理规则（维护者/代理先读）
```

开发文档：[中文](docs/开发文档-中文.md) / [English](docs/DevGuide-EN.md)。
维护与自动化代理：[AGENTS.md](AGENTS.md)（固定工作流与硬性约束）。

## 许可与致谢

- 基于 [LION](https://github.com/anmi2004/LION)（作者：Stefan Moisei、Cary-rowen、anmi2004、hwf1324）。
- 许可：**GPL-2.0-or-later**，完整协议见 [COPYING.txt](COPYING.txt)；修改说明与许可信息见 [NOTICE.md](NOTICE.md)。
- 修改版作者：**xiaoshunxing**（GitHub：[@xiaoshunxing](https://github.com/xiaoshunxing)）。
- 测试用的 vendored configobj 为 BSD-3-Clause，仅用于测试，不进入插件包。
- 插件不包含 OCR 引擎、模型或其他二进制依赖；内置模式依赖用户自行安装的 [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)，外部模式依赖自行部署的 PaddleOCR 服务。
- 文档与修改版代码由 DeepSeek Harness（dsh）参与创作；上游原文与许可证原文除外，详见 [AI-DISCLOSURE.md](AI-DISCLOSURE.md)。

## 免责声明

本插件基于 LION 修改，与 NV Access 及原版作者没有隶属关系；按 GPL 协议“不提供担保”分发。

## English summary

LION modified is our fork of [LION](https://github.com/anmi2004/LION) for NVDA. It keeps the screen-reader
workflow but talks to an external PaddleOCR HTTP service by default, and can alternatively call the optional
built-in **RapidOCR** backend provided by the separate [rapidocr-nvda](https://github.com/xiaoshunxing/rapidocr-nvda)
add-on (service API v1, fully offline,
NVDA 2026.3+). It adds multiple OCR areas, per-area de-duplication strategies, queued speech, optional merged
region capture, per-area classic similarity thresholds, a globally fixed settings section on NVDA 2026.3+,
configurable models/endpoints, and 19 advanced RapidOCR parameters in a four-tab accessible dialog.
Two add-ons are provided: the full `LION-modified` and the simpler `LION-modified-lite`. Licensed under
**GPL-2.0-or-later**; see [COPYING.txt](COPYING.txt) and [NOTICE.md](NOTICE.md). We are not affiliated with
NV Access or the original authors.

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
