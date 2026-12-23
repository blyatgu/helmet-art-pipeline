# 真实头盔模型与按头盔形状切分贴纸

这里放着 `外壳85` 真实头盔的**三维模型、展开数据、40 片刀线蒙版和真实形状切分演示**，可以弄明白一个平面图案是怎么按真实头盔曲面被切成 40 片贴纸的。

> **命令约定：** 下面所有终端命令都在**仓库根目录**（包含 `README.md`、`examples/`、`helmet_atlas/` 的那一层）执行；命令里的 `helmet_atlas/...`、`examples/...` 都相对这个根目录。如果你已经在 `helmet_atlas/` 里，先 `cd ..` 回到仓库根目录。`7z` 命令也按根目录写全了路径，可直接复制。

**第一次来，建议这样看：**

1. **先看效果**（2 分钟）：下面的 40 片真实轮廓、贴到头盔上的装配预览、两份 1:1 试贴 PDF。
2. **想看原理**：读 [`docs/切分算法说明.md`](docs/切分算法说明.md)——分片、展开、出图各用了什么算法，公式和真实数字都有。
3. **想自己切一张**：装好基础依赖后运行 `python examples/helmet_cut_demo.py --designs 1`（约 30 秒），输出 24 主壳 + 16 帽檐真实形状片、刀线、1:1 PDF 和装配预览。
4. **想换自己的图**：见下面“自己试一次”；整款母图（2000×1600，`--art-dir`）或单片模板（600 dpi、按 `px` 尺寸）两条路都给了命令。
5. **想打开模型/模板**：在仓库根目录解压 `helmet_atlas/model/helmet_shell85_assembly_unfold.blend.7z`，或者直接下载 Release 里的原始 `.blend`；模板在 `helmet_atlas/templates/`。

## 先看效果

| 想看什么 | 打开 |
|---|---|
| 40 片真实轮廓和它们贴到头盔上的样子 | [`real_cut_demo/preview/40片真实轮廓总览.jpg`](real_cut_demo/preview/40片真实轮廓总览.jpg)、[`装配_右侧.jpg`](real_cut_demo/preview/装配_右侧.jpg) |
| 1:1 实尺寸试贴稿（主壳 / 帽檐） | [`real_cut_demo/pdf/H_主壳_实尺寸试贴纸样.pdf`](real_cut_demo/pdf/H_主壳_实尺寸试贴纸样.pdf)、[`V_帽檐_实尺寸试贴纸样.pdf`](real_cut_demo/pdf/V_帽檐_实尺寸试贴纸样.pdf) |
| 每片贴在哪、哪里不能贴 | [`docs/figures/01_装配与禁贴区.png`](docs/figures/01_装配与禁贴区.png) |
| 展开后哪里会被拉伸 | [`docs/figures/02_展开伸缩热图.png`](docs/figures/02_展开伸缩热图.png) |
| 安装孔和间隙 | [`docs/figures/03_安装孔与间隙.png`](docs/figures/03_安装孔与间隙.png) |
| 完整切分过程 | [`docs/切割流程_从模型到头盔形状贴纸.md`](docs/切割流程_从模型到头盔形状贴纸.md) |
| 为什么这样切、用的什么算法 | [`docs/切分算法说明.md`](docs/切分算法说明.md) |

![分片位置与禁贴区](docs/figures/01_装配与禁贴区.png)

![展开伸缩热图](docs/figures/02_展开伸缩热图.png)

## 这里有什么

| 路径 | 是什么 |
|---|---|
| [`model/helmet_shell85_assembly_unfold.blend.7z`](model/helmet_shell85_assembly_unfold.blend.7z) | 原始 `外壳85_装配与展开.blend` 的无损压缩包（源文件 108,267,585 字节）。Blender 5.2.2 LTS 工程，148 个对象、99 个网格、6 个场景、40 个贴片、3 个导出脚本。校验值在 [`model/ORIGINAL_MODEL.txt`](model/ORIGINAL_MODEL.txt)。 |
| [`atlas_specs.json`](atlas_specs.json) | 原 `展开数据.json` 原值。40 片贴纸的毫米轮廓 `outline`、外扩 2 mm 出血 `bleed`、内缩 2 mm 安全线 `safety`，以及尺寸、面积、原贴图像素 `px`、板位。dpi 600。 |
| [`templates/`](templates/) | 40 张 `<片号>_蒙版.png`：白色是可以贴的区域；40 张 `<片号>_辅助线.svg`：橙=2 mm 出血，洋红=裁切线，绿=2 mm 安全内缩线。 |
| `连图数据/`（20 个） | 每片在头盔三维表面的位置和三角映射，用来把同一幅图沿曲面连续取景。 |
| `预览数据/`（16 个） | B/D/E/F/H/L/R/V 八个视角的映射场 `.npz`，加对应的白色头盔模型图 `.jpg`。这些是白模，不含原作品图案。 |
| [`blender_scripts/`](blender_scripts/) | 从原 `.blend` 文本块原样导出的脚本和说明：从平铺网格导出刀线、刷新贴图、直接导出平面图、使用说明。原工程里的换图 `.cmd`/旧预览没有公开，哪些能直接运行见 [`blender_scripts/README.md`](blender_scripts/README.md)。 |
| [`real_cut_demo/`](real_cut_demo/) | 用真实数据和原脚本切分新画的中性测试图得到的样例：整板/单片刀线、2 份试贴 PDF、5 张装配预览、真实透明片和 [`real_cut_report.json`](real_cut_demo/real_cut_report.json)。 |
| [`docs/`](docs/) | 流程说明、原说明适配版和几何分析图。 |
| [`SHA256SUMS.txt`](SHA256SUMS.txt) | 本目录文件的 SHA-256 清单（不含自身）。 |

## 贴纸是怎么按头盔形状切出来的

**1. 模型分片和展开。** 外壳被分成 40 片：主壳 H01–H12 左右各一片，共 24 片；帽檐 V01–V08 左右各一片，共 16 片。`R` 是佩戴者右侧，`L` 是左侧。帽檐有独立自由姿态，装配时用形态键带动。模型的前方是 +Y，上方是 +Z，右侧是 +X。

**2. 每片变成毫米轮廓。** 展开后，每片的外形、裁切线、2 mm 出血和 2 mm 安全线写进 `atlas_specs.json`；同时生成蒙版和辅助线。主壳和帽檐各自排在一张板上：主壳 **740×505 mm / 24 个位置**，帽檐 **440×285 mm / 16 个位置**。

**3. 图案按真实曲面放回每片。** 出图脚本用 `连图数据` 判断每片在头盔上的位置，从母图里取出对应区域，所以一张图可以跨多片连续；`预览数据` 则用来生成贴在白色头盔模型上的装配预览。

**4. 中缝过渡。** 左右画面在盔顶相接时，脚本用真实三维位置，在距中缝 20 mm 内做 C1 连续的镜像交叉淡化；左右本来就是镜像的 01 款跳过这一步。

**5. 裁切和出图。** 原 [`出图_非对称.py`](../workflow/reference/atlas/出图_非对称.py) 依次调用 `groupmap.py`、`接缝过渡.py`、`export.py`、`previewmap.py`：给每片取景、处理接缝、套蒙版裁成透明片，再输出单片/整板刀线 SVG/DXF、分层设计 SVG、1:1 试贴 PDF、2 mm 出血印刷 PDF、5 张装配预览和 zip。

完整的数据流、坐标和注意事项见 [`docs/切割流程_从模型到头盔形状贴纸.md`](docs/切割流程_从模型到头盔形状贴纸.md)。

## 打开模型

- 在仓库根目录解压：`7z x helmet_atlas/model/helmet_shell85_assembly_unfold.blend.7z -o<目录>`。也可以到 [Release v1.1.0](https://github.com/blyatgu/helmet-art-pipeline/releases/tag/v1.1.0) 直接下载未压缩的 `.blend`。
- 用 Blender 5.2.2 LTS 打开。六个场景分别是：成品装配、贴片与禁贴区、主壳单独、帽檐自由姿态、主壳平铺、帽檐平铺。
- 工程里的 40 张贴图只是相对路径 `//贴图/<片号>.png` 的外部引用，**没有打包原画**。只看几何、刀线和场景可以直接打开。要显示图案，需要先把 40 张 PNG 放进 `.blend` 旁边的 `贴图/` 文件夹，再在 Blender 里运行内嵌的 `刷新全部贴图.py`；这个脚本只重新读取已有引用，**不会生成或下载 PNG**。基线贴图可以从路线 A 的产物里取：在仓库根目录运行 `python examples/helmet_cut_demo.py --designs 1 --out examples/out/helmet_cut_demo`，把 `examples/out/helmet_cut_demo\run\review\artwork_series\deliveries\01_design_01\主壳\原色分片\*.png` 和 `帽檐\原色分片\*.png` 复制到 `贴图/`；也可以从 [`../original_results/`](../original_results/README.md) 的 02–05 成品包取 `主壳/原色分片` 与 `帽檐/原色分片`（01 原贴图不公开）。
- 原工程里的脚本已导出到 `blender_scripts/`：`从平铺网格导出刀线.py` 从平铺网格的真实边界重新提取 SVG 刀线；`刷新全部贴图.py` 重新读取磁盘贴图；`直接导出平面图.py` 调用原工程 `工具/export.py` 重出整套平面图（原 `工具/`、换图 `.cmd` 未公开，详情见 [`blender_scripts/README.md`](blender_scripts/README.md)）。

## 自己试一次

```powershell
python -m pip install -r requirements.txt
python examples/helmet_cut_demo.py --designs 1
```

大约 30 秒，输出在 `examples/out/helmet_cut_demo/`（不进 Git）。它会复制本目录的真实数据到临时工作区，生成一张新的测试图，再运行原 `出图_非对称.py`。每个款会得到：

- 24 片主壳 + 16 片帽檐的原色片和透明片，形状就是真实头盔的展开形状；
- 40 张单片刀线 SVG，以及主壳、帽檐整板 SVG 和 DXF；
- 1:1 实尺寸试贴 PDF 和带 2 mm 出血的印刷 PDF；
- 5 张装配预览（右侧、左侧、斜俯视、顶部、帽檐）和一个打样 zip。

`--designs 1 2 3 4 5` 跑五款中性测试图，约 2.5 分钟。**这次切的是脚本临时生成的中性测试图，不是你的图。**

换成自己的图时，把 2000×1600 的 PNG 母图放进一个文件夹：

- `hr{N}.png` 主壳右侧、`vr{N}.png` 帽檐右侧；`hl{N}.png` 主壳左侧、`vl{N}.png` 帽檐左侧。
- 01 是镜像款，只放 `hr1.png` 和 `vr1.png` 即可，脚本会自动水平翻转生成左侧；02–05 每款四张都要放齐。

```powershell
# 01 款
python examples/helmet_cut_demo.py --art-dir 'my-art\design_01' --designs 1 --out examples/out/my_design_01
# 五款
python examples/helmet_cut_demo.py --art-dir 'my-art' --designs 1 2 3 4 5 --out examples/out/my_art
```

输出格式与中性测试图相同；`helmet_cut_demo_report.json` 会记下母图来源。也可以手动搭工作区后直接运行原 `出图_非对称.py`（一次固定五款，需要 20 张母图），具体命令见 [流程文档第 6 节](docs/切割流程_从模型到头盔形状贴纸.md#6-换成自己的图)。想用图形界面换图/出图，可看参考的 Tkinter GUI 源码 [`workflow/reference/atlas/studio.py`](../workflow/reference/atlas/studio.py)（单片与多片换图、撤销/备份、出图调用）；旧版 `.cmd` 启动方式、预置工作区和历史说明见 [`docs/先读我_换图与打样.md`](docs/先读我_换图与打样.md)、[`docs/多片连图_使用说明.md`](docs/多片连图_使用说明.md)。

## 打印和贴之前

- 1:1 PDF 按实际大小打印，先量 100 mm 标尺确认没有缩放。
- 出血是四周各 2 mm；重要文字和方向标志留在绿色安全线内，背景铺到橙色出血外缘。
- 安装孔、风口、结构筋和禁贴区要留空，别把图案印到这些位置。主壳覆盖率约 86.01%，帽檐约 59.79%。
- 展开伸缩热图（`02`）里，主壳 95% 面积内伸缩约 0.501%，帽檐约 0.035%；帽檐更薄，装配形变更明显。曲面展开、胶层和材质回弹都会影响最终效果，建议先打纸样、用同材质试贴，再批量打印。

## 来源和许可

- 这里的头盔模型、展开数据、模板/辅助线、连图/预览数据、几何分析图和中性的真实切分样例，来自原项目 `外壳85_分片与展开`，是项目作者的首方原创内容；作者于 2026-12-23 明确授权公开，统一按仓库 [MITNC-1.0](../LICENSE) 许可。
- 原始 `外壳85_装配与展开.blend` 为 108,267,585 字节（SHA-256 见 [`model/ORIGINAL_MODEL.txt`](model/ORIGINAL_MODEL.txt)）。公开前已核对：没有打包图片，40 张图片只是到 `//贴图/<片号>.png` 的相对引用；对象、网格、场景和内嵌脚本里不含原作品主题名或私人路径。
- 01 款作品、原 prompt、旧查看器、历史 QA 和模型权重不在这里；**原五款中的 02–05 成品（含原美术、成品分片/PDF/预览）已按作者授权公开在 [`../original_results/`](../original_results/README.md) 与 Release 附件**。这里的 `helmet_atlas/` 本身仍只放真实模型、展开/切分数据和中性的重切演示。
- 模型里的原画引用只是路径占位，`.blend` 本身不含这些图片；几何分析图和 `real_cut_demo` 都是形状/中性测试图案，不含原作品图案。
- 这里的切分演示验证了真实头盔几何下的流程和文件输出，不代表已经做过实体贴合或印刷验收。
