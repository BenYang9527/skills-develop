# 架构文档生成指导

> **使用边界**：仅供初始化／升级。先读 [派发约定](init-agents.md#2-派发约定) 与 [共同生成方法](init-project-docs.md)，按主 Agent 指定的输入、文件范围和授权处理。

## 1. 调查

用 **rg --files** 定位实际语言的入口、模块、协议、依赖及运行配置，读取关键代码。从核心场景输入追踪到输出或副作用，核对消息确认、数据归属及资源生命周期。不能从框架名称或文件数量直接判断架构模式。

## 2. 填写与核对

唯一骨架和专题规则为 [architecture.md](../assets/project/docs/architecture.md)。按各章节说明定位、模块、流程、决策及适用的部署与公共机制；README 只作来源，不全文复制。外部集成明细引用 dependencies.md。

图、实际证据与局部日期按 [Docs](../assets/workflows/development/03-docs.md) 核对。新文件按模板生成，已有文件按升级规则融合；报告已核验范围及缺口。
