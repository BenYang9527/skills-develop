"""Resolve a single engine. Never install into a project or a global environment."""

import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import tomllib

PINS = json.loads(Path(__file__).with_name("versions.json").read_text())
CACHE = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "td-mutation-testing"
GO = "github.com/go-gremlins/gremlins"
CORE = "@stryker-mutator/core"
RUNNER = "@stryker-mutator/vitest-runner"


def read(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def package(modules, name):
    return read(modules / name / "package.json").get("version")


def python_for(root):
    paths = [root / ".venv/bin/python", root / "venv/bin/python"]
    if os.getenv("VIRTUAL_ENV"):
        paths.append(Path(os.environ["VIRTUAL_ENV"]) / "bin/python")
    return next((p for p in paths if p.is_file()), Path(sys.executable))


def project_version(root, engine):
    if engine == "stryker":
        locked = read(root / "package-lock.json").get("packages", {})
        manifest = read(root / "package.json")
        versions = {
            locked.get("node_modules/" + name, {}).get("version")
            or manifest.get("devDependencies", {}).get(name)
            or manifest.get("dependencies", {}).get(name)
            for name in (CORE, RUNNER)
        }
        exact = {v for v in versions if v and re.fullmatch(r"\d+\.\d+\.\d+", v)}
        if len(exact) > 1:
            raise ValueError("Stryker Core 与 Vitest Runner 版本冲突")
        return next(iter(exact), None)
    if engine == "gremlins":
        mod = (root / "go.mod").read_text()
        m = re.search(r"(?m)^\s*(?:require\s+)?" + re.escape(GO) + r"\s+v(\S+)", mod)
        return m[1] if m else None
    for name in ("uv.lock", "poetry.lock"):
        lock = root / name
        if lock.exists():
            for item in tomllib.loads(lock.read_text()).get("package", []):
                if item.get("name") == "mutmut":
                    return item["version"]
    for name in ("requirements-dev.txt", "requirements.txt", "pyproject.toml"):
        if (root / name).exists():
            m = re.search(r"(?m)^[ \t'\"\[]*mutmut\s*==\s*([\d.]+)", (root / name).read_text())
            if m:
                return m[1]
    return None


def resolve(root, engine, run, prepare=False, pin=None):
    locked = project_version(root, engine)
    if locked and pin and pin != locked:
        raise ValueError(f"指定版本与项目锁定的 {locked} 冲突")
    wanted = locked or pin or PINS[engine]
    if not re.fullmatch(r"\d+\.\d+\.\d+", wanted):
        raise ValueError("版本必须是明确的 x.y.z")
    modules = root / "node_modules"
    tag = wanted
    if engine == "stryker":
        vitest = package(modules, "vitest")
        if not vitest or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", vitest):
            raise ValueError("请先准备项目的 Vitest 依赖")
        compiler = None
        if (root / "tsconfig.json").is_file():
            compiler = package(modules, "typescript") or PINS["typescript"]
            if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", compiler):
                raise ValueError("无法确定 TypeScript 版本")
            tag += "-ts-" + compiler
        tag += "-vitest-" + vitest
        entries = [modules]
        exe = shutil.which("stryker")
        if exe:
            entries.append(Path(exe).resolve().parents[3])
    else:
        entries = [root / d / engine for d in (".venv/bin", "venv/bin", "bin", ".bin")]
        if engine == "mutmut":
            entries.append(python_for(root).parent / engine)
            tag += (
                "-py"
                + run(
                    [python_for(root), "-I", "-c", "import sys;print('%d.%d'%sys.version_info[:2])"]
                ).strip()
            )
        exe = shutil.which(engine)
        if exe:
            entries.append(Path(exe).absolute())
    cache = CACHE / engine / tag
    relative = "node_modules" if engine == "stryker" else "bin/" + engine

    def version(path):
        if engine == "stryker":
            v = package(path, CORE)
            if (
                v
                and package(path, RUNNER) == v
                and package(path, "vitest") == vitest
                and (not compiler or package(path, "typescript") == compiler)
                and (path / CORE / "bin/stryker.js").is_file()
            ):
                return v
        elif path.is_file() and os.access(path, os.X_OK):
            if engine == "gremlins":
                info = run(["go", "version", "-m", path], check=False)[1]
                m = re.search(r"\bmod\s+" + re.escape(GO) + r"\s+v([\d.]+)\s", info)
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    (Path(tmp) / "src").mkdir()
                    m = re.search(r"version ([\d.]+)", run([path, "--version"], cwd=tmp, check=False)[1])
            if m:
                return m[1]
        return None

    def compatible(v):
        # CLI flags and structured report formats are version specific.
        width = 2 if engine != "stryker" else 1
        return v.split(".")[:width] == PINS[engine].split(".")[:width]

    if not compatible(wanted):
        raise ValueError(f"{engine} {wanted} 的报告格式未验证，保留项目版本")
    for path in dict.fromkeys(entries + [cache / relative]):
        v = version(path)
        if v and compatible(v) and (v == wanted or (not pin and not locked and path.is_relative_to(root))):
            return path, v
    if not prepare:
        raise ValueError(f"缺少兼容的 {engine} {wanted}。获准安装后用 --prepare 单独准备")
    if cache.exists():
        raise ValueError(f"缓存版本不匹配，未覆盖 {cache}")
    cache.parent.mkdir(parents=True, exist_ok=True)
    # A venv has absolute shebangs. Create it at the final path, never move it.
    cache.mkdir()
    try:
        if engine == "gremlins":
            run(
                ["go", "install", GO + "/cmd/gremlins@v" + wanted],
                cwd=cache,
                env={"GOBIN": str(cache / "bin"), "GOWORK": "off"},
            )
        elif engine == "mutmut":
            run([python_for(root), "-m", "venv", cache], cwd=cache)
            run(
                [
                    cache / "bin/python",
                    "-m",
                    "pip",
                    "install",
                    "--disable-pip-version-check",
                    f"mutmut=={wanted}",
                    "pytest==" + PINS["pytest"],
                ],
                cwd=cache,
            )
        else:
            run(
                [
                    "npm",
                    "install",
                    "--prefix",
                    cache,
                    "--ignore-scripts",
                    "--no-audit",
                    "--no-fund",
                    "--save-exact",
                    CORE + "@" + wanted,
                    RUNNER + "@" + wanted,
                    "vitest@" + vitest,
                    *(["typescript@" + compiler] if compiler else []),
                ],
                cwd=cache,
            )
        if version(cache / relative) != wanted:
            raise ValueError("安装后版本核验失败")
    except BaseException:
        shutil.rmtree(cache, ignore_errors=True)
        raise
    return cache / relative, wanted
