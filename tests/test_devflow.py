import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "devflow.py"
FILLER = "本阶段结论基于已确认的需求与设计，覆盖正常流程、异常流程与边界条件。" * 30


class DevflowTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="devflow-test-")
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def run_cli(self, *args, expect=0):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=self.root,
            text=True,
            capture_output=True,
        )
        if expect is not None and result.returncode != expect:
            self.fail(f"{args} returned {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")
        return result

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def write_state(self, phase, **overrides):
        state = {
            "schemaVersion": 3,
            "project": "test",
            "ui": True,
            "phase": phase,
            "commands": {},
            "stale": {},
            "skipped": {},
            "completed": {},
            "approvals": {},
            "handoff": {},
            "changes": [],
        }
        state.update(overrides)
        path = self.write(".devflow/state.json", json.dumps(state, ensure_ascii=False, indent=2))
        return path

    def review_doc(self, conclusion_line):
        return (
            "# 设计方案评审结果\n\n"
            + conclusion_line
            + "\n\n覆盖矩阵：需求、模块、表、接口、页面均已覆盖。\n"
            + "问题清单：无阻塞问题。\n待确认：无。\n\n"
            + FILLER
            + "\n"
        )


class ConclusionTests(DevflowTest):
    def test_inline_conclusion_passes(self):
        self.write_state("review")
        self.write("docs/design/05.设计方案评审结果.md", self.review_doc("- 评审结论：通过"))
        self.run_cli("gate", "--phase", "review")

    def test_table_conclusion_passes(self):
        self.write_state("review")
        self.write("docs/design/05.设计方案评审结果.md", self.review_doc("| 评审结论 | 通过 |"))
        self.run_cli("gate", "--phase", "review")

    def test_heading_then_inline_passes(self):
        self.write_state("review")
        self.write("docs/design/05.设计方案评审结果.md", self.review_doc("## 评审结论\n\n评审结论：通过"))
        self.run_cli("gate", "--phase", "review")

    def test_conditional_conclusion_is_rejected(self):
        self.write_state("review")
        self.write("docs/design/05.设计方案评审结果.md", self.review_doc("评审结论：通过（附条件）"))
        result = self.run_cli("gate", "--phase", "review", expect=1)
        self.assertIn("只允许精确", result.stdout)

    def test_conflicting_conclusions_are_rejected(self):
        self.write_state("review")
        doc = self.review_doc("评审结论：通过\n评审结论：不通过")
        self.write("docs/design/05.设计方案评审结果.md", doc)
        result = self.run_cli("gate", "--phase", "review", expect=1)
        self.assertIn("冲突", result.stdout)

    def test_not_passed_conclusion_is_rejected(self):
        self.write_state("review")
        self.write("docs/design/05.设计方案评审结果.md", self.review_doc("评审结论：不通过"))
        result = self.run_cli("gate", "--phase", "review", expect=1)
        self.assertIn("未达到通过条件", result.stdout)


class MetricTests(DevflowTest):
    def setUp(self):
        super().setUp()
        self.write(
            "docs/testing/01.测试用例与步骤.md",
            "# 测试用例与步骤\n\n"
            "测试用例：TC-01 主流程。\n"
            "步骤：打开首页 → 输入账号 → 提交。\n"
            "预期：进入首页。\n"
            "录制：docs/delivery/recordings/TC-01.webm\n\n"
            + FILLER
            + "\n",
        )

    def metric_doc(self, p95="210ms", coverage="86%"):
        return (
            "# 测试报告\n\n## 质量指标\n\n"
            "| 指标 | 实际 | 目标 | 结论 |\n"
            "|---|---|---|---|\n"
            f"| 覆盖率 | {coverage} | ≥80% | 通过 |\n"
            "| 关键路径覆盖率 | 100% | 100% | 通过 |\n"
            "| 用例执行率 | 100% | 100% | 通过 |\n"
            "| 用例通过率 | 99% | ≥98% | 通过 |\n"
            "| P0 缺陷 | 0 | 0 | 通过 |\n"
            "| P1 缺陷 | 0 | 0 | 通过 |\n"
            f"| 接口 P95 | {p95} | <300ms | 通过 |\n\n"
            "- 测试结论：通过\n\n"
            + FILLER
            + "\n"
        )

    def test_p95_ms_passes(self):
        self.write_state("testing")
        self.write("docs/delivery/02.测试报告.md", self.metric_doc())
        self.run_cli("gate", "--phase", "testing", "--no-run")

    def test_p95_seconds_is_rejected(self):
        self.write_state("testing")
        self.write("docs/delivery/02.测试报告.md", self.metric_doc(p95="0.5s"))
        result = self.run_cli("gate", "--phase", "testing", "--no-run", expect=1)
        self.assertIn("只接受毫秒", result.stdout)

    def test_rate_without_percent_is_rejected(self):
        self.write_state("testing")
        self.write("docs/delivery/02.测试报告.md", self.metric_doc(coverage="86"))
        result = self.run_cli("gate", "--phase", "testing", "--no-run", expect=1)
        self.assertIn("百分比", result.stdout)


class TestPlanTests(DevflowTest):
    def test_testing_requires_test_case_document(self):
        self.write_state("testing")
        result = self.run_cli("gate", "--phase", "testing", "--no-run", expect=1)
        self.assertIn("docs/testing/01.测试用例与步骤.md", result.stdout)


class StaleAndForceTests(DevflowTest):
    def api_doc(self):
        self.write("docs/design/04.API接口设计.md", "# API\n\n接口：GET /x。错误码：400。待确认：无。\n\n" + FILLER)

    def test_stale_blocks_gate_and_enter_until_reconfirm(self):
        self.write_state("api")
        self.api_doc()
        self.run_cli("change", "--phase", "api", "--reason", "接口变更", "--affects", "api")
        gate = self.run_cli("gate", "--phase", "api", expect=1)
        self.assertIn("已过期", gate.stdout)
        enter = self.run_cli("enter", "review", expect=1)
        self.assertIn("已过期", enter.stderr + enter.stdout)
        self.run_cli("gate", "--phase", "api", "--reconfirm")
        self.run_cli("enter", "review")

    def test_force_requires_reason_and_is_logged(self):
        self.write_state("api")
        self.run_cli("enter", "review", "--force", expect=1)
        self.run_cli("enter", "review", "--force", "--reason", "hotfix P0")
        events = (self.root / ".devflow/events.jsonl").read_text(encoding="utf-8")
        self.assertIn("hotfix P0", events)
        self.assertIn('"forced": true', events)

    def test_change_always_marks_source_phase(self):
        self.write_state("api")
        self.run_cli("change", "--phase", "api", "--reason", "只影响下游", "--affects", "review")
        state = json.loads((self.root / ".devflow/state.json").read_text(encoding="utf-8"))
        self.assertIn("api", state["stale"])
        self.assertIn("review", state["stale"])


class CommandTests(DevflowTest):
    def development_doc(self):
        self.write("docs/delivery/00.开发完成说明.md", "# 开发完成说明\n\n自测：已跑单测。\n变更：无。\n\n" + FILLER)

    def test_command_output_is_saved_to_evidence(self):
        self.write_state(
            "development",
            commands={"development": [{"name": "probe", "run": "printf hello-evidence"}]},
        )
        self.development_doc()
        self.run_cli("gate")
        self.assertEqual(list((self.root / ".devflow").glob("*.tmp")), [])
        evidence = list((self.root / ".devflow/evidence").glob("*.log"))
        self.assertEqual(len(evidence), 1)
        self.assertIn("hello-evidence", evidence[0].read_text(encoding="utf-8"))
        events = (self.root / ".devflow/events.jsonl").read_text(encoding="utf-8")
        self.assertIn('"event": "command"', events)

    def test_command_failure_is_saved_and_blocks_gate(self):
        self.write_state(
            "development",
            commands={"development": [{"name": "probe", "run": "exit 7"}]},
        )
        self.development_doc()
        result = self.run_cli("gate", expect=1)
        self.assertIn("退出码 7", result.stdout)
        evidence = list((self.root / ".devflow/evidence").glob("*.log"))
        self.assertEqual(len(evidence), 1)
        self.assertIn("exit: 7", evidence[0].read_text(encoding="utf-8"))


class ContextTests(DevflowTest):
    def test_context_only_keeps_previous_confirmed_and_earlier_open(self):
        handoff = {
            "requirements": {"confirmed": ["R-confirmed"], "open": ["R-open"]},
            "prd-review": {"confirmed": ["PRD-confirmed"], "open": ["PRD-open"]},
            "prototype": {"confirmed": ["Proto-confirmed"], "open": ["Proto-open"]},
            "ui-spec": {"confirmed": ["UI-confirmed"], "open": ["UI-open"]},
        }
        self.write_state("modules", handoff=handoff)
        result = self.run_cli("context", "modules")
        self.assertIn("UI-confirmed", result.stdout)
        self.assertIn("R-open", result.stdout)
        self.assertIn("PRD-open", result.stdout)
        self.assertIn("Proto-open", result.stdout)
        self.assertNotIn("R-confirmed", result.stdout)
        self.assertNotIn("PRD-confirmed", result.stdout)
        self.assertNotIn("Proto-confirmed", result.stdout)
        self.assertIn("docs/design/01.功能模块梳理.md", result.stdout)

    def test_packet_contains_boundaries_and_testing_recording(self):
        self.write_state("testing")
        result = self.run_cli("packet", "testing")
        self.assertIn("独立阶段执行子 agent", result.stdout)
        self.assertIn("不执行 approve", result.stdout)
        self.assertIn("Playwright", result.stdout)
        self.assertIn("docs/delivery/recordings/", result.stdout)
        self.assertIn("confirmed:", result.stdout)

    def test_gate_suggests_new_session(self):
        self.write_state("development")
        self.write("docs/delivery/00.开发完成说明.md", "# 开发完成说明\n\n自测：通过。\n变更：无。\n\n" + FILLER)
        result = self.run_cli("gate")
        self.assertIn("开新会话", result.stdout)
        self.assertIn("context integration", result.stdout)


class SchemaTests(DevflowTest):
    def test_old_schema_is_rejected(self):
        self.write(".devflow/state.json", json.dumps({"schemaVersion": 2, "phase": "requirements"}))
        result = self.run_cli("status", expect=1)
        self.assertIn("不兼容", result.stderr)

    def test_init_creates_schema_v3_and_events(self):
        self.run_cli("init", "--name", "demo")
        state = json.loads((self.root / ".devflow/state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["schemaVersion"], 3)
        self.assertTrue((self.root / "docs/delivery/recordings").is_dir())
        self.assertTrue((self.root / "docs/testing").is_dir())
        events = (self.root / ".devflow/events.jsonl").read_text(encoding="utf-8")
        self.assertIn('"event": "init"', events)

    def test_migrate_rejects_old_schema(self):
        self.write(".devflow/state.json", json.dumps({"schemaVersion": 2, "phase": "requirements"}))
        result = self.run_cli("migrate", expect=1)
        self.assertIn("不兼容", result.stderr)

    def test_migrate_is_noop_on_current_schema(self):
        self.write_state("requirements")
        result = self.run_cli("migrate")
        self.assertIn("无需迁移", result.stdout)


if __name__ == "__main__":
    unittest.main()
