<p align="right">中文 | <a href="README.md">English</a></p>

# TD Coding Retro

默认复盘一次 **AI Coding 会话**，找出值得改进的问题和可以保留的做法，并生成 **HTML 报告**。明确要求跨会话复盘时，按独立事件查找有证据的共因和改进建议。

## 一、复盘效果

![复盘与改进流程](assets/workflow-overview.svg)

<details>
<summary>查看报告示例</summary>

![复盘报告](assets/report-preview.png)

</details>

## 二、开始使用

**安装**

```bash
npx skills@latest add YangZhaoWeblog/skills-develop --skill td-coding-retro -g -y
```

**复盘当前会话**

```text
$td-coding-retro 复盘当前会话。
```

**复盘指定会话**

```text
$td-coding-retro 复盘会话 <Session ID>。
```

**跨会话复盘**

```text
$td-coding-retro 跨会话复盘 <项目名> 从 <起始日期> 到 <结束日期> 的返工。
```

也可以直接指定多个 Session ID。按事件去重，给出有来源的共因和改进建议。

**看完报告，选择要实施的改进**

```text
实施第 1、3、5 项，其他先不改。
```

改进分为通用改进和项目改进。你选定后，Agent 先确认改动位置和验证标准。断链等问题可直接核验。若要比较两种做法才好决定，Agent 可按需调用 `td-agent-eval`。复盘方负责实施、保留或回退，并更新原报告。

选定事项经独立上下文 Agent 验证后，结果更新到原 HTML。保留的改动留在工作区，供你查看 Git Diff；commit、push 按你的明确授权执行。
