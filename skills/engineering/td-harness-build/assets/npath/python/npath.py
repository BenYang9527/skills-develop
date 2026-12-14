"""估计 Python 3.11+ 源码中每个 def 和 async def 的无环路径数。"""

import argparse
import ast
import json
import sys
from pathlib import Path

MAX_NPATH = 32


def comparison(node):
    # 中间比较失败即停止。最后一次比较仅在用作条件时区分真假出口。
    live, stopped = expression(node.left), 0
    for right in node.comparators[:-1]:
        live *= expression(right)
        stopped += live
    live *= expression(node.comparators[-1])
    return live, stopped + live


def condition(node):
    """分别计数条件为真和为假的路径。"""
    if isinstance(node, ast.Compare):
        return comparison(node)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return condition(node.operand)[::-1]
    if isinstance(node, ast.BoolOp):
        yes, no = condition(node.values[0])
        for operand in node.values[1:]:
            right_yes, right_no = condition(operand)
            if isinstance(node.op, ast.And):
                yes, no = yes * right_yes, no + yes * right_no
            else:
                yes, no = yes + no * right_yes, no * right_no
        return yes, no
    if isinstance(node, ast.IfExp):
        yes, no = condition(node.test)
        a, b = condition(node.body)
        c, d = condition(node.orelse)
        return yes * a + no * c, yes * b + no * d
    choices = expression(node)
    return choices, choices


def expression(node):
    if isinstance(node, ast.Compare):
        _, paths = comparison(node)
        return paths
    if isinstance(node, ast.Lambda):
        return 1
    if isinstance(node, ast.BoolOp):
        paths = expression(node.values[-1])
        for operand in reversed(node.values[:-1]):
            yes, no = condition(operand)
            paths = (
                yes * paths + no if isinstance(node.op, ast.And) else yes + no * paths
            )
        return paths
    if isinstance(node, ast.IfExp):
        yes, no = condition(node.test)
        return yes * expression(node.body) + no * expression(node.orelse)
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        paths = (
            expression(node.key) * expression(node.value)
            if isinstance(node, ast.DictComp)
            else expression(node.elt)
        )
        for clause in reversed(node.generators):
            for test in reversed(clause.ifs):
                yes, no = condition(test)
                paths = yes * paths + no
            paths = expression(clause.iter) * (1 + paths)
        return paths
    paths = 1
    for child in ast.iter_child_nodes(node):
        paths *= expression(child)
    return paths


# 按继续、终止、跳出循环三种出口计数。continue 到达回边，该路径终止。
def scale(k, paths):
    return tuple(n * k for n in paths)


def merge(left, right):
    return tuple(a + b for a, b in zip(left, right))


def block(statements):
    live, stop, leave = 1, 0, 0
    for node in statements:
        if not live:
            break
        a, b, c = statement(node)
        live, stop, leave = live * a, stop + live * b, leave + live * c
    return live, stop, leave


def try_paths(node):
    live, stop, leave = block(node.body)
    paths = merge((0, stop, leave), scale(live, block(node.orelse)))
    for handler in node.handlers:
        paths = merge(paths, block(handler.body))
    a, b, c = block(node.finalbody)
    return merge(scale(a, paths), scale(sum(paths), (0, b, c)))


def statement(node):
    if isinstance(node, ast.If):
        yes, no = condition(node.test)
        return merge(scale(yes, block(node.body)), scale(no, block(node.orelse)))
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return 1, 0, 0
    if isinstance(node, (ast.Return, ast.Raise)):
        return 0, expression(node), 0
    if isinstance(node, ast.Continue):
        return 0, 1, 0
    if isinstance(node, ast.Break):
        return 0, 0, 1
    if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
        yes, no = condition(node.test) if isinstance(node, ast.While) else (1, 1)
        live, stop, leave = block(node.body)
        paths = merge(
            scale(no, block(node.orelse)), (leave * yes, (live + stop) * yes, 0)
        )
        return (
            paths
            if isinstance(node, ast.While)
            else scale(expression(node.iter), paths)
        )
    if isinstance(node, ast.Try):
        return try_paths(node)
    if isinstance(node, (ast.With, ast.AsyncWith)):
        paths = block(node.body)
        for item in node.items:
            paths = scale(expression(item), paths)
        return paths
    if isinstance(node, (ast.TryStar, ast.Match)):
        raise NotImplementedError(f"第 {node.lineno} 行不支持 {type(node).__name__}")
    if isinstance(node, ast.Assert):
        return (*condition(node.test), 0)
    return expression(node), 0, 0


def scan(files, all_functions=False):
    count = 0
    rows = []
    for path in files:
        if path.suffix != ".py":
            raise ValueError(f"需要 Python 源文件：{path}")
        tree = ast.parse(path.read_bytes(), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            count += 1
            location = f"{path.as_posix()}:{node.lineno}:{node.col_offset + 1}"
            try:
                score = sum(block(node.body))
            except NotImplementedError as error:
                raise ValueError(f"{location} {node.name} {error}") from error
            if all_functions or score > MAX_NPATH:
                rows.append({"id": location, "name": node.name, "value": str(score)})
    if not count:
        raise ValueError("没有可测函数")
    return {"functions": count, "npath": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="输出全部函数")
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(scan(args.files, args.all), ensure_ascii=False))
    except (OSError, ValueError, SyntaxError) as error:
        sys.exit(str(error))
