"""Exercise the real builder in disposable project directories."""

from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch


SKILL = Path(__file__).resolve().parents[2]
TEMPLATE = (SKILL / "assets/agents.md").read_bytes()


def chapters(content):
    start = content.index("## 二、".encode())
    end = content.index("## 三、".encode(), start)
    return content[:start], content[start:end], content[end:]


class BuildHarnessTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="harness-builder-")
        self.addCleanup(self.directory.cleanup)
        self.project = Path(self.directory.name)
        home = tempfile.TemporaryDirectory(prefix="harness-home-")
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, HOME=home.name)
        env.start()
        self.addCleanup(env.stop)
        for name in ("grill-with-docs", "grilling", "domain-modeling"):
            path = Path(home.name) / ".agents/skills" / name
            path.mkdir(parents=True)
            (path / "SKILL.md").write_text(f"---\nname: {name}\n---\nInstructions\n")
        self.entry = self.project / "AGENTS.md"

    def build(self, *options, project=None):
        result = subprocess.run(
            ["bash", str(SKILL / "scripts/build_harness.sh"), str(project or self.project),
             "--has-api=false", "--has-db=false", *options],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def snapshot(self, project=None):
        """Capture paths, types, modes and bytes, including dangling links."""
        root = project or self.project
        return {
            str(path.relative_to(root)): (
                path.lstat().st_mode,
                str(path.readlink()) if path.is_symlink() else
                path.read_bytes() if path.is_file() else None,
            )
            for path in root.rglob("*")
        }

    def optional_source(self):
        source = Path.home() / "trusted package"
        for file in ("SKILL.md", "scripts/run.py", "scripts/versions.json",
                     "scripts/tools_local.py", "references/tools.md"):
            path = source / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("---\nname: td-mutation-testing\n---\n" if file == "SKILL.md" else "fixture\n")
        return source

    def test_optional_skill_is_not_installed_by_default(self):
        self.optional_source()
        self.build()
        self.assertFalse((self.project / ".agents/skills/td-mutation-testing").exists())
        for path in (self.project / ".harness").rglob("*.md"):
            self.assertNotIn("td-mutation-testing", path.read_text())
            self.assertNotIn("变异测试（可选）", path.read_text())

    def test_opt_in_is_project_local_repeatable_and_preserves_customization(self):
        source = self.optional_source()
        option = f"--mutation-skill={source}"
        self.build(option)
        dest = self.project / ".agents/skills/td-mutation-testing"
        self.assertEqual(self.snapshot(source), self.snapshot(dest))
        for name in ("testing/tdd.md", "code-review.md"):
            doc = self.project / ".harness/docs" / name
            self.assertEqual(doc.read_text().count("td-mutation-testing"), 1)
        verification = self.project / ".harness/docs/verification.md"
        checks = verification.read_text().split("### 1.1")[0]
        self.assertEqual(checks.count("变异测试（可选）"), 1)
        self.assertIn("每个 Task 默认最多自主调用一次。未完成时记录缺口，不阻塞交付，追加验证建议随交付汇报。", checks)
        (dest / "custom.md").write_text("local")
        before = self.snapshot()
        self.build(option)
        self.build()
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((Path.home() / ".cache/td-mutation-testing").exists())

    def test_optional_upgrade_preserves_custom_verification_policy(self):
        self.build()
        doc = self.project / ".harness/docs/verification.md"
        doc.write_text(doc.read_text().replace("| **AT（", "| 变异测试 | 仅手动执行 |\n| **AT（", 1))
        before = self.snapshot()
        result = subprocess.run(
            ["python3", str(SKILL / "scripts/setup_mutation.py"), str(self.project),
             str(self.optional_source())], capture_output=True, text=True,
        )
        self.assertIn("[MERGE]", result.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_optional_failure_does_not_interrupt_base_setup(self):
        other = self.project / "control"
        other.mkdir()
        self.build(project=other)
        candidate = self.project / "candidate"
        candidate.mkdir()
        result = subprocess.run(
            ["bash", str(SKILL / "scripts/build_harness.sh"), str(candidate),
             "--has-api=false", "--has-db=false", "--mutation-skill=missing"],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("[OPTIONAL]", result.stderr)
        self.assertEqual(self.snapshot(other), self.snapshot(candidate))

    def test_optional_integration_failure_leaves_no_dangling_pointers(self):
        self.build()
        source = self.optional_source()
        doc = self.project / ".harness/docs/code-review.md"
        for case in ("missing", "incomplete", "link", "custom"):
            with self.subTest(case=case):
                if case == "incomplete":
                    (source / "scripts/run.py").unlink()
                if case == "link":
                    (source / "scripts/run.py").write_text("fixture")
                    (self.project / ".agents").symlink_to(Path.home() / ".agents")
                if case == "custom":
                    (self.project / ".agents").unlink()
                    doc.write_text("# Project-specific review\n")
                before = self.snapshot()
                src = source / "missing" if case == "missing" else source
                result = subprocess.run(
                    ["bash", str(SKILL / "scripts/build_harness.sh"), str(self.project),
                     "--has-api=false", "--has-db=false", f"--mutation-skill={src}"],
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("[OPTIONAL]", result.stderr)
                self.assertEqual(self.snapshot(), before)
                self.assertFalse((Path.home() / ".agents/skills/td-mutation-testing").exists())

    def test_testing_rules_are_available_without_a_separate_unit_test_doc(self):
        self.build()
        docs = self.project / ".harness/docs"
        self.assertFalse((docs / "testing/unit-tests.md").exists())
        for path in [self.entry, *docs.rglob("*.md")]:
            self.assertNotIn("unit-tests.md", path.read_text(), path)
        tdd = (docs / "testing/tdd.md").read_text()
        for rule in ("保护已有测试", "测试独立性", "就近放置"):
            self.assertIn(rule, tdd)
        self.assertIn("显式授权", (docs / "testing/integration-test.md").read_text())

    def test_existing_unit_test_rules_are_flagged_and_preserved_for_migration(self):
        folder = self.project / ".harness/docs/testing"
        folder.mkdir(parents=True)
        old = folder / "unit-tests.md"
        old.write_text("custom test rule")
        self.assertIn("[MERGE] Preserve testing/unit-tests.md", self.build())
        self.assertEqual(old.read_text(), "custom test rule")
        self.assertTrue((folder / "tdd.md").is_file())

    def test_workflow_links_resolve_in_generated_project(self):
        self.build()
        workflow = chapters(self.entry.read_bytes())[1].decode()
        for path in re.findall(r"\]\((\.harness/[^)#]+)", workflow):
            with self.subTest(path=path):
                self.assertTrue((self.project / path).is_file())

    def test_fresh_product_layout_has_only_current_forms(self):
        self.build()
        folder = self.project / ".harness/templates/product"
        self.assertEqual({path.name for path in folder.iterdir()}, {
            "00-overview.md", "01-discussion.md", "02-delivery-requirements.md",
            "03-acceptance-criteria.md",
        })
        self.assertFalse((self.project / ".harness/docs/product-state").exists())
        for name in ("01-prd.md", "02-backlog.md", "03-discussion-pool.md"):
            self.assertTrue((self.project / ".harness/product" / name).is_file())
        self.assertFalse((self.project / ".harness/product/tmp-disscussion.md").exists())

    def test_new_ac_table_contains_scenario_and_expected_result(self):
        self.build()
        ac = (self.project / ".harness/templates/product/03-acceptance-criteria.md").read_text()
        for field in ("对应需求", "场景前提与操作", "预期结果", "来源"):
            self.assertIn(field, ac)
        example = next(line for line in ac.splitlines() if line.startswith("| AC-001"))
        self.assertEqual(len([cell for cell in example.split("|")[1:-1] if cell.strip()]), 5)
        self.assertNotIn("acceptance.feature", ac)

    def test_contract_index_does_not_require_a_separate_change_log(self):
        self.build("--has-api=true")
        folder = self.project / ".harness/docs/contracts"
        history = folder / "change-history.md"
        self.assertFalse(history.exists())
        for path in (self.entry, folder / "index.md", folder / "api-standards.md",
                     self.project / ".harness/templates/development/03-docs.md"):
            self.assertNotIn("change-history.md", path.read_text())

        history.write_text("Local project decisions\n")
        self.build("--has-api=true")
        self.assertEqual(history.read_text(), "Local project decisions\n")

    def test_legacy_feature_stays_but_new_product_task_skips_it(self):
        self.entry.write_text("# Existing project\n## 二、Workflow\n### 2.1 进入流程\n"
                              "## 三、Rules\nPreserve project rules\n")
        legacy_template = self.project / ".harness/templates/product/acceptance.feature"
        legacy_template.parent.mkdir(parents=True)
        legacy_template.write_bytes(b"Customized legacy feature\n")
        legacy_task = self.project / ".harness/plans/old/product/acceptance.feature"
        legacy_task.parent.mkdir(parents=True)
        legacy_task.write_bytes(b"Existing approved scenario\n")
        output = self.build()
        self.assertIn("[KEEP] 旧 acceptance.feature 模板原件保留", output)
        self.assertIn("Preserve project rules", self.entry.read_text())
        self.assertEqual(legacy_template.read_bytes(), b"Customized legacy feature\n")
        self.assertEqual(legacy_task.read_bytes(), b"Existing approved scenario\n")

        template = self.project / ".harness/templates/product"
        (template / ".custom-note").write_text("Keep custom template content\n")
        match = re.search(r"```bash\n(template_dir='\.harness/templates/product'\n.*?)\n```",
                          self.entry.read_text(), re.S)
        self.assertIsNotNone(match, "The product task copy command is missing")
        for shell in (name for name in ("bash", "zsh") if shutil.which(name)):
            with self.subTest(shell=shell):
                task_path = f".harness/plans/new-{shell}/product"
                script = match.group(1).replace(
                    ".harness/plans/YYYY-MM-DD_<title>/product", task_path)
                result = subprocess.run([shell, "-e", "-c", script], cwd=self.project,
                                        capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                new_task = self.project / task_path
                self.assertFalse((new_task / "acceptance.feature").exists())
                self.assertTrue((new_task / "03-acceptance-criteria.md").is_file())
                self.assertEqual((new_task / ".custom-note").read_text(),
                                 "Keep custom template content\n")
                self.assertEqual(legacy_template.read_bytes(), b"Customized legacy feature\n")
                self.assertEqual(legacy_task.read_bytes(), b"Existing approved scenario\n")

                # A resumed task is never overwritten by a second copy.
                (new_task / "00-overview.md").write_text("In progress\n")
                subprocess.run([shell, "-e", "-c", script], cwd=self.project, check=True)
                self.assertEqual((new_task / "00-overview.md").read_text(), "In progress\n")

    def test_generated_prototype_guidance_describes_temporary_lifecycle(self):
        self.build()
        guidance = (self.project / ".harness/docs/clarify.md").read_text()
        self.assertIn("不纳入 Git", guidance)
        self.assertIn("整轮交付验收通过", guidance)
        self.assertIn("未验收", guidance)
        self.assertNotIn("交付结束后原型保留在原目录", guidance)

    def test_new_task_copies_current_templates_and_preserves_existing_work(self):
        self.build()
        templates = self.project / ".harness/templates/development"
        (templates / ".local-note").write_text("Project guidance")
        match = re.search(r"```bash\n(template_dir='\.harness/templates/development'\n.*?)\n```",
                          self.entry.read_text(), re.S)
        self.assertIsNotNone(match)
        for shell in (name for name in ("bash", "zsh") if shutil.which(name)):
            with self.subTest(shell=shell):
                task = f".harness/plans/new-{shell}/development/task"
                copy = match.group(1).replace(".harness/plans/YYYY-MM-DD_<title>/development/<task>", task)
                subprocess.run([shell, "-e", "-c", copy], cwd=self.project, check=True)
                folder = self.project / task
                self.assertEqual(self.snapshot(folder), self.snapshot(templates))
                self.assertTrue((folder / "01-plan.md").is_file())
                self.assertEqual((folder / ".local-note").read_text(), "Project guidance")
                overview = folder / "00-overview.md"
                self.assertIn("01-plan.md#1-clarify", overview.read_text())
                overview.write_text("Work in progress")
                subprocess.run([shell, "-e", "-c", copy], cwd=self.project, check=True)
                self.assertEqual(overview.read_text(), "Work in progress")

    def test_development_overview_routes_six_stages_to_current_records(self):
        self.build()
        folder = self.project / ".harness/templates/development"
        targets = {
            "Clarify": "01-plan.md#1-clarify",
            "Plan": "01-plan.md#2-方案概述",
            "Implement": "02-implement.md",
            "Docs": "03-docs.md",
            "Review": "04-review.md",
            "Submit": "05-submit.md",
        }
        self.assertEqual({p.name for p in folder.iterdir()},
                         {"00-overview.md"} | {t.split("#")[0] for t in targets.values()})
        overview = (folder / "00-overview.md").read_text()
        links = re.findall(r"^\| (\w+) +\|[^|\n]+\| *\[[^\]]+\]\(([^)]+)\)", overview, re.M)
        self.assertEqual(links, list(targets.items()))
        plan = (folder / "01-plan.md").read_text()
        self.assertIn("## 1. Clarify\n", plan)
        self.assertIn("## 2. 方案概述\n", plan)
        self.assertIn("### 7.1 AC 与 AT 对应", plan)
        review = (folder / "04-review.md").read_text()
        for topic in ("01-plan.md §7.1", ".harness/docs/verification.md §1–2",
                      "verification.md §3.2", "实际验证", "审阅发现", "授权核对"):
            self.assertIn(topic, review)
        verification = (self.project / ".harness/docs/verification.md").read_text()
        for topic in ("01-plan.md §7.4", "环境准备", "UT 覆盖率", "证据记录"):
            self.assertIn(topic, verification)
        self.assertNotIn("04-verify.md", overview)
        self.assertNotIn("Verify", overview)

    def test_generated_harness_preserves_workflow_terminology(self):
        self.build()
        self.assertIn("### 2.6 用户确认", self.entry.read_text().splitlines())
        harness = self.project / ".harness"
        review = (harness / "templates/development/04-review.md").read_text()
        with self.subTest(heading="Findings"):
            self.assertIn("## 2. Findings（审阅发现）", review.splitlines())
        cases = {
            "templates/development/02-implement.md": ("Refactor（重构）",),
            "templates/development/05-submit.md": ("§2.6「用户确认」",),
            "docs/code-review.md": ("§2「Findings（审阅发现）」",),
            "docs/verification.md": ("不进入 Submit", "§2.6「用户确认」"),
        }
        for path, terms in cases.items():
            content = (harness / path).read_text()
            for term in terms:
                with self.subTest(path=path, term=term):
                    self.assertIn(term, content)

    def test_readme_diagrams_distinguish_workflow_steps_from_file_numbers(self):
        stages = ["① Clarify", "② Plan", "③ Implement", "④ Docs", "⑤ Review", "⑥ Submit"]
        for lang in ("", ".en"):
            for name in ("workflow-overview", "workflow-feedback"):
                path = SKILL / "assets" / f"{name}{lang}.svg"
                with self.subTest(diagram=path.name):
                    labels = [node.text for node in ET.parse(path).iter("{http://www.w3.org/2000/svg}text")]
                    start = labels.index("③ Confirm") + 1 if name == "workflow-overview" else 0
                    self.assertEqual([label for label in labels[start:] if label in stages], stages)

    def test_global_product_documents_keep_existing_content(self):
        originals = {
            ".harness/product/01-prd.md": "Confirmed product requirements\n",
            ".harness/product/02-backlog.md": "Custom backlog with external links\n",
            ".harness/product/03-discussion-pool.md": "Detailed deferred discussion\n",
        }
        for relative, content in originals.items():
            path = self.project / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        self.build()
        for relative, content in originals.items():
            self.assertEqual((self.project / relative).read_text(), content)

    def test_each_legacy_product_path_blocks_all_writes_without_approval(self):
        for index, relative in enumerate((
            ".harness/templates/product/01-requirements.md",
            ".harness/templates/product/02-acceptance-criteria.md",
            ".harness/docs/product-state",
        )):
            with self.subTest(relative=relative):
                project = self.project / str(index)
                legacy = project / relative
                legacy.parent.mkdir(parents=True)
                if relative.endswith(".md"):
                    legacy.write_bytes(b"Custom legacy content\r\n")
                else:
                    legacy.mkdir()
                    (legacy / "prd.md").write_bytes(b"Actual product facts\n")
                before = self.snapshot(project)
                result = subprocess.run(
                    ["bash", str(SKILL / "scripts/build_harness.sh"), str(project)],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
                self.assertIn("[MERGE] Existing layout retained: " + relative, result.stdout)
                self.assertEqual(self.snapshot(project), before)

    def test_approved_product_migration_retains_old_documents_and_tasks(self):
        originals = {
            ".harness/templates/product/01-requirements.md": b"Old requirements\r\n",
            ".harness/templates/product/02-acceptance-criteria.md": b"Old AC\n",
            ".harness/docs/product-state/prd.md": b"Real current facts\n",
            ".harness/docs/product-state/backlog.md": b"Unscheduled ideas\n",
            ".harness/plans/old/product/01-requirements.md": b"Historical decisions\n",
            ".harness/plans/old/product/02-acceptance-criteria.md": b"Historical AC\n",
        }
        for relative, content in originals.items():
            path = self.project / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        output = self.build("--accept-migrations")
        self.assertIn("[MERGE] Existing layout retained: .harness/docs/product-state", output)
        for relative, content in originals.items():
            self.assertEqual((self.project / relative).read_bytes(), content)
        for name in ("01-discussion.md", "02-delivery-requirements.md", "03-acceptance-criteria.md"):
            self.assertTrue((self.project / ".harness/templates/product" / name).is_file())
        self.assertEqual({path.name for path in (self.project / ".harness/docs/product-state").iterdir()},
                         {"prd.md", "backlog.md"})

    def test_isolated_generation_preserves_custom_bytes_and_historical_numbering(self):
        original = self.project / "original"
        custom = original / ".harness/templates/product/00-overview.md"
        custom.parent.mkdir(parents=True)
        custom.write_bytes(b"# Custom overview\r\nProject-specific approval rule\r\n")
        history = original / ".harness/plans/old/product/01-requirements.md"
        history.parent.mkdir(parents=True)
        history.write_bytes(b"Original approved requirements\r\n")
        before = self.snapshot(original)
        candidate = self.project / "candidate"
        candidate.mkdir()
        self.build(project=candidate)
        self.assertEqual(self.snapshot(original), before)
        # Demonstrate the caller-owned merge in isolation; the builder does not merge semantics.
        merged = candidate / ".harness/templates/product/00-overview.md"
        merged.write_bytes(merged.read_bytes() + b"\n" + custom.read_bytes())
        self.assertIn(custom.read_bytes(), merged.read_bytes())
        self.assertEqual(self.snapshot(original), before)
        self.assertFalse((original / ".harness/plans/old/product/01-discussion.md").exists())

    def test_current_generation_is_byte_stable_on_second_run(self):
        self.build()
        before = self.snapshot()
        self.build()
        self.assertEqual(self.snapshot(), before)

    def test_missing_entry_copies_template(self):
        self.build()
        self.assertEqual(self.entry.read_bytes(), TEMPLATE)
        self.assertTrue((self.project / ".harness/agent-roles.md").is_file())
        self.assertFalse((self.project / ".harness/agents.md").exists())

    def test_skeleton_does_not_guess_language_configuration(self):
        for relative in (".", "apps/server"):
            with self.subTest(module=relative):
                project = self.project / ("root" if relative == "." else "nested")
                folder = project / relative
                folder.mkdir(parents=True)
                (folder / "go.mod").write_text("module example.test/server\n\ngo 1.24\n")
                for _ in range(2):
                    self.build(project=project)
                    self.assertEqual(list(project.rglob(".golangci.*")), [])

    def test_existing_root_and_module_lint_configurations_are_preserved(self):
        for relative in (".", "apps/server"):
            for extension in ("yml", "yaml", "json", "toml"):
                with self.subTest(module=relative, extension=extension):
                    project = self.project / (("root-" if relative == "." else "nested-") + extension)
                    folder = project / relative
                    folder.mkdir(parents=True)
                    (folder / "go.mod").write_text("module example.test/server\n\ngo 1.24\n")
                    path = folder / (".golangci." + extension)
                    content = ("Existing project configuration: " + str(path)).encode()
                    path.write_bytes(content)
                    for _ in range(2):
                        self.build(project=project)
                        self.assertEqual(path.read_bytes(), content)
                        self.assertEqual(set(project.rglob(".golangci.*")), {path})

    def test_legacy_role_document_requires_review_and_is_not_shadowed(self):
        old = self.project / ".harness/agents.md"
        old.parent.mkdir()
        content = "Custom role boundaries and previous verification evidence.\n"
        old.write_text(content)
        result = subprocess.run(
            ["bash", str(SKILL / "scripts/build_harness.sh"), str(self.project)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertEqual(set(self.project.rglob("*")), {old.parent, old})
        self.assertEqual(old.read_text(), content)
        self.assertIn(".harness/agents.md", result.stdout)
        output = self.build("--accept-migrations")
        self.assertIn("[MERGE] Populate .harness/agent-roles.md", output)
        self.assertEqual(old.read_text(), content)
        new = self.project / ".harness/agent-roles.md"
        self.assertFalse(new.exists())
        self.assertFalse(new.is_symlink())

        # The approved semantic merge belongs to the caller; reruns retain it.
        old.rename(new)
        self.build()
        self.assertEqual(new.read_text(), content)

    def test_role_document_migration_preserves_both_existing_versions(self):
        folder = self.project / ".harness"
        folder.mkdir()
        old = folder / "agents.md"
        new = folder / "agent-roles.md"
        old.write_text("Legacy evidence\n")
        new.write_text("Current project role boundaries\n")
        self.build("--accept-migrations")
        self.assertEqual(old.read_text(), "Legacy evidence\n")
        self.assertEqual(new.read_text(), "Current project role boundaries\n")

    def test_linked_legacy_role_document_is_retained(self):
        external = self.project / "shared-role-rules.md"
        external.write_text("Shared role constraints\n")
        folder = self.project / ".harness"
        folder.mkdir()
        old = folder / "agents.md"
        old.symlink_to(external)
        self.build("--accept-migrations")
        self.assertTrue(old.is_symlink())
        self.assertEqual(external.read_text(), "Shared role constraints\n")
        self.assertFalse((folder / "agent-roles.md").exists())
        self.assertFalse((folder / "agent-roles.md").is_symlink())

    def test_dangling_legacy_role_link_is_not_shadowed(self):
        folder = self.project / ".harness"
        folder.mkdir()
        old = folder / "agents.md"
        target = self.project / "unavailable-role-rules.md"
        old.symlink_to(target)
        self.build("--accept-migrations")
        self.assertEqual(old.readlink(), target)
        self.assertFalse(target.exists())
        new = folder / "agent-roles.md"
        self.assertFalse(new.exists())
        self.assertFalse(new.is_symlink())

    def test_current_role_links_are_not_replaced_or_followed(self):
        folder = self.project / ".harness"
        folder.mkdir()
        new = folder / "agent-roles.md"
        target = self.project / "shared-role-rules.md"
        for target_exists in (False, True):
            with self.subTest(target_exists=target_exists):
                if target_exists:
                    target.write_text("External role constraints\n")
                new.symlink_to(target)
                self.build()
                self.assertEqual(new.readlink(), target)
                self.assertEqual(target.exists(), target_exists)
                if target_exists:
                    self.assertEqual(target.read_text(), "External role constraints\n")
                new.unlink()

    def test_devops_layout_is_current_and_project_content_is_preserved(self):
        self.build()
        folder = self.project / ".harness/docs/devops"
        self.assertTrue((folder / "release.md").is_file())
        local = folder / "local-dev.md"
        local.write_text("Actual project startup command\n")
        self.build()
        self.assertEqual(local.read_text(), "Actual project startup command\n")
        self.assertFalse((self.project / ".harness/docs/runtime").exists())

    def test_legacy_runtime_requires_approval_and_keeps_original_documents(self):
        folder = self.project / ".harness/docs/runtime"
        folder.mkdir(parents=True)
        for name in ("local-dev.md", "release.md"):
            (folder / name).write_text("Existing project instructions: " + name)
        result = subprocess.run(
            ["bash", str(SKILL / "scripts/build_harness.sh"), str(self.project)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertFalse(self.entry.exists())
        output = self.build("--accept-migrations")
        for name in ("local-dev.md", "release.md"):
            self.assertEqual((folder / name).read_text(), "Existing project instructions: " + name)
            self.assertFalse((self.project / ".harness/docs/devops" / name).exists())
            self.assertIn("[MERGE] Populate .harness/docs/devops/" + name, output)

    def test_legacy_devops_filenames_do_not_get_shadowed_by_empty_templates(self):
        folder = self.project / ".harness/docs/devops"
        folder.mkdir(parents=True)
        for name in ("env.md", "development.md", "deployment.md"):
            (folder / name).write_text("Existing " + name)
        self.build("--accept-migrations")
        for name in ("env.md", "development.md", "deployment.md"):
            self.assertEqual((folder / name).read_text(), "Existing " + name)
        self.assertFalse((folder / "local-dev.md").exists())
        self.assertFalse((folder / "release.md").exists())

    def test_refresh_restores_workflow_and_preserves_project_rules(self):
        prefix = "# 自有项目\n\n## 一、Index\n\n自有入口\n\n".encode()
        suffix = "## 三、项目规则\n\n禁止更改我的约束。".encode()
        self.entry.write_bytes(prefix + "## 二、Workflow\n\n### 2.3 开发工作流\n\n".encode() + suffix)
        self.entry.chmod(0o640)
        output = self.build()
        expected = prefix + chapters(TEMPLATE)[1] + suffix
        self.assertEqual(self.entry.read_bytes(), expected)
        self.assertEqual(self.entry.stat().st_mode & 0o777, 0o640)
        self.assertIn("[WORKFLOW]", output)
        self.build()
        self.assertEqual(self.entry.read_bytes(), expected)

    def test_final_rerun_completes_partial_workflow_after_initial_build(self):
        self.build()
        prefix, _, suffix = chapters(self.entry.read_bytes())
        self.entry.write_bytes(prefix + "## 二、Workflow\n\n### 2.6 用户确认\n\n".encode() + suffix)
        task = self.project / ".harness/plans/current/development/task/02-plan.md"
        task.parent.mkdir(parents=True)
        task.write_text("Existing plan: leave unchanged.\n")
        copied_template = self.project / ".harness/templates/development/01-plan.md"
        copied_template.write_text("Obsolete template\n")
        self.build()
        self.assertEqual(self.entry.read_bytes(), TEMPLATE)
        self.assertEqual(task.read_text(), "Existing plan: leave unchanged.\n")
        self.assertEqual(copied_template.read_bytes(),
                         (SKILL / "assets/workflows/development/01-plan.md").read_bytes())

    def test_unrecognized_or_ambiguous_chapters_require_merge(self):
        for old in (b"# My project\nKeep all rules.\n",
                    "## 二、安全红线\n禁止生产写入\n## 三、Commands\n".encode(),
                    "## 三、Rules\n## 二、Workflow\n".encode(),
                    "## 二、Workflow\n## 三、Rules\n## 三、Duplicate\n".encode(),
                    "```md\n## 二、Example\n## 三、Example\n```\n".encode(),
                    "## 二、Workflow\n## 二、Duplicate\n## 三、Rules\n".encode()):
            with self.subTest(old=old):
                self.entry.write_bytes(old)
                self.assertIn("[MERGE] AGENTS.md", self.build())
                self.assertEqual(self.entry.read_bytes(), old)

    def test_symlink_is_not_followed(self):
        external = self.project / "shared-rules.md"
        original = "# Shared rules\n## 二、Workflow\nSummary\n## 三、Private rules\n".encode()
        external.write_bytes(original)
        self.entry.symlink_to(external)
        self.assertIn("[MERGE] AGENTS.md", self.build())
        self.assertTrue(self.entry.is_symlink())
        self.assertEqual(external.read_bytes(), original)

    def test_non_file_is_not_replaced(self):
        self.entry.mkdir()
        self.assertIn("[MERGE] AGENTS.md", self.build())
        self.assertTrue(self.entry.is_dir())


if __name__ == "__main__":
    unittest.main()
