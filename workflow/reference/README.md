# 原始生产与交付源码（脱敏参考；核心/扩展链已在中性 fixture 上真实运行）

> 第一次来？先读 [根 README](../../README.md) 或 [文档索引](../../docs/README.md)。这里放的是原项目 38 个脚本的公开对应，用于核对流程和实现；真实头盔模型、展开数据和切分流程见 [`helmet_atlas/`](../../helmet_atlas/README.md)。

> **REFERENCE + NEUTRAL-FIXTURE RUNNABLE（30/38 已执行/smoke，8 个边界有测试）。** 本目录把私有归档的首方生产、交付与验收脚本**脱敏、参数化并改为中性占位布局**后纳入公开仓库，便于核对完整工作流与源码对应关系。除公开 `src/` 等价实现外，**原始脚本本身**已在中性 fixture 上真实运行并纳入测试：atlas 核心链（`出图_非对称.py`→`export.py`/`groupmap.py`/`previewmap.py`/`接缝过渡.py`、`batchsave.py`/`subset.py`）与 `examples/production_atlas.py`；movable 03/04/05/06 与 `examples/production_movable.py`；composition 5 + atlas 扩展（总览/融合/帽檐/预览/重打包）+ `studio.py` smoke + `01_整理蒙版.py` 与 `examples/production_extras.py`；release 链 `09→交付自检→11→12→核对出图` 与 `examples/production_release.py`。第 38 个绘制脚本公开为改名后的 `atlas/伴生纹样通用绘制框架.py`，默认用公开中性 `examples/neutral_pattern_spec.json` 开箱运行（`tests/test_pattern_framework.py`）。剩余 8 个为外部权重/私有截图/Blender/旧 UI 回归副本（`tests/test_reference_boundaries.py`）。本目录不随仓库附带任何原始素材、母图、模型权重、字体、私有截图或交付成品；真实头盔模型、展开/UV、模板与切分数据另按作者授权公开在 [`helmet_atlas/`](../../helmet_atlas/README.md)。

## 收录口径（重要）

- 原归档共有 **38 个唯一原始 Python 脚本**（40 个 `.py` 文件：三份 `交付自检.py` 中 r1 与构建暂存副本逐字节相同，r2 为小改版，按逻辑去重为 38 个）。
- **38 个唯一原始脚本全部有公开对应**：
  - **37 个**为脱敏/参数化后的源码（原逻辑结构保留；主题/元素/画面/路径等中性化）；
  - **第 38 个** 公开文件改名为 `伴生纹样通用绘制框架.py`（原归档基名只保留在 `SOURCE_MAP.md` 的映射列），为**通用程序化伴生纹样绘制框架**（框架公开、配方外置）：公开文件只包含 Drawing 原语、数据驱动的 op 解释器、合成/保存/CLI/错误处理与 schema；**不含**原五套调色板色值、原几何坐标或原图案 ops。原脚本的五套视觉配方全部外置为私有 `HELMET_PATTERN_SPEC_JSON` 参数（私有归档侧保存，不进入公开树）。未显式提供 spec 时，框架默认使用随仓库公开的**全新中性示例 spec** `examples/neutral_pattern_spec.json`（灰蓝色几何，仅 4 个中性 hex，与原配方无关），因此开箱即可运行；显式指定的 spec 不存在、JSON/字段非法或 op 不被支持时，以清晰的 `SystemExit` 退出且不写输出。
- 原归档的 **1 个生成包装 `.cmd`**（已改名、去历史主题名并参数化）也随目录公开。
- 因此本目录现为 **38 个 `.py` + 1 个 `.cmd` + `README.md` + `SOURCE_MAP.md` = 41 个文件**。38 个 `.py` 中 37 个是原始脚本脱敏源码，第 38 个是原绘制脚本的公开框架对应。逐文件映射（中性占位路径）见 [`SOURCE_MAP.md`](SOURCE_MAP.md)。

## 中性占位布局

原项目内部目录/记录名已从全部公开脚本、本 README 与 `SOURCE_MAP.md` 中移除，替换为下列中性占位名（仅用于保留脚本中的相对路径结构，不代表本仓库或真实磁盘目录）：

| 角色 | 中性占位 |
|---|---|
| 素材与工程根 | `<workspace>/artwork_data/custom_art/shell_atlas/` |
| 审查/预览根 | `.../shell_atlas/review/` |
| 作品系列/设计目录 | `.../review/artwork_series/`（设计目录 `0i_design_0i`；旧版目录 `0i_legacy_design_0i`） |
| 合成工作区 | `.../artwork_series/composition_src/`、`.../artwork_series/merge_workshop/` |
| 交付根与历史交付 | `.../artwork_series/deliveries/`、`legacy/`、`legacy_delivery/`、`fusion_deliveries/`、`delivery_v1/`、`delivery_r2/` |
| 维护/发布工作区 | `ops/movable_ops/`、`ops/backup_v1/`、`ops/backup_r1/`、`ops/release_notes.md`、`ops/regression_notes.md` |
| 模板与规格 | `templates/`、`atlas_specs.json`（中性占位） |
| 可动资产输出 | `movable/`（底图、透明图层、蒙版、数据 JSON、预览、说明） |
| 工作/构建子目录 | `work/staging/`、`work/fill/`、`work/checks_final/`、`work/checks_r2/`、`work/checks_*`、`work/fix_regression/`、`work/fix_regression_regen/regen_v2/`、`work/qa_images/` |
| 工作台产物 | `movable_workbench.html` |
| 伴生纹样框架默认输出根 | `review/pattern_output/`（可用 `HELMET_PATTERN_OUTPUT_DIR` / `--output-dir` 覆盖；具体输出名来自私有 spec 的 `output` 字段） |

这些名称是 **reference-only 占位**：脚本中的相对路径结构、模块导入关系与算法/参数保留，但公开副本不映射旧私有目录名，也不要求直接对私有原布局运行。若要在自己的私有工作区复跑，请按上表布置目录，或修改脚本中的路径常量。**不要**据此重命名或覆盖私有归档原件。

## 脱敏与内容边界

- **原创作内容与公开边界**：01 款主题名与未公开的原型名称、原 prompt / negative prompt、构图 brief、画面内容描述与取景说明不进入公开树；02–05 主题名已按作者授权公开在 `original_results/`（成品与预览）。参考代码中仍只保留通用的 `design_01..05`、`element_01..03`、`legacy_design_01..05` 标签；算法、坐标、蒙版、混合系数与调色参数保持。
- **第 38 个脚本的配方外置**：`伴生纹样通用绘制框架.py` 公开的是框架，不是旧五款配方。原五套样式名、调色板、全部绘制 ops、纹理随机参数与输出名仅存在于私有归档的私有 JSON 中；公开文件不含这些值，也不含任何旧默认样式；公开的 `examples/neutral_pattern_spec.json` 是本次新写的中性几何示例，仅用于开箱演示。验证时使用公开框架 + 私有 spec 重建**重新执行归档原脚本**得到的五款输出：**5/5 与该重跑输出 SHA-256 及逐像素完全一致**；私有归档旧交付目录残留的 01/03 PNG 与当前环境重跑输出不同，不是基线、不公开（详见 `SOURCE_MAP.md`）。
- **原私有 prompt 全部外置**：`03_SD局部重绘.py`、`生成背景_MOSS.py`、`生成_legacy_design_01头盔版画.py` 中不存在任何原私有 prompt/negative prompt 文本；运行时从仓库外读取，未设置时以清晰的 `SystemExit` 退出。公开树中的 `examples/demo_prompts.json` 是为公开中性合成示例新写的公开中性 prompt（非原私有 prompt，不属于本目录参考脚本的输入）。
- **本机环境清除**：本机绝对路径、用户目录、工具链/模型绝对路径、临时目录与旧内部记录路径全部删除或环境变量化（`HELMET_WORKSPACE`、`MOSS_IMAGE_*` 等）；仅保留 `C:/Windows/Fonts/...` 与 `WINDIR` 这类通用 Windows 系统位置，跨平台请自行替换为有 OFL 许可的字体。
- **私有回归材料**：`tests/test_issue05_fix.py` 的 SIFT 对比只从 `HELMET_FEEDBACK_SCREENSHOT` 读取私有回归截图；未设置或无效时直接 `SystemExit`（skip/error），不把原路径、对象哈希或图片副本写入仓库或报告。原始母图期望哈希改为可选 `HELMET_ORIG_HL5_SHA256`，源码不再硬编码资产哈希。
- **验收叙述通用化**：`09_组装交付.py`、`11_重出r2.py`、`12_收尾r2.py` 中与内部验收通过数、逐元素 QA、画面状态、私有交互记录相关的硬编码叙述全部移除或改为通用 "regression check / fix" 技术说明；验收报告中的通过数在运行时从测试 JSON 动态汇总。
- **没有私有资产**：本目录不含模型权重、字体、贴图、母图、PDF/SVG/DXF/PNG 成品、`.blend`/STL/GLB、zip、私有截图或旧记录；也不包含归档中的备份与一次性生成物。

> 原五款中的 02–05 原成品已按作者后续授权公开在 [`original_results/`](../../original_results/README.md) 与 Release 附件；01 款原作品、原创作 brief / prompt / 私有配方仍需另行授权后才会公开，本目录不替权利人作此决定。

## 环境变量与私有配置

所有"私有"输入都应放在仓库之外，由环境变量指向。公开的 `examples/production_{atlas,movable,extras,release}.py` 会自动创建临时中性工作区并传入所需环境变量，**克隆后即可运行**；手动直接执行依赖私有输入的脚本时，未设置环境变量会回退到仓库根占位或明确失败（prompt/私有截图/模型等），不会伪造私有数据。

| 变量 | 用途 / 适用脚本 | 说明 |
|---|---|---|
| `HELMET_WORKSPACE` | composition、atlas、generation、movable、release、tests | 私有/临时工作区根；内部按上节中性占位布局或脚本中的相对常量解析。缺省回退到仓库根，仅占位；production_* 运行器在临时目录设置它。 |
| `HELMET_ATLAS_DIR` | `export.py`、`groupmap.py`、`previewmap.py`、`出图_非对称.py`、`融合出图.py`、`生成_五款*总览.py` 等 project-scope atlas 脚本 | 可选；`HELMET_WORKSPACE` 为项目根时，用本变量指向 shell 目录（含 `atlas_specs.json`/`连图数据`/`预览数据`/`templates` 等）；缺省保留 `DATA=P, ROOT=P.parent`。`production_atlas`/`production_extras` 会自动设置。 |
| `HELMET_MOVABLE_DIR` | `movable/01_整理蒙版.py`、`03_SD局部重绘.py`、`04_生成可动资产.py`、`05_构建工作台.py`、`06_整合三维查看器.py` | 可选；重定向每次运行的 `masks/`、`masks_raw/`、`work/` 数据与产物目录（配合 `HELMET_WORKSPACE` 使用）。 |
| `HELMET_FONT` / `HELMET_SD_MODEL` / `HELMET_INPAINT_BACKEND` | `movable/03_SD局部重绘.py`（`HELMET_FONT` 亦见 `04`） | 可选；字体文件覆盖、本地 SD diffusers 模型目录、`sd`/`deterministic` 后端选择（详见脚本 docstring）。 |
| `HELMET_WORKBENCH_SRC` / `HELMET_VIEWER_FIXTURE` | `movable/05_构建工作台.py` / `06_整合三维查看器.py` | 可选；工作台模板源目录覆盖、查看器整合测试用的中性 fixture HTML 路径。 |
| `HELMET_PATTERN_SPEC_JSON` | `atlas/伴生纹样通用绘制框架.py` | 可选（或 CLI `--spec`）。私有伴生纹样 spec JSON 路径（schema 见下节）；**未提供时默认用公开中性 `examples/neutral_pattern_spec.json`**。显式路径不存在/无效时 `SystemExit`，不写输出。 |
| `HELMET_PATTERN_OUTPUT_DIR` | `atlas/伴生纹样通用绘制框架.py` | 可选输出根；缺省 `$HELMET_WORKSPACE/review/pattern_output/`（设 `HELMET_WORKSPACE` 时）或 gitignored `<repo>/examples/out/pattern_output/`。实际输出相对路径来自 spec 各 style 的 `output`。 |
| `HELMET_LEGACY_ART_GLOB` | `composition/融合母图.py` | 历史母图/构图稿的相对 glob，默认 `legacy_design_*{name}.png`。 |
| `HELMET_PROMPTS_JSON` | `03_SD局部重绘.py`（首选）、`生成背景_MOSS.py`、`生成_legacy_design_01头盔版画.py` | 私有 JSON 文件：`{"prompts": {"1": "...", ..., "5": "..."}, "neg": {"1": "...", ..., "5": "..."}}`。03 需要 `prompts`（`neg` 缺失的款按空负向处理）；MOSS 只需 `prompts`（键可为 `1..5` 或 `01..05`）；旧版单款脚本取 design 1 的 prompt（也可用单文件或 CLI）。 |
| `HELMET_PROMPT_FILE` | `03_SD局部重绘.py`、`生成背景_MOSS.py`、`生成_legacy_design_01头盔版画.py` | 单个 UTF-8 纯文本 prompt。03 与 MOSS 将同一 prompt 应用于当次所有选中款（03 的 negative 为空）；旧版单款脚本作为 design 1 prompt。 |
| `MOSS_IMAGE_REPO` | generation 脚本与 cmd 包装 | MOSS-Image 仓库根（脚本加入 `sys.path`；cmd 设置 `PYTHONPATH`）；默认仅 `<path-to-MOSS-Image>` 占位。 |
| `MOSS_IMAGE_MODEL` | `生成背景_MOSS.py`、`生成_legacy_design_01头盔版画.py` | 本地 MOSS-Image-SFT 模型目录；默认 `<path-to-MOSS-Image-SFT>` 占位。 |
| `MOSS_IMAGE_PYTHON` | `运行_本地legacy_design_01版画.cmd` | MOSS 独立虚拟环境的 Python 可执行文件；未设置时 cmd 给出说明并退出。 |
| `HELMET_OUTPUT_DIR` | `生成_legacy_design_01头盔版画.py` | 默认输出目录；缺省为工作区 `review/`。 |
| `HELMET_TEST_ROOT` / `HELMET_TEST_QA` | `tests/*` | 被测成品/构建目录与测试报告/截图输出目录。 |
| `HELMET_FEEDBACK_SCREENSHOT` | `tests/test_issue05_fix.py` | **必需**。私有回归截图路径；只读使用，未设置/无效则 `SystemExit`；不落路径/哈希。 |
| `HELMET_ORIG_HL5_SHA256` | `tests/test_issue05_fix.py` | 可选。原始左母图期望 SHA-256；未设置时只记录运行期当前值。 |
| `HELMET_CHROME` / `HELMET_OLD_VIEWER` | `tests/test_viewer_ui.py`、`tests/test_workbench_ui.py` | 可选。Chrome/Chromium 可执行文件（缺省用 Playwright 内置 Chromium）与基线查看器 HTML（仅作顶视对照）。 |
| `HELMET_UVX` / `HELMET_MCP_OUT` | `blender/blender_mcp_call.py` | `uvx` 可执行文件（缺省查 `PATH`）与返回图片保存目录（缺省当前目录）。 |

**未设置 prompt 时的行为**：`03_SD局部重绘.py`、`生成背景_MOSS.py`、`生成_legacy_design_01头盔版画.py` 在开始推理前检查并抛出 `SystemExit`，提示 `Creative prompts are not published; set HELMET_PROMPTS_JSON / HELMET_PROMPT_FILE ...`。私有输出目录里的元数据 JSON 会在运行时记录当次 prompt（属于运行期私有产物，不在仓库内）。

## 伴生纹样绘制框架（第 38 个原始脚本的公开对应）

`atlas/伴生纹样通用绘制框架.py` 是参数化后的通用绘制框架：包含 `P`（scale 坐标变换）、`make_bg`、`poly`、`ellipse`、`line`、`curve`、`star`、`flower`、`arc`、`texture` 等原语，以及数据驱动 op 解释器、合成、PNG 保存、DPI 设置、`--spec`/`--output-dir`/`--only` 命令行与错误处理。它**不包含旧五套调色板、旧坐标或旧 ops**，也没有默认样式。

### `HELMET_PATTERN_SPEC_JSON` / 公开中性示例 schema（`helmet-pattern-spec/1`）

公开中性示例的独立文件：[`examples/neutral_pattern_spec.json`](../../examples/neutral_pattern_spec.json)（`styles[0].id="neutral_demo"`，输出 `neutral_demo/pattern.png`；新写灰蓝几何，非原配方）。

```json
{
  "schema": "helmet-pattern-spec/1",
  "canvas": {
    "width": 160,
    "height": 120,
    "scale": 2,
    "dpi": [96, 96],
    "resample": "LANCZOS",
    "optimize": true
  },
  "styles": [
    {
      "id": "neutral_demo",
      "output": "neutral_demo/pattern.png",
      "background": "paper",
      "palette": {
        "paper": "#f5f5f4",
        "ink": "#3f4a56",
        "slate": "#8a99a8",
        "pale": "#c9d2db"
      },
      "ops": [
        {"op": "polygon", "points": [[10, 10], [150, 10], [150, 110], [10, 110]], "fill": "pale"},
        {"op": "ellipse", "box": [24, 24, 72, 96], "fill": "slate"},
        {"op": "arc", "box": [88, 24, 136, 72], "start": 170, "end": 350, "fill": "ink", "width": 2},
        {"op": "line", "points": [[24, 60], [136, 60]], "fill": "ink", "width": 2},
        {"op": "curve", "p0": [80, 80], "p1": [90, 50], "p2": [120, 50], "p3": [140, 80], "fill": "ink", "width": 2},
        {"op": "star", "x": 120, "y": 36, "r": 10, "fill": "ink"},
        {"op": "flower", "x": 40, "y": 88, "r": 12, "petal": "slate", "center": "paper", "rot": 0.2},
        {"op": "texture", "seed": 7, "colors": ["slate", "pale"], "count": 60, "margin": 5, "density": 0.5, "radii": [0.6, 1.0]}
      ]
    }
  ]
}
```

- **canvas**（全部字段必需，框架不内置旧画布尺寸/DPI）：`width`/`height` 为成品像素尺寸；`scale` 为设计单位到工作画布的倍率（工作画布 `width*scale` × `height*scale`，最后按 `resample` 缩回 `width`×`height`）；`dpi` 写入 PNG；`resample` 为 Pillow `Image.Resampling` 名称（如 `LANCZOS`）；`optimize` 为 PNG 优化开关。
- **styles[]**：`id` 唯一；`output` 是输出根下的相对路径（父目录自动创建）；`palette` 的值可为 `#rrggbb` 或 `[r,g,b]`；`background` 与各 op 的 `fill`/`outline`/`petal`/`center`/`colors` 可引用调色板键、十六进制字面量或 `[r,g,b]`（`fill`/`outline` 允许 `null`）；`ops` 按顺序执行。
- **支持的 op**（坐标为设计单位；省略的可选字段使用括号内默认值）：
  - `polygon`: `points`（≥3 个 `[x,y]`）、`fill`、`outline`（null）、`width`（1）
  - `ellipse`: `box`（`[x0,y0,x1,y1]`）、`fill`、`outline`（null）、`width`（1）
  - `line`: `points`（≥2 个 `[x,y]`）、`fill`、`width`（2）、`joint`（`"curve"`）
  - `curve`: `p0`、`p1`、`p2`、`p3`、`fill`、`width`（4）、`n`（100，采样 `n+1` 个点）
  - `star`: `x`、`y`、`r`、`fill`
  - `flower`: `x`、`y`、`r`、`petal`、`center`、`rot`（0，弧度；8 瓣）
  - `arc`: `box`、`start`、`end`（角度）、`fill`、`width`（1）
  - `texture`: `seed`（整数）、`colors`（颜色数组，非空）、`count`（正整数）、`margin`、`density`（0–1）、`radii`（非空数组）；在 `[margin, width-margin] × [margin, height-margin]` 上按 seed 确定性采样，`density` 比例的候选位置绘制小椭圆。
- **运行**：`python -B -X utf8 workflow/reference/atlas/伴生纹样通用绘制框架.py --output-dir examples/out/pattern_output`（未设 `--spec`/`HELMET_PATTERN_SPEC_JSON` 时自动使用公开中性示例，生成 160×120 PNG；`--only neutral_demo` 可选）；或 `HELMET_PATTERN_SPEC_JSON=/private/spec.json python -B -X utf8 workflow/reference/atlas/伴生纹样通用绘制框架.py --output-dir /tmp/pattern_out`。显式 spec 路径不存在、JSON/schema/字段/颜色/op 非法时均以清晰 `SystemExit` 报错且不创建输出目录。测试：`tests/test_pattern_framework.py`（2 项，开箱/确定性/非法 spec 均验）。
- 私有归档中保存了从原脚本提取的完整五套配方 JSON（样式、调色板、全部 ops 与原输出名）；它与公开框架配合可重建**归档原脚本重跑的五款输出**，**5/5 的 SHA-256 与逐像素对比一致**（旧交付残留 01/03 PNG 不是基线、不公开）；该 JSON 不进入公开树。

## 文件索引

### `composition/` — 母图合成、预览与融合核验（5 个）

| 文件 | 原用途 | 说明 |
|---|---|---|
| `融合母图.py` | 由原始素材切片、蒙版与混合参数生成 2000×1600 单侧/左右合成母图 | 素材索引、混合坐标保留；历史素材 glob 改 `legacy_design_*`；`HELMET_WORKSPACE`。 |
| `非对称构图.py` | 02–05 独立左右母图的逐款合成配方 | 画面/取景注释改为通用混合、色阶、图层说明；坐标与系数不变。 |
| `融合预览.py` | 合成母图到分片预览的渲染与总览 JPG | 仅写预览；逻辑保留。 |
| `非对称映射.py` | 非对称视图底图映射与四视角预览 | 依赖 `融合母图.pic` 与 `groupmap.fields`；逻辑保留。 |
| `融合核验.py` | 分片数量/镜像/透明蒙版/PDF 图像数校验、zip 打包与总览 | 说明文字与逐款 notes 通用化；校验与打包逻辑保留。 |

### `generation/` — 文本生图原型（2 个 Python + 1 个 cmd）

| 文件 | 原用途 | 说明 |
|---|---|---|
| `生成背景_MOSS.py` | 本地 MOSS-Image-SFT 生成五款整幅背景（旧路线，后被 SD 局部重绘取代） | 删除内置 prompt；从 `HELMET_PROMPTS_JSON` 或 `HELMET_PROMPT_FILE` 读取；`MOSS_IMAGE_REPO/MODEL`。 |
| `生成_legacy_design_01头盔版画.py` | 旧版本地 MOSS 单款版画实验脚本（历史原型，逻辑保留） | 公开文件名与默认输出改为 `legacy_design_01`；内置 prompt 删除，改由 `--prompt-file` / `HELMET_PROMPT_FILE` / `HELMET_PROMPTS_JSON` 提供。 |
| `运行_本地legacy_design_01版画.cmd` | 上述脚本的启动包装 | 无绝对路径；要求 `MOSS_IMAGE_PYTHON`、`MOSS_IMAGE_REPO`；调用重命名后的脚本。 |

### `atlas/` — UV 映射、分片、刀线、打印/打样、旧版资料与纹样框架（15 个）

| 文件 | 原用途 / 说明 |
|---|---|
| `groupmap.py` | 由私有坐标/采样场计算每片的三维坐标、UV 与局部映射；真实 `x` 也用于中缝融合 |
| `export.py` | 分片裁切、透明分片、SVG/DXF 刀线、分层 SVG、试贴/出血 PDF、装配图、尺寸表（ReportLab） |
| `previewmap.py` | 贴图到装配预览的映射与绘制 |
| `studio.py` | Tkinter 换图/取景/出图 GUI（单片与多片） |
| `subset.py` | 仅导出所选分片的出图模板 |
| `batchsave.py` | 批量保存、备份与撤销 |
| `出图_非对称.py` | 五款成品生产入口：母图 → 分片、中缝过渡、透明分片、刀线、分层设计、PDF、装配图、单款/完整 zip（PDF 页数改用纯标准库校验；PyMuPDF 已移除；可在 `examples/production_atlas.py` 中性 fixture 上真实运行） |
| `接缝过渡.py` | C1 中缝融合原版：真实三维 `x` 场，±20 mm 镜像交叉淡化；公开核心实现为 `src/helmet_art/seam.py` |
| `生成_五款非对称总览.py` | 五款 × 四列（左右母图、左右装配）总览图 |
| `融合出图.py` | 合成母图 → 主壳/帽檐分片、矢量/PDF、分层设计、装配预览、单款 zip |
| `生成_五款版画总览.py` | 旧版五款总览图（legacy 版式；主题/描述 → `legacy_design_0i`） |
| `打包_五款头盔版画.py` | 历史五款成品逐款/整体 zip 重打包与完备性校验 |
| `生成_五款版画帽檐套装.py` | 单个 1280×1024 帽檐母图 → 16 片帽檐套件（试贴/印刷 PDF、刀线、分层） |
| `预览_版画主壳单侧连图.py` | 单侧 5:4 主壳母图 → 左右镜像试贴、核对图与厂家核对包 |
| **`伴生纹样通用绘制框架.py`** | **第 38 个原始脚本的公开对应：通用程序化伴生纹样绘制框架（框架公开、原视觉配方外置到私有 `HELMET_PATTERN_SPEC_JSON`；无旧配色/坐标/图案）**。见上节 schema。 |

### `movable/` — 局部补全、可动图层与工作台（6 个）

| 文件 | 原用途 | 公开可运行对应 |
|---|---|---|
| `01_整理蒙版.py` | 原始 SAM 蒙版 → 15 个最终元素蒙版（最大连通域、内部填洞、3×3 闭运算）及 QC 图 | 概念对应 `src/helmet_art/movable.py` 的蒙版校验；不随库提供 SAM 原始输出 |
| `02_局部补全.py` | LaMa（`big-lama.pt`）整幅局部补全对照路线（后因发糊/残影淘汰）；标签通用化 | 无（需权重/GPU）；合成示例见 `examples/` |
| `03_SD局部重绘.py` | 采用路线：SD 1.5 Inpainting 局部重绘 + 仅编辑区内羽化回贴；prompt 外置 `HELMET_PROMPTS_JSON`（或 `HELMET_PROMPT_FILE` 单文本回退） | 无（需权重/GPU/私有 prompt）；合成公式与约束见 `docs/workflow.md` |
| `04_生成可动资产.py` | 底图、15 个透明背景图层、蒙版、图层清单、质量指标与质检图 | 通用资产构建部分见 `src/helmet_art/movable.py`、`examples/build_demo.py` |
| `05_构建工作台.py` | 可动资产 + 工作台源码 → 单文件 HTML（原版写死旧目录） | 泛化的 `src/helmet_art/workbench.py` + `web/workbench/` |
| `06_整合三维查看器.py` | 旧查看器 200 张内嵌缩略图/15 张兜底装配图换新，接入工作台全屏浮层与 `?design=0x` | 无（依赖私有查看器 HTML 与素材） |

### `release/` — 组装、回归修正、自检与打样核对（5 个）

| 文件 | 原用途 |
|---|---|
| `09_组装交付.py` | 组装最终交付目录、导航、根入口脚本、证据图、验收报告、清单与 zip（报告通过数运行期汇总） |
| `11_重出r2.py` | r2：在 design_05 上重建左母图并重出成品，重嵌查看器该款贴图/兜底图、总览、清单与归档 |
| `12_收尾r2.py` | r2 收尾：前后对比证据图、通用回归修正说明、验收报告、清单与 zip |
| `交付自检.py` | 成品交付包离线自检（仅标准库：逐文件哈希/规格、局部约束、入口自包含、印刷结构、zip CRC）；保留 r2 版 |
| `核对出图.py` | 只读核对原厂打样 zip 与工程贴图/尺寸表（Windows `os.startfile`、Tkinter；需原目录布局） |

### `blender/` — Blender 插件与 MCP 调用（2 个 Python）

| 文件 | 原用途 | 许可 |
|---|---|---|
| `helmet_pic_addon.py` | Blender 4.2+ 插件：把贴图投影到选中面，支持缩放/伸缩/偏移/旋转并实时更新 UV；`author` 统一为 `blyatgu` | 首方原件，随仓库 **MITNC-1.0** |
| `blender_mcp_call.py` | 经 `uvx mcp-for-blender` 启动外部 MCP 服务并调用工具/保存返回图片的客户端封装 | 首方原件，随仓库 **MITNC-1.0**；不打包第三方程序 |

### `tests/` — 生产期回归脚本（3 个，不在本仓库 CI 执行）

| 文件 | 原用途 |
|---|---|
| `test_issue05_fix.py` | design_05 左母图回归修正专项：文件级 diff、母图/查看器内嵌核对；`HELMET_FEEDBACK_SCREENSHOT` 进行 SIFT 对比（未设置即 skip/error） |
| `test_viewer_ui.py` | 查看器 + 内嵌工作台联动 + 旧版顶视对比（Playwright） |
| `test_workbench_ui.py` | 单文件工作台端到端检查：五款切换、显隐、拖动、缩放/旋转、原图对照、导出、布局与响应式（Playwright） |

### 其他文件

| 文件 | 说明 |
|---|---|
| [`SOURCE_MAP.md`](SOURCE_MAP.md) | 中性占位归档路径 → 公开路径映射、逐文件脱敏/外置说明、第 38 个脚本的框架/配方说明、重复副本处理 |
| `README.md` | 本说明 |

## 适配与运行说明（中性 fixture 可运行 + 私有输入边界）

- **运行方式**：① 中性 fixture 运行器——`python examples/production_atlas.py`（atlas 核心，~14 s）、`production_movable.py`（03–06，deterministic ~22 s / real SD ~99 s）、`production_extras.py`（composition/总览/融合/打包/studio smoke/01，~53 s；`--with-mapping` +5 款，~60 s）、`production_release.py`（09→自检→11→12→核对，~63 s）都会在临时目录生成全新可再分发中性输入并**真实执行本目录原始脚本**；测试分别 12/13/11/10 项。② 第 38 个框架——`python workflow/reference/atlas/伴生纹样通用绘制框架.py --output-dir <dir>` 默认用公开中性 `examples/neutral_pattern_spec.json` 开箱运行（`--spec`/`HELMET_PATTERN_SPEC_JSON` 可传私有/自定义 spec）。③ 真实私有数据/模型/GUI——需要**有明确授权**的素材、权重、几何、Blender 或显示环境，并按上节占位布局布置；`HELMET_WORKSPACE` 可指向你的私有工作区。真实头盔模型、展开/UV、模板、映射数据已按作者授权公开在 `helmet_atlas/`；02–05 原成品与预览已公开在 `original_results/` 与 Release 附件。01 款原美术、原 prompt/配方、旧查看器、私有 QA、模型权重与上游“扫描→分片→展开数据”构建脚本仍不公开；本目录自身不含这些私有素材。
- **目录命名已通用化**：成品设计目录为 `0i_design_0i`（如 `01_design_01`）；旧版历史图目录为 `0i_legacy_design_0i`；遮罩与图层使用 `element_01..03`。遮罩路径为 `masks/0i/element_0j_mask.png`（相对 movable 工作目录）；可动资产输出目录为 `movable/`（底图、透明图层、蒙版、数据 JSON、预览）。
- **模块关系**：`composition/` 内部相互导入并从 `atlas/` 导入 `export`、`groupmap`、`previewmap`；`atlas/融合出图.py` 依赖 `composition/融合预览.py`；`atlas/生成_五款非对称总览.py`、`09/11` 会以文件路径动态加载其它脚本；重排目录后已用 `sys.path` 补齐同组模块位置，但仍需私有数据与对应依赖。
- **完整链路**：`01_整理蒙版` → `03_SD局部重绘` → `04_生成可动资产` → `05_构建工作台` → `06_整合三维查看器` → `09_组装交付` → 两套 `tests/` → `09 --finalize`；`11_重出r2` → 两套 `tests/` + `test_issue05_fix` → `12_收尾r2`。各阶段输入/输出路径使用中性占位名，由环境变量/占位工作区决定。
- **伴生纹样框架**：公开文件改名 `atlas/伴生纹样通用绘制框架.py`；独立运行只需 Pillow + spec JSON；未显式给 spec 时默认使用公开新写中性 `examples/neutral_pattern_spec.json`（灰蓝几何，非旧配方；仅 4 个中性 hex），显式无效 spec 才 `SystemExit`。私有五套配方 JSON 保存在私有归档，不随公开仓库分发；私有框架+私有 spec 重建归档原脚本重跑输出 5/5 一致。
- **字体**：atlas 链在缺少 Windows 微软雅黑/黑体时自动回退 ReportLab 内置 CID `STSong-Light`（Linux CI 可跑，不下载/不打包字体）；`studio.py` 的 tkinter 为可选导入（无 Tk/无显示时模块仍可导入，`Studio` 构造跳过并记录原因）；`融合核验`/`生成_五款*总览` 缺 CJK 字体时回退 Pillow 默认字体/ASCII 标签；原 `融合预览.py` 的 Arial 路径经 `pm._font()` 回退。仍可用 `HELMET_FONT` / 系统字体覆盖。
- **测试覆盖范围（117 项总计）**：`tests/test_production_atlas.py`（12）真实执行原 atlas 核心 7 脚本；`tests/test_production_movable.py`（13，含 1 项默认 skip 的真实 SD opt-in）真实执行原 03/04/05/06；`tests/test_production_extras.py`（11）真实执行原 composition 5（非对称映射默认测 design 1，`--with-mapping` 全 5）、atlas 扩展 6、movable/01、studio smoke；`tests/test_production_release.py`（10）真实执行原 09/交付自检/11/12/核对出图；`tests/test_pattern_framework.py`（2）验证第 38 框架公开中性 spec 开箱/非法 spec；`tests/test_reference_boundaries.py`（3）验证 03/MOSS 无私有 prompt 失败关闭、私有截图回归失败关闭、LaMa `02 --help`、Blender 编译/MITNC 头、全部参考脚本零 PyMuPDF 导入。剩余 8 个边界见 [`docs/demo.md`](../../docs/demo.md) 第 5.5 节。全部 38 个 `.py` 通过 `py_compile`。

## 可运行实现（本仓库真正可执行的部分）

| 原脚本能力 | 公开可运行实现 |
|---|---|
| `出图_非对称.py`→`export.py`/`groupmap.py`/`previewmap.py`/`接缝过渡.py`（真实 UV/分片/刀线/PDF/C1） | 原脚本**真实运行**：`examples/production_atlas.py` + `examples/production/atlas_fixture.py` + `tests/test_production_atlas.py`（中性 40 片 3D 面/fixture，不含旧几何） |
| `03_SD局部重绘.py`→`04_生成可动资产.py`→`05_构建工作台.py`→`06_整合三维查看器.py` | 原脚本**真实运行**：`examples/production_movable.py` + `examples/production/viewer_fixture.html` + `tests/test_production_movable.py`（SD 后端可用真实权重或确定性 CPU 后端；06 使用中性 2D fixture） |
| composition `融合母图/非对称构图/融合预览/融合核验`（+`非对称映射`）与 atlas 扩展（`生成_五款非对称总览`、`融合出图`、`生成_五款版画总览`、`生成_五款版画帽檐套装`、`预览_版画主壳单侧连图`、`打包_五款头盔版画`）+ `studio.py` smoke + `movable/01_整理蒙版.py` | 原脚本**真实运行**：`examples/production_extras.py` + `examples/production/extras_fixture.py` + `tests/test_production_extras.py`（全新 AST 源图/母图/蒙版；无旧配方；缺字体回退；`studio` 仅 smoke） |
| `09_组装交付.py`→`交付自检.py`→`11_重出r2.py`→`12_收尾r2.py`→`核对出图.py` | 原脚本**真实运行**：`examples/production_release.py` + `examples/production/release_fixture.py` + `tests/test_production_release.py`（V1/R2 清单与 zip、自检、重出 05、收尾证据、篡改负向；中性模拟 r2 05 回归） |
| `绘制...伴生纹样` 第 38 脚本 | 公开改名 `atlas/伴生纹样通用绘制框架.py`：默认公开中性 spec `examples/neutral_pattern_spec.json` 开箱生成 160×120 PNG；8 类 op、确定性、非法 spec 干净失败；`tests/test_pattern_framework.py` |
| `接缝过渡.py`（真实三维 x 坐标的 C1 中缝融合） | [`src/helmet_art/seam.py`](../../src/helmet_art/seam.py) + [`examples/seam_demo.py`](../../examples/seam_demo.py) |
| `01/04` 蒙版整理与透明图层构建（通用部分） | 原脚本 `04` 已由 production_movable 真实运行；独立通用实现见 [`src/helmet_art/movable.py`](../../src/helmet_art/movable.py) + [`examples/build_demo.py`](../../examples/build_demo.py) |
| `05_构建工作台.py`（单文件打包） | [`src/helmet_art/workbench.py`](../../src/helmet_art/workbench.py) + [`web/workbench/`](../../web/workbench/) |
| 端到端可跑示例（原创合成素材 → **真实 SD1.5 局部重绘** → 图层/清单 → 离线工作台 → 查看器 → 发布回滚） | [`examples/build_demo.py`](../../examples/build_demo.py)、[`examples/demo/`](../../examples/demo/)、[`examples/demo_prompts.json`](../../examples/demo_prompts.json)（公开中性 prompt；权重不随仓库分发） |
| 原工作流与数据契约说明 | [`docs/workflow.md`](../../docs/workflow.md)、[`docs/data-contracts.md`](../../docs/data-contracts.md) |

## 依赖与许可提示

本目录脚本**不在** `requirements.txt` 中，也不随仓库附带依赖；如需运行请自行安装并遵守各自许可：

- Pillow（HPND/MIT-CMU）、NumPy（BSD-3）、OpenCV（Apache-2.0）——核心与多数绘图/校验脚本（`伴生纹样通用绘制框架.py` 仅需 Pillow + 标准库）；
- ReportLab（BSD-3）——`export.py`、`atlas/` 下 PDF 生成；
- **PyMuPDF / `fitz`**——**本目录全部参考脚本已移除/不导入**（`出图_非对称.py`、`融合出图.py`、`打包_五款头盔版画.py`、`composition/融合核验.py` 等的 PDF 页数/MediaBox/图像数校验改为纯标准库 + Pillow）；`tests/test_reference_boundaries.py` 断言参考脚本零 `import fitz`。公开核心同样不导入（可选第三方，不随仓库分发）。
- Torch（BSD-3）、diffusers（Apache-2.0）、SD 1.5 Inpainting 权重（CreativeML OpenRAIL-M）——`SD15InpaintProvider`/`03_SD局部重绘.py` 真实 SD 路线所需，权重不随仓库提供；`examples/demo_prompts.json` 是公开中性 prompt，`production_movable.py` 另有自己生成的中性 prompt；LaMa/MOSS 等仅历史参考；详见 [`THIRD_PARTY_NOTICES.md`](../../THIRD_PARTY_NOTICES.md) 与 [`docs/privacy-and-licensing.md`](../../docs/privacy-and-licensing.md)；
- Tkinter（Tcl/Tk 许可，可选）——`studio.py`、`核对出图.py`；`studio.py` 无 Tk/无显示时模块仍可导入、`crop()` 可用，GUI 构造在测试中自动 skip。
- Playwright（Apache-2.0）——`tests/` 下 UI 回归；
- Windows 字体（微软雅黑/黑体/Arial）——脚本只引用系统字体位置，不随仓库分发；跨平台运行需替换为有 OFL 许可的字体；
- `blender_mcp_call.py` 调用的 `mcp-for-blender` 为外部第三方程序，不随仓库分发；本目录**全部首方文件**（含 `blender/helmet_pic_addon.py`）与仓库其余首方代码均按 **MITNC-1.0** 提供。

## 未包含的原文件 / 资产

- 原始素材、母图、贴图、私有 SAM 蒙版与中间结果、模型权重、字体、私有查看器 HTML、`.blend`/STL/GLB、PDF/PNG/SVG/DXF/zip 成品与所有 QA 截图/报告/旧验收记录；
- **伴生纹样的私有配方 JSON 与旧配方数据**：仅保存在私有归档，不进入公开树；公开树只含通用框架，不含原配色、坐标、ops 或输出名；
- 根目录 `00_项目导航.html`、各启动 `.cmd` 与 `.lnk` 快捷方式（入口包装，非首方核心源码；见 `SOURCE_MAP.md` §4）；
- 归档中的备份副本、`work/` 下一次性生成物、`ops/backup_*` 与历史记录原文；
- 旧版 `交付自检.py` 的 r1 与构建暂存副本（内容与 r2 相近，仅保留 r2 一份）。

若你持有这些资产的合法授权并希望公开，请先在独立仓库/分支完成授权核对与脱敏，再按本仓库的 [`scripts/check_public_release.py`](../../scripts/check_public_release.py) 检查；不要将原件直接加入本仓库。
