# JavaScript / TypeScript 检查参考

> 建立或补充 JS/TS 检查入口时读取。先核实 package.json、锁文件、Node 版本、测试及 ESLint 配置。门槛见 [verification.md](../../assets/project/docs/verification.md)。

## 工具选择

| 检查 | 选择 / 已评估版本 | 采用理由 / 限制 |
|---|---|---|
| UT / 覆盖 | 已有框架优先；无框架默认 [Vitest](https://vitest.dev/guide/) + 匹配版本的 @vitest/coverage-v8 | 可测 JS/TS，集成断言与 Mock；保留 Jest、Vitest、node:test 等既有方案 |
| 圈复杂度 / 嵌套 | [ESLint](https://eslint.org/docs/latest/rules/) 10.12.0：complexity / max-depth | 沿用 ESLint 的分支和嵌套口径，分别配置 10 / 4 |
| 认知复杂度 | [eslint-plugin-sonarjs](https://github.com/SonarSource/SonarJS) 4.2.2 | 配置 sonarjs/cognitive-complexity 为 15；TS parser 按项目匹配 |
| CRAP | [poly-crap](https://github.com/drew-simmons/poly-crap) 0.8.2 | 与 Python 共用，直接读取 LCOV。覆盖映射须验证 |
| NPath | [TypeScript 脚本与测试](../../assets/npath/typescript/) | 复用 TypeScript Compiler API，计入实参、对象和数组中的条件表达式。纯 JS 另验 |
| 调用深度 | TypeScript Compiler API | 据声明定位实现，可与 NPath 共用 Program。按[共享接入](../setup-checks.md#npath-与调用深度)复验 |
| 重复检测 | [jscpd共享接入](../setup-checks.md#4-重复代码检测jscpd) | 版本、范围与验证只维护在共享指导；已有有效工具继续沿用 |

## 命令与配置

**NPath**　复用项目锁定的 TypeScript，已测 Node 24.15.0、TypeScript 6.0.2。在脚本目录运行 `node --test npath.test.mjs`。固定入口调用 `node <脚本目录>/npath.mjs <源码文件…>`，已有 Program 可直接调用 `measureNPath(sourceFiles)`。可选链和空值合并按直线处理，标签语句和 with 报分析失败。

**poly-crap 是独立 Rust CLI，不是 pip/npm 包。** 从官方 Release 获取对应平台的固定版本，或用 **cargo install poly-crap --version 0.8.2 --locked --root <工具目录>** 安装；核对校验和／版本，再记录可执行文件路径，不写进 Python 或 Node 依赖清单。

**无测试框架时**：核对 Node 与构建依赖，安装兼容的 Vitest 和同版本覆盖插件，写入项目开发依赖及锁文件。添加固定 **test**、**test:coverage** 入口，分别执行 **vitest run**、**vitest run --coverage**，覆盖输出包含 LCOV。先验证一个实际行为的通过与失败；不把“未找到测试”配置成成功。

当前版本不兼容时选兼容版本或报告缺口，不升级项目运行时来迁就工具。Obsidian 等宿主 API 在 UT 中隔离；界面与真实宿主行为另验。没有 Makefile 直接用 package scripts。

Verification 引用实际 UT、覆盖率和 CRAP 入口；编码规范维护实际 lint 和类型检查入口。使用项目包管理器及锁文件，不用每次下载 latest 的临时命令。

以下规则以警告触发审阅。已有 `--max-warnings 0` 时，隔离这几项或把其他须阻断的警告显式设为错误。保留原插件和文件范围。

```json
{
  "complexity": ["warn", 10],
  "max-depth": ["warn", 4],
  "sonarjs/cognitive-complexity": ["warn", 15]
}
```

CRAP 命令样例；尖括号须替换成项目真实参数：

```text
poly-crap --path <生产源码目录> --coverage <当前LCOV或Cobertura文件> --threshold 10 --min 0 --format json
```

生产代码指标统计排除测试和生成代码。常规扫描和测试发现均排除覆盖率报告及工具临时目录。

Vitest 项目使用匹配版本的覆盖 provider 和 `vitest run --coverage`，配置 LCOV 输出再交给 poly-crap。隔离试跑中 `c8 ... vitest run` 虽然测试成功，却生成了空 LCOV；不能只凭文件存在就接入 CRAP。

## 结果核对与缺口

先证明当前 UT 成功，再核对覆盖文件确实匹配当前源码；poly-crap 的 `coverage:null` 或输入不匹配不能判通过。读取逐函数结果，超标只报告，不加 `--fail-above`。

默认在相关模块全量计算，AI 对照 git diff，独立 Reviewer 核对变化函数；可靠支持自动筛选时可使用。CRAP 只评价生产代码，独立 Reviewer 核对测试有效性。

重复检测按共享指导接入。架构依赖检查复用已有入口，缺少必要检查时明确报告缺口。
