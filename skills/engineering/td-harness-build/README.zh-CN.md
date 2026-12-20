<p align="right">中文 | <a href="README.md">English</a></p>

# TD Harness Build

为项目构建或升级 **Harness**，提供从需求澄清到实现、验证与交付的 **多 Agent 协作工作流**。

## 一、开始使用

在项目目录安装：

```bash
npx skills@latest add YangZhaoWeblog/skills-develop --skill td-harness-build -y
```

**新项目**

```text
$td-harness-build 我想做一个 Obsidian 插件。
```

**已有项目**

```text
$td-harness-build
```

完成后检查差异，确认原有规则得到保留。

## 二、开始开发

直接说需求，AI 会按项目 **Workflow** 推进。

- **新增功能**：将选中的笔记导出为 Anki 卡片。
- **修复问题**：导出笔记时图片丢失了，帮我排查并修复。
- **改进体验**：导出设置太繁琐了，帮我重新设计一下。

## 三、工作流

创建产品文档前，Agent 会随范围确认或开发授权推荐处理方式，由你选择。**快速处理**适合一次会话能完成的小改动，计划和验证结果留在对话里。**完整流程**保留任务档案，便于追溯和交接。两者都要测试、更新受影响的项目文档并独立 Review。

1. **产品澄清**　明确目标与范围，比较方案，确认需求与验收条件（AC）。
2. **开发授权**　确认整体方案、可启动的 Task 和自动执行终点。可在新会话启动开发。
3. **任务执行**　完整流程中，Clarify 和 Plan 共用 `01-plan.md`。Owner 在 §1 核验需求与 AC，遇到待决问题先确认。核验通过后从 §2 制定计划，范围内计划就绪即实施。开发授权默认包含检查通过后在任务分支上的本地增量提交。
4. **交付**　独立验收通过后，Owner 在 Submit 阶段核对范围与授权，随后按授权交付并核实结果。推送、创建 PR、合并和发布分别需要授权。

[![产品与开发工作流](assets/workflow-overview.svg)](assets/workflow-overview.svg)

<details>
<summary>查看详细返工图</summary>

![开发工作流与反馈闭环](assets/workflow-feedback.svg)

</details>

### 并行执行

仅启动已授权且依赖就绪的 Task。上层看任务之间的依赖，下层展开一个 Task 内部的实现分工。

<p align="center">
  <a href="assets/task-relationships.svg"><img src="assets/task-relationships.svg" alt="Task 之间的并行与依赖，以及 Task 内部的实现并行与汇合" width="1200"></a>
</p>

支持一个会话协调多个 Task，也支持多个终端分别负责 Task。具体分工与资源隔离见 [Agent 职责](assets/project/agent-roles.md#1-分工)。
