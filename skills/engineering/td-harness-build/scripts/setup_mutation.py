"""Install the optional skill and its project guidance in an isolated Build candidate."""
import argparse
from pathlib import Path
import os
import re
import shutil
import tempfile

NAME = "td-mutation-testing"
RULE = f"对关键行为的测试有效性存疑时，可使用 `{NAME}` 验证。"
POLICY = "每个 Task 默认最多自主调用一次。未完成时记录缺口，不阻塞交付，追加验证建议随交付汇报。"
ANCHORS = {
    "testing/tdd.md": "测试应通过 public interface",
    "code-review.md": "- [ ] 测试断言使用独立预期",
    "verification.md": "| **AT（Acceptance Test，验收测试）**",
}


def validate(folder):
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError(f"需要可信的独立 Skill 目录 {folder}")
    for p in folder.rglob("*"):
        if p.is_symlink() or not (p.is_file() or p.is_dir()):
            raise ValueError(f"Skill 中包含链接或特殊文件 {p}")
    for item in ("SKILL.md", "scripts/run.py", "scripts/tools_local.py", "scripts/versions.json",
                 "references/tools.md"):
        path = folder / item
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Skill 不完整 {path}")
    text = (folder / "SKILL.md").read_text()
    if not re.match(r"\A---\nname: td-mutation-testing\n", text):
        raise ValueError(f"Skill 名称不匹配 {folder}")


def integrate(root, source):
    dest = root / ".agents" / "skills" / NAME
    docs = root / ".harness" / "docs"
    changes = {}
    for path in [dest, *(docs / item for item in ANCHORS)]:
        current = root
        for part in path.relative_to(root).parts:
            current = current / part
            if current.is_symlink():
                raise ValueError(f"目标路径包含链接 {current}")
    existing = dest.exists()
    if not existing and source.resolve() in (root, *root.parents):
        raise ValueError("Skill 来源不能包含目标项目")
    validate(dest if existing else source)
    for item, anchor in ANCHORS.items():
        path = docs / item
        original = path.read_bytes().decode()
        lines = original.splitlines(keepends=True)
        is_policy = item == "verification.md"
        if (POLICY if is_policy else RULE) in original:
            continue
        hits = [i for i, line in enumerate(lines) if line.startswith(anchor)]
        if len(hits) != 1 or NAME in original or (is_policy and "变异测试" in original):
            raise ValueError(f"[MERGE] 请保留并核对已有规则 {path}")
        i = hits[0]
        if is_policy:
            newline = "\r\n" if lines[i].endswith("\r\n") else "\n"
            lines.insert(i, f"| **变异测试（可选）** | {POLICY} |{newline}")
        else:
            line = lines[i].rstrip("\r\n")
            lines[i] = line + RULE + lines[i][len(line):]
        changes[path] = "".join(lines).encode()

    # Stage all files before changing the candidate. Never edit hard-linked originals in place.
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        for path, content in changes.items():
            f = stage / path.name
            f.write_bytes(content)
            shutil.copymode(path, f)
        if not existing:
            shutil.copytree(source, stage / NAME, ignore=shutil.ignore_patterns(
                ".git", "__pycache__", "*.pyc", ".venv", ".ruff_cache", ".pytest_cache"))
            validate(stage / NAME)
            dest.parent.mkdir(parents=True, exist_ok=True)
            (stage / NAME).rename(dest)
        for path in changes:
            os.replace(stage / path.name, path)
    print(f"[{'KEEP' if existing else 'ADD'}] {dest.relative_to(root)}; TDD + Review + verification ready")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    try:
        integrate(args.project.resolve(strict=True), args.source.absolute())
    except (OSError, ValueError) as error:
        parser.exit(2, f"[OPTIONAL] {error}\n")
