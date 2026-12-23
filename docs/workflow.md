# 完整工作流：从母图到头盔版画交付（七阶段）

> 第一次来？先读 [根 README](../README.md) 或 [文档索引](README.md)。这篇是偏技术的阶段与实现说明，方便核对每一步的输入输出和代码位置；普通使用不必通读。

本页说明原私人项目的七阶段生产链、关键公式与数据流，以及公开仓库中**每个阶段的可运行实现**与**脱敏参考脚本**的对应关系。原项目是五款非对称头盔版画工程：主壳 24 片（左右各 12）、帽檐 16 片（左右各 8），每款右侧主图再拆 3 个可动透明图层，成品嵌入旧 WebGL 查看器并打包交付。

> **口径说明：** 历史验收数字只保留脱敏工程记录；原五款中的 02–05 原成品已按作者后续授权公开在 `original_results/` 与 Release 附件。本次公开仓库的中性示例数字来自 `examples/build_demo.py` 与 `examples/production_{atlas,movable}.py` 的中性 fixture：**已提交示例的底图由真实本地 SD 1.5 Inpainting 生成**（权重由使用者自备、不随仓库分发；prompt 是公开新写的中性文本；CPU 调和扩散只作无权重回退）。真实头盔模型、展开/切分数据也已按作者授权公开在 `helmet_atlas/`；02–05 原成品（原美术、成品分片/PDF/预览）已按作者后续授权公开在 `original_results/` 与 Release 附件；原私有查看器与 01 款旧作品不随仓库分发。**原 38 个唯一原始 `.py` 全部有公开对应**：37 个脱敏源码 + 第 38 个为通用数据驱动伴生纹样框架（旧五套配方外置私有 `HELMET_PATTERN_SPEC_JSON`；公开框架+私有配方重建**重新执行归档原脚本**得到的 5 份输出逐像素一致；旧交付残留 01/03 PNG 与当前环境重跑输出不同，非基线、不公开）；该框架未显式提供 spec 时默认使用新写公开中性示例 `examples/neutral_pattern_spec.json` 开箱运行，显式路径缺失/无效才 `SystemExit`，另含 1 个原生成 `.cmd`；`workflow/reference/` 共 41 文件，全部首方统一 MITNC-1.0。实测明细见 [demo.md](demo.md)。

## 1. 设计原则

1. **真实三维位置优先于平面贴图**：中缝融合按贴图每个纹素对应的物理 `x`（距中轴 mm）计算权重，而不是在母图上画固定像素渐变带。
2. **生产件与预览件分离**：查看器/工作台里的贴图是缩小或内嵌预览；生产以原始分片、刀线、校样/印刷 PDF 为准（原项目为 600 dpi / 真实片形；公开夹具为 4 px/mm 中性网格）。
3. **构图可动，主体不重画**：透明图层的 RGB 直接取原图像素；底图只在元素遮挡的局部编辑区补全；元素本身不被重绘。
4. **硬约束机器可验证**：编辑区外 0 改、蒙版并集外 0 叠层、不透明实心区 0 还原差异；不靠目测。
5. **默认不覆盖、可回滚**：新版本另建目录/新 zip；旧版保留；失败自动恢复。
6. **隐私与许可隔离**：可运行核心、中性原创示例、第三方素材/模型/真实几何与私有创作内容严格分开；公开树只含首方代码/文档/原创合成物。
7. **全源码可审计**：私有值外置而不是删掉脚本；所有阶段保留公开对应，算法/参数可核对。

## 2. 端到端数据流

```text
[1] 母图与非对称构图 ─────► 左右母图（原 5 款 2000×1600；演示 3 款）
        │
        ▼
[2] 分片/刀线/校样/印刷 ─► 主壳 24 片 + 帽檐 16 片；原色/RGBA/刀线/PDF
        │
        ▼
[3] 真实 x 坐标 C1 中缝融合（±20 mm；01 跳过）──► 覆盖回分片
        │
        ▼
[4] 蒙版 → 局部补全 → 仅区内羽化回贴 → 透明 RGBA / 底图 / 清单 / 质量约束
        │
        ├─► [5] 单文件离线工作台（显隐/拖动/缩放/旋转/对照/导出/布局）
        │            │
        │            ▼
        │   [6] 嵌入中性 WebGL 宿主（iframe 覆层、款号同步、2D 回退）
        │            │
        ▼            ▼
[7] 交付清单 / SHA256SUMS / 安全 zip / 解包自检 / 升级与回滚演练
```

| 阶段 | 原脚本（公开参考；需私有输入） | 公开可运行实现（本仓库） |
|---|---|---|
| 1 构图 | `composition/融合母图.py`、`非对称构图.py`、`融合预览.py`、`非对称映射.py`、`融合核验.py` | `src/helmet_art/compose.py` + `examples/demo_art.py`（中性原创夹具） |
| 2 分片/出图 | `atlas/*.py`（15 原始脚本：`出图_非对称.py`、`export.py`、`groupmap.py`、`previewmap.py`、`studio.py`、`subset.py`、`batchsave.py`、`融合出图.py`、`打包_五款头盔版画.py`、`接缝过渡.py` 等；其中出图核心链已在中性 fixture 上真实运行） | 公开示例 `src/helmet_art/atlas.py::build_atlas`；**原始生产脚本**：`examples/production_atlas.py` + `examples/production/atlas_fixture.py`（40 片解析椭球面 fixture，真实运行原 `出图_非对称.py`→`export/groupmap/previewmap/接缝过渡`） |
| 3 C1 中缝 | `atlas/接缝过渡.py`（真实三维 `x` 场） | `src/helmet_art/seam.py` + `examples/seam_demo.py`；原始 `接缝过渡.py` 由 `production_atlas` 真实执行（100 对 C1 核对） |
| 4 补全/可动 | `movable/01_整理蒙版.py`、`02_局部补全.py`（LaMa 旧路线）、`03_SD局部重绘.py`（采用路线，prompt 外置）、`04_生成可动资产.py`；`generation/` MOSS 旧路线 | 公开示例 `src/helmet_art/inpaint.py` 的 **`SD15InpaintProvider` 真实 SD1.5** + `movable.py`；**原始 03→04** 由 `examples/production_movable.py` 真实执行（deterministic 或真实 SD 权重） |
| 5 工作台 | `movable/05_构建工作台.py`；`web/workbench` 为公开首方前端 | `src/helmet_art/workbench.py` + `web/workbench/`；原始 `05` 由 `production_movable` 真实执行（5 款/15 层 → 20.08 MB） |
| 6 三维集成 | `movable/06_整合三维查看器.py`（旧私有查看器 HTML/200 内嵌贴图/15 兜底图） | 公开示例 `src/helmet_art/viewer.py` + `web/viewer_host/`（中性 WebGL 椭球 + 2D 回退 + iframe 消息协议）；**原始 06** 由 `production_movable` 在中性 2D viewer fixture 上真实执行（200 贴图 + 15 兜底图 → 6.77 MB） |
| 7 交付/回滚 | `release/09_组装交付.py`、`11_重出r2.py`、`12_收尾r2.py`、`交付自检.py`、`核对出图.py` | `src/helmet_art/release.py`（打包/自检/解包验证/事务提升/回滚） |
| 其他 | `blender/helmet_pic_addon.py`、`blender_mcp_call.py`；`tests/test_issue05_fix.py`、`test_viewer_ui.py`、`test_workbench_ui.py` | 原脚本脱敏保留；全部首方（含插件）统一 **MITNC-1.0**；可运行测试见 `tests/` |

逐文件原名→公开名、环境变量与脱敏说明：[`workflow/reference/SOURCE_MAP.md`](../workflow/reference/SOURCE_MAP.md)、[`workflow/reference/README.md`](../workflow/reference/README.md)。

## 3. 阶段 1：母图与左右构图

- 原项目：每款右侧主图 `hr{i}.png`（2000×1600）与左侧 `hl{i}.png`；01 左右镜像同图，02–05 左右独立构图以制造非对称观感。`融合母图.py`/`非对称构图.py` 用 500×400 逻辑网格（4× 超采样）与像素级 `warp / poly / mix / put` 操作；参考副本保留坐标、混合系数与算法，但把素材/画面/主题描述去掉，glob/输出改为 `design_*` / `legacy_design_*`，通过 `HELMET_WORKSPACE` 指向授权工作区。
- 公开可运行实现 `compose.build_masters`：
  - 01：左母图 = 右母图精确水平镜像（`left_kind="mirror"`）；
  - 02/03：`independent_left_master` = 镜像 + HSV 色相旋转（按款 14°/33°/46°/24° 映射）+ 饱和度/明度调整 + 对角光扫 + 小位移混合，得到与右侧内容/配色明显不同的独立左图（`left_kind="independent_variant"`）；这不是简单镜像，C1 融合因此有真实事做。
  - 输出 `masters/<id>_R.png`、`<id>_L.png`、`masters.json`、`masters_overview.jpg`。
- 中性声明：三款画面完全由 `examples/demo_art.py` 原创绘制；`compose.py` 是阶段接口/独立重组算法的中性夹具，不读取原素材，也不复刻原五款的具体构图。原构图脚本保留为参考，运行需私有创作输入。

## 4. 阶段 2：分片、刀线、试贴/印刷与总览

### 4.1 原项目做法（参考）

`atlas/出图_非对称.py` 为生产入口，读取 UV/分片规格（40 片毫米轮廓/尺寸/画板/网格；真实结果已公开在 `helmet_atlas/atlas_specs.json`）、模板（已公开在 `helmet_atlas/templates/`）、分片母图与字体（母图/字体需自备；参考脚本可指向中性占位或你自己的真实工作区），调用 `groupmap.py`（三维坐标/UV 采样场）、`export.py`（分片裁切、透明片、SVG/DXF、分层 SVG、试贴/出血 PDF、装配图）、`previewmap.py`、`batchsave.py`、`subset.py`、`studio.py` 等；其他历史脚本覆盖单款帽檐、主壳单侧、总览、重打包等。输出原为 600 dpi 原色分片、RGBA 透明分片、矢量刀线、分层设计、1:1 PDF 与装配预览。真实头盔几何/模板及 02–05 原成品印刷品已按作者授权公开在 `helmet_atlas/` 与 `original_results/`；01 款原作、原 prompt/私有配方、旧查看器、权重与上游构建脚本不公开。公开参考脚本里的内部工作区目录名已替换为中性占位布局（见 `workflow/reference/README.md`）。

### 4.2 公开可运行实现（`atlas.build_atlas`）

- **中性半壳纹理**：每侧 960×1536（由左右母图各半幅缩放到该尺寸）；左片以自身方向存储、中缝在**最后一列**；右片中缝在**第一列**。横向映射 `x_mm = col / 959 × 239.75`（4 px/mm，半壳宽 239.75 mm），带宽 20 mm（对应近缝 80 px）。
- **分片**：H 主壳每侧 3 列 × 4 行 = 12 片，左右共 **24**；V 帽檐（同一半壳纹理的布片 fixture）每侧 2 列 × 4 行 = 8 片，左右共 **16**；每款 **40** 片，三款共 120 片。每片带 `side`、`group`、`row`、`col_from_seam`、`physical_x_mm` 范围、像素/毫米尺寸。
- **每片产物**：`pieces/{H,V}/{name}.png` 原色 RGB；`transparent/{H,V}/{name}.png` RGBA（圆角片形 alpha，INSET 4 px、R 18 px、4× 超采样）；`cutlines/{H,V}/{name}.svg`（mm 视图/CutContour 洋红路径）与 `.dxf`（LWPOLYLINE，INSETUNITS=4 mm）；`proof_H.pdf` / `proof_V.pdf`（ReportLab，1:1 mm 放置原色片 + 矢量刀线，自定页面尺寸，中性 proof fixture）。
- **融合**：`blend_pair` 在整幅半壳上以真实 `x_mm` 做 C1 融合后切分（等价于逐片对相交片调用；片外/带外逐字节不变）；01 跳过。参考 `atlas/接缝过渡.py` 展示原项目按三维 `x` 字段处理。
- **输出**：`atlas/<id>/{pieces,transparent,cutlines}`, `unwrap_before/after.{png,jpg}`, `atlas.json`, 两份 PDF，以及 `atlas_overview.jpg`（三款融合前后总览）。
- 本次实测：120 RGB + 120 RGBA + 120 SVG + 120 DXF + 6 PDF；02 缝最大通道差 62→0，03 121→0；01 0→0；仅 16 片/款受影响；带宽外改动 0；全部文件实存（`test_stages.py` 9 项 + `test_pipeline_e2e.py` 2 项验证）。

## 5. 阶段 3：中缝 C1 镜像融合

### 5.1 问题

02–05 左右母图独立；分别映射到左右半盔后，在正中 `x=0` 形成颜色/内容硬切线。像素带等宽假设错误，因为分片在真实表面的 `x` 不均匀；正确做法是对每个纹素按其物理 `x`（mm）计算权重。

### 5.2 公式

对右/左配对分片 `R`、`L`（`H×W×(3|4)`），`mirror(L)` 为水平翻转，`x` 为距中缝的毫米数（右半侧非负）：

```text
t = clip(x / band_mm, 0, 1)
w(x) = 0.5 * (1 - (3t² - 2t³))          # band_mm = 20

R' = (1 - w) * R + w * mirror(L)
L' = mirror( (1 - w) * mirror(L) + w * R )
```

性质：`w(0)=0.5`、`w(20mm)=0`、两端导数为 0（C1）；跨界两侧收敛到 `(R+mirror(L))/2`；`x≥band` 逐字节不变；只处理右片 `x` 与带宽相交的配对；01 跳过。输入 `x≤0` 按原算法 clamp 到 0.5；请只传右半侧非负物理 `x`。`blend_pair` 对非法 bandwidth、NaN/Inf、形状不匹配显式抛 `ValueError`。

**显示方向约定（重要）：** `L` 以自身方向存储/返回，中缝在最后一列；`R` 中缝在第一列；展示时将 `L` 原样放在左、`R` 放在右（不镜像 L），两缝边相邻才正确。`examples/seam_demo.py` 与 `atlas.py` 均遵循该约定；`mirror(L)` 仅用于算法内部对齐。`seam_demo` 的 `before` 显示曾错误镜像 L 导致接缝视觉错位，本次已修正并保留指标。

### 5.3 公开实现与验证

- `src/helmet_art/seam.py::seam_weight, blend_pair`：纯数组 API，无 `groupmap`/私有依赖；支持标量/逐列向量/`(H,W)` 完整 x，2D/3D 多通道，整数/浮点，保留 alpha。
- `examples/seam_demo.py`：独立程序化纹理，硬接缝平均差 65.665、最大 117 → 融合后均 0；带外左右改动 0；`weight_at_seam=0.5`、`weight_at_band_edge=0`。
- `tests/test_seam.py` 11 项：端点单调/C1、带外逐字节不变、缝边收敛、alpha 保留、2D/3D/标量/向量 x、对称性、非法输入。

## 6. 阶段 4：局部补全与透明可动图层

目标：把每款右侧主图的 3 个主要元素变成独立透明 RGBA 图层，元素后的背景局部补全为完整底图。默认全部可见还原原始构图；隐藏全部元素时只看到补全底图。

### 6.1 蒙版（原项目与参考）

原项目由 SAM 候选再逐元素精修/复核（最大连通域、内部填洞、3×3 闭运算、保留细结构等），`01_整理蒙版.py` 的私有命名/审核叙述已通用化，参考保留。公开可运行核心只消费最终二值蒙版；演示的蒙版由 `demo_art.py` 图层 alpha 直接导出。

### 6.2 局部补全：原项目路线 vs 公开可运行算法

编辑区：`E = dilate(union(mask_1, mask_2, mask_3), N_px)`；原项目五款 `N_px = 10/10/45/24/10`（历史记录；公开夹具统一 10）。

原项目评估过 LaMa（`02_局部补全.py`，淘汰）、Photoshop 内容识别（淘汰）、MOSS 整幅背景（淘汰）、**Stable Diffusion 1.5 Inpainting**（采用，`03_SD局部重绘.py`）：

1. 原图与二值 E 缩到 1024×816，E 稍膨胀避免残影；
2. 每款用主题 prompt/negative prompt（denoising 由 inpainting pipeline 处理），DPM Solver、32 步、CFG 7.5、seed 基值 20261222 按款偏移；**prompt 已全部删除，只从 `HELMET_PROMPTS_JSON` / `HELMET_PROMPT_FILE` 读取**；
3. 结果双线性上采样回 2000×1600；
4. 用距 E 边界距离向内羽化回贴：

```text
d  = distanceTransform(E)                 # E 内到边界距离（px）
a  = smoothstep( clip((d - 1) / 7, 0, 1) ) * E
base = round( orig * (1 - a) + model_up * a )
base[~E] = orig[~E]                       # 区外强制原图
```

公开仓库提供**真实 SD 1.5 可运行路线**（`src/helmet_art/inpaint.py::SD15InpaintProvider`）与原始脚本路线（`workflow/reference/movable/03_SD局部重绘.py`，由 `examples/production_movable.py` 真实执行）：

- **`SD15InpaintProvider`（真实本地 SD 1.5 Inpainting，已提交示例的底图路线）**：`diffusers.StableDiffusionInpaintPipeline.from_pretrained(<本地 diffusers 模型目录>, torch_dtype=fp16, local_files_only=True)` + DPM Solver；输入原图/E 缩 1024×816，二值掩码缩后 5×5 椭圆轻膨胀；**32 steps / CFG 7.5 / 固定种子**；生成结果 LANCZOS 上采样回原尺寸；再由 `local_inpaint` 执行上式向内羽化并强制 `base[~E]=orig[~E]`。权重文件不随仓库分发（CreativeML OpenRAIL-M；通过 `--sd-model`/`HELMET_SD_MODEL` 提供）；prompt 必须显式传递：公开示例使用 [`examples/demo_prompts.json`](../examples/demo_prompts.json) 中**为中性合成场景新写**的 prompt/negative，原私有 prompt 继续不公开。
- **原始脚本路线**：`03_SD局部重绘.py` 默认后端为 `sd`：加载同一 diffusers pipeline（DPM/fp16/CFG 7.5/32 steps/1024×816），保存 raw、上采样、羽化回写、QA；`--real-sd`/`HELMET_INPAINT_BACKEND=sd` 在 5 款中性夹具上真实运行通过（`outside=0`）。CI 无权重时使用 `HELMET_INPAINT_BACKEND=deterministic`（OpenCV Telea 候选图走**同一套**原后处理/回写/QA 与 04/05/06 原脚本），报告如实标注 backend。
- **无权重回退（`method="harmonic"`，仅回退/测试）**：第一方多尺度调和扩散（高斯金字塔 + 掩码平滑）；`--inpaint harmonic` 或 `--inpaint auto` 且未提供模型时启用；`tests/test_pipeline_e2e.py` 用它验证构建/约束/发布，**不冒充 SD 输出**。另有 `directional`、OpenCV `telea`/`ns` 与自定义 `provider` 钩子；任何 provider 违背 `outside changed == 0` 即抛 `RuntimeError`。
- **已提交示例（真实 SD）实测**：种子 01=20261223、02=20261231、03=20261225；
  - 01：E=444,050 px，区内改动 **430,558**，区外 **0**，最大差 246；
  - 02：E=408,516 px，区内 **395,375**，区外 **0**，最大差 255；
  - 03：E=595,256 px，区内 **577,654**，区外 **0**，最大差 255。
  视觉证据 `examples/demo/preview/{inpaint_overview,demo_overview}.jpg`：02 的月亮/灯塔/帆船、03 的极光/木屋/独木舟均被移除，01 房车处保留为道路浅色延伸。`pipeline_report.json` 记录 `provider=sd15-inpaint`、backend、seed、steps、CFG、尺寸与 prompt/negative 的 SHA-256。
- **无权重回退实测**（`--inpaint harmonic`；仅供对照/CI）：区内改动 425,923 / 374,000 / 546,102；区外 0。公开示例的底图**不是**该回退结果，也不是独立背景渲染。
- 参考 `02_局部补全.py`（LaMa 淘汰路线）与 `generation/` MOSS 原型仍为参考，需要授权权重/环境；`03_SD局部重绘.py` 的私有 prompt 仍从 `HELMET_PROMPTS_JSON`/`HELMET_PROMPT_FILE` 读取（未设置即 `SystemExit`；`production_movable.py` 生成自己的公开中性 prompt 传入）。运行期可能写当次 prompt 到仓库外元数据，自行保护。

### 6.3 透明图层生成与资产清单（`movable.build_movable_assets`）

- 距离变换只向蒙版内侧羽化：`alpha = round(255*smoothstep(clip((dist(mask)-0.5)/1.5, 0, 1)))`；`alpha>0` 包围盒裁切，RGB 直接取原图像素；默认 `x/y=center_norm, scale=1, rot=0, visible=true`。
- 输入 `designs=[{id,slug,name,original,base,dilate_px,layers:[{index,title,z,mask}]}]`；输出 `original/`、`base/`、`layers/`、`masks/`、`preview/`、`data/manifest.json`、`data/quality.json`；字段详见 [data-contracts.md](data-contracts.md)。
- **三条硬约束**（任一不满足抛 `QualityConstraintError`，不写合格清单）：
  1. 编辑区外底图不变：`changed_outside_edit_px == 0`；
  2. 蒙版并集外叠层不改底图：`outside_union_vs_base_changed == 0`；
  3. 不透明实心区还原原图：`opaque_px_changed_vs_orig == 0`。
  允许差异只在蒙版边缘 1–2 px 羽化带与被遮挡的补全区。
- 原项目历史结果（私有五款真实作品，仅工程记录，不可由本仓库复现）：

| 款 | 编辑区 px | 改动 px | 编辑区外改动 | 实心区差异 | 全图还原 MAE / PSNR |
|---|---:|---:|---:|---:|---:|
| 01 | 563,770 | 555,222 | 0 | 0 px | 0.65 / 30.4 dB |
| 02 | 374,942 | 365,439 | 0 | 0 px | 0.40 / 33.9 dB |
| 03 | 887,174 | 881,586 | 0 | 0 px | 1.38 / 29.1 dB |
| 04 | 307,546 | 300,861 | 0 | 0 px | 0.53 / 31.6 dB |
| 05 | 420,083 | 407,033 | 0 | 0 px | 0.50 / 32.7 dB |

- 本次公开夹具实测（真实 SD 底图）：三款三条约束全部为 **0**；全图重建 MAE/PSNR 01 `0.2404 / 35.05 dB`、02 `0.1559 / 39.75 dB`、03 `0.3957 / 34.69 dB`（差异来自羽化边缘和补全区；无权重 harmonic 回退时为 0.2181/38.64、0.1490/39.99、0.3560/34.87）。原始脚本 `04_生成可动资产.py` 在 `production_movable` 的 5 款中性 fixture 上也真实运行并断言三条硬约束为 0（真实 SD 与 deterministic 两路均验证）。

### 6.4 图层复用

`examples/demo/assets/`：`original/` 原图、`base/` 无损底图、`layers/` 透明 PNG、`masks/` 二值蒙版、`data/` 清单与质量。Photoshop/Illustrator 新建 2000×1600 画布 → 放 base → 按 `center_norm`/`center_px` 放置 layers，`z` 小在下、大在上，默认 `scale=1,rot=0` 即还原原构图。工作台布局 JSON 的 `x/y` 是归一化中心。

## 7. 阶段 5：离线可动工作台

`workbench.build_workbench(manifest, out_html, demo=True, viewer_href="viewer.html")` 读取资产清单：

- 底图 PNG → data URI；原图 → 最长边 1400 px JPEG（对照用）；每个透明 RGBA 层 → PNG data URI + 缩略图；内联 `web/workbench/{app.css,app.js}` 与 `window.__WB_DATA__`。
- 单文件无外链/CDN/第三方 JS；`file://` 直接打开；头部注释内嵌完整 MITNC-1.0 许可；`demo=true` 顶栏徽标取 `window.__WB_DATA__.demoNote`，由调用方按真实 provider 传入（公开示例为“合成示例 · 程序化绘制 · 底图由本地 SD 1.5 局部补全”；无权重回退为“CPU 调和扩散回退（非 SD）”；模板默认不声称 provider），不得硬编码与实际 provider 冲突的文案；`viewerHref` 配置时显示查看器按钮（`file://` 嵌入 iframe 时隐藏顶栏但保留 tabs/三栏）。
- 交互：款切换、单层显隐、全部显隐、选中、拖动、缩放 25%–300%、旋转 ±180°、±15° 快转、重置、原图对照、PNG 导出（2000×1600，不含选框）、布局 JSON 保存/载入校验、响应式无溢出；命中检测考虑旋转/缩放。
- 实测：**3,329,519 B**（3.33 MB，真实 SD 底图），3 款 9 层；Playwright 5/5（`tests/test_workbench_ui.py`）。**原始 `05_构建工作台.py`** 在 `production_movable` 的 5 款/15 层中性 fixture 上真实构建 20.08 MB 单文件工作台（嵌入公开 `web/workbench` 的 template/css/js）。`window.__WB__` 暴露 `getState/switchDesign/defaults/allState/bounds` 供测试；`window.__WB_DATA__` 契约见 [data-contracts.md](data-contracts.md)。

## 8. 阶段 6：中性三维预览与工作台嵌入

原项目：`06_整合三维查看器.py` 把工作台嵌入旧私有 WebGL 查看器：用 200 张内嵌缩略图/15 张兜底装配图替换，注入 iframe 覆层与 `?design=0x`；依赖旧查看器 HTML（约 30 MB，内嵌真实网格/UV/贴图）与私有成品树，不公开。**原始 `06` 现已在 `examples/production_movable.py` 中于中性 2D viewer fixture 上真实执行**：重建 200 贴图 + 15 兜底图（`embedded=200, significant_changed=2, fallback=15`）生成 6.77 MB 集成页，并由 Playwright 验证贴图/兜底加载、`?design=03`、工作台浮层打开/切款/返回联动；该 fixture 是 2D 占位页，不是真实头盔三维渲染。

公开等价实现：

- `viewer.build_viewer(designs, out_html, workbench_href="workbench.html")`：`designs=[{id,name,texture}]`，纹理为 2:1 PNG/JPG/bytes → ≤1400 px 宽 JPEG data URI 内嵌；模板/样式/脚本来自 `web/viewer_host/` 内联；头部内嵌完整 MITNC 许可。生成约 **490 KB** 单文件离线 HTML。
- `web/viewer_host/`：原生 WebGL 将 2:1 展开纹理贴到程序化椭球壳面（u=0.5 在正前中缝）；伪光照；拖拽 yaw ±75°/pitch ±40°，滚轮 60%–240%，键盘方向键/±/0，重置视角；顶部 3 款 tabs、`?design=02` 初始款。WebGL 不可用或 shader 失败 → 自动 2D `<img>` 回退，不抛未捕获错误，所有按钮/协议仍可用。`window.__VIEWER__` 提供 `isReady/getState/switchDesign/openWorkbench/closeWorkbench/resetView/designs` 以及 `mode/current/...` 读取。
- 工作台嵌入协议（与 `web/workbench/app.js` 对齐）：
  - 宿主打开 `workbench.html?embed=1&design=<current>` 覆层 iframe；iframe 加载后宿主发 `{type:'movable-workbench:set-design', style:id}`；宿主切款时若覆层开着也发 `set-design`；
  - iframe 内切款后点“← 返回三维查看器”向 iframe 发 `{type:'movable-workbench:request-return'}`；工作台回 `{type:'movable-workbench:switch-design', style:<当前款>}`；宿主更新当前款并关闭覆层；
  - iframe 点自己顶部（嵌入时隐藏的）查看器按钮或按 Esc → `switch-design` + `close`；覆层内 Esc 由 `app.js` keydown 转发 `close`（`file://` 跨源 iframe 下仍生效）；同源 http 下宿主也监听 iframe keydown；
  - 覆盖层含“返回三维查看器”“关闭 ✕”；关闭后焦点回 `#btnOpenWorkbench`；`switchDesign(id)` 只接受存在的款；恶意名称按文本渲染（无 XSS）。
- 实测：本机 Chrome 159 无头 `mode=webgl`（画布非空，中心像素为暖色中缝）、DPR=2、390×844 移动端无溢出；强制 2D 与 shader 失败回退；真实 `examples/demo/workbench.html` 嵌入返回 02、宿主切 03 同步、Esc/关闭/焦点均通过；`tests/test_viewer_unit.py` 5 + `tests/test_viewer_ui.py` 11 全过。
- 中性声明：椭球与光照由首方脚本实时绘制，**不是真实头盔网格/UV/贴合验证**；纹理为中性分片展开图重采样到 2:1 仅用于预览。

## 9. 阶段 7：交付清单、打包、自检与回滚

原项目：`09_组装交付.py` 组装成品树/导航/证据/验收报告/清单与 zip；`11_重出r2.py` 只重建 05 款再重嵌查看器/总览/清单/归档；`12_收尾r2.py` 回归对比证据、报告与收尾；`交付自检.py` 离线逐文件哈希/规格/约束/入口自包含/zip CRC。历史事故包括把 `.partial` 临时归档自己打进 zip 导致不自洽；因此打包必须先显式列文件、排除归档自身与临时文件，再用 CRC/条目集合校验。

公开可运行 `release.py`：

- `build_release(source_dir, dest_dir, name, version)`：复制过滤后的 payload（跳过 `*.zip`, `*.partial`, `*.tmp`, `*.pyc`, `__pycache__`, `.DS_Store`, 符号链接拒绝）→ 写 `delivery_manifest.json`（schema `helmet-delivery-manifest/1`：path/size/sha256/group、counts/total）→ 写 `SHA256SUMS.txt`（覆盖全部文件+manifest）→ `self_check` → 用**显式排序条目表**写 zip 到 `.partial`，`ZipInfo` 固定时间戳，`testzip`/去重/条目集合校验后原子 `os.replace` → `verify_archive` 解包到全新临时目录再次自检。
- `self_check(root)`：逐条核对文件存在/大小/SHA-256、无未列文件、manifest 计数/总字节、SHA256SUMS 全集合一致；发现篡改/缺件/额外文件全部报错。
- `verify_archive(arc)`：CRC、重复名、绝对路径/`..`/反斜杠路径穿越拒绝 → 解压到全新目录 → `self_check`。
- `promote_release(candidate, live, backup=None)`：先确认候选自检通过；有 live 则先移入备份槽；候选→live；复检，失败自动移回备份恢复 live；备份槽已存在则拒绝。`rollback_release(live, backup)`：先校验备份，live→`_failed`，备份→live，复检。
- `exercise_release_workflow(payload, work_dir, ...)`：真实执行 v1→提升→v2→提升→回滚 v1，返回报告。
- 本次实测见 [demo.md](demo.md)：公开 `release.py` 49 entries（47 payload，含 `real/` 7 张真实头盔/原成品封面与预览）；v1 zip 12,107,024 B / sha256 `776a…e7c9`；v2 12,107,025 B / sha256 `7c20…d9f8`；两版解包自检通过；v1→v2→回滚 v1 通过，`live_failed` 留 v2；测试覆盖篡改、路径穿越、坏候选不触碰 live、缺备份明确报错。**原始 release 链**（`09_组装交付.py`→`交付自检.py`→`11_重出r2.py`→`12_收尾r2.py`→`核对出图.py`）已由 `examples/production_release.py` 在中性 fixture 上真实执行并由 `tests/test_production_release.py`（10 项）覆盖：V1 771 文件/zip 96,860,848 B；R2 783 文件/zip 102,519,784 B；自检 V1/V2/解压副本三次通过，同长度篡改被原 `SHA-256 与清单不符` 检出；r2 的 05 回归与证据截图为**中性模拟/程序化占位**，不是原历史证据；20 MB 下限通过追加 HTML 来源注释（166,733 B，数据未改）达到。

## 10. 用公开核心处理你自己的数据

```python
from helmet_art import build_movable_assets, build_workbench, local_inpaint

# original: 你自己的 2000x1600 RGB；base 可先由局部补全生成
base, report = local_inpaint(original, edit_region(masks, dilate_px=10), method="harmonic", feather_px=7.0)
designs = [{
    "id": "01", "slug": "my_design", "name": "My Design",
    "original": original, "base": base, "dilate_px": 10,
    "layers": [
        {"index": 1, "title": "Element A", "z": 0, "mask": mask_a},
        {"index": 2, "title": "Element B", "z": 1, "mask": mask_b},
        {"index": 3, "title": "Element C", "z": 2, "mask": mask_c},
    ],
}]
manifest, quality = build_movable_assets(designs, "assets", canvas=(2000, 1600))
build_workbench("assets/data/manifest.json", "workbench.html", demo=False, viewer_href="viewer.html")
```

要点：`base` 与 `original` 只允许在 `E=dilate(union(masks),dilate_px)` 内不同，否则 `QualityConstraintError`；图层互相遮挡时下层像素会带在自己透明层上（移动后可能露出旧内容），属该资产模型固有限制，尽量选互不重叠元素或自行补洞；alpha 只向内羽化；模型重绘须用有权的权重/素材并遵守其许可（如 SD 1.5 的 CreativeML OpenRAIL-M）；真实头盔需要你自己的 UV/几何映射生成 `x_mm` 与真实片形，再替换 `atlas.py` 的中性网格；真实预览可把 `viewer.py` 换成你的查看器，保持工作台消息协议即可。

## 11. 原始源码对应与剩余边界

- **源码口径：** 原 38 个唯一原始 `.py` **全部有公开对应**：37 个脱敏/参数化源码 + 第 38 个 `伴生纹样通用绘制框架.py` 为**通用数据驱动绘制框架**（原五套视觉配方——调色板、几何/控制点、ops、纹理/输出名——全部外置私有 `HELMET_PATTERN_SPEC_JSON`，公开框架不含旧配方；公开框架+私有 spec 重建**重新执行归档原脚本**得到的 5 份输出，5/5 逐像素一致；旧交付残留 01/03 PNG 不同，非基线、不公开）。**开箱运行**默认使用公开新写中性示例 `examples/neutral_pattern_spec.json`（灰蓝几何，4 个中性 hex，与原配方交集 0；`tests/test_pattern_framework.py` 2 项覆盖默认运行/确定性/非法 spec），显式 spec 缺失/无效才 `SystemExit`。公开 `workflow/reference/` 共 **41 文件** = 38 `.py` + 1 `.cmd` + README + SOURCE_MAP。内部目录/记录名全部替换为中性占位布局。逐文件清单见 `workflow/reference/README.md` 与 `SOURCE_MAP.md`。根目录 10 个 `.cmd`/1 个 `.lnk` 仅是私有路径快捷启动，不是生产源码，未单独发布。
- **原始脚本的可运行范围**：**30/38 个公开参考脚本**已真实执行或 headless smoke 覆盖——`production_atlas.py`（atlas 核心 7；12 项）、`production_movable.py`（03–06；13 项含真实 SD opt-in）、`production_extras.py`（composition 5 + atlas 扩展 6 + `studio` smoke + `movable/01`；11 项）、`production_release.py`（09/自检/11/12/核对出图；10 项）、`test_pattern_framework.py`（第 38 框架默认公开中性 spec；2 项）。剩余 8 个（LaMa `02`、MOSS 生成 2、私有截图回归、旧 UI 测试副本 2、Blender 2）由 `test_reference_boundaries.py`（3 项）验证失败关闭/CLI/编译/许可头/零 PyMuPDF 导入；完整矩阵见 [demo.md](demo.md) §5.5。fixture 为中性解析几何/合成图/2D 占位 viewer，release 05 回归为中性模拟、证据截图为程序化占位，不主张真实头盔几何/贴合、原查看器三维渲染或原历史证据。
- 仍私有的输入：01 款原美术与创作内容、原 prompt/brief/私有配方、第三方授权素材与商业参考、模型权重文件、旧私有查看器、私有 QA、上游“扫描→分片→展开数据”构建脚本。**真实头盔模型、真实展开/UV 数据、40 片蒙版/辅助线、连图/预览映射与按头盔形状切分流程已按作者 2026-12-23 明确授权公开在 `helmet_atlas/`**；**02–05 原成品（原美术、成品分片/PDF/预览）已按作者后续授权公开在 `original_results/` 与 Release 附件**，由 `examples/helmet_cut_demo.py` 在原脚本上真实切分中性图案并测试。真实 SD 1.5 路线需要使用者自备有权本地权重（`SD15InpaintProvider`/原 `03` 均支持真实权重运行）；公开中性 prompt 是新写文本，不宣称复刻原作品外观/完全相同的原模型输出或真实贴合/印刷验收。
- 许可：**全部首方文件（含 `blender/helmet_pic_addon.py`）统一 MITNC-1.0**（source-available，非 OSI；无 GPL 例外、无第三方 GPL 文本副本）；第三方/模型/素材保留各自条款。详见 [privacy-and-licensing.md](privacy-and-licensing.md)、[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)。
