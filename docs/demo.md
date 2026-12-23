# 示例说明：离线 Demo 里有什么、怎么重建

`examples/demo/` 是仓库里可以直接在浏览器打开的成品示例。它和真实头盔切分 demo 是两套东西：

- **这里的示例**用三款程序化场景和 9 个可动图层，展示取景、分片、中缝、补全、透明图层、工作台、3D 预览和打包的完整流程。分片是中性 2D 网格，方便在浏览器里看交互。
- **真实头盔形状的切分**放在 [`helmet_atlas/`](../helmet_atlas/README.md)，用原始头盔模型和真实展开数据，见 `examples/helmet_cut_demo.py`。

## 直接看

**在线地址（GitHub Pages）：** https://blyatgu.github.io/helmet-art-pipeline/ （首页先显示 02–05 原成品封面，往下是真实头盔中性切分图和本文介绍的离线合成示例；另有 `viewer.html` / `workbench.html`）

不想联网就下载或克隆仓库，双击本地 `examples/demo/` 里的 HTML。它们是自包含页面，不需要 Python 或网络；在 GitHub 源码页里点 `.html` 只会看到源码，不会运行。

**离线演示包**：[Release v1.1.0](https://github.com/blyatgu/helmet-art-pipeline/releases/tag/v1.1.0) 附件 `helmet-art-demo_1.1.0.zip`（12,107,025 B，sha256 `7c200e84…d9f8`）；解压后双击 `index.html`。它包含本页的合成 demo、`real/` 里 3 张真实头盔中性切分图和 4 张 02–05 封面（离线图片不会丢）；`helmet-art-demo_1.0.0.zip` 是同次演练的 v1 基线名，公开发布的是 1.1.0 包。

| 文件 | 内容 |
|---|---|
| [`examples/demo/index.html`](../examples/demo/index.html) | 三款示例的导航页，展示母图、接缝、补全、透明图层、分片、工作台、预览和发布结果 |
| [`examples/demo/viewer.html`](../examples/demo/viewer.html) | 3D 预览页：中性椭球壳面，可打开工作台并带回款号；WebGL 不可用时退回 2D |
| [`examples/demo/workbench.html`](../examples/demo/workbench.html) | 可动要素工作台：3 款、9 层，支持显示/隐藏、拖动、缩放、旋转、导出 PNG 和布局 JSON |

工作台和预览页都是自包含 HTML，不需要 Python 或网络。截图在 [`docs/assets/`](assets/)。

![工作台](assets/demo-workbench.png)

## 三款场景和底图

- 场景：`Sunrise Ridge`（Morning Sun、Hot-air Balloon、Retro Camper Van）、`Moon Harbor`（Full Moon、Cliff Lighthouse、Red Sailboat）、`Aurora Lake`（Aurora Curtains、Warm Log Cabin、Red Canoe）。
- 原图和 9 个透明图层由 [`examples/demo_art.py`](../examples/demo_art.py) 用 Pillow/NumPy 原创绘制，不含原项目美术或第三方素材；原五款中的 02–05 原成品另按授权公开在 [`original_results/`](../original_results/README.md) 与 Release 附件，01 未公开。
- 已提交的底图由真实本地 Stable Diffusion 1.5 Inpainting 对原图做局部重绘：`SD15InpaintProvider` 读取模型目录，以 1024×816、32 步、DPM Solver、CFG 7.5 和固定种子生成，只把编辑区内羽化回贴，区外保持原图。provider/backend/method 记录为 `sd15-inpaint`，改动像素数在 `examples/demo/pipeline_report.json` 里可查。
- 权重不随仓库分发；`examples/demo_prompts.json` 是这次为示例新写的公开中性 prompt，不是原项目的私有 prompt。

## 推荐先跑：无权重 CPU 回退

`requirements.txt` 只有 numpy / Pillow / opencv / reportlab，**不含 torch 和 diffusers**。想直接重建示例，先用不需要 GPU 的 `--inpaint harmonic`：

```powershell
python -m pip install -r requirements.txt
python examples/build_demo.py --inpaint harmonic
```

它走确定性的 CPU 调和扩散回退，仍然做同一套透明层约束、羽化和区外强制，但会明确标注“CPU 调和扩散回退（非 SD）”，不会冒充 SD 输出。约 1 分钟；默认写到 `examples/out/demo_harmonic/`，不会覆盖已提交的 `examples/demo/`。

## 可选：用真实本地 SD 1.5 重建

真实 SD 路线只在这时需要：**NVIDIA CUDA GPU**（`build_demo.py` 默认 `--sd-device cuda`，fp16）＋ `torch`、`diffusers` 等运行时＋本地有权权重。这些依赖不在 `requirements.txt` 里，需要单独安装：

```powershell
python -m pip install -r requirements-sd.txt     # 含 requirements.txt + torch 2.1.0+cu118 / diffusers 0.30.3 / transformers / accelerate 等
$env:HELMET_SD_MODEL = '<你的本地 diffusers SD1.5-Inpainting 目录>'
python examples/build_demo.py --inpaint sd --sd-model "$env:HELMET_SD_MODEL" --out examples/out/demo_sd   # 默认 cuda；没有 GPU 可加 --sd-device cpu（很慢）
# 想更新仓库自带的 examples/demo（会同步覆盖 docs/assets 预览）才省略 --out；只试跑请保留 --out
```

`requirements-sd.txt` 记录的是本机实测组合（Python 3.10、torch 2.1.0+cu118、diffusers 0.30.3、transformers 4.45.0、accelerate 1.13.0、safetensors 0.7.0、huggingface_hub 0.25.2、numpy 1.26.4）；较新的兼容版本也可能工作。本机约 65–70 秒。当前产物：工作台 3,329,519 字节，viewer 490,350 字节。

默认输出到 **`examples/out/demo_harmonic/`**，不会覆盖已提交的 `examples/demo/`，不会改 `docs/assets/` 里的配图，也不会影响后续测试。真实 SD 且不传 `--out` 时才默认写回 `examples/demo/`；如果显式要把非 SD 结果写进 `examples/demo/`，命令会直接拒绝并提示换一个输出目录。`HELMET_DEMO_HOME` 可以把默认输出根改到别的位置（测试用）。`tests/test_workbench.py` 里有两项回归测试验证这些行为。

## 可动图层和工作台

- 9 个透明图层来自三款场景各 3 个可动元素。每个图层有 RGBA 数据和蒙版，满足三条硬约束：底层与原图一致、非编辑区不变、透明区域裁剪/羽化正确。
- 工作台是离线 HTML：可以拖动、缩放、旋转图层，切换显示/隐藏，前后移动图层，导出 PNG 或布局 JSON。页面内嵌完整 MITNC-1.0 许可。
- `viewer.html` 用中性椭球壳面显示分片纹理，并通过 `postMessage` 与工作台双向联动。它只是预览示例，不是原项目的 3D 查看器，也不代表真实头盔几何；真实模型在 `helmet_atlas/`。

![3D 预览联动](assets/demo-viewer.png)

## 重建和测试

```powershell
# 试跑真实 SD 重建（需要本地权重；写到独立目录，不覆盖已提交的 examples/demo）
python examples/build_demo.py --inpaint sd --sd-model "$env:HELMET_SD_MODEL" --out examples/out/demo_sd
# 维护者要更新仓库自带的 examples/demo 时，才省略 --out 或显式写 --out examples/demo（会同步 docs/assets 预览）

# 无权重回退，写到独立目录
python examples/build_demo.py --inpaint harmonic

# 全量测试：117 项（116 通过，1 项默认跳过），约 6–6.5 分钟
python -m pip install -r requirements-dev.txt
$env:CHROME_PATH = '<Chrome/Chromium 可执行文件>'
python -m unittest discover -s tests -v

# 单独跑真实 SD 测试（约 2 分钟，需本地权重）
$env:HELMET_TEST_REAL_SD = '1'
python -m unittest tests.test_production_movable.RealSDProductionTest -v
```

测试覆盖：接缝、补全和 SD15 provider、分片/刀线/PDF、打包/篡改/路径穿越/升级回滚、工作台构建和浏览器交互、3D 预览、原 atlas/movable/extras/release 链在中性测试数据上的运行、真实头盔资产和切分。全量结果是 **117 项：116 通过，1 项默认跳过**（需要真实 SD 权重的 opt-in 测试）。最近一次官方归档复测的精确耗时和完整输出见 Release v1.1.0 正文与附件 `test-run.txt`；本地跑约 6–6.5 分钟。`RealSDProductionTest` 单跑约 103–135 秒（视机器负载）。完整结果和边界见 [case-study.md](case-study.md)。

## 哪些是真实运行的，哪些是测试数据

- **真实 SD**：已提交示例底图由本地 SD 1.5 Inpainting 权重生成；原 03 的 `--real-sd`/opt-in 测试也会真实加载本地权重。权重由使用者提供，仓库不附带。
- **真实头盔资产**：`helmet_atlas/` 是原模型、原展开数据和原模板；`examples/helmet_cut_demo.py` 用它们和原 `出图_非对称.py` 切分新画的中性图。
- **中性测试数据**：`examples/production_atlas.py`、`production_movable.py`、`production_extras.py`、`production_release.py` 用的是新生成的测试素材：解析椭球面、圆角矩形片、2D 占位查看器、程序化占位截图，以及模拟的 r2 05 回归。它们验证原脚本逻辑能跑通，不是原作品或原历史验收记录。release 的 20 MB 下限通过追加来源注释达到（数据未改）。
- **没有自动化的部分**：原 `studio.py` 的 Tk 交互面板只做导入/构造 smoke；Blender 工程通过几何分析、内嵌脚本和实际切分验证，没有做 Blender GUI 自动化。
- **许可**：首方内容按 [MITNC-1.0](../LICENSE)；**02–05 原成品、原美术与真实头盔几何/模板已按作者授权公开在 [original_results/](../original_results/README.md) 与 `helmet_atlas/`**；01 款原美术、原 prompt/配方、旧查看器、私有 QA、权重与上游构建脚本不包含在内；第三方素材各自有许可。详见 [privacy-and-licensing.md](privacy-and-licensing.md)。
