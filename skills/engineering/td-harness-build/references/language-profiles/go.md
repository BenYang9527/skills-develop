# Go 检查参考

> 建立或补充 Go 项目检查入口时读取。先复用项目配置，再使用本参考；通过条件统一见 [verification.md](../../assets/project/docs/verification.md)。以下版本是评估基线，不代表已安装。

## 工具选择

| 检查 | 选择 | 采用理由 / 限制 |
|---|---|---|
| UT / 覆盖 | 项目现有 `go test` 入口 | 标准工具；复用同次成功 UT 的覆盖数据 |
| 圈 / 认知复杂度 | golangci-lint 2.12.2 的 gocyclo / gocognit | 共用 [lint 配置](../../assets/.golangci.yml)，单独输出审阅项，保留同一行上的多项告警 |
| 嵌套深度 | Go 标准库 `go/ast` | revive 1.15.0 和 1.17.1 的 max-control-nesting 漏报五层 `for range`，同级 `else if` 也会误报。保留其他 revive 规则 |
| CRAP | [padiazg/go-crap](https://github.com/padiazg/go-crap) v0.5.1 | 复用 UT 覆盖文件，实测圈复杂度与 gocyclo 一致。按覆盖块计，可能与 Go 语句覆盖率不同。构建工具需要 Go 1.26.2，不修改项目 go.mod |
| NPath | [Go 脚本与测试](../../assets/npath/go/) | 用 x/tools/go/cfg 构建控制流图，补计短路求值。每个 case 值独立判断 |
| 调用深度 | go/packages + go/types | 解析跨包调用和方法接收者，按[共享接入](../setup-checks.md#npath-与调用深度)复验 |
| 重复检测 | [jscpd共享接入](../setup-checks.md#4-重复代码检测jscpd) | 版本、范围与验证只维护在共享指导；已有有效工具继续沿用 |
| 架构依赖 | 项目 depguard 规则 + Go 编译 | 只检查项目明确的禁止依赖与循环；函数语义归属仍需独立 Review |

## Go 单元测试默认方案

**go test** 负责运行；**testify/assert、require** 负责断言；需要隔离的 Go 接口统一使用 **mockgen + gomock**。按需采用 **httptest** 或 **go-sqlmock** 验证 HTTP / SQL 交互；不整批安装所有工具。已有工具或项目规则冲突时，先按升级规则确认迁移范围。

### 安装与版本

先核对 **go.mod、工具锁定方式、项目安装脚本和当前平台**，只补缺失项，不为检查工具改变项目语言版本。

在实际 Go 模块目录核对已有 lint 配置；缺少时以 [配置样例](../../assets/.golangci.yml) 为起点，按项目版本和源码范围适配，再验证固定命令。骨架脚本不自动复制语言配置。

```bash
# 已有 Go 环境的检查示例；读取实际结果，不用后续 echo 掩盖失败
go version
go env GOTOOLCHAIN

# macOS 且项目已选择 Homebrew 管理 Go 时的安装示例
brew install go
```

Windows / Linux 按项目包管理方式或官方对应平台安装方式填写，不执行 brew 示例。只在必要且已获授权时修改 PATH 等环境配置；完成后报告实际操作与未完成项，不用新安装覆盖已可用的环境。

### 接口替身生成

**mockgen** 从接口生成替身，**gomock** 配置返回值和调用核验。固定兼容项目的生成器及运行库版本，维护唯一生成入口、源接口和输出位置，不手写替身或修改生成文件。

```text
# 示例：接入时替换固定版本与项目路径，不能原样执行
go run go.uber.org/mock/mockgen@<固定版本> -source=<接口文件> -destination=<生成文件> -package=<生成包名>
```

接口变化后重新生成，核对差异并运行受影响测试。仅需固定返回值时也配置生成替身；参数、次数和顺序只约束需要验证的行为。纯函数直接测试，不为采用工具强制增加无用接口。禁止用 gomonkey / monkey 运行时 patch 生产函数绕过隔离设计。

### 文件组织与执行示例

沿用项目测试布局。Go 默认使用 **_test.go**，内部测试可同包，公开 API 黑盒测试可用外部测试包。相似场景可用表驱动，不要求所有用例共用一个文件或写法。

```text
# 示例包名和用例名须替换为项目实际值
go test ./...
go test ./internal/service/... -run '^TestCreateUser$' -count=1 -v
go test ./... -coverprofile=coverage.out
go tool cover -func=coverage.out
```

先确认 UT 成功，再分析同次生成的覆盖文件；不要因报告命令成功而忽略测试失败。项目使用嵌套 module 时按实际模块运行。

Go 并发代码须执行适用范围的 **go test -race**；平台或工具不支持时按验证规则报告缺口，不擅自省略。Fuzz 与 Benchmark 仅在 Plan 需要时使用，不作为每次任务必跑项。

## 命令落点

**NPath**　把 Go 目录作为独立工具模块。示例用 Go 1.24 和 x/tools v0.41.0，不修改业务 go.mod。在工具目录执行 `go test ./...` 和 `go build -o npath .`，再从项目根运行 `<工具目录>/npath <源码文件…>`。按源码语法处理直接 panic，不推断其他调用是否返回。

以下尖括号是待填写参数，不是可直接执行的命令。落到项目文档时换成真实目录、文件和配置，验证一次后作为固定入口；每次任务只改变范围。

Verification 引用：

```text
<项目 UT 命令，生成本次 coverage.out>
go-crap scan --coverage-profile <coverage.out> --threshold 10 --format json <源码范围>
```

编码规范维护：

```text
golangci-lint run ./...
golangci-lint run --enable-only gocyclo,gocognit --uniq-by-line=false --max-same-issues 0 --max-issues-per-linter 0 --show-stats=false --output.json.path stdout ./...
dupl -t 150 -plumbing -files < <显式源码文件清单>
```

样例配置把复杂度留给第二条命令。接入脚本仅将退出码 1 且 JSON 中有诊断且全部为 gocyclo 或 gocognit 的情况转为审阅报告。类型错误、工具故障和报告缺失仍失败。用 16 个平行 if 验证同一函数的圈复杂度 17 和认知复杂度 16 都会报告。

嵌套检查与调用深度共用语法树。按函数或闭包独立计算，`if`、`for`、`range`、`switch`、类型开关和 `select` 进入控制体加一层，`else if` 同级，普通块和 `case` 不加层。验证 4／5 层循环、混合控制流、同级条件和闭包。

以上 dupl 命令仅供已有 **mibk/dupl v1.1.0** 项目沿用；新接入默认见共享jscpd指导，不额外安装两套。`150` 是重复候选的检测起点，不是函数行数或零重复门槛。重复扫描的输入先排除生成代码；读取两端位置和语义，不自动抽象。

## 结果核对

go-crap 默认阈值为 30，须显式传入项目值。核对逐函数分数和超标摘要，超标只触发审阅，不加 `--fail-above`。

UT 必须独立成功，覆盖文件必须与当前源码和范围匹配。go-crap 的成功退出或低分不能证明 UT 已成功，也不能证明覆盖输入有效。计算范围排除生成代码和测试代码，测试质量另行审查。

depguard 的文件范围要同时覆盖目录直接文件和子目录。禁止包规则区分包本身、子包及相似名字；按本项目分层制定，不把某个项目的 helper/logic 名称强加到所有项目。
