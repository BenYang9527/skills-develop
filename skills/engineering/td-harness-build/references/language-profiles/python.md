# Python 检查参考

> 建立或补充 Python 检查入口时读取。先核实 pyproject.toml、锁文件、测试框架和 CI。门槛见 [verification.md](../../assets/project/docs/verification.md)。以下版本是评估基线。

## 工具选择

| 检查 | 选择 / 已评估版本 | 采用理由 / 限制 |
|---|---|---|
| UT / 覆盖 | 已有框架优先；无框架默认 [pytest](https://docs.pytest.org/en/stable/getting-started.html) + [pytest-cov](https://pytest-cov.readthedocs.io/en/latest/) | 断言和 fixture 简洁；生成当前源码覆盖数据，保留既有 unittest 等方案 |
| 圈复杂度 | [Ruff](https://docs.astral.sh/ruff/rules/complex-structure/) 0.16.10 C901 | 成熟 lint 入口；max-complexity 配置为 10 |
| 认知复杂度 | [complexipy](https://github.com/rohaquinlop/complexipy) 8.0.1 | 可直接检查 15 门槛，已测边界 |
| 嵌套深度 | [Ruff 0.16.10 PLR1702](https://docs.astral.sh/ruff/rules/too-many-nested-blocks/) | 复用 Ruff，单独启用此预览规则。同一文件中两个 4 层函数均应通过，再加一个 5 层函数应只报告后者 |
| CRAP | [poly-crap](https://github.com/drew-simmons/poly-crap) 0.8.2 | 与 JS/TS 共用；读取覆盖文件，生态较小 |
| NPath | [Python 脚本与测试](../../assets/npath/python/) | 标准库 ast 解析 def 与 async def，嵌套函数独立计数 |
| 调用深度 | ast 与符号绑定 | 按模块导入和作用域解析直接调用，标明动态调用边界。按[共享接入](../setup-checks.md#npath-与调用深度)复验 |
| 重复检测 | [jscpd共享接入](../setup-checks.md#4-重复代码检测jscpd) | 版本、范围与验证只维护在共享指导；已有有效工具继续沿用 |

## 命令与配置

**NPath**　使用 Python 3.11+。在脚本目录运行 `python -m unittest test_npath`，项目入口调用 `python <脚本目录>/npath.py <源码文件…>`。不展开 lambda，遇到函数内的 match 或 except* 会报分析失败。目标项目有这些语法时先补样例和支持。

**poly-crap 是独立 Rust CLI，不是 pip/npm 包。** 从官方 Release 获取对应平台的固定版本，或用 **cargo install poly-crap --version 0.8.2 --locked --root <工具目录>** 安装；核对校验和／版本，再记录可执行文件路径，不写进 Python 或 Node 依赖清单。

**无测试框架时**：在项目虚拟环境安装兼容的 pytest、pytest-cov，并按现有依赖方式锁定。固定入口为 **python -m pytest**；覆盖命令指定生产模块，例如 **python -m pytest --cov=package_name --cov-report=term-missing --cov-report=xml**。替换示例包名，先验证一个实际行为的通过与失败；未收集到测试不能记为通过。

Anki 等宿主依赖在 UT 中隔离，真实宿主行为另验。没有 Makefile 使用项目既有脚本或记录直接命令。

安装沿用项目虚拟环境及依赖管理方式，锁定兼容版本；不修改系统 Python。Verification 引用 UT、覆盖率和 CRAP 入口，编码规范维护 Ruff 和 complexipy 入口。

保留常规 lint 的阻断规则。以下审阅命令传入已筛选的生产源码，分别运行以隔离预览规则。项目禁用预览时，用标准库 `ast` 补嵌套检查，复验同文件样例。

```text
ruff check --isolated --select C901 --config 'lint.mccabe.max-complexity=10' --output-format json <源码范围>
ruff check --isolated --preview --select PLR1702 --config 'lint.pylint.max-nested-blocks=4' --output-format json <源码范围>
complexipy <源码范围> --max-complexity-allowed 15 --ignore-complexity --plain
poly-crap --path <生产源码目录> --coverage <当前覆盖XML> --threshold 10 --min 0 --format json
```

## 结果核对与缺口

Ruff 退出码 1 时，只有非空 JSON 报告中每项都是本次指定规则，才转为审阅。其他错误仍阻断。complexipy 读取函数实测值，超过 15 的列入审阅。用 15／16 和无效源码分别复验。已有配置启用相同规则时，避免在常规 lint 中重复阻断。

UT 独立成功后核对覆盖输入有效性。poly-crap 的 `coverage:null`、错误源码映射或缺少相关函数覆盖不能因低分而通过。相关模块全量计算后 AI 对照 git diff，独立 Reviewer 核对变化函数；可靠支持自动筛选时可使用。

重复检测按共享指导接入。架构依赖检查复用已有入口，缺少必要检查时明确报告缺口。
