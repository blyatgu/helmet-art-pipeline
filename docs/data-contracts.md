# 数据契约

> 第一次来？先读 [根 README](../README.md) 或 [文档索引](README.md)。这篇是 JSON 字段和各阶段接口的技术参考，写脚本或排查数据时再看。

本文描述公开可运行核心（`src/helmet_art/` 的 8 个模块）的输入/输出数据格式：构图 masters、中性分片/中缝 atlas、局部补全报告、可动资产 manifest/quality、工作台/查看器运行时数据、发布清单/归档/回滚报告与端到端 pipeline 报告。原始生产脚本的中间目录与旧 `assets_manifest.json` 格式并不完全相同；要复用参考脚本（`workflow/reference/`）请按此处 schema 适配，或直接使用本仓库核心函数。

## 1. 设计输入：`build_movable_assets(designs, out_dir, ...)`

`designs` 为设计字典序列，每项：

| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `id` | str | ✅ | ASCII 标识（`[A-Za-z0-9][A-Za-z0-9_-]*`），用于文件名、图层 id 前缀、z 排序；如 `"01"` |
| `slug` | str | 建议 | ASCII 文件名 slug；缺省 `design_<id>`；同一批次唯一 |
| `name` | str | 建议 | 展示名（可为任意 Unicode，如 `Sunrise Ridge`） |
| `original` | RGB 数组 / PIL / 路径 | ✅ | 原始合成图，HxWx3 uint8（或可转换 RGB） |
| `base` | 同上 | ✅ | 局部补全后的底图，与 `original` 同形状 |
| `layers` | list[dict] | ✅ | 每个可动元素一项，见下 |
| `dilate_px` | int | 否 | 局部编辑区相对蒙版并集的外扩像素，默认 10 |
| `title_zh` / `tagline` / `palette` | 任意 | 否 | 原样写入 manifest（展示/元数据用） |
| `notes` | str | 否 | 原样写入 manifest |

`layers[]`：

| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `title` | str | ✅ | 图层标题（任意 Unicode；同一设计内唯一） |
| `mask` | 2D bool/uint8 数组 / 单通道图路径 | ✅ | 二值蒙版；数组按 `>127` 或 `>0`（bool/float 规则见源码）二值化；非空 |
| `index` | int | 否 | ≥1；缺省按列表位置 1..n；同一设计内唯一；决定图层 id 后缀 `NN` |
| `z` | int | 否 | 叠放次序，小在下、大在上；缺省按列表位置；同一设计内唯一；会按排序归一化为 `0..n-1` |

约束：

- 所有设计共享 `canvas=(W,H)`（默认 `(2000,1600)`；传 `None` 不检查尺寸并让 manifest `canvas` 为 `null`）；
- `original`/`base`/所有蒙版形状一致；
- `base` 只允许在 `edit = dilate(union(masks), dilate_px)` 内与 `original` 不同，否则抛 `QualityConstraintError`；
- 至少一个图层，且每个蒙版非空、至少能保留 alpha>0 的像素。

## 2. 输出文件树

```text
out_dir/
├─ original/<slug>.png               (write_original=True；只有原项目对照需要的原始图)
├─ base/<slug>_base.png
├─ layers/<id>/<id>-<index>.png      RGBA，按 alpha>0 紧密裁剪
├─ masks/<id>/<id>-<index>_mask.png  8-bit 灰度，0/255
├─ preview/transparent_layers_overview.jpg
└─ data/
   ├─ manifest.json
   └─ quality.json
```

- PNG 写入 DPI 300（仅元数据；尺寸真值以像素为准）。
- `write_original=False` 时不写 `original/`；manifest 的 `original_file`/`original_sha256` 为 `null`，此时 `build_workbench` 会报错（它需要原图作对照）。
- 重建时会原地覆盖同名文件；若设计/层数变化，清理旧目录后重建更干净。

## 3. `data/manifest.json`（schema `helmet-movable-assets/1`）

示例（截断）：

```json
{
  "schema": "helmet-movable-assets/1",
  "generated": "2026-12-22",
  "canvas": [2000, 1600],
  "license_note": "First-party code and synthetic demo assets; see LICENSE and docs/privacy-and-licensing.md.",
  "designs": [
    {
      "id": "01",
      "slug": "sunrise_ridge",
      "name": "Sunrise Ridge",
      "title_zh": "晨曦山脊",
      "tagline": "A warm retro sunrise over layered mountains, a striped balloon and a camper van.",
      "original_file": "original/sunrise_ridge.png",
      "original_sha256": "…",
      "base": {
        "file": "base/sunrise_ridge_base.png",
        "sha256": "…",
        "dilate_px": 10,
        "edit_region_px": 444050,
        "changed_px": 425923,
        "element_mask_px_unchanged": 81,
        "edit_bbox_xyxy": [362, 245, 1715, 1456]
      },
      "mask_files": { "01-01": "masks/01/01-01_mask.png", "01-02": "…" },
      "layer_order": ["Morning Sun", "Hot-air Balloon", "Retro Camper Van"],
      "layers": [
        {
          "id": "01-01",
          "index": 1,
          "title": "Morning Sun",
          "z": 0,
          "file": "layers/01/01-01.png",
          "size_px": [530, 530],
          "crop_xyxy": [1175, 255, 1705, 785],
          "center_px": [1440.0, 520.0],
          "center_norm": [0.72, 0.325],
          "bbox_xyxy": [1175, 255, 1705, 785],
          "mask_area_px": 161122,
          "default": { "x": 0.72, "y": 0.325, "scale": 1.0, "rot": 0.0, "visible": true }
        }
      ]
    }
  ]
}
```

字段说明：

| 字段 | 说明 |
|---|---|
| `id` / `slug` / `name` | 与输入一致；`slug` 用于文件名 |
| `layer_order` | 按 z 升序（下→上）的标题列表 |
| `layers[].id` | `<design id>-<layer index:02d>`；同一设计唯一 |
| `size_px` | `[宽, 高]`，透明 PNG 裁剪尺寸 = `crop_xyxy` 的宽高 |
| `crop_xyxy` | `[x0, y0, x1, y1]`，左闭右开像素框，相对 2000×1600 原图 |
| `center_px` / `center_norm` | 裁剪框中心的像素与归一化坐标；`center_norm = center_px / [W,H]` |
| `bbox_xyxy` | 原始蒙版非零区域的包围盒（可能比透明层裁剪框略小，因为羽化向外） |
| `mask_area_px` | 原始蒙版像素数 |
| `default` | 工作台/PS 的默认构图：`x,y` 为中心归一化坐标，`scale=1` 为原始像素尺寸，`rot=0°`，`visible=true` |
| `base.edit_bbox_xyxy` | 局部编辑区 `E` 的包围盒 |
| `base.changed_px` | `base != original` 的像素数（必须全在 E 内） |
| `base.element_mask_px_unchanged` | 蒙版并集内、底图与原始图相同的像素数（越小说明补全改动越多） |

### 坐标与还原规则

- 工作台画布逻辑尺寸 `W×H`（默认 2000×1600）。图层记录 `size_px=[w,h]` 与默认中心 `(x*W, y*H)`；在 Canvas 中依次 `translate(x*W, y*H)`、`rotate(rot*π/180)`、`scale(scale, scale)` 后，在局部坐标 `(-w/2, -h/2, w, h)` 绘制该图层（即图像中心对齐构图中心）；工作台显示与 PNG 导出使用同一变换。
- 默认布局 = `x=center_norm[0], y=center_norm[1], scale=1, rot=0, visible=true`；按 `z` 升序叠在 `base` 上。
- 在 Photoshop/Illustrator 中还原：新建 `W×H` 画布 → 放入 `base` → 每个透明 PNG 以自身中心对齐 `center_px`，`scale=1`、`rot=0`，图层顺序同 `layer_order`。

## 4. `data/quality.json`（schema `helmet-movable-quality/1`）

结构：

```json
{
  "schema": "helmet-movable-quality/1",
  "generated": "2026-12-22",
  "constraints": { "…": "文本说明" },
  "designs": {
    "01": {
      "name": "Sunrise Ridge",
      "slug": "sunrise_ridge",
      "dilate_px": 10,
      "union_px": 375397,
      "edit_region_px": 444050,
      "changed_px_total": 425923,
      "changed_outside_edit_px": 0,
      "element_mask_px_unchanged": 81,
      "element_masks": { "Morning Sun": { "area_px": 161122, "coverage_pct": 5.035, "bbox_xyxy": [1175, 255, 1705, 785] } },
      "reconstruction_at_default": {
        "mae_rgb_all": 0.2181,
        "rmse_rgb_all": 2.9833,
        "psnr_db_all": 38.64,
        "mae_rgb_inside_union": 0.6479,
        "psnr_db_inside_union": 33.68,
        "max_abs_diff": 168,
        "pixels_diff_gt10": 23995,
        "pixels_diff_gt20": 16563,
        "outside_union_vs_base_changed": 0,
        "opaque_px": 361099,
        "opaque_px_changed_vs_orig": 0,
        "note": "…"
      },
      "layer_sizes": { "Morning Sun": [530, 530], "…": ["…"] }
    }
  }
}
```

（上例取本次构建的 design 01 实际值；三款完整数值以 [`examples/demo/assets/data/quality.json`](../examples/demo/assets/data/quality.json) 为准。）

关键指标：

| 字段 | 含义 | 合格条件 |
|---|---|---|
| `changed_outside_edit_px` | `base != original` 且 `~E` 的像素 | `0` |
| `reconstruction_at_default.outside_union_vs_base_changed` | 默认合成 `recon != base` 且 `~union` 的像素 | `0` |
| `reconstruction_at_default.opaque_px_changed_vs_orig` | `recon != original` 且 `opaque` 的像素 | `0` |
| `reconstruction_at_default.mae_rgb_all` / `psnr_db_all` | 全图重建误差（边缘/补全区导致非 0） | 报告值；无硬阈值 |
| `element_mask_px_unchanged` | 蒙版内底图未变化像素 | 报告值 |

任何硬约束不为 0 时，`build_movable_assets` 立即抛 `QualityConstraintError`，不会写出 manifest/quality。

## 5. 工作台数据契约 `window.__WB_DATA__`

`build_workbench` 生成并内嵌：

```js
window.__WB_DATA__ = {
  app: "可动要素工作台",
  version: manifest.generated,
  canvas: [W, H],
  note: "…",
  demo: true,
  viewerHref: "viewer.html",    // 可选三维查看器 URL/相对文件名；无则独立模式隐藏查看器按钮
  designs: [{
    id, name,
    baseSrc: "data:image/png;base64,…",
    origSrc: "data:image/jpeg;base64,…",   // 最长边 1400 的对照图
    layers: [{ id, index, title, z, size_px,
               src: "data:image/png;base64,…",
               thumb: "data:image/png;base64,…",
               default: { x, y, scale, rot, visible } }]
  }]
};
```

`app.js` 维护的运行时状态（`window.__WB__.getState()`）：

```js
{
  current: "01", selectedId: "01-03", compareMode: false, busy: false,
  layers: [{ id, title, z, x, y, scale, rot, visible }, …]
}
```

补充约定：

- `demo: true` 时页面顶栏显示 `window.__WB_DATA__.demoNote` 徽标；`demo_note` 由调用方按**真实补全 provider** 传入，模板默认/未传时为不声称 provider 的“合成示例 · 程序化绘制”。`examples/build_demo.py` 在真实 SD 路线传“合成示例 · 程序化绘制 · 底图由本地 SD 1.5 局部补全”，无权重 CPU 回退传“合成示例 · 程序化绘制 · CPU 调和扩散回退（非 SD）”，与 `pipeline_report.json` 的 `provider`/`fixture_note` 一致；模板/测试不得再硬编码与真实 provider 冲突的旧文案。`viewerHref` 为空且独立打开时隐藏三维查看器按钮；非空时显示“在三维查看器中查看此款 ↗”并跳到 `<viewerHref>?design=<当前 id>`。`build_workbench` 生成的 HTML 在 `<!doctype html>` 后以注释内嵌完整 `LICENSE` 文本。示例配置 `viewerHref="viewer.html"`。
- 页面显示名称/标题通过 HTML 转义后写入；布局 JSON 中的 `x,y`、`scale`、`rot` 只接受数值（非有限数回退/保持），`visible` 仅在值为布尔时更新，其他类型忽略并保持当前值。
- 导出 PNG 的文件名为 `<design id>_<name>_可动合成_<W>x<H>.png`，加载状态中的选择框不会写入导出图；画布尺寸为 `manifest.canvas`，并非固定 2000×1600。

布局 JSON（保存的下载文件）：

```json
{
  "app": "可动要素工作台",
  "version": "2026-12-22",
  "savedAt": "2026-12-22T15:00:00.000Z",
  "canvas": [2000, 1600],
  "currentDesign": "01",
  "layouts": {
    "01": [{ "id": "01-01", "title": "Morning Sun", "x": 0.706, "y": 0.3025, "scale": 1, "rot": 0, "visible": true }],
    "02": ["…"],
    "03": ["…"]
  }
}
```

载入规则（`app.js`）：

- `layouts` 必须为对象；对每个 design 的 `layers` 按 `id` 匹配；`x,y` clamp 到 `[0,1]`，`scale` clamp 到 `[0.25,3]`，`rot` 归一化到 `(-180,180]`；`visible` 仅在为布尔值时更新，非布尔（包括字符串 `"false"`、数字 `0`）被忽略并保持当前值；
- 全部无匹配时报错；`currentDesign` 有效则切到该方案；
- 载入只影响布局/显隐，不改底图、透明图层像素或文件。

## 6. 与原生产脚本的差异

| 项 | 原生产版（私有数据；脱敏参考/中性 fixture 可运行） | 公开核心 |
|---|---|---|
| 设计数量/名称/顺序 | `01/04` 内写死 5 款标题/顺序 | 任意 `designs` 列表 |
| 底图来源 | 原工作区 SD 输出目录（私有，路径占位不公开） | 调用方传入 `base`；已提交示例由 `SD15InpaintProvider` 用真实本地 SD 1.5 Inpainting（`examples/demo_prompts.json` 公开中性 prompt；权重由调用者自备）在原图上生成；无权重时 `--inpaint harmonic` 第一方多尺度调和扩散仅作显式回退（不是独立背景渲染，报告标注 provider/backend） |
| 透明层输出路径/命名 | 原工作区暂存目录的可动资产树（私有，路径占位不公开） | 英文 `base/layers/masks/original/data/preview` + 数字 `id` |
| 清单文件 | `work/assets_manifest.json` 等（供原 05 使用） | `data/manifest.json` + `data/quality.json`（供 `build_workbench` 使用） |
| 原图获取 | 原工作区母图目录的右母图（私有，路径占位不公开） | 调用方提供 `original`；可选写入 `original/` |
| 工作台数据 | `window.__WB_DATA__` 由原 05 组装 | 同一运行时结构，字段值来自公开 manifest；`viewerHref="viewer.html"`，与中性 3D 宿主联动 |
| 原图对照 | `hr{i}.png` 缩到 1400×1120 JPEG q86 | `original_file` 最长边 1400 JPEG q86 |

若要把原脚本输出接入公开 `build_workbench`，可写转换器把原工作区暂存树里的底图、透明层、`assets_manifest.json` 与原右母图转成上述 manifest 结构；或直接用 `build_movable_assets` 重算。原交付自检脚本的脱敏参考版在 `workflow/reference/release/交付自检.py`（依赖私有成品树与旧标签，校验原交付结构，不适用于本公开 schema）；可运行等价实现为 `src/helmet_art/release.py`。

## 7. 阶段 1 构图：`masters.json`（`helmet-masters/1`）

`compose.build_masters(artworks, out_dir) -> manifest`，默认每款写入 `{id}_{slug}_R.png`、`{id}_{slug}_L.png`（2000×1600 RGB）及 `masters_overview.jpg`：

```json
{
  "schema": "helmet-masters/1",
  "fixture": "neutral procedural scenes; original artistic sources are not included",
  "designs": [{
    "id": "01", "name": "Sunrise Ridge",
    "right": "01_sunrise_ridge_R.png", "left": "01_sunrise_ridge_L.png",
    "right_sha256": "…", "left_sha256": "…",
    "left_kind": "mirror",            // 或 "independent_variant"
    "canvas": [2000, 1600]
  }]
}
```

- `mirror`：`left = right[:, ::-1]`（设计 01）；`independent_variant`：镜像 + 色相旋转（按索引）+ 饱和度/明度调整 + 对角光扫 + 水平小位移重配（02/03+）。
- 输出只依赖输入原图，无随机数；`sha256` 为 PNG 文件哈希。`build_atlas` 读取 `masters.json` 与左右母图。

## 8. 阶段 2/3 分片与中缝：`atlas.json`（`helmet-atlas/1`）

`atlas.build_atlas(artworks, masters_dir, out_dir, band_mm=20.0, write_pdfs=True) -> manifest`；每款目录 `out_dir/<id>/` 含 `atlas.json`、`pieces/`、`transparent/`、`cutlines/`、`unwrap_before/after.{png,jpg}`、`proof_H.pdf`、`proof_V.pdf`；顶层 `out_dir/atlas.json` 汇总并生成 `atlas_overview.jpg`。

```json
{
  "schema": "helmet-atlas/1",
  "fixture": "neutral 2D half-shell panels; not real helmet UV/geometry; 4 px/mm; 80 mm lateral span",
  "designs": [{
    "id": "02", "name": "Moon Harbor",
    "masters": { "…": "copy of masters.json design entry" },
    "seam": {
      "enabled": true, "status": "blended_c1",       // 或 skipped_mirrored
      "band_mm": 20.0, "span_mm": 239.75, "px_per_mm": 4.0,
      "seam_abs_diff_before": {"mean": 12.698, "max": 62},
      "seam_abs_diff_after": {"mean": 0.0, "max": 0},
      "changed": true,
      "changed_pair_bases": ["H01","H04","H07","H10","V01","V03","V05","V07"],
      "changed_piece_count": 16,
      "left_pixels_changed_outside_band": 0,
      "right_pixels_changed_outside_band": 0
    },
    "counts": {"H": 24, "V": 16, "total": 40, "H_each_side": 12, "V_each_side": 8},
    "unwrap_before": "unwrap_before.jpg", "unwrap_after": "unwrap_after.jpg",
    "unwrap_before_png": "unwrap_before.png", "unwrap_after_png": "unwrap_after.png",
    "proof_H": "proof_H.pdf", "proof_V": "proof_V.pdf",
    "pieces": [{
      "name": "H01R", "side": "R", "group": "H", "row": 0, "col_from_seam": 0,
      "physical_x_mm": [0.0, 79.75], "size_px": [320, 384], "size_mm": [80.0, 96.0],
      "raw": "pieces/H/H01R.png", "transparent": "transparent/H/H01R.png",
      "cut_svg": "cutlines/H/H01R.svg", "cut_dxf": "cutlines/H/H01R.dxf",
      "changed_by_seam": true, "sha256": "…"
    }]
  }]
}
```

- 命名：`H01..H12R/L`（每侧 3 列×4 行）、`V01..V08R/L`（每侧 2 列×4 行）；`k = row*cols + col_from_seam + 1`；`H01R` 等近缝列为 `col_from_seam=0`。
- 物理映射：`x_mm = col * (960-1)/4 / 959`；半壳 239.75 mm ≈ 960 px（4 px/mm）。像素/毫米尺寸由 `size_px / 4` 得出；`physical_x_mm` 为该片在 R 侧物理 `x` 范围（L 配对片映射到同一范围）。
- 接缝：`changed_pair_bases` 为受影响的配对基名（H+V，按字母序），每基名有 R/L 两片（`changed_piece_count = 2 × len(bases)`）；`changed_by_seam` 逐片标记；其他片逐字节相同。`status`：`blended_c1` / `skipped_mirrored`。
- 透明分片为 RGBA，圆角片形 alpha=0/255（4× 超采样、INSET 4 px、R 18 px）；SVG `<g id="CutContour">` 与 DXF `LWPOLYLINE` 使用 mm 坐标（`PX_PER_MM=4.0`）；校样 PDF 页面自定 mm 尺寸，放置原色片与刀线，**中性 proof fixture**，不是真实印刷出血稿。
- 示例 `demo/preview/atlas_overview.jpg` 为 before/after `unwrap`（`L | R`）总览；`unwrap_after` 亦用于中性查看器的 2:1 纹理预览（仅预览重采样，不改分片）。

## 9. 阶段 4 补全报告与 provider 契约

```python
base, report = local_inpaint(
    original_rgb, edit_mask,          # HxWx3 uint8; HxW bool/uint8 E
    provider=None,                    # SD15InpaintProvider(...) 或 callable(original_rgb, edit_mask_bool) -> HxWx3 uint8
    method="harmonic",                # harmonic | directional | telea | ns（provider=None 时）
    radius=5, feather_px=7.0,
)
```

- `provider` 若提供，报告 `provider` 取 `provider.provider_name`（或 `__name__`/类型名），`method` 记为 provider 名；provider 必须返回同形状 uint8 RGB。无论哪个 provider，`base[~E] = original[~E]` 且若发现区外改动立即 `RuntimeError`；空 E 返回原图副本与零报告。
- **真实 SD 路线**：`SD15InpaintProvider(model_dir=..., prompt=..., negative_prompt=..., seed=..., steps=32, guidance_scale=7.5, width=1024, height=816, device="cuda", scheduler="dpm")`：
  - lazy import `torch`/`diffusers`；`StableDiffusionInpaintPipeline.from_pretrained(model_dir, torch_dtype=fp16, local_files_only=True)` + `DPMSolverMultistepScheduler`（加载缓存）；`prompt` 必须非空，权重文件不随仓库分发；
  - `__call__(original, edit_mask)`：原图 LANCZOS 缩 `width×height`；E 双线性缩后 `>8` 二值化并做 5×5 椭圆膨胀（`mask_dilate_px=2`）；DPM 32 steps / CFG 7.5 / 固定 seed 推理；结果 LANCZOS 回原尺寸；
  - `local_inpaint` 再做向内羽化（`feather_px=7`）并强制区外=0；`pipeline=None` 可注入 fake pipeline 做无权重单测。真实本地权重以 `--sd-model` / `HELMET_SD_MODEL` 提供。
- **已提交示例**：`provider="sd15-inpaint"`, `backend="sd15-inpaint"`, `method="sd15-inpaint"`, `prompt_file="examples/demo_prompts.json"`, `prompt_sha256`、`seed`（01=20261223, 02=20261231, 03=20261225）、`steps=32`、`guidance_scale=7.5`、`width=1024`、`height=816`；每款区外改动 0。`prompt_file` 的 SHA-256 与公开 `demo_prompts.json` 三款正向 prompt **3/3 一致**。逐款 `prompt_key` 与 `negative_prompt_sha256` 只在 `local_inpaint` 的**运行期 report** 中计算，不写入已提交 `pipeline_report.json`（因此 JSON 中不应期待这两个键）；`negative` 文本可由公开 JSON 的 `neg` 映射按款复算。
- `report` 字段（示例值见 `examples/demo/release_report.json` 与 `pipeline_report.json`；真实 SD 构建为 `provider=sd15-inpaint`；下面为 CPU 回退时的字段形状）：

```json
{
  "provider": "harmonic_diffusion", "method": "harmonic", "radius": 5, "feather_px": 7.0,
  "edit_region_px": 444050, "changed_inside_edit_px": 425923, "changed_outside_edit_px": 0,
  "max_abs_diff": 215,
"note": "provider=None uses first-party classical harmonic diffusion (no weights); SD15InpaintProvider executes real local Stable Diffusion 1.5 inpainting with caller-supplied weights and explicit prompts; custom providers are also accepted."
}
```

- 所有 provider 对 `E` 的语义与历史公式一致（`smoothstep((dist(E)-1)/feather_px)` 仅向内羽化；`base = round(orig*(1-a)+filled*a)` 后强制区外原图）。`pipeline_report.stages.04_inpaint.designs` 为每款完整报告；`assets/data/quality.json` 另行校验底图与蒙版约束。
- **公开中性 prompt 文件** `examples/demo_prompts.json`（schema `helmet-demo-prompts/1`）：`{schema, note, model_route, seeds:{id:int}, prompts:{id:str}, neg:{id:str}}`；`note` 声明为合成场景新写、非私有项目 prompt；`build_demo.py --inpaint sd` 逐款读取并把 `prompt_sha256`、`seed`、`prompt_file` 写入已提交 `pipeline_report.json`，`negative_prompt_sha256`/`prompt_key` 只在运行期 `rep` 中计算（不落已提交报告；negative 文本可由公开 `neg` 复算）。原始参考 `03_SD局部重绘.py` 仍从 `HELMET_PROMPTS_JSON`/`HELMET_PROMPT_FILE` 读取自己的 prompt，不读取公开示例文件；生产夹具 `production_movable.py` 生成自己的中性 prompt。

## 10. 阶段 6 查看器数据与协议

`build_viewer(designs, out_html, *, workbench_href="workbench.html", title="可动要素 3D 预览", template_dir=None)`；`designs=[{"id","name","texture": Path|bytes}]`，纹理为 2:1 展开图（PNG/JPG/bytes），缩到 ≤1400 宽 JPEG q86 内嵌 data URI。返回：`output, bytes, designs(数量), title, workbench_href, texture_bytes, items([{id,name,width,height,source_size,texture_bytes,aspect}]), license_embedded, warnings`；非 2:1 仅警告并拉伸（示例传入 1920×960 的 2:1 预览纹理，无警告）。

```js
window.__VIEWER_DATA__ = {
  app: "helmet-art-viewer", version: "1", title: "可动要素 3D 预览（中性壳面）",
  workbenchHref: "workbench.html", license: "LicenseRef-MITNC-1.0",
  designs: [{ id: "01", name: "Sunrise Ridge", texture: "data:image/jpeg;base64,…",
              width: 1400, height: 700, sourceWidth: 1920, sourceHeight: 960 }]
};
window.__VIEWER__ = {
  version, mode: "webgl"|"2d", current, overlayOpen, ready,
  isReady(), getState(),    // {current, mode, overlayOpen, designIds, ready, yaw, pitch, zoom, frames, fallbackReason, error, overlayUrl}
  switchDesign(id), openWorkbench(), closeWorkbench(), resetView(), designs
};
```

- 映射：纹理 `u=0.5` 对应正前中缝；`yaw ∈ [-75°,75°]`、`pitch ∈ [-40°,40°]`、`zoom ∈ [0.6,2.4]`；WebGL 上下文/着色器失败时 `mode="2d"`、`fallbackReason` 为 `unavailable`/`shader` 等，显示当前纹理 `<img>`，控件与协议仍可用。
- 工作台嵌入消息（`window.postMessage(..., '*')`，iframe=`${workbenchHref}?embed=1&design=<current>`）：
  - 父→iframe：`movable-workbench:set-design`（`style: id`，加载/父切款时）；`movable-workbench:request-return`（点“返回三维查看器”）；
  - iframe→父：`movable-workbench:switch-design`（`style: id`，工作台当前款）；`movable-workbench:close`（关闭/Esc/工作台内查看器按钮）。
  - 宿主的 `wbOverlay`/`btnOpenWorkbench`/`btnReturnViewer`/`btnCloseOverlay`/`wbFrame` 元素与 `#btnViewer` 在工作台中的行为见 `tests/test_viewer_ui.py`。

## 11. 阶段 7 发布清单、归档与回滚

`delivery_manifest.json`（schema `helmet-delivery-manifest/1`）：

```json
{
  "schema": "helmet-delivery-manifest/1", "name": "helmet-art-demo", "version": "1.0.0", "generated": "2026-12-22",
  "note": "Synthetic demo release; first-party code/docs/demo assets only. MITNC-1.0 (source-available, not OSI).",
  "file_count": 40, "total_bytes": 0,
  "files": [{"path":"index.html","size":0,"sha256":"…","group":"root"},
            {"path":"assets/data/manifest.json","size":0,"sha256":"…","group":"assets"}]
}
```

- 归档内条目 = 所有 payload 文件 + `delivery_manifest.json` + `SHA256SUMS.txt`；`SHA256SUMS.txt` 行为 `<sha256>  <path>`（两空格），覆盖 payload 文件 + manifest（不含自身）；`manifest.file_count = len(files)`（只计 payload），`total_bytes = sum(files.size)`。
- `build_release(source_dir, dest_dir, name, version, archive_path=None) -> {name, version, release_dir, manifest_sha256, self_check, archive:{path,file,bytes,sha256,entries}, archive_verification, passed}`；`self_check(root) -> {root, passed, errors, checked_files, checked_bytes, manifest_sha256}`；`verify_archive(arc, extract_dir=None) -> {archive, archive_sha256, passed, self_check}`。
- 排除规则：复制/归档均跳过 `*.zip`、`*.partial`、`*.tmp`、`*.pyc`/`*.pyo`、`__pycache__`、`.git`、`.DS_Store`、`Thumbs.db`；拒绝 symlink；zip 路径禁绝对/`..`/反斜杠；归档先写 `*.zip.partial`，CRC、重名、显式条目集合校验通过后 `os.replace` 原子发布；固定 `ZipInfo.date_time=(2026,12,22,0,0,0)` 保证确定性。
- `promote_release(candidate, live, backup=None)`：候选自检失败拒绝；live 存在则移到 backup；候选→live；复检失败自动回滚备份；`rollback_release(live, backup)`：备份自检通过后 live→`<live>_failed`、backup→live、复检；旧备份槽已存在时 `promote` 报错不覆盖。
- `exercise_release_workflow(payload, work_dir, name, version_baseline="1.0.0", version_candidate="1.1.0")` 在 `<work_dir>/release/` 下实际执行 v1→提升→v2→提升→回滚 v1，返回 `{schema:"helmet-release-drill/1", baseline, candidate, promote_v1_passed, promote_v2_passed, live_after_promote, rollback:{passed,live_after_rollback_passed,restored_version,failed_slot_present}, passed, live, archive_baseline, archive_candidate}`；`examples/demo/release_report.json` 是它的稳定化摘要（`work_artifacts` 为相对示例目录的路径）。
- 实测（本次真实 SD 重构）：47 payload/49 entries（新增 `real/` 7 张真实头盔/原成品封面与预览）；v1 zip 12,107,024 B（sha256 `776a…e7c9`），v2 zip 12,107,025 B（sha256 `7c20…d9f8`）；首页本地 src/href 30 个引用已在 out、release_payload、live 和 zip 内校验存在；v1/v2 解包自检通过；回滚后 live=1.0.0、`live_failed/`=1.1.0；详见 `release_report.json`。

## 12. 端到端 `pipeline_report.json`（`helmet-pipeline-report/1`）

`examples/demo/pipeline_report.json` 由 `examples/build_demo.py` 汇总，不含绝对路径：

- `stages.01_compose`：`designs`、`masters`（2n）、`rules`（id→mirror/independent_variant）。
- `stages.02_atlas_03_seam`：`designs[{id,name,left_kind,seam}]`、`total_counts{raw,transparent,svg,dxf,proof_pdfs}`、`fixture{half_shell_px,px_per_mm,span_mm,band_mm,H_per_side,V_per_side,alpha}`。
- `stages.04_inpaint`：`provider`、`provider_note`、`note`、`total_changed_outside_edit_px`、`designs{id→{name,provider,backend,method,feather_px,dilate_px,edit_region_px,changed_inside_edit_px,changed_outside_edit_px,max_abs_diff,base_sha256[,prompt_file,prompt_sha256,seed,steps,guidance_scale,width,height]}}`；`--inpaint harmonic` 回退时 `provider/backend=harmonic_diffusion`，不写 SD prompt 字段；已提交示例为 `sd15-inpaint`。`negative_prompt_sha256`/`prompt_key` 仅属运行期 report，**不在**已提交设计字典中。
- `stages.04_movable`：`designs{id→{layers,edit_region_px,changed_outside_edit_px,opaque_px_changed_vs_orig,outside_union_vs_base_changed,mae_rgb_all,psnr_db_all}}`。
- `stages.05_workbench` / `06_viewer`：`designs`、`layers`（工作台）、`bytes`、`sha256`、`viewer_href`/`workbench_href`（查看器另有 `note`）。
- `stages.07_release`：`baseline`、`candidate`、`promote_v1_passed`、`promote_v2_passed`、`live_after_promote`、`rollback`、`passed`。
- `seam_demo`：独立 seam_demo 的指标（`band_mm`、`texture_width_mm`、`size_px`、`changed`、`seam_abs_diff_before/after`、`right/left_pixels_changed_outside_band`、`weight_at_seam`、`weight_at_band_edge`）。
