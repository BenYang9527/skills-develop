"""Run one scoped mutation check in a disposable snapshot (Python 3.11+, POSIX)."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tomllib
import tempfile
import time
from collections import Counter

from tools_local import python_for, resolve

ENGINES = {".ts": "stryker", ".tsx": "stryker", ".go": "gremlins", ".py": "mutmut"}
SKIP = {"venv", "__pycache__", "mutants", "node_modules", "reports", "coverage"}

# Keep project-specific switches and secrets out of the inherited environment.
RUNTIME_ENV = {
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TZ",
    "TMPDIR",
    "TMP",
    "TEMP",
    "XDG_CACHE_HOME",
    "XDG_CONFIG_HOME",
    "GOPATH",
    "GOROOT",
    "GOCACHE",
    "GOMODCACHE",
    "GOPROXY",
    "GOSUMDB",
    "GOTOOLCHAIN",
    "CGO_ENABLED",
    "CC",
    "CXX",
    "SDKROOT",
    "DEVELOPER_DIR",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
}


def command(argv, cwd=None, env=None, check=True):
    base = {k: v for k, v in os.environ.items() if k in RUNTIME_ENV}
    base.update(
        PYTHONDONTWRITEBYTECODE="1", GOWORK="off", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1"
    )
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env=base | (env or {}),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            code = proc.wait()
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            raise
        log.seek(max(0, log.tell() - 16384))
        output = log.read().decode(errors="replace")
    if check and code:
        # Preserve the cause even if a tool ends its log with a long stack trace.
        cause = next(
            (
                line
                for line in output.splitlines()
                if re.search(r"Cannot find|ModuleNotFoundError|ImportError|^FAILED |^ERROR:", line)
            ),
            "",
        )
        tail = output[-1100:]
        prefix = cause[:360] + "\n" if cause and cause not in tail else ""
        raise ValueError(f"{Path(argv[0]).name} exited {code}: {prefix}{tail}")
    return output if check else (code, output)


def local_file(name):
    p = Path(name)
    if (
        p.is_absolute()
        or ".." in p.parts
        or not p.is_file()
        or p.resolve() != Path.cwd() / p
        or any(x in SKIP or x.startswith(".") for x in p.parts[:-1])
        or p.name.startswith((".env", ".td-results"))
        or p.name in {".netrc", ".npmrc"}
        or re.search(r"[\n\r*?\[\]{}!:,]", str(p))
    ):
        raise ValueError(f"需要项目内无通配符的普通文件路径 {p}")
    return p


def scope(spec, source):
    if spec is None:
        return []
    nums = set()
    for part in spec.split(","):
        if not re.fullmatch(r"[1-9]\d*(-[1-9]\d*)?", part):
            raise ValueError("行号格式应为 24,46-49")
        bounds = list(map(int, part.split("-")))
        if not bounds[0] <= bounds[-1] <= len(source.splitlines()):
            raise ValueError(f"行号越界 {part}")
        nums.update(range(bounds[0], bounds[-1] + 1))
    return sorted(nums)


def dependencies(root, work):
    # Copy the directory structure, not the package trees. Keep caches private
    # and point workspace links at the snapshot, never at the live source.
    def bind(src, dst):
        dst.mkdir(exist_ok=True)
        for entry in src.iterdir():
            if entry.name.startswith(".") and entry.name != ".bin":
                continue
            target = entry.resolve()
            if entry.name.startswith("@") and entry.is_dir():
                bind(entry, dst / entry.name)
            else:
                if target.is_relative_to(root) and "node_modules" not in target.relative_to(root).parts:
                    target = work / target.relative_to(root)
                (dst / entry.name).symlink_to(target, target_is_directory=entry.is_dir())

    bind(root / "node_modules", work / "node_modules")
    for subdir in work.rglob("package.json"):
        parent = subdir.parent.relative_to(work)
        dep = root / parent / "node_modules"
        if parent.parts and dep.is_dir():
            bind(dep, work / parent / "node_modules")


def snapshot(root, work, ts):
    if work.resolve().is_relative_to(root):
        raise ValueError("请将 TMPDIR 设在项目之外")

    def skip(folder, names):
        return [
            n
            for n in names
            if n in SKIP
            or n in {".git", ".netrc", ".npmrc"}
            or (n.startswith(".") and (Path(folder) / n).is_dir())
            or n.startswith((".env", ".td-results", ".git-"))
            or n.endswith((".sqlite", ".sqlite-shm", ".sqlite-wal", ".pyc"))
            or (Path(folder) / n).is_symlink()
            or not ((Path(folder) / n).is_dir() or (Path(folder) / n).is_file())
        ]

    shutil.copytree(root, work, ignore=skip)
    if ts:
        dependencies(root, work)


def stryker(a, work, modules):
    from tools_local import CORE, RUNNER

    # Share installed packages without sharing the project test cache.
    if modules == Path.cwd() / "node_modules":
        modules = work / "node_modules"
    opts = dict(
        mutate=[f"{a.src}:{i}-{i}" for i in a.nums] or [str(a.src)],
        testRunner="vitest",
        testFiles=[str(a.test)],
        coverageAnalysis="perTest",
        concurrency=a.workers,
        incremental=False,
        reporters=["json"],
        jsonReporter={"fileName": ".td-results.json"},
        ignorePatterns=["node_modules"],
        plugins=[str(modules / RUNNER / "dist/src/index.js")],
    )
    if a.config:
        opts["vitest"] = {"configFile": str(a.config)}
    (work / "td-stryker.json").write_text(json.dumps(opts))
    command(["node", modules / CORE / "bin/stryker.js", "run", "td-stryker.json"], cwd=work)
    report = json.loads((work / ".td-results.json").read_text())
    for path, file in report["files"].items():
        for row in file["mutants"]:
            line = row["location"]["start"]["line"]
            if Path(path) != a.src or (a.nums and line not in a.nums):
                raise ValueError("Stryker 结果超出指定范围")
            yield row["status"].lower(), f"{line} {row['mutatorName']} → {row['replacement'][:120]}"


def go_env(a):
    if a.test:
        if not re.fullmatch(r"Test\w+(?:,Test\w+)*", a.test):
            raise ValueError("Go --test 接收 Test 名称，逗号分隔")
        return {"GOFLAGS": "-run=^(" + a.test.replace(",", "|") + ")$"}
    return {}


def gremlins(a, work, tool):
    # Gremlins 0.6 compares filenames relative to the package under test.
    # Only the temporary Git index receives a synthetic parent with marked lines.
    pkg = work / a.src.parent

    def git(*args):
        return command(
            [
                "git",
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "user.name=Probe",
                "-c",
                "user.email=probe@example.invalid",
                *args,
            ],
            cwd=pkg,
        ).strip()

    git("init", "-q")
    git("config", "diff.context", "0")
    original = (work / a.src).read_bytes()
    chosen = set(a.nums)
    marked = b"".join(
        b"// td-parent\n" if not chosen or n in chosen else line
        for n, line in enumerate(original.splitlines(True), 1)
    )
    if marked == original:
        raise ValueError("无法生成局部 diff")
    marker = pkg / ".td-parent"
    marker.write_bytes(marked)
    blob = git("hash-object", "-w", marker.name)
    marker.unlink()
    git("update-index", "--add", "--cacheinfo", "100644", blob, a.src.name)
    git("update-ref", "HEAD", git("commit-tree", git("write-tree"), "-m", "temporary scope"))
    env = go_env(a) | {"GIT_DIR": str(pkg / ".git"), "GIT_WORK_TREE": str(pkg)}
    package = "./" + str(a.src.parent) if a.src.parent != Path(".") else "."
    report = work / ".td-results.json"
    command(
        [
            tool,
            "unleash",
            "--workers",
            str(a.workers),
            "--invert-logical",
            "--diff",
            "HEAD",
            "--output",
            report,
            package,
        ],
        cwd=work,
        env=env,
    )
    for file in json.loads(report.read_text())["files"]:
        for m in file["mutations"] or []:
            if m["status"] == "SKIPPED":
                continue
            if file["file_name"] != a.src.name or (a.nums and m["line"] not in a.nums):
                raise ValueError("Gremlins 结果超出指定范围")
            yield m["status"].lower().replace("lived", "survived"), f"{m['line']}:{m['column']} {m['type']}"


def mutmut(a, work, tool):
    from difflib import unified_diff

    # Overlay only selection settings in the disposable copy. Preserve pytest settings.
    path = work / "pyproject.toml"
    text = path.read_text() if path.exists() else ""
    parsed = tomllib.loads(text)
    cfg = parsed.get("tool", {}).get("mutmut", {})
    folder = a.src.parts[0] if len(a.src.parts) > 1 else str(a.src)
    settings = dict(
        source_paths=[folder], only_mutate=[str(a.src)], pytest_add_cli_args_test_selection=[str(a.test)]
    )
    if cfg.get("tests_dir"):
        raise ValueError("现有 mutmut tests_dir 会扩大测试范围")
    if "mutmut" in parsed.get("tool", {}):
        # Keep the original config for test collection, override selection via a generated table.
        text = re.sub(r"(?ms)^\[tool\.mutmut\][^\n]*\n.*?(?=^\[[A-Za-z]|\Z)", "", text)
    merged = {k: v for k, v in cfg.items() if k != "paths_to_mutate"} | settings
    path.write_text(
        text + "\n[tool.mutmut]\n" + "".join(f"{k} = {json.dumps(v)}\n" for k, v in merged.items())
    )
    tomllib.loads(path.read_text())
    args = [tool, "run", "--max-children", str(a.workers)]
    if a.function:
        args.append("*.x_" + a.function + "__mutmut_*")
    command(args, cwd=work)
    target = work / "mutants" / a.src
    code = target.read_text().splitlines()
    spans = json.loads(Path(str(target) + ".spans").read_text())["spans"]
    meta = json.loads(Path(str(target) + ".meta").read_text())["exit_code_by_key"]

    def body(key):
        lo, hi = spans[key]
        return code[lo:hi]

    for key, value in meta.items():
        if value is None:
            continue
        short = key.split(".")[-1]
        orig = short.rsplit("_", 1)[0] + "_orig"
        if a.function and not short.startswith("x_" + a.function + "__mutmut_"):
            raise ValueError("mutmut 结果超出指定函数")
        delta = " ".join(
            x
            for x in list(
                unified_diff(body(orig), [line.replace(short, orig) for line in body(short)], n=0)
            )[2:]
            if x.startswith(("+", "-"))
        )
        yield (
            {0: "survived", 1: "killed", 5: "no-tests", 33: "no-tests", 36: "timeout"}.get(
                value, f"unknown-{value}"
            ),
            f"{key} {delta[:180]}",
        )


def targeted(a, work):
    path = work / a.src
    old, new = a.replace
    original = path.read_bytes()
    if not old or old == new or original.count(old.encode()) != 1:
        raise ValueError("定向替换必须匹配唯一一段源码，且新旧内容不同")
    if a.engine == "gremlins":
        cmd = ["go", "test", "-count=1", "-v", "./" + str(a.src.parent)]
        env = go_env(a)
    elif a.engine == "mutmut":
        python = python_for(Path.cwd())
        if command([python, "-c", "import pytest"], cwd=work, check=False)[0]:
            # An already prepared environment may supply pytest. No mutation engine
            # needs to run for an explicit replacement.
            mut, _ = resolve(Path.cwd(), "mutmut", command, pin=a.pin)
            python = mut.with_name("python")
        cmd = [python, "-m", "pytest", "-q", str(a.test)]
        env = {}
    else:
        cmd = ["node", "node_modules/vitest/vitest.mjs", "run", str(a.test), "--no-cache", "--no-color"]
        if a.config:
            cmd.extend(["--config", str(a.config)])
        env = {}

    def check():
        code, log = command(cmd, work, env, check=False)
        if "[no tests to run]" in log or "[no test files]" in log or "no tests ran" in log:
            raise ValueError("没有匹配的测试")
        return code, log

    rc, log = check()
    if rc:
        raise ValueError("基线失败 " + log[-700:])
    try:
        path.write_bytes(original.replace(old.encode(), new.encode()))
        rc, log = check()
    finally:
        path.write_bytes(original)
    if check()[0]:
        raise ValueError("恢复后复验失败")
    if rc and (rc != 1 or not re.search(r"--- FAIL:|AssertionError|\bFAILED |× ", log)):
        raise ValueError("故障未产生可识别的测试失败 " + log[-700:])
    yield ("test-failed" if rc else "survived"), log[-900:] if rc else "注入故障后所选测试仍通过"


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("--test", help="Vitest 文件、pytest 文件或 node ID、逗号分隔的 Go 测试名")
    p.add_argument("--config", help="Vitest 配置文件")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--lines", help="TS/Go 代码行，如 24,47-49")
    group.add_argument("--function", help="Python 顶层函数名")
    group.add_argument("--file", action="store_true", help="显式检查整个目标文件")
    group.add_argument("--replace", nargs=2, metavar=("OLD", "NEW"))
    group.add_argument("--prepare", action="store_true", help="获准后单独准备所需工具")
    p.add_argument("--workers", type=int, choices=(1, 2, 3), default=1)
    p.add_argument("--seconds", type=int, default=60)
    p.add_argument("--details", action="store_true", help="附上被测试发现的变异点")
    p.add_argument("--pin", help="项目明确锁定的工具版本")
    a = p.parse_args()
    a.src = local_file(a.source)
    a.engine = ENGINES.get(a.src.suffix)
    if (
        not a.engine
        or any(part in {"test", "tests", "__tests__"} for part in a.src.parts[:-1])
        or a.src.name.endswith(("_test.go", ".d.ts", "_test.py"))
        or a.src.name.startswith("test_")
        or re.search(r"\.(spec|test)\.tsx?$", a.src.name)
    ):
        raise ValueError("请选择一个支持的生产文件")
    if not 1 <= a.seconds <= 60:
        raise ValueError("时间预算仅允许 1–60 秒")
    if a.prepare:
        return a
    if a.config:
        if a.engine != "stryker":
            raise ValueError("--config 仅用于 Vitest")
        a.config = local_file(a.config)
    if a.engine != "gremlins":
        if not a.test:
            raise ValueError("必须指定对应的测试文件")
        selectors = a.test.split("::") if a.engine == "mutmut" else [a.test]
        if not all(part.isidentifier() for part in selectors[1:]):
            raise ValueError("请使用 pytest 文件、类名和函数名指定测试")
        a.test_file = local_file(selectors[0])
        if a.test_file == a.src:
            raise ValueError("测试文件和生产文件必须不同")
    if a.engine == "gremlins":
        if not Path("go.mod").is_file():
            raise ValueError("请从 go.mod 所在目录运行")
        go_env(a)
    if a.engine == "mutmut" and a.lines:
        raise ValueError("Python 请指定 --function")
    if a.function and (a.engine != "mutmut" or not a.function.isidentifier()):
        raise ValueError("--function 仅支持 Python 顶层函数名")
    if not (a.lines or a.function or a.file or a.replace):
        raise ValueError("请指定 --lines、--function、--file 或 --replace")
    a.nums = scope(a.lines, a.src.read_text())
    return a


def execute(a, result):
    root = Path.cwd()
    result.update(
        file=str(a.src),
        engine="direct" if a.replace else a.engine,
        test=a.test,
        scope=a.lines or a.function or ("direct" if a.replace else "file"),
    )
    if not a.replace:
        tool, v = resolve(root, a.engine, command, a.prepare, a.pin)
        result.update(tool=str(tool), version=v)
        if a.prepare:
            result.update(status="ready", scope="tool")
            return 0
    with tempfile.TemporaryDirectory(prefix="td-mut-") as tmp:
        work = Path(tmp) / "project"
        snapshot(root, work, a.engine == "stryker")
        result["source_sha256"] = hashlib.sha256((work / a.src).read_bytes()).hexdigest()
        result["workers"] = 1 if a.replace else a.workers
        if a.engine == "gremlins":
            digest = hashlib.sha256()
            for file in sorted((work / a.src.parent).glob("*_test.go")):
                digest.update(file.name.encode() + b"\0" + file.read_bytes())
            result["test_sha256"] = digest.hexdigest()
        if a.test and a.engine != "gremlins":
            result["test_sha256"] = hashlib.sha256((work / a.test_file).read_bytes()).hexdigest()
        if a.replace:
            rows = list(targeted(a, work))
        else:
            runners = {"gremlins": gremlins, "mutmut": mutmut, "stryker": stryker}
            rows = list(runners[a.engine](a, work, tool))
        if not rows:
            raise ValueError("没有实际变异结果，请核对范围与测试发现")
        if a.nums:
            seen = {int(detail.split(":")[0].split()[0]) for _, detail in rows}
            result["lines_with_results"] = sorted(seen)
        if a.details:
            result["detected"] = [v for k, v in rows if k == "killed"]
        result["counts"] = dict(Counter(k for k, _ in rows))
        result["findings"] = [{"status": k, "detail": v} for k, v in rows if k != "killed"]
        if set(result["counts"]) - {"killed", "survived", "test-failed"}:
            result["status"] = "incomplete"
            return 2
        result["status"] = result["findings"][0]["status"] if result["findings"] else "observed"
        return 1 if result["findings"] else 0


def main():
    start = time.monotonic()
    result = {}

    def timeout(*_):
        raise TimeoutError("时间预算已用尽，未完成验证")

    try:
        a = arguments()
        signal.signal(signal.SIGALRM, timeout)
        signal.alarm(a.seconds)
        rc = execute(a, result)
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, IndexError, AttributeError) as exc:
        result.update(status="incomplete", error=str(exc))
        rc = 2
    finally:
        signal.alarm(0)
    print(json.dumps(dict(result, seconds=round(time.monotonic() - start, 3)), ensure_ascii=False))
    return rc


if __name__ == "__main__":
    sys.exit(main())
