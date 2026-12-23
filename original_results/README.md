# 原五款头盔成品（作者授权公开的 02–05 款）

项目作者在后续反馈中明确：“允许把后面四个头盔的成品放上去”。这里公开原五款里的**后四款成品**：02 土星环下、03 夜渡东京湾、04 花岸守望、05 群峰引航。01 款没有上传（其主题名等未公开创作信息不在这里）；原提示词、旧私有查看器、模型权重和历史 QA 记录也不在这里。

成品取自原项目最终 r2 交付目录 `最终交付_20261222_可动要素版_r2` 的对应单款文件夹，保持原样打包。四个完整单款包作为 **Release v1.1.0** 的附件提供（每个约 460–660 MB）：

| 款 | 名称 | 单款成品包（Release 附件） | 大小 | SHA-256 |
|---|---|---|---:|---|
| 02 | 土星环下 | [`helmet_result_02_saturn_ring.zip`](https://github.com/blyatgu/helmet-art-pipeline/releases/download/v1.1.0/helmet_result_02_saturn_ring.zip) | 582,599,315 B | `50402c19e3a86681949ec81d59f64bb3ce31da6b67714a4d4a95324f8eef3d20` |
| 03 | 夜渡东京湾 | [`helmet_result_03_tokyo_bay_night.zip`](https://github.com/blyatgu/helmet-art-pipeline/releases/download/v1.1.0/helmet_result_03_tokyo_bay_night.zip) | 690,945,156 B | `6835aa47608e2efe18f1da091ffe2cc529a8c6147c6d5e20850fec6b7d8fcba2` |
| 04 | 花岸守望 | [`helmet_result_04_flower_shore.zip`](https://github.com/blyatgu/helmet-art-pipeline/releases/download/v1.1.0/helmet_result_04_flower_shore.zip) | 609,511,075 B | `3dee117a6246228e44081fd4682a00c51c23cb0248e5691a0cfdc598ed461007` |
| 05 | 群峰引航 | [`helmet_result_05_mountain_peaks.zip`](https://github.com/blyatgu/helmet-art-pipeline/releases/download/v1.1.0/helmet_result_05_mountain_peaks.zip) | 483,684,448 B | `57c172209b6e604e55fa6640a58c6393db1280b10f14f8fea776b9d1c425fde2` |

## 先看四款装配预览

图都来自各款成品目录的 `装配_*.jpg`；每个成品包内还有左侧、斜俯视、顶部、帽檐等 5 张预览。

### 02 土星环下

![02 土星环下 装配右侧](preview/02_土星环下_装配_右侧.jpg)

![02 土星环下 装配左侧](preview/02_土星环下_装配_左侧.jpg)

### 03 夜渡东京湾

![03 夜渡东京湾 装配右侧](preview/03_夜渡东京湾_装配_右侧.jpg)

![03 夜渡东京湾 装配左侧](preview/03_夜渡东京湾_装配_左侧.jpg)

### 04 花岸守望

![04 花岸守望 装配右侧](preview/04_花岸守望_装配_右侧.jpg)

![04 花岸守望 装配左侧](preview/04_花岸守望_装配_左侧.jpg)

### 05 群峰引航

![05 群峰引航 装配右侧](preview/05_群峰引航_装配_右侧.jpg)

![05 群峰引航 装配左侧](preview/05_群峰引航_装配_左侧.jpg)

全部 20 张预览（每款 5 张）在 [`preview/`](preview/)。

## 每个成品包里有什么

单款 zip 内的顶层文件夹以片号+中文名命名（如 `02_土星环下/`），包含：

- `主壳/`：24 片主壳的原色分片、透明分片（RGBA）、单片刀线 SVG/DXF、整板刀线、分层设计 SVG、1:1 实尺寸试贴 PDF、2 mm 出血印刷 PDF、连图母图等；
- `帽檐/`：16 片帽檐的同类文件；
- `装配_右侧.jpg`、`装配_左侧.jpg`、`装配_斜俯视.jpg`、`装配_顶部.jpg`、`装配_帽檐.jpg`：5 张装配预览；
- `打样说明.txt`：该款原打印/试贴说明。

这些是原项目的最终 r2 成品，保留了原私有美术与主题（02–05）；与 `helmet_atlas/` 里用中性测试图重切的新演示不是同一批图。原 r2 根目录的共享页面（五款三维查看器、可动要素工作台、可动要素图层、验收证据）包含未获授权的 01 款或整体内容，没有上传；本目录只放 02–05 各自的成品包和预览。

## 验证与许可

- 四个 zip 由原 r2 最终交付目录对应文件夹直接打包（`7z a -tzip -mx=1`），打包完成后已核对大小和 SHA-256（见上表）；Release 附件名用 ASCII 便于下载，包内保留原文件夹名。
- 这些成品由项目作者授权公开，随仓库按 [MITNC-1.0](../LICENSE) 提供；原项目的提示词、模型权重、旧查看器仍不公开。
- 成品是原项目在 600 dpi、真实头盔展开形状下出的生产稿；实体贴合、材质伸缩与印刷效果仍以实际打样为准。
