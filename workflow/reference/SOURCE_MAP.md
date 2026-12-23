# SOURCE_MAP — 原归档源码 → 公开参考目录（中性占位版）

本文件记录私有归档首方源码到 `workflow/reference/` 的映射、脱敏/参数化与外置配置。**不包含任何真实内部目录/记录名、私有路径、用户名、主机名、品牌、私人截图名、主题/元素名、画面描述或 prompt 内容**。原归档路径统一以 `<archive>/<generic_group>/<original_basename>` 占位；旧历史主题名不出现在原文件名中（以 `<redacted_basename>` 表示）。

## 1. 收录口径（38/38 全部有公开对应）

- 原归档共有 **40 个 `.py` 文件**；`交付自检.py` 有三份（r1 成品内、r2 成品内、构建暂存副本；r1 与构建暂存逐字节相同，r2 为小改版），按逻辑去重为 **38 个唯一原始 Python 脚本**。
- **38 个唯一原始 `.py` 全部有公开对应**：
  - **37 个**：脱敏/参数化后的源码（保留原逻辑结构，主题/元素/画面/路径中性化）；
- **第 38 个**：`原伴生纹样绘制脚本`（原基名仅保留在本映射列；公开文件名已改为不含旧名的 `atlas/伴生纹样通用绘制框架.py`）为**通用程序化伴生纹样绘制框架**：原语/工具、数据驱动 op 解释器、合成/保存/DPI/命令行/错误处理与 schema 公开；**原五套视觉配方（样式、调色板、几何/控制点、全部 ops、纹理参数、输出名）全部外置**到私有 `HELMET_PATTERN_SPEC_JSON` 参数（私有归档侧 JSON，不在公开树）。公开文件不含原配色色值、原坐标或原图案 ops，也不含旧默认样式。**开箱运行**：未显式提供 spec 时默认使用新写的公开中性示例 `examples/neutral_pattern_spec.json`（`neutral_demo`：灰蓝 polygon/ellipse/arc/line/curve/star/flower/texture，仅 4 个中性 hex，与原配方色交集 0）；显式 spec 路径不存在/非法时才 `SystemExit` 且不写输出。
  - 第 38 个原始脚本的公开对应为其通用绘制框架。
- 原归档的 **1 个生成包装 `.cmd`**（改名、去历史主题名并参数化）也随目录公开。
- 公开 `workflow/reference/` 现为 **38 个 `.py` + 1 个 `.cmd` + `README.md` + `SOURCE_MAP.md` = 41 个文件**。
- `交付自检.py` 只保留 **r2 版**一份（`release/交付自检.py`）；r1/r2 的组装、重出与收尾逻辑分别由 `release/09_组装交付.py`、`release/11_重出r2.py`、`release/12_收尾r2.py` 覆盖。
- 原归档根目录、维护备份区及工具目录下的其他 `.cmd` 入口为启动包装或副本，不是独立 Python 源码，未单独建立公开对应（见 §4）。
- **验证**：用公开框架 + 私有归档侧的完整五套配方 JSON（不进入公开树）重建原脚本五款输出；5/5 与直接运行归档原脚本的输出 **SHA-256 相同且逐像素一致**（1280×1024 RGB，Pillow 12.3.0，2026-12-23 复核）。公开中性示例 spec 已独立文件化并真实运行输出 160×120 PNG；`tests/test_pattern_framework.py` 2 项覆盖默认中性 spec、全部 8 类 op、确定性、非法 spec 报错。
- **原始生产脚本中性 fixture 真实运行（本仓库测试）**：`examples/production_atlas.py`（`examples/production/atlas_fixture.py`）在 40 片全新中性几何 fixture 上真实执行 `atlas/出图_非对称.py` → `export.py`/`groupmap.py`/`previewmap.py`/`接缝过渡.py` 及 `batchsave.py`/`subset.py`，覆盖 12 项测试（`tests/test_production_atlas.py`）；`examples/production_movable.py`（`examples/production/viewer_fixture.html`）在 5 款中性夹具上真实执行 `movable/03_SD局部重绘.py` → `04_生成可动资产.py` → `05_构建工作台.py` → `06_整合三维查看器.py`，覆盖 13 项测试（`tests/test_production_movable.py`，其中真实 SD 权重路线默认 skip，可设 `HELMET_TEST_REAL_SD=1` opt-in；本机已用真实 SD1.5 权重跑通 5 款）。SD 配方来自外部权重与公开/测试自拟中性 prompt，不含私有内容。随后新增 `examples/production_extras.py`（11 项测试）在 AST 生成的中性源图上真实运行 composition 5（`非对称映射` 默认测 design 1、`--with-mapping` 全 5）、atlas 扩展 6（总览/融合/帽檐/预览/重打包等）、`studio.py` smoke 与 `movable/01_整理蒙版.py`；`examples/production_release.py`（10 项测试）真实运行 `09→交付自检→11→12→核对出图`；`tests/test_pattern_framework.py`（2 项）用公开中性 `examples/neutral_pattern_spec.json` 开箱验证第 38 框架；剩余 8 个（生成模型×2、LaMa `02`、私有截图回归、旧 UI 测试副本×2、Blender×2）的边界由 `tests/test_reference_boundaries.py`（3 项）验证。完整矩阵见 README 与 `docs/demo.md` §5.5。

## 2. 脱敏与中性化规则

| 类别 | 处理 |
|---|---|
| 本机绝对路径、用户目录、工具链/模型绝对路径、临时路径 | 全部删除；改为 `HELMET_WORKSPACE`、`MOSS_IMAGE_*`、`HELMET_*` 环境变量或 `<workspace>/...`、`<path-to-...>` 占位；仅保留通用 `C:/Windows/Fonts` / `WINDIR` 系统字体位置。 |
| 原项目内部目录/记录名 | 全部替换为中性占位布局（见 §2.1 与 §3 各脚本说明）；`README.md` 与 `SOURCE_MAP.md` 不保留任何真实内部目录/记录名。 |
| 五款当前主题/15 元素/旧历史主题名 | 当前主题 → `design_01..05`；元素 → `element_01..03`（按款）；历史/旧原型 → `legacy_design_01..05`；目录 `0i_design_0i`、旧版目录 `0i_legacy_design_0i`；源码、文件名、文档均无旧主题/元素名。 |
| 画面描述 / 构图 brief / 具体取景 | 注释与说明改写为通用技术描述（图层、混合、蒙版、色阶、几何图形、渲染步骤）；算法、坐标、蒙版、混合系数、调色数值保留。伴生纹样原配方整体外置到私有 JSON，公开框架不含其配色/坐标/ops。 |
| prompt / negative prompt | 公开树**不含原私有项目的 prompt / negative prompt / 创作 brief 文本**。公开的 [`examples/demo_prompts.json`](../../examples/demo_prompts.json) 只是为中性合成示例**新写**的通用背景 prompt/negative（并明确标注非私有项目 prompt，用于真实 SD 示例路线与 `build_demo.py`），`production_movable.py` 的夹具也自行生成中性 prompt；它们不属于原私有 prompt。参考脚本 `03_SD局部重绘.py`、`生成背景_MOSS.py`、`生成_legacy_design_01头盔版画.py` 不含任何内置 prompt，仍从仓库外读取（`HELMET_PROMPTS_JSON` / `HELMET_PROMPT_FILE` / `--prompt-file`）；未配置即 `SystemExit`。 |
| 私有截图 / 交互记录 | `test_issue05_fix.py` 只从 `HELMET_FEEDBACK_SCREENSHOT` 读取私有回归夹具；未设置/无效时在导入重依赖前 `SystemExit`；不写入原路径或对象哈希，不复制截图。`12_收尾r2.py` 等只保留通用 "regression check / fix" 技术说明。 |
| 内部验收数字/逐元素 QA | 09/11/12 中的硬编码通过数、逐元素 QA 叙述、私有交互引用与具体画面描述删除；验收报告通过数在运行期从测试 JSON 动态汇总。 |
| 资产哈希 | 源码无 ≥32 位硬编码十六进制哈希；`test_issue05_fix.py` 改可选 `HELMET_ORIG_HL5_SHA256`；`12_收尾r2.py` 清单中的母图哈希运行期计算。 |
| 文件头 | 既有 `.py` 统一为 `REFERENCE ONLY - original production script, redacted and parameterised for publication.`；`.cmd` 用 `REM` 对应说明。第 38 个框架文件为 `REFERENCE ONLY - original production script, parameterised: drawing framework only; original visual recipe externalised to private HELMET_PATTERN_SPEC_JSON.` |
| 许可 | **全部首方文件（含 `blender/helmet_pic_addon.py` 与 `blender/blender_mcp_call.py`）统一按仓库 MITNC-1.0 提供**；`helmet_pic_addon.py` 文件头已与仓库一致。第三方程序（如外部 `mcp-for-blender`、模型/字体等）不打包，各自许可见仓库根目录与 `docs/privacy-and-licensing.md` 的说明。 |

### 2.1 中性占位布局（公开脚本/README 使用的占位名）

| 角色 | 中性占位 |
|---|---|
| 工程素材根 | `<workspace>/artwork_data/custom_art/shell_atlas/`（分片流程目录占位为 `atlas_work/`） |
| 审查/预览根 | `.../shell_atlas/review/` |
| 作品系列根 | `.../review/artwork_series/` |
| 合成工作区 | `.../artwork_series/composition_src/`、`.../artwork_series/merge_workshop/` |
| 交付区 | `.../artwork_series/deliveries/`、`legacy/`、`legacy_delivery/`、`fusion_deliveries/`、`delivery_v1/`、`delivery_r2/` |
| 维护/发布区 | `ops/movable_ops/`、`ops/backup_v1/`、`ops/backup_r1/`、`ops/backup_*`、`ops/release_notes.md`、`ops/regression_notes.md` |
| 模板/规格 | `templates/`、`atlas_specs.json` |
| 可动资产目录 | `movable/`（含底图、透明图层、蒙版、数据 JSON、预览、说明）；工作台 HTML 占位 `movable_workbench.html` |
| 工作/构建子目录 | `work/staging/`、`work/fill/`、`work/checks_final/`、`work/checks_r2/`、`work/checks_*`、`work/fix_regression/`、`work/fix_regression_regen/regen_v2/`、`work/qa_images/` |
| 伴生纹样框架默认输出根 | 设 `HELMET_WORKSPACE` 时为 `review/pattern_output/`；未设时为 gitignored `examples/out/pattern_output/`（可由 `HELMET_PATTERN_OUTPUT_DIR` / `--output-dir` 覆盖）；输出名来自所选 spec 的 `output`（公开中性示例为 `neutral_demo/pattern.png`） |

这些是 **reference-only 占位**：脚本相对路径结构与逻辑保留，但不要求对原私有布局直接运行；复用时应按上表布置工作区或自行修改路径常量。原私有归档与原始未脱敏文件保持不动。真实头盔模型/真实展开数据/模板与切分流程已按作者授权另公开在 `helmet_atlas/`，可由原 atlas 脚本直接消费（`examples/helmet_cut_demo.py`）。

## 3. 逐文件映射

> 通用占位：`<archive>` = 私有归档根；`<generic_group>` = 中性分组占位（`atlas_tools` / `movable_ops` / `release_ops` / `ops_tools` / `tests_ops`）；`<original_basename>` = 原脚本基名（不含目录、不含历史主题名）。公开路径均相对 `workflow/reference/`。

### 3.1 `composition/` — 母图合成与融合校验（5 个原始脚本）

| 原归档占位路径 | 公开路径 | 原职责 | 脱敏 / 参数化说明 |
|---|---|---|---|
| `<archive>/<atlas_tools>/融合母图.py` | `composition/融合母图.py` | 由原始素材生成 2000×1600 单侧/左右合成母图 | 历史素材 glob → `legacy_design_*`（`HELMET_LEGACY_ART_GLOB`）；素材根 → `HELMET_WORKSPACE` + 中性占位；新增通用技术注释；坐标/蒙版/混合公式保留（AST 对齐）。 |
| `<archive>/<atlas_tools>/非对称构图.py` | `composition/非对称构图.py` | 02–05 左右独立母图的合成配方 | 画面/取景注释改为通用混合、色阶、前景/背景技术说明；坐标、控制点、系数保留。 |
| `<archive>/<atlas_tools>/融合预览.py` | `composition/融合预览.py` | 合成母图的预览渲染与总览 JPG | 路径常量改中性占位 + `HELMET_WORKSPACE`；模块搜索路径调整；逻辑保留。 |
| `<archive>/<atlas_tools>/非对称映射.py` | `composition/非对称映射.py` | 非对称视图底图重映射与预览 | 无 prompt/主题值；`sys.path` 补齐；路径置中性占位；算法保留。 |
| `<archive>/<atlas_tools>/融合核验.py` | `composition/融合核验.py` | 分片/镜像/透明蒙版/PDF 校验，打包与总览 | 逐款 notes 通用化；`templates/` 占位；输出目录 `0i_design_0i`；校验与打包逻辑保留。 |

### 3.2 `generation/` — 文本生图原型（2 个原始 Python + 1 个原始 cmd）

| 原归档占位路径 | 公开路径 | 原职责 | 脱敏 / 参数化说明 |
|---|---|---|---|
| `<archive>/<atlas_tools>/生成背景_MOSS.py` | `generation/生成背景_MOSS.py` | MOSS-Image-SFT 整幅背景生成（后被局部重绘路线取代） | 删除 5 条内置 prompt 与 JOBS 中的主题名；改 `HELMET_PROMPTS_JSON` / `HELMET_PROMPT_FILE` 读取，缺失时 `SystemExit`；`MOSS_IMAGE_REPO` / `MOSS_IMAGE_MODEL` / `HELMET_WORKSPACE`；输出/工作路径改中性占位（`review/artwork_series/movable_workbench`）。 |
| `<archive>/<atlas_tools>/<redacted_basename>.py`（原基名含历史主题名） | `generation/生成_legacy_design_01头盔版画.py` | 旧版本地 MOSS 生成单款版画的实验脚本 | **公开文件名去历史主题名**；删除内置 prompt；提示词由 `--prompt-file` / `HELMET_PROMPT_FILE` / `HELMET_PROMPTS_JSON`（design 1）提供，否则 `SystemExit`；模型 `MOSS_IMAGE_MODEL`、仓库 `MOSS_IMAGE_REPO`；默认输出改 `HELMET_OUTPUT_DIR`（缺省 `.../review/`）下 `legacy_design_01_本地生成_*.png`；推理/元数据逻辑保留。 |
| `<archive>/<atlas_tools>/<redacted_basename>.cmd`（原基名含历史主题名） | `generation/运行_本地legacy_design_01版画.cmd` | 上述旧版脚本的启动包装 | **公开文件名去历史主题名**；无绝对路径；要求 `MOSS_IMAGE_PYTHON`、`MOSS_IMAGE_REPO`，未设置时说明并退出；调用重命名后脚本；CRLF；已做语法/分支检查。 |

### 3.3 `atlas/` — UV 映射、出图、打样、旧版资料与纹样框架（15 个原始脚本）

| 原归档占位路径 | 公开路径 | 原职责 | 脱敏 / 参数化说明 |
|---|---|---|---|
| `<archive>/<atlas_tools>/batchsave.py` | `atlas/batchsave.py` | 批量暂存、备份与撤销 | 既有脱敏版保留；统一文件头；无旧内部目录名。 |
| `<archive>/<atlas_tools>/export.py` | `atlas/export.py` | 裁切、透明分片、SVG/DXF 刀线、分层 SVG、PDF、装配图与尺寸表 | 既有脱敏版保留；统一文件头；`templates/` 等中性占位；通用系统字体路径；无旧内部目录名。 |
| `<archive>/<atlas_tools>/groupmap.py` | `atlas/groupmap.py` | 三维坐标 → UV / 局部映射核心 | 既有脱敏版保留；统一文件头；无旧内部目录名。 |
| `<archive>/<atlas_tools>/previewmap.py` | `atlas/previewmap.py` | 分片共用画布与模型预览 | 既有脱敏版保留；统一文件头；无旧内部目录名。 |
| `<archive>/<atlas_tools>/studio.py` | `atlas/studio.py` | Tkinter 换图/取景/出图 GUI（单片与多片） | 既有脱敏版保留；统一文件头；界面提示不含创作内容。 |
| `<archive>/<atlas_tools>/subset.py` | `atlas/subset.py` | 仅所选分片出图与共用取景模板 | 既有脱敏版保留；统一文件头。 |
| `<archive>/<atlas_tools>/出图_非对称.py` | `atlas/出图_非对称.py` | 五款成品生产入口（分片、中缝过渡、矢量/PDF、装配、zip） | 五主题名 → `design_01..05`；逐款 NOTES → 通用文本；`INFO` 仅留技术打印/中缝约定；成品目录 `0i_design_0i`；路径常量为中性占位；打印/中缝/打包逻辑保留。**中性 fixture 可运行**：`HELMET_WORKSPACE` 覆盖 DATA/ROOT；`import fitz` 已移除，PDF 页数改用纯标准库 `%PDF`+`/Type /Page` 计数；字体缺 Windows 字体时回退 ReportLab CID `STSong-Light`；由 `examples/production_atlas.py` 子进程真实执行、`tests/test_production_atlas.py` 覆盖。 |
| `<archive>/<atlas_tools>/接缝过渡.py` | `atlas/接缝过渡.py` | 真实三维 x 坐标的 ±20 mm C1 中缝交叉淡化 | 既有脱敏版保留；统一文件头；算法/`BAND_MM`/`ENABLED_DESIGNS` 不变。 |
| `<archive>/<atlas_tools>/生成_五款非对称总览.py` | `atlas/生成_五款非对称总览.py` | 五款 × 四列（左右母图/左右装配）总览图 | 主题名 → `design_01..05`；母图根 `composition_src`、交付根 `deliveries`、输出目录 `0i_design_0i`；布局/参数保留。 |
| `<archive>/<atlas_tools>/融合出图.py` | `atlas/融合出图.py` | 合成母图 → 主壳/帽檐分片、分层设计、PDF、装配图、单款 zip | 主题名 → `design_0i`；Notes 通用；归档路径 → `legacy/fusion_deliveries`；输出目录 `0i_design_0i`；打印/校验逻辑保留。 |
| `<archive>/<atlas_tools>/打包_五款头盔版画.py` | `atlas/打包_五款头盔版画.py` | 历史五款成品逐款/整体 zip 重打包与完备性校验 | `HELMET_WORKSPACE` + 中性占位（`legacy_delivery`、`0i_*`）；片数/版面/zip CRC/嵌套包校验逻辑保留；文件名按现有中文可读名保留。 |
| `<archive>/<atlas_tools>/生成_五款版画总览.py` | `atlas/生成_五款版画总览.py` | 旧版五款总览图（legacy 版式） | 历史主题/画面描述 → `legacy_design_0i` / `legacy iteration 0i`；归档根 `legacy_delivery`；配色/版式保留（非旧五款纹样配方）。 |
| `<archive>/<atlas_tools>/生成_五款版画帽檐套装.py` | `atlas/生成_五款版画帽檐套装.py` | 单个 1280×1024 帽檐母图 → 16 片帽檐套件 | 仅统一文件头与同目录导入路径；说明文案为通用打印/试贴技术说明；无旧内部目录名。 |
| `<archive>/<atlas_tools>/预览_版画主壳单侧连图.py` | `atlas/预览_版画主壳单侧连图.py` | 单侧 5:4 主壳母图 → 左右镜像试贴、核对图与厂家核对包 | 默认素材/输出路径改为 `legacy_design_01_*`（`review/legacy_design_01_主壳单侧母图5比4.png`、`review/legacy_design_01_主壳单侧连图试贴/`）；`HELMET_WORKSPACE` + 中性占位；逻辑保留。 |
| `<archive>/<atlas_tools>/绘制_五款独立帽檐伴生图.py` | `atlas/伴生纹样通用绘制框架.py`（公开改名） | 旧五款独立帽檐伴生纹样自包含生成器的**公开对应：通用绘制框架** | **框架公开、配方外置**：保留通用原语（`P`、`make_bg`、`poly`、`ellipse`、`line`、`curve`、`star`、`flower`、`arc`、`texture` 等）、op 解释器、合成/保存/DPI/CLI/错误处理与 schema；**不保留**原五套调色板值、坐标/控制点、图案 ops、样式名、纹理参数或输出名。这些全部从 `HELMET_PATTERN_SPEC_JSON` 私有 JSON 读取；未显式提供时默认用新写的公开中性示例 `examples/neutral_pattern_spec.json`，显式路径无效才 `SystemExit`，无旧默认样式。私有归档侧保存从原脚本提取的五套配方 JSON；公开框架+私有 spec 重建 5/5 输出与归档原脚本运行结果 SHA-256/逐像素一致。schema 见 README / 公开中性 spec。 |

### 3.4 `movable/` — 可动图层、局部补全、工作台（6 个原始脚本）

| 原归档占位路径 | 公开路径 | 原职责 | 脱敏 / 参数化说明 |
|---|---|---|---|
| `<archive>/<movable_ops>/01_整理蒙版.py` | `movable/01_整理蒙版.py` | 原始 SAM 蒙版 → 15 个最终元素蒙版 + QC 图 | JOBS → `design_0i` / `element_0j`；精修叙述通用化；QC 图名 `design_04_element_01_mask_review.jpg`；工作子目录 → `work/qa_images`；`HELMET_WORKSPACE` + `review/artwork_series/composition_src` 占位；算法保留。 |
| `<archive>/<movable_ops>/02_局部补全.py` | `movable/02_局部补全.py` | LaMa 整幅局部补全对照路线（后淘汰） | NAMES/TITLES → generic；去本机硬件型号与旧批次引用；统一文件头；工作目录 `work/qa_images`；`TEMP` 环境变量约定保留（非本机绝对路径）；权重/GPU/羽化合成逻辑保留。 |
| `<archive>/<movable_ops>/03_SD局部重绘.py` | `movable/03_SD局部重绘.py` | SD 1.5 Inpainting 局部重绘（采用路线） | 全部 `PROMPTS`/`NEG` 文本删除；`load_private_prompts()` 读取 `HELMET_PROMPTS_JSON`（`prompts`/`neg`，缺省空负向）或回退 `HELMET_PROMPT_FILE`（单一纯文本，negative 为空）；未设置即 `SystemExit`；工作目录 → `work/fill`、`work/qa_images`；降采样重绘 + 羽化回贴逻辑保留。 |
| `<archive>/<movable_ops>/04_生成可动资产.py` | `movable/04_生成可动资产.py` | 底图、15 个透明背景图层、蒙版、清单、质量指标与 QC 图 | NAMES/TITLES/ORDER → generic（保留层序映射）；id 解析 `element_0j`；输出根 → `work/staging/movable`；底层填充输入 → `work/fill`；QC → `work/qa_images`；`rights_note` 通用；`HELMET_WORKSPACE`；逐位约束/指标逻辑保留。 |
| `<archive>/<movable_ops>/05_构建工作台.py` | `movable/05_构建工作台.py` | 可动资产 + 工作台源码 → 单文件 HTML | 既有脱敏版保留；统一文件头；路径 → `work/staging`、`work/staging/movable`、`review/artwork_series/composition_src`、输出 `movable_workbench.html`；数据注册/打包结构不变。 |
| `<archive>/<movable_ops>/06_整合三维查看器.py` | `movable/06_整合三维查看器.py` | 旧查看器内嵌 200 张缩略图/兜底图换新，并接入工作台全屏浮层 | NAMES → `design_0i`；帮助文案具体元素举例 → 通用；路径 → `work/staging`、`work/qa_images`、`review/artwork_series/deliveries/三维查看器/...`；内嵌 JSON 替换/浮层脚本/状态暴露逻辑保留。 |

### 3.5 `release/` — 组装、r2 回归修正、自检与打样核对（5 个原始脚本）

| 原归档占位路径 | 公开路径 | 原职责 | 脱敏 / 参数化说明 |
|---|---|---|---|
| `<archive>/<movable_ops>/09_组装交付.py` | `release/09_组装交付.py` | 组装最终交付目录、导航、启动脚本、证据、验收报告、清单与 zip | `HELMET_WORKSPACE` + 中性占位（`artwork_series`、`deliveries`、`delivery_v1`、`ops/backup_v1`、`work/checks_final`、`work/qa_images`、`ops/release_notes.md`）；PRINT_DIRS/NAMES/LAYERS generic；导航/报告中的逐元素叙述、内部通过数、用户内容删除；报告通过数运行期汇总；组装/哈希/清单/zip 逻辑保留。 |
| `<archive>/<movable_ops>/11_重出r2.py` | `release/11_重出r2.py` | r2：在 design_05 上替换左母图并重出成品，重嵌查看器该款贴图/兜底图、总览、清单、归档 | NAMES generic；路径 → `delivery_v1`/`delivery_r2`、`artwork_series_delivery_v1/r2.zip`、`ops/backup_r1`、`work/fix_regression`、`work/fix_regression_regen/regen_v2`、`work/checks_r2`、`ops/regression_notes.md`、`ops/release_notes.md`；使用说明注入段落的私有交互引用/具体视觉元素/内部通过数改为通用回归修正说明；重出/重嵌/补丁/备份逻辑保留。 |
| `<archive>/<movable_ops>/12_收尾r2.py` | `release/12_收尾r2.py` | r2 收尾：对比证据图、通用回归修正说明、验收报告、清单、zip | 证据标签/说明/报告/清单改写为通用 "design_05 left-master regression fix"；删除私有交互引用、逐元素画面描述、硬编码对象哈希、内部通过数；`orig_hl5_sha256` 改运行期计算；路径 → `work/fix_regression`、`work/fix_regression_regen/regen_v2`、`work/checks_r2`、`delivery_v1`、`delivery_r2`、`movable/`；收尾/清单/zip 逻辑保留。 |
| `<archive>/<release_ops>/交付自检.py`（r2 副本） | `release/交付自检.py` | 成品交付包离线自检（标准库：清单哈希、PNG 规格、局部约束、入口、印刷结构、zip CRC） | PRINT_DIRS → `0i_design_0i`；路径 → `movable/`、`movable_workbench.html`、`artwork_series_delivery_r2.zip`；通用技术校验文案；逻辑保留。r1 与构建暂存副本不重复保留。 |
| `<archive>/<ops_tools>/核对出图.py` | `release/核对出图.py` | 只读核对打样 zip 与工程贴图/尺寸表 | 既有脱敏版保留；统一文件头；相对路径改为中性占位（`artwork_data/.../review`、通用目录词、数据文件 `atlas_specs.json`）；逻辑保留。 |

### 3.6 `blender/` — Blender 插件与 MCP 调用（2 个原始脚本）

| 原归档占位路径 | 公开路径 | 原职责 | 脱敏 / 参数化说明 |
|---|---|---|---|
| `<archive>/<ops_tools>/helmet_pic_addon.py` | `blender/helmet_pic_addon.py` | Blender 4.2+ 插件：贴图投影到选中面并实时调整 UV | `bl_info["author"]` → `blyatgu`；文件头统一为仓库首方 MITNC-1.0 声明；无其它私有值。 |
| `<archive>/<ops_tools>/blender_mcp_call.py` | `blender/blender_mcp_call.py` | 本地启动 `mcp-for-blender` 并调用工具/保存图片的异步客户端 | 硬编码用户目录 `uvx` → `HELMET_UVX` 或 PATH；项目内绝对输出路径 → `HELMET_MCP_OUT`（默认当前目录）；首方文件随仓库 MITNC-1.0；不打包第三方程序。 |

### 3.7 `tests/` — 生产期回归脚本（3 个原始脚本）

| 原归档占位路径 | 公开路径 | 原职责 | 脱敏 / 参数化说明 |
|---|---|---|---|
| `<archive>/<tests_ops>/test_issue05_fix.py` | `tests/test_issue05_fix.py` | design_05 左母图回归修正专项：文件级 diff、母图/查看器内嵌核对、SIFT 对比 | 私有截图硬编码路径 → `HELMET_FEEDBACK_SCREENSHOT`（未设置/无效在导入重依赖前 `SystemExit`）；截图只读不入库，不保存原路径/对象哈希；原始母图哈希 → 可选 `HELMET_ORIG_HL5_SHA256`；目录 → `delivery_v1`/`delivery_r2`/`composition_src`，工作目录 → `work/fix_regression`、`work/fix_regression_regen/regen_v2`、`work/checks_r2`；Chrome → `HELMET_CHROME`；文案改 "regression fixture/check"；逻辑保留。 |
| `<archive>/<tests_ops>/test_viewer_ui.py` | `tests/test_viewer_ui.py` | 查看器 + 内嵌工作台联动 + 旧版顶视对比的 Playwright 验收 | 硬编码路径 → `HELMET_WORKSPACE`（`ops/movable_ops`、`work/staging`、`artwork_series/deliveries/三维查看器/...`）、`HELMET_OLD_VIEWER`、`HELMET_CHROME`、`HELMET_TEST_ROOT/QA`；NAMES → `design_0i`；保留全部交互断言。 |
| `<archive>/<tests_ops>/test_workbench_ui.py` | `tests/test_workbench_ui.py` | 单文件工作台端到端 Playwright 验收 | 路径环境化同上；主题/元素标签 → `design_0i`/`element_0j`；工作台文件 → `movable_workbench.html`；截图名 `工作台_01_拖动element_01.png`、`工作台_01_隐藏element_02.png`（与 09 证据复制映射一致）；导出/布局文件名 `checks_export_01.png`、`checks_layout.json`；测试逻辑保留。 |

## 4. 重复副本与未单独纳入项

- **`交付自检.py`**：原归档三份（r1 成品、r2 成品、构建暂存副本；r1 与暂存副本逐字节相同，r2 为小改版）→ 公开仅保留 **r2 一份**。
- **入口 `.cmd`**：根目录与 `ops/backup_*`（占位名）下的入口包装/副本，以及工具目录下的 `多片连图.cmd`、`换图与出图.cmd`、`直接重出平面图.cmd` 等简单启动包装，均为 `09/11` 生成物或副本；未单独纳入。唯一含独立生成逻辑的包装 `运行_本地…版画.cmd` 已纳入并改名。
- **伴生纹样私有配方 JSON**：从归档原脚本提取的样式/调色板/ops/输出名保存在私有归档侧（不在公开树）；公开目录仅含通用绘制框架，不含原配方数据。
- **根目录导航 HTML、`.lnk`、旧 HTML、构建暂存物、QA 报告/截图/归档、模型权重、字体、贴图、STL/GLB/BLEND、PDF/PNG/SVG/DXF/zip** 等均不在公开范围；
- **原归档构建暂存目录下的其它生成物**不复制；
- 无遗漏的首方 Python 源码：38 个唯一原始 `.py` 全部有公开对应（37 脱敏源码 + 第 38 个框架/配方外置）。

## 5. 外置配置速查

| 配置 | 适用脚本 | 说明 |
|---|---|---|
| `HELMET_WORKSPACE` | composition、atlas、generation、movable、release、tests | 私有/临时工作区根（按 §2.1 中性占位布局）。未设置时回退仓库根，仅占位。 |
| `HELMET_ATLAS_DIR` | `export.py`、`groupmap.py`、`previewmap.py`、`出图_非对称.py`、`融合出图.py`、`生成_五款*总览.py` 等 project-scope atlas 脚本 | 可选；`HELMET_WORKSPACE` 为项目根时指向 shell 目录（含 `atlas_specs.json`/`连图数据`/`预览数据`/`templates`）；缺省保留原相对布局。`production_atlas`/`production_extras` 自动设置。 |
| `HELMET_MOVABLE_DIR` | movable 03/04/05/06 | 可选；重定向每次运行的 `masks/`、`work/` 数据与产物目录。 |
| `HELMET_FONT` / `HELMET_SD_MODEL` / `HELMET_INPAINT_BACKEND` | movable 03（`HELMET_FONT` 亦见 04） | 可选；字体覆盖、本地 SD 模型目录、`sd`/`deterministic` 后端。 |
| `HELMET_WORKBENCH_SRC` / `HELMET_VIEWER_FIXTURE` | movable 05 / 06 | 可选；工作台模板源目录与查看器整合测试 fixture HTML。 |
| `HELMET_PATTERN_SPEC_JSON` | `atlas/伴生纹样通用绘制框架.py` | 可选（或 `--spec`）。私有/自定义 spec JSON；schema `helmet-pattern-spec/1`。未提供时默认用公开中性 `examples/neutral_pattern_spec.json`；显式路径不存在/无效才 `SystemExit`。 |
| `HELMET_PATTERN_OUTPUT_DIR` | `atlas/伴生纹样通用绘制框架.py` | 可选输出根；缺省 `$HELMET_WORKSPACE/review/pattern_output/`（设工作区时）或 gitignored `examples/out/pattern_output/`。 |
| `HELMET_LEGACY_ART_GLOB` | `composition/融合母图.py` | 历史母图/构图稿 glob，默认 `legacy_design_*{name}.png`。 |
| `HELMET_PROMPTS_JSON` | `03_SD局部重绘.py`、`生成背景_MOSS.py`、`生成_legacy_design_01头盔版画.py` | 私有 JSON：`{"prompts": {"1": "..."}, "neg": {"1": "..."}}`；03 首选（`neg` 缺省为空），MOSS 可用，旧版取 design 1。 |
| `HELMET_PROMPT_FILE` | `03_SD局部重绘.py`、`生成背景_MOSS.py`、`生成_legacy_design_01头盔版画.py` | 单个纯文本 prompt；03/MOSS 应用于所有选中款（03 negative 为空），旧版脚本作为 design 1 prompt。 |
| `MOSS_IMAGE_REPO` / `MOSS_IMAGE_MODEL` | generation 脚本；cmd 用 `MOSS_IMAGE_REPO` | MOSS-Image 仓库与本地模型目录；默认仅 `<path-to-...>` 占位。 |
| `MOSS_IMAGE_PYTHON` | `运行_本地legacy_design_01版画.cmd` | MOSS 独立虚拟环境的 Python 可执行文件。 |
| `HELMET_OUTPUT_DIR` | `生成_legacy_design_01头盔版画.py` | 默认输出目录（缺省为工作区 `review/` 占位）。 |
| `HELMET_TEST_ROOT` / `HELMET_TEST_QA` | tests | 被测成品/构建目录与 QA 输出目录。 |
| `HELMET_FEEDBACK_SCREENSHOT` | `test_issue05_fix.py` | 私有回归截图路径（只读、不入库、不落路径/哈希）；必需。 |
| `HELMET_ORIG_HL5_SHA256` | `test_issue05_fix.py` | 可选的原始左母图期望哈希；未设置只记录运行期值。 |
| `HELMET_CHROME` / `HELMET_OLD_VIEWER` | UI tests | 可选 Chromium/Chrome 路径与旧版查看器 HTML 路径。 |
| `HELMET_UVX` / `HELMET_MCP_OUT` | `blender/blender_mcp_call.py` | `uvx` 路径（缺省查 PATH）与返回图片保存目录。 |

## 6. 其他说明

- 公开脚本/README 中所有原内部目录、记录、备份与交付目录名均已替换为中性占位名；原始归档与原件未被修改。
- 第 38 个原始脚本的公开对应为通用绘制框架，原五套视觉配方完整外置到私有归档侧的 `HELMET_PATTERN_SPEC_JSON`；**38 个唯一原始脚本全部有公开对应（37 脱敏源码 + 第 38 个框架公开、配方外置）**。
- 伴生纹样私有配方提取与重建验证结果保存在私有归档 `_audit`；公开树无该 JSON 数据。
- **全部首方文件（含 Blender 插件）按仓库 MITNC-1.0 提供**。更详细的运行/适配边界、schema 示例、可运行实现与依赖许可见 [`README.md`](README.md)。
