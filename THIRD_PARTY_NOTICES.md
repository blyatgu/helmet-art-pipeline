# 第三方组件与外部资源声明

本仓库**不打包**任何第三方源代码、二进制、模型权重、字体、图片或文档；只包含首方代码、文档、原创程序化示例，以及**项目作者原创并按授权公开的真实头盔模型/展开/切分数据（`helmet_atlas/`；`.blend` 由 Blender 5.2.2 保存，不含第三方资产或打包原画）**。**全部首方文件（含 Blender 插件）统一按 [MITNC-1.0](LICENSE) 提供，没有任何首方 GPL 例外。** 下列第三方依赖与外部模型各自保留原许可，不随仓库分发。本文不是法律意见；许可原文与版本以各项目官方发布为准。

## 1. 运行示例/测试所需依赖

通过 `pip install -r requirements.txt` 自行安装，不随仓库分发：

| 组件 | 用途 | 许可（上游标注） | 链接 |
|---|---|---|---|
| NumPy | 数组/图像数值计算 | BSD-3-Clause | <https://numpy.org/> |
| Pillow | 图像读写、绘制、合成 | HPND（Historical Permission Notice and Disclaimer） | <https://python-pillow.org/> |
| OpenCV（`opencv-python-headless`） | 距离变换、膨胀、连通域、经典补全/校正等 | OpenCV: Apache-2.0；Python 打包层: MIT | <https://opencv.org/license/> · <https://github.com/opencv/opencv-python> |
| ReportLab | 公开 `atlas.py` 校样 PDF、`movable.py` 总览、原始 `export.py` 参考脚本 | BSD-3-Clause | <https://www.reportlab.com/> |
| Python 标准库 | 测试、CLI、JSON、哈希、zip | PSF License | <https://docs.python.org/3/license.html> |

可选（`requirements-dev.txt` / 浏览器烟测）：

| 组件 | 用途 | 许可 | 链接 |
|---|---|---|---|
| Playwright（Python） | 浏览器自动化烟测 | Apache-2.0 | <https://github.com/microsoft/playwright-python> |
| Chromium（`playwright install chromium`） | 无头浏览器 | BSD 风格等（见发行物） | <https://www.chromium.org/> |
| Google Chrome（可选 `CHROME_PATH`） | 无头浏览器 | 专有许可；不随仓库分发 | <https://www.google.com/chrome/> |

## 2. 真实 Stable Diffusion 1.5 局部重绘（可选运行时，权重不随仓库分发）

公开 `src/helmet_art/inpaint.py::SD15InpaintProvider` 与原始参考脚本 `workflow/reference/movable/03_SD局部重绘.py` 都实现了原项目的最终采用路线：**本地 Stable Diffusion 1.5 Inpainting**。仓库不包含权重；使用者需自备有权使用的本地 diffusers 格式模型目录并安装兼容的 `torch` + `diffusers`（另需其常规依赖如 `transformers`/`safetensors`/`accelerate`，按上游安装）：

| 资源 | 作用 | 许可/条款（据上游；需自行复核） | 链接 |
|---|---|---|---|
| **Stable Diffusion 1.5 Inpainting**（`runwayml/stable-diffusion-inpainting` / `stable-diffusion-v1-5/stable-diffusion-inpainting` 权重） | 可动图层的局部背景重绘（原项目最终采用；`SD15InpaintProvider` 与参考 `03_SD局部重绘.py`） | CreativeML OpenRAIL-M（允许商用/再分发但附使用限制；再分发权重需附许可与限制，不随本仓库分发） | <https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-inpainting> · <https://huggingface.co/spaces/CompVis/stable-diffusion-license> |
| PyTorch | SD/LaMa 推理运行时（本机以兼容的 NumPy 1.x 环境运行；不随仓库分发） | BSD-3-Clause | <https://pytorch.org/> |
| Hugging Face Diffusers | SD 1.5 Inpainting pipeline / DPM Solver / DDIM scheduler | Apache-2.0 | <https://github.com/huggingface/diffusers> |

- **公开示例的实际生成方式**：`examples/build_demo.py --inpaint sd --sd-model <本地模型目录>` 真实调用 `SD15InpaintProvider`（1024×816、32 steps、DPM Solver、CFG 7.5、固定种子、仅编辑区内羽化回贴、区外强制原图），在 3 张原创程序化原图上生成当前提交的底图；prompt / negative prompt 来自公开的 [`examples/demo_prompts.json`](examples/demo_prompts.json)——它们是**为中性合成场景新写的通用描述**，不是原私人项目的 prompt。
- **必须如实说明**：模型权重受 OpenRAIL-M 及其使用限制约束；模型输出（含本仓库提交的 SD 生成底图）不构成对任何真实人物/商标/第三方作品的授权，也不保证与任何原始输入相同。商业使用/再分发前请自行核对模型条款与输入授权。
- **无权重环境**：`--inpaint harmonic`（E2E/CI 测试使用）或 `--inpaint auto` 在未提供模型时使用第一方经典多尺度调和扩散 CPU 替代，仅用于验证同一羽化/区外=0/资产约束管线；它不是 SD 输出，`pipeline_report.json` 会如实标注 `provider`。检查已提交示例请以 `examples/demo` 为准（`provider=sd15-inpaint`）。

## 3. 参考脚本/其他实验路线可能用到的依赖与外部工具

参考脚本多数**不由公开测试/CI 执行**（已由 `examples/production_atlas.py`、`examples/production_movable.py` 在中性 fixture 上真实执行并测试的核心子链除外）；若要运行其余脚本请自行评估许可并安装：

| 组件/资源 | 涉及脚本或用途 | 许可（上游标注） | 链接 |
|---|---|---|---|
| Tkinter / Tcl/Tk | `studio.py`、`核对出图.py` 等桌面 GUI 参考 | Tcl/Tk License（BSD 风格） | <https://www.tcl.tk/software/tcltk/license.html> |
| **MOSS-Image-SFT**（OpenMOSS） | 早期文本生图背景/母图探索（未用于最终底图）；公开 `generation/` 参考需要自备权重与私有 prompt | 权重标注 Apache-2.0；pipeline 与第三方组件保留各自许可 | <https://openmoss.ai/MOSS-Image/> |
| **LaMa / big-lama** | 局部补全对照路线（后淘汰）；`02_局部补全.py` 参考需自备权重 | Apache-2.0（据 Hugging Face 模型卡，以原作者发布为准） | <https://huggingface.co/smartywu/big-lama> |
| **Segment Anything（SAM）** | 原项目生成/精修可动元素蒙版；公开示例蒙版由 `demo_art.py` 图层 alpha 自产，不在仓库内推理 | Apache-2.0（Meta） | <https://github.com/facebookresearch/segment-anything> |
| **Real-ESRGAN x4plus** | 原项目旧阶段超分；当前流程未使用 | BSD-3-Clause（以官方为准） | <https://github.com/xinntao/Real-ESRGAN> |
| **mcp-for-blender** | 原项目 Blender MCP 桥接；`blender_mcp_call.py` 只是外部客户端，不包含/不打包该程序 | GPL-3.0（据上游；未随仓库分发） | <https://github.com/ahujasid/mcp-for-blender> |
| **Blender**（软件与中文手册） | 原项目建模/投影参考；插件面向 Blender 4.2+ API，但 Blender 本体与手册不随仓库分发 | Blender 软件 GPL；手册 CC BY-SA 4.0（代码/商标例外） | <https://docs.blender.org/manual/en/latest/copyright.html> |
| **PyMuPDF（`fitz`）** | **不再被公开 `src/` 或任何参考脚本导入**：`出图_非对称.py`、`融合出图.py`、`打包_五款头盔版画.py`、`composition/融合核验.py` 等的 PDF 页数/MediaBox/图像数校验均改为纯标准库 + Pillow；`test_reference_boundaries.py` 断言参考脚本零 `import fitz`。如你自行在其他工具中安装使用，遵循其许可 | AGPL-3.0 或 Artifex 商业许可 | <https://pymupdf.readthedocs.io/> |

- **首方 Blender 插件** `workflow/reference/blender/helmet_pic_addon.py` 由本项目作者编写，**按仓库统一的 MITNC-1.0 提供**，不是第三方 GPL 代码；`blender_mcp_call.py` 仅调用外部 `mcp-for-blender`，不包含其代码。第三方程序（Blender、mcp-for-blender 等）的 GPL 义务只适用于它们自身，MITNC 不能为它们重新许可。参考脚本的中性 fixture 运行测试（`examples/production_{atlas,movable,extras,release}.py`）只使用 `requirements.txt` 的依赖，不需要 PyMuPDF、Playwright、Torch/GPU 或真实 SD 权重（真实 SD 全链为单独 opt-in；`studio.py` 的 Tkinter 为可选导入，无 Tk/无显示时测试自动 skip）。
- 上述模型权重（MOSS、SD 1.5 Inpainting、LaMa、SAM、Real-ESRGAN 等）、字体、Blender 手册与私有素材均**不在本仓库**。参考脚本中的模型路径/环境变量只是接口说明。

## 4. 字体与素材

- 本仓库**不包含字体文件**。公开示例的合成图用 Pillow 默认字体/矢量绘制；报告与校样 PDF 使用 ReportLab 内置字体（拉丁）或内置 CID 中文字体回退（`STSong-Light`），无需安装专有字体。
- `workflow/reference/` 中部分脚本保留 Windows 系统字体位置（微软雅黑/黑体/Arial）作为原环境可选默认；`export.py::fonts()` 在缺失时回退 ReportLab 内置 CID 字体，Linux CI 可运行。系统字体不随仓库分发；跨平台可替换为有 OFL 许可的字体（如 Noto Sans CJK / 思源黑体）。
- 原项目的源插画、即时通讯截图、商业头盔产品参考图/商标、扫描/UV/模板/成品与验收截图均未包含；公开示例图片由本仓库代码原创绘制，底图由公开可运行的 SD 1.5 管线（或显式选择的 CPU 回退）生成。

## 5. 未使用的第三方库声明

- 本仓库**没有**使用或打包 three.js、React、Vue、jQuery、D3 等前端库/CDN；`web/workbench` 与 `web/viewer_host`（手写 WebGL/Canvas 回退）均为原生 HTML/CSS/JS。
- 构建/测试不使用其他托管服务；`ci/github-actions.yml` 模板使用 GitHub 托管的 `actions/checkout` 与 `actions/setup-python`（各自遵循其许可）。

## 6. 许可证来源

- 本仓库 [`LICENSE`](LICENSE) 为 **MIT + NO CLAUDE License（MITNC-1.0）**，取自 [the-shop/mitnc](https://github.com/the-shop/mitnc)，仅将版权行替换为 `Copyright (c) 2026 blyatgu`。其文本包含对 Anthropic 等主体的排除条款；**不是 OSI 认可的开源许可**（详见 [docs/privacy-and-licensing.md](docs/privacy-and-licensing.md)）。
- **全部首方文件采用同一 MITNC-1.0**：`src/`、`examples/`、`web/`、`scripts/`、`ci/`、`workflow/reference/`（含 blender/）、文档与测试；仓库内没有 GPL 例外、没有第三方 GPL 文本副本。第三方代码/模型/工具仅以独立依赖或外部资源形式被引用，保留各自许可。
- 首方中性 WebGL 预览宿主（`web/viewer_host/`、`src/helmet_art/viewer.py`）为手写原生 WebGL，无第三方 JS 库。

## 7. 免责声明

以上许可信息基于各上游公开仓库/模型卡与审计记录整理，可能随上游版本变化；不构成法律意见或授权担保。使用者在安装依赖、运行参考脚本、使用模型或再分发产物前，应自行核对适用许可与素材授权。
