---
name: td-mutation-testing
description: 当用户要求局部变异测试，或需要确认断言修改是否削弱保护、回归用例能否抓住特定错误时使用。支持 TypeScript/Vitest、Go 和 Python/pytest。
---

# 局部变异测试

**如果把一条业务规则改错，现有测试能发现吗？** 能直接重放原始故障时，先用它验证。

## 1. 选定行为

从需求、契约或已知故障确定**正确行为、预期错误和相关测试**。例如满 100 元免运费，把条件改成超过 100 元后，金额恰好为 100 元的测试应失败。

即使只改了测试，也要选中它保护的生产代码。每次限定一个生产文件，只运行可信的本地测试。临时副本隔离文件改动，无法隔离网络或外部服务。

## 2. 验证

在项目或模块根目录运行。将 **RUN** 设为本 Skill 内 [run.py](scripts/run.py) 的绝对路径。需要 **Python 3.11+**、macOS 或 Linux，以及项目的测试环境。

**自动变异**　按语言选一条命令，替换示例路径、行号或函数名。用 **--details** 核对是否实际生成了预期错误。

```bash
python3 "$RUN" src/shipping.ts --lines 12 --test tests/shipping.test.ts --details
python3 "$RUN" shipping.go --lines 12 --test TestFreeShipping --details
python3 "$RUN" shipping.py --function free_shipping --test test_shipping.py --details
```

**定向变异**　工具无法生成目标错误，或需要定位具体失败用例时，用 **--replace** 指定唯一匹配的原文与替换文本。脚本只改临时副本中的生产文件，依次运行原版、故障版和恢复版。

```bash
python3 "$RUN" shipping.py --test test_shipping.py --replace 'total >= 100' 'total > 100'
```

默认单进程执行变异，最多 3 个 worker，单次预算 60 秒。缺少工具、版本冲突、测试未匹配或需要缩小范围时，查[工具准备与排错](references/tools.md)。超时就报告未完成。

## 3. 判断与反馈

自动变异只能说明**所选测试集**能否发现该错误。要确认具体用例或断言，须用 **--replace** 重放并核对失败原因。证据不足时标为未确认。

- **observed**　已执行的变异均被检测。先确认目标错误在 **detected** 中，再判定该行为有保护。
- **survived**　逐项核对 **findings**。只有改变了约定行为且测试仍通过，才算保护缺口。等价变异不算。
- **test-failed**　定向变异后测试失败。只有预期断言失败才能证明有效。
- **incomplete**　说明失败原因和未验证范围。空结果、基线失败或超时均不能证明测试有效。

反馈**目标行为、实际变异、测试反应、耗时和必要建议**。要认定某次改动削弱了测试，须固定生产代码、故障和运行条件，证明原测试能发现错误，修改后的测试却放过了它。
