<p align="right">English | <a href="README.zh-CN.md">中文</a></p>

# TD Harness Build

Build or upgrade a project **Harness** with a **multi-agent workflow**, from requirements to implementation, verification and delivery.

## 1. Getting started

Install in the project directory:

```bash
npx skills@latest add YangZhaoWeblog/skills-develop --skill td-harness-build -y
```

**New project**

```text
$td-harness-build I want to build an Obsidian plugin.
```

**Existing project**

```text
$td-harness-build
```

After completion, review the diff and confirm that existing rules have been preserved.

## 2. Start developing

Tell the AI what you need. It will follow the project's **Workflow**.

- **Add a feature**: Export selected notes as Anki cards.
- **Fix a bug**: Images are missing from exported notes. Help me investigate and fix it.
- **Improve the experience**: The export settings are too complicated. Help me redesign them.

## 3. Workflow

Before creating product documents, the agent recommends an option when confirming scope or asking for development authorization. **Quick changes** fit in one session and keep the plan and verification results in the conversation. The **full workflow** keeps task files for handoffs and later reference. Both require testing, updates to affected project documentation and independent review.

1. **Product clarification.** Agree on the problem, explore designs, then confirm requirements and acceptance criteria (AC).
2. **Development authorization.** Confirm the overall design, which tasks may start and how far the agent may proceed. Development can start in a new session.
3. **Task execution.** In the full workflow, Clarify and Plan share `01-plan.md`. The Owner checks the requirements and AC in §1, then plans from §2 onward. The Owner asks you about unresolved decisions and implements once the plan is ready within scope. By default, development authorization covers incremental local commits on the task branch after checks pass.
4. **Delivery.** After independent review, the Owner checks scope and approvals in Submit, performs only authorized actions and verifies the result. Pushing, opening a PR, merging and releasing each require authorization.

[![Product and development workflow](assets/workflow-overview.en.svg)](assets/workflow-overview.en.svg)

<details>
<summary>Detailed rework diagram</summary>

![Development workflow and feedback loops](assets/workflow-feedback.en.svg)

</details>

### Parallel execution

Only authorized tasks with ready dependencies may start. The first layer shows task dependencies; the second expands one task's implementation.

<p align="center">
  <a href="assets/task-relationships.en.svg"><img src="assets/task-relationships.en.svg" alt="Parallel tasks and parallel implementation blocks within one task" width="1200"></a>
</p>

Use one session to coordinate multiple tasks, or separate terminals for individual tasks. See [Agent responsibilities](assets/project/agent-roles.md#1-分工) for ownership and resource isolation.
