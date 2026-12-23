# 头盔贴纸切分与出图工具

把一张图做成能贴在真实头盔上的 40 片贴纸：**主壳 24 片、帽檐 16 片**。它按头盔曲面把画面展开、分片，用真实头盔轮廓生成蒙版和刀线，处理左右中缝，再输出透明片、打印试贴 PDF 和预览图。

仓库里既有**原始头盔模型和真实切分数据**，也有可以直接在浏览器打开的离线示例，以及一套可复用的 Python 实现。

中文 | [English](README.en.md) · 许可证 [MITNC-1.0](LICENSE)（可看、可改、可复用；禁止 Anthropic 使用；不是 OSI 认证的开源许可）

## 封面：原五款成品中的 02–05（作者授权公开）

<p align="center">
  <a href="original_results/README.md"><img src="original_results/preview/02_土星环下_装配_右侧.jpg" width="24%" alt="02 土星环下 成品"></a>
  <a href="original_results/README.md"><img src="original_results/preview/03_夜渡东京湾_装配_右侧.jpg" width="24%" alt="03 夜渡东京湾 成品"></a>
  <a href="original_results/README.md"><img src="original_results/preview/04_花岸守望_装配_右侧.jpg" width="24%" alt="04 花岸守望 成品"></a>
  <a href="original_results/README.md"><img src="original_results/preview/05_群峰引航_装配_右侧.jpg" width="24%" alt="05 群峰引航 成品"></a>
</p>

<p align="center"><sub>02 土星环下 · 03 夜渡东京湾 · 04 花岸守望 · 05 群峰引航 —— 原五款后四款成品（01 款未上传）</sub></p>

四个单款成品包（每个约 460–660 MB，含主壳 24 片 + 帽檐 16 片的原色/透明片、刀线、分层设计、试贴/出血 PDF、5 张装配预览）已作为 Release v1.1.0 附件上传；预览、文件清单和 SHA-256 见 [`original_results/README.md`](original_results/README.md) 或 [Release v1.1.0](https://github.com/blyatgu/helmet-art-pipeline/releases/tag/v1.1.0)。

## 先看效果：真实头盔切出来的 40 片

**在线首页：** https://blyatgu.github.io/helmet-art-pipeline/ —— 打开先看到 **02–05 原成品封面**，往下是真实头盔中性切分图（40 片轮廓、装配预览、展开热图）和算法说明，再往下才是离线合成示例。也可以下载/克隆仓库后双击本地 `examples/demo/index.html`（自包含、离线可用）。**在 GitHub 源码页直接点 `.html` 只会看到源码，不会运行；要交互请用在线地址或本地双击。**

- [`helmet_atlas/real_cut_demo/preview/40片真实轮廓总览.jpg`](helmet_atlas/real_cut_demo/preview/40片真实轮廓总览.jpg)：40 片真实轮廓一次看完
- [`H_主壳_实尺寸试贴纸样.pdf`](helmet_atlas/real_cut_demo/pdf/H_主壳_实尺寸试贴纸样.pdf) / [`V_帽檐_实尺寸试贴纸样.pdf`](helmet_atlas/real_cut_demo/pdf/V_帽檐_实尺寸试贴纸样.pdf)：1:1 实尺寸试贴稿
- [`装配_右侧.jpg`](helmet_atlas/real_cut_demo/preview/装配_右侧.jpg)：贴到真实头盔上的装配预览

![真实头盔形状的 40 片切分](helmet_atlas/real_cut_demo/preview/40片真实轮廓总览.jpg)

> 图里的图案是这次新画的中性测试图，用来检查形状、刀线和流程；不是原来的五款作品。

**真实头盔和离线合成示例是两套内容，别混：**

- **真实头盔**：`helmet_atlas/` + `examples/helmet_cut_demo.py`，用真实模型、真实展开数据、真实蒙版。上面这些图、1:1 PDF、[`切分算法说明`](helmet_atlas/docs/切分算法说明.md) 都是它。
- **离线合成示例（不是真实头盔）**：`examples/demo/` 里的 `viewer.html`（中性椭球 3D 预览，不是真实头盔几何）和 `workbench.html`（可动要素工作台，9 个透明图层）。用三款原创程序化场景展示换图、透明图层、工作台和打包；在线页面的下半部分和本地文件都从这里进入。

## 原始头盔模型与切分流程

原始头盔、展开数据和模板都放在 [`helmet_atlas/`](helmet_atlas/README.md)，是项目作者的首方原创内容，可按 MITNC-1.0 使用。

- **原始模型**：[`helmet_atlas/model/helmet_shell85_assembly_unfold.blend.7z`](helmet_atlas/model/helmet_shell85_assembly_unfold.blend.7z)（Blender 5.2.2 LTS，148 个对象、6 个场景、40 个贴片，内嵌 3 个导出脚本）。
  不想解压 7z，也可以直接到 [Release v1.1.0](https://github.com/blyatgu/helmet-art-pipeline/releases/tag/v1.1.0) 下载原始 `.blend` 附件。
- **切分数据**：[`helmet_atlas/atlas_specs.json`](helmet_atlas/atlas_specs.json) 保存每片贴纸的真实毫米轮廓、出血、安全线和版位。主壳板 740×505 mm，帽檐板 440×285 mm，600 dpi。
- **模板和刀线**：[`helmet_atlas/templates/`](helmet_atlas/templates/) 是 40 张蒙版 PNG 和 40 张辅助线 SVG。白色区域可以贴，橙色是 2 mm 出血，洋红是裁切线，绿色是 2 mm 安全内缩线。
- **3D 取景数据**：`连图数据/`（20 个文件）和 `预览数据/`（映射场 + 白色头盔模型预览图），用来把平面画面贴回曲面并生成装配预览。
- **流程文档**：[`helmet_atlas/docs/切割流程_从模型到头盔形状贴纸.md`](helmet_atlas/docs/切割流程_从模型到头盔形状贴纸.md)；**分片和展开用的什么算法**：[`helmet_atlas/docs/切分算法说明.md`](helmet_atlas/docs/切分算法说明.md)；原 Blender 工程里的脚本在 [`blender_scripts/`](helmet_atlas/blender_scripts/)。

切分步骤可以简单理解成：

1. 在 Blender 里把外壳拆成 40 个贴片面，展开成平面。
2. 把每片的展开轮廓、出血、安全线保存成 `atlas_specs.json` 和蒙版/辅助线。
3. 准备左右母图（均为 2000×1600 PNG）：**02–05 左右独立，每款需要 `hr{N}.png`、`hl{N}.png`、`vr{N}.png`、`vl{N}.png` 四张**；**01 是镜像款，通常只需 `hr1.png` 和 `vr1.png` 两张**，脚本会自动水平翻转出左侧（想自己指定左侧时再补 `hl1.png`/`vl1.png`）。
4. 运行原来的出图脚本 `workflow/reference/atlas/出图_非对称.py`：它按真实曲面为每片取景、在 20 mm 中缝内做过渡、套真实蒙版裁切，再输出透明片、刀线 SVG/DXF、试贴 PDF 和装配预览。

**先跑一次中性测试图（不用准备素材）**：

```powershell
python -m pip install -r requirements.txt
python examples/helmet_cut_demo.py --designs 1
```

大约 30 秒，结果在 `examples/out/helmet_cut_demo/`：24 片主壳 + 16 片帽檐的真实形状片、40 张单片刀线、整板 SVG/DXF、2 份 1:1 试贴 PDF、5 张装配预览和压缩包。`--designs 1 2 3 4 5` 会跑五款（约 2.5 分钟）。**这一次切的是脚本临时生成的中性测试图，不是你的图。**

**换成自己的图**：

1. 准备 2000×1600 的 PNG 母图，文件名按款号 N 命名：
   - `hr{N}.png`＝主壳右侧母图，`vr{N}.png`＝帽檐右侧母图。
   - `hl{N}.png`＝主壳左侧母图，`vl{N}.png`＝帽檐左侧母图。
   - **01 是镜像款**：只放 `hr1.png` 和 `vr1.png` 就行，脚本会自动水平翻转生成左侧；也可以自己放 `hl1.png`/`vl1.png` 覆盖。
   - **02–05 左右独立**：每款四张都要放齐。
2. 用 `--art-dir` 指向放母图的文件夹，用 `--designs` 选要做的款：

```powershell
# 只做 01 款（文件夹里放 hr1.png、vr1.png 即可；会自动生成左侧镜像）
python examples/helmet_cut_demo.py --art-dir 'my-art\design_01' --designs 1 --out examples/out/my_design_01

# 做五款（放 18 张即可：01 的 hr1/vr1 + 02–05 各四张；想自己指定 01 左侧可再补 hl1/vl1，共 20 张）
python examples/helmet_cut_demo.py --art-dir 'my-art' --designs 1 2 3 4 5 --out examples/out/my_art
```

输出格式和上面的测试图一样，在 `--out` 指定的目录；`helmet_cut_demo_report.json` 里的 `artwork_source` 会标明使用的是 `--art-dir` 提供的图。

**路线 A 的报错规则：** 走 `--art-dir` 时，缺母图、某张母图不是 2000×1600、或 02–05 漏了左侧母图，脚本会直接报错并指出缺哪个文件。母图准备好也可以直接调用原 `出图_非对称.py`：把 `helmet_atlas/atlas_specs.json`、`helmet_atlas/templates/`、`helmet_atlas/连图数据/`、`helmet_atlas/预览数据/` 和母图按流程文档第 6 节摆进工作区，设 `HELMET_ATLAS_DIR` 后运行；原脚本默认一次做五款，只做一款用 `--art-dir` 更省事。

**路线 B：按单片模板画（看各片 `px`，不是 2000×1600）**

打开仓库里的 `helmet_atlas/templates/<片号>_辅助线.svg`：这是 600 dpi、1:1 毫米的单片画布，像素尺寸看 `helmet_atlas/atlas_specs.json` 里该片的 `px`。例如 `H01R` 画布是 345.88032×73.07683 mm，对应 `px = [8170, 1726]`；`V08L` 是 `px = [618, 426]`。按这个像素尺寸画好后保存为工作区的 `贴图/<片号>.png`（例如 `my-panel-edit\贴图\H01R.png`），配齐 40 张基线贴图后用 `workflow/reference/atlas/export.py` 重出。`export.py` 校验的是每张贴图等于**该片自己的 px**，不是 2000×1600。基线怎么生成、怎么复制和运行见流程文档第 6 节。
打印前先按 100 mm 标尺确认比例；主壳覆盖约 86%，帽檐约 60%，安装孔、风道和结构筋要留空。展开伸缩和实际胶层会影响贴合，正式批量前建议先打纸样、用同材质试贴。

## 离线示例与 Python 实现

`examples/demo/` 是不需要 Python 的成品示例：三款程序化场景（Sunrise Ridge、Moon Harbor、Aurora Lake），每款 3 个可动图层，共 9 层。

**直接下载离线演示包**：[Release v1.1.0](https://github.com/blyatgu/helmet-art-pipeline/releases/tag/v1.1.0) 附件 `helmet-art-demo_1.1.0.zip`（**12,107,025 B**，sha256 `7c200e84bb6d6fa5ea226193bc4b2a99f11a251163d06d51b237735eb3add9f8`）。解压后双击 `index.html`；离线包包含合成 demo、真实头盔中性切分预览和 02–05 封面图（`real/` 7 张，clone 仓库也可直接用）。
底图由真实本地 Stable Diffusion 1.5 Inpainting 在原图上局部重绘得到，权重由使用者自备、不随仓库分发；没有权重时可以用 CPU 调和扩散回退，同样的约束管线，不会冒充 SD 输出。

![中性椭球 3D 预览与工作台联动（不是真实头盔）](docs/assets/demo-viewer.png)

可复用的 Python 实现放在 [`src/helmet_art/`](src/helmet_art/)：构图、曲面分片与刀线、C1 中缝融合、局部补全接口、透明图层约束、工作台/预览页构建、发布与回滚。`examples/build_demo.py` 用一条命令重建整个示例。

## 仓库里都有什么

| 想找什么 | 去哪里 |
|---|---|
| 原始头盔模型、展开数据、蒙版、切分演示、流程说明 | [`helmet_atlas/`](helmet_atlas/README.md) |
| 原五款成品（02–05，作者授权公开）的预览与单款包 | [`original_results/`](original_results/README.md) |
| 用真实头盔形状切一张自己的/测试图 | [`examples/helmet_cut_demo.py`](examples/helmet_cut_demo.py) |
| 零安装看的离线工作台、3D 预览和示例页 | [`examples/demo/`](examples/demo/) |
| 可复用的 Python 代码 | [`src/helmet_art/`](src/helmet_art/) |
| 重建示例、分阶段生产、发布/回滚脚本 | [`examples/`](examples/) |
| 原项目 38 个脚本的公开对应（算法保留，私有主题和配方已换成通用内容） | [`workflow/reference/`](workflow/reference/README.md) |
| 更细的技术说明、数据格式、隐私与许可 | [`docs/`](docs/) |
| 自动化测试 | [`tests/`](tests/) |

原项目的 38 个生产/交付脚本都保留了对应的公开源码；其中 atlas、可动资产、工作台、预览和发布链等都有可运行版本与测试。原五款中的 **02–05 成品（原美术、成品分片/PDF/预览）已按作者授权公开在 [`original_results/`](original_results/README.md) 与 Release 附件**；01 款、原 prompt、旧查看器、历史 QA 和模型权重没有上传。

## 自己跑一遍

需要 Python 3.10+；基础依赖只有 `requirements.txt`（numpy / Pillow / opencv-python-headless / reportlab）。浏览器测试另需 `requirements-dev.txt` 和本机 Chrome/Chromium（可用 `CHROME_PATH` 指定）。**要跑真实 SD 1.5 重建才需要 torch / diffusers 和 NVIDIA CUDA GPU**，其余流程都不需要。

```powershell
# 0) 基础依赖（切分、CPU 重建、多数测试都只需要它）
python -m pip install -r requirements.txt

# 1) 真实头盔形状切分（约 30 秒/款；输出到 examples/out/helmet_cut_demo）
python examples/helmet_cut_demo.py --designs 1

# 2) 重建离线示例 —— 默认推荐：无权重 CPU 回退（不需要 torch/diffusers/GPU）
#    约 1 分钟，输出到 examples/out/demo_harmonic；不会覆盖已提交的 examples/demo
python examples/build_demo.py --inpaint harmonic

# 可选：用真实本地 SD 1.5 Inpainting 重建（约 65–70 秒；需要 NVIDIA CUDA GPU）
# requirements.txt 不含 torch/diffusers；先装可选运行时（本机实测 Python 3.10 + torch 2.1.0+cu118、diffusers 0.30.3）
python -m pip install -r requirements-sd.txt
$env:HELMET_SD_MODEL = '<本地 diffusers SD1.5-Inpainting 目录>'
# 输出到 examples/out/demo_sd：不覆盖已提交的 examples/demo 与 docs/assets 配图
python examples/build_demo.py --inpaint sd --sd-model "$env:HELMET_SD_MODEL" --out examples/out/demo_sd   # 默认 --sd-device cuda；CPU 加 --sd-device cpu
# 注意：真实 SD 模式不传 --out 时默认写回 examples/demo（并同步 docs/assets 预览）；只想试跑请保留上面的 --out

# 3) 全量测试（117 项：116 通过，1 项默认跳过（需真实 SD 权重）；约 6–6.5 分钟）
# 浏览器 UI 测试 16 项需要 Playwright + 本机 Chrome/Chromium（不在默认位置时用 CHROME_PATH 指定）
# 没装这些会被跳过（变成 100 通过 / 17 跳过），跑不出下面的全量结果
python -m pip install -r requirements-dev.txt
# $env:CHROME_PATH = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"   # 如果自动找不到 Chrome/Chromium
python -m unittest discover -s tests -v
```

想只看现有成品，不需要跑任何命令。想看完整测试结果和各项边界，见 [docs/demo.md](docs/demo.md)。

## 许可与范围

- 代码、文档、原创示例、`helmet_atlas/` 里的头盔模型、展开数据、模板和切分演示都按 [MITNC-1.0](LICENSE) 授权：可以查看、修改、复用和分发，但不能用于 Anthropic 相关用途。它是源码可得的许可，不是 OSI 认证的开源许可证。
- `helmet_atlas/model/...blend` 里没有打包原画，只保存了到 `//贴图/<片号>.png` 的相对引用；**02–05 成品已按作者授权公开在 [`original_results/`](original_results/README.md) 与 Release 附件**，01 款作品、原 prompt、旧查看器、历史 QA 和模型权重没有公开。Blender 本体、第三方库和 SD 权重遵循各自的许可。
- 切分演示和 1:1 PDF 只验证真实头盔形状下的流程与出图；实体头盔的贴合、胶层、材质伸缩和印刷效果仍需自行打样确认。

## 更多文档

- [文档总索引](docs/README.md)
- [真实头盔资产与切分说明](helmet_atlas/README.md)
- [从模型到头盔形状贴纸：完整流程](helmet_atlas/docs/切割流程_从模型到头盔形状贴纸.md)
- [分片与展开算法说明](helmet_atlas/docs/切分算法说明.md)
- [示例详解、运行结果与边界](docs/demo.md)
- [七阶段工作流说明](docs/workflow.md)
- [数据格式约定](docs/data-contracts.md)
- [隐私、来源与许可](docs/privacy-and-licensing.md)
- [原脚本公开对应表](workflow/reference/SOURCE_MAP.md)
