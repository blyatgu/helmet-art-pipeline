# 文档索引

第一次来，建议先读根目录的 [README](../README.md)，再按需要往下看：

| 你想了解 | 看这篇 |
|---|---|
| 项目能做什么、先看哪些效果、怎么跑起来 | [根 README](../README.md) |
| 原五款成品中的 02–05（作者授权公开，预览与单款包） | [original_results/README.md](../original_results/README.md) |
| 真实头盔模型、展开数据、蒙版和切分流程 | [helmet_atlas/README.md](../helmet_atlas/README.md)、[从模型到头盔形状贴纸](../helmet_atlas/docs/切割流程_从模型到头盔形状贴纸.md) |
| 头盔分片和展开用的什么算法 | [切分算法说明](../helmet_atlas/docs/切分算法说明.md) |
| 离线示例是什么、怎么重建、哪些是真实运行结果 | [示例说明 docs/demo.md](demo.md) |
| 七阶段工作流每一步的输入输出 | [工作流 docs/workflow.md](workflow.md) |
| 报告 JSON、清单和阶段接口的字段 | [数据约定 docs/data-contracts.md](data-contracts.md) |
| 来源、哪些内容没有公开、为什么用 MITNC-1.0 | [隐私与许可 docs/privacy-and-licensing.md](privacy-and-licensing.md) |
| 这些数字和边界是怎么一步步来的 | [案例复盘 docs/case-study.md](case-study.md) |
| 原项目 38 个脚本对应到公开仓库的哪个文件 | [原脚本映射 workflow/reference/SOURCE_MAP.md](../workflow/reference/SOURCE_MAP.md) |

说明：`workflow.md`、`data-contracts.md`、`case-study.md` 是偏技术的详细资料，方便核对实现和数据；普通使用不必通读。真实头盔模型和切分流程的入口在 [`helmet_atlas/`](../helmet_atlas/README.md)。
