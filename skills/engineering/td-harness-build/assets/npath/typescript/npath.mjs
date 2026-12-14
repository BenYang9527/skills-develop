// 按函数估计无环结构路径。调用方传入筛选后的 SourceFile，可以直接复用现有 Program。
import { existsSync, readFileSync, realpathSync } from "node:fs";
import process from "node:process";
import { relative, sep } from "node:path";
import { pathToFileURL } from "node:url";
import ts from "typescript";

export const MAX_NPATH = 32n;

// 条件按真、假分开计数，只有实际求值的右侧才贡献路径。
function condition(node) {
  if (ts.isParenthesizedExpression(node)) return condition(node.expression);
  if (
    ts.isPrefixUnaryExpression(node) &&
    node.operator === ts.SyntaxKind.ExclamationToken
  ) {
    return condition(node.operand).reverse();
  }

  if (ts.isBinaryExpression(node)) {
    const op = node.operatorToken.kind;
    if (
      op === ts.SyntaxKind.AmpersandAmpersandToken ||
      op === ts.SyntaxKind.BarBarToken
    ) {
      const [yes, no] = condition(node.left);
      const [rightYes, rightNo] = condition(node.right);
      return op === ts.SyntaxKind.AmpersandAmpersandToken
        ? [yes * rightYes, no + yes * rightNo]
        : [yes + no * rightYes, no * rightNo];
    }
  }

  if (ts.isConditionalExpression(node)) {
    const [yes, no] = condition(node.condition);
    const [a, b] = condition(node.whenTrue);
    const [c, d] = condition(node.whenFalse);
    return [yes * a + no * c, yes * b + no * d];
  }

  const paths = expression(node);
  return [paths, paths];
}

// 赋值或传参只计求值路径。遍历所有子表达式，嵌套函数另算。
function expression(node) {
  if (!node) return 1n;
  if (ts.isFunctionLike(node)) {
    return node.name && ts.isComputedPropertyName(node.name)
      ? expression(node.name.expression)
      : 1n;
  }

  if (ts.isConditionalExpression(node)) {
    const [yes, no] = condition(node.condition);
    return yes * expression(node.whenTrue) + no * expression(node.whenFalse);
  }

  if (ts.isBinaryExpression(node)) {
    const op = node.operatorToken.kind;
    if (
      op === ts.SyntaxKind.AmpersandAmpersandToken ||
      op === ts.SyntaxKind.BarBarToken
    ) {
      const [yes, no] = condition(node.left);
      const right = expression(node.right);
      return op === ts.SyntaxKind.AmpersandAmpersandToken
        ? yes * right + no
        : yes + no * right;
    }
  }

  let paths = 1n;
  ts.forEachChild(node, (child) => {
    paths *= expression(child);
  });
  return paths;
}

// 四类出口依次为继续执行、终止、break、continue。仅继续执行的路径与后续语句相乘。
const flow = (next, stop = 0n, leave = 0n, skip = 0n) => [
  next,
  stop,
  leave,
  skip,
];
const add = (left, right) => left.map((n, i) => n + right[i]);
const scale = (count, paths) => paths.map((n) => n * count);
const total = (paths) => paths.reduce((a, b) => a + b);
const straight = flow(1n);

function append([next, stop, leave, skip], tail) {
  return add(flow(0n, stop, leave, skip), scale(next, tail));
}

function sequence(statements, tail = straight) {
  let paths = straight;
  for (const node of statements) {
    if (!paths[0]) return paths;
    paths = append(paths, statement(node));
  }

  return append(paths, tail);
}

function switchPaths(node) {
  // 穿透时只执行后续语句，不再求值 case 标签。
  const cases = [];
  let tail = straight;
  let fallback = straight;
  for (const clause of [...node.caseBlock.clauses].reverse()) {
    tail = sequence(clause.statements, tail);
    const [next, stop, leave, skip] = tail;
    const body = flow(next + leave, stop, 0n, skip);
    if (ts.isDefaultClause(clause)) fallback = body;
    else cases.push({ test: clause.expression, body });
  }

  // 仅未匹配的路径继续比较下一个 case，最后才使用 default。
  let paths = fallback;
  for (const { test, body } of cases) {
    paths = scale(expression(test), add(body, paths));
  }

  return scale(expression(node.expression), paths);
}

// 循环回边终止当前无环路径，只有未进入循环及 break 的路径继续执行。
function loopPaths(node) {
  const [next, stop, leave, skip] = statement(node.statement);
  if (ts.isDoStatement(node)) {
    const [yes, no] = condition(node.expression);
    return flow(leave + (next + skip) * no, stop + (next + skip) * yes);
  }

  if (ts.isForOfStatement(node) || ts.isForInStatement(node)) {
    return scale(
      expression(node.expression),
      flow(1n + leave, next + stop + skip),
    );
  }

  const test = ts.isWhileStatement(node) ? node.expression : node.condition;
  const [yes, no] = test ? condition(test) : [1n, 0n];
  const back = (next + skip) * expression(node.incrementor);
  return scale(
    expression(node.initializer),
    flow(no + yes * leave, yes * (back + stop)),
  );
}

function tryPaths(node) {
  let paths = statement(node.tryBlock);
  if (node.catchClause) paths = add(paths, statement(node.catchClause.block));
  if (!node.finallyBlock) return paths;
  const [next, stop, leave, skip] = statement(node.finallyBlock);
  return add(
    scale(next, paths),
    scale(total(paths), flow(0n, stop, leave, skip)),
  );
}

function statement(node) {
  if (!node) return straight;
  if (ts.isBlock(node)) return sequence(node.statements);
  if (ts.isIfStatement(node)) {
    const [yes, no] = condition(node.expression);
    return add(
      scale(yes, statement(node.thenStatement)),
      scale(no, statement(node.elseStatement)),
    );
  }

  if (ts.isReturnStatement(node) || ts.isThrowStatement(node))
    return flow(0n, expression(node.expression));
  if (ts.isBreakStatement(node)) return flow(0n, 0n, 1n);
  if (ts.isContinueStatement(node)) return flow(0n, 0n, 0n, 1n);
  if (ts.isIterationStatement(node, false)) return loopPaths(node);
  if (ts.isSwitchStatement(node)) return switchPaths(node);
  if (ts.isTryStatement(node)) return tryPaths(node);
  return flow(expression(node));
}

function location(node, source) {
  const pos = source.getLineAndCharacterOfPosition(node.getStart(source));
  const file = relative(process.cwd(), source.fileName).split(sep).join("/");
  return `${file}:${pos.line + 1}:${pos.character + 1}`;
}

function countPaths(node) {
  let score = ts.isBlock(node.body)
    ? total(statement(node.body))
    : expression(node.body);
  for (const parameter of node.parameters) {
    score *= expression(parameter.initializer) * expression(parameter.name);
  }

  return score;
}

function describe(node, source) {
  const id = location(node, source);
  const name =
    node.name?.getText(source) ??
    node.parent.name?.getText(source) ??
    "<anonymous>";
  const owner = ts.isClassLike(node.parent)
    ? node.parent.name?.text
    : undefined;
  try {
    return {
      id,
      name: owner ? `${owner}.${name}` : name,
      value: String(countPaths(node)),
    };
  } catch (error) {
    throw new Error(`${id} ${error.message}`, { cause: error });
  }
}

/** 汇总生产源码。默认仅列超标函数，all 用于复算和回归。 */
export function measureNPath(sources, all = false) {
  let functions = 0;
  const npath = [];
  for (const source of sources) {
    if (source.parseDiagnostics.length) {
      const message = ts.flattenDiagnosticMessageText(
        source.parseDiagnostics[0].messageText,
        " ",
      );
      throw new Error(`${source.fileName} ${message}`);
    }

    function visit(node) {
      if (ts.isLabeledStatement(node) || ts.isWithStatement(node)) {
        throw new Error(
          `${location(node, source)} NPath 不支持带标签的语句或 with`,
        );
      }

      if (ts.isFunctionLike(node) && node.body) {
        const row = describe(node, source);
        functions++;
        if (all || BigInt(row.value) > MAX_NPATH) npath.push(row);
      }

      ts.forEachChild(node, visit);
    }

    visit(source);
  }

  if (!functions) throw new Error("没有可测函数");
  return { functions, npath };
}

function loadFile(file) {
  if (!/\.[cm]?tsx?$/.test(file) || /\.d\.[cm]?ts$/.test(file))
    throw new Error(`需要 TypeScript 源文件：${file}`);
  return ts.createSourceFile(
    file,
    readFileSync(file, "utf8"),
    ts.ScriptTarget.Latest,
    true,
  );
}

if (
  process.argv[1] &&
  existsSync(process.argv[1]) &&
  import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href
) {
  const files = process.argv.slice(2);
  const all = files[0] === "--all";
  if (all) files.shift();
  const result = measureNPath(files.map(loadFile), all);
  process.stdout.write(JSON.stringify(result) + "\n");
}
