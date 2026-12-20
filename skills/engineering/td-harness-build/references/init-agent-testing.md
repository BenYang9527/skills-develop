# 单元测试规范生成指导

> **使用边界**：仅供初始化／升级。先读 [派发约定](init-agents.md#2-派发约定) 与 [共同生成方法](init-project-docs.md)，按主 Agent 指定的输入、文件范围和授权处理。

> 按 [TDD](../assets/project/docs/testing/tdd.md) 核对项目测试约定。

## 1. 核对项目事实

读取依赖与锁文件、已有测试、项目脚本和 CI 配置，确认语言、运行环境、测试框架、替身方式及实际命令。只读取对应语言参考：

| 项目语言 | 读取 |
|---|---|
| Go | [go.md](language-profiles/go.md) |
| JavaScript / TypeScript | [javascript-typescript.md](language-profiles/javascript-typescript.md) |
| Python | [python.md](language-profiles/python.md) |

已有工具沿用；其他语言或未确定的选型报告缺口，不强套 Go。项目无代码时保留通用骨架，尚未接入的入口明确标记。

## 2. 归入现有规则

- **TDD · 何时使用 Mock**　补充项目特有的替身工具和隔离边界。Go 项目的 mockgen、gomock 及生成方式按 [Go 参考](language-profiles/go.md) 核对。
- **Verification**　向主 Agent 返回静态契约正反样例、检查命令及覆盖率配置入口。Type Test 只验证编译期约束。常规命令引用现有脚本。
- **Integration Test**　把真实依赖的启用条件与单项命令交给[集成测试专题](init-agent-integration-test.md)核对。

## 3. 升级与核验

已有 TDD 对照模板补齐测试保护、隔离与组织规则。旧单测文档按上述职责迁移，更新 AGENTS 索引和 Verification、编码规范中的旧链接。保留项目独有约定，核对命令、索引和链接，按[升级规则](upgrade-project.md)确认删除授权后再移除旧文件。
