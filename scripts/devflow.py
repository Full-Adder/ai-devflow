#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""devflow — AI 辅助开发全流程的状态机、提示词渲染与门禁校验。

在目标项目根目录执行。只依赖 Python 3 标准库。

常用命令：
  init      生成 AGENTS.md / docs/rules / 目录结构 / 状态文件
  status    当前阶段、进度、门禁、签核与待办
  enter     切换阶段（上一阶段门禁与签核未过会拒绝）
  context   输出阶段启动简报（上一阶段结论 + 未决问题 + 路径，适合新会话）
  packet    输出子 agent 启动包（含阶段边界、执行命令与返回格式）
  prompt    渲染并输出本阶段提示词（自动带上游结论）
  gate      校验产出物、质量指标与配置的命令
  approve   对需要人工签核的阶段签字
  change    记录变更并标记受影响的下游阶段过期
  migrate   把旧版状态迁移到 16 阶段
  rules     列出本阶段应先加载的规则文件
  set       修改 state.json 中的字段
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS = SKILL_DIR / "assets"
STATE_REL = Path(".devflow") / "state.json"
EVENTS_REL = Path(".devflow") / "events.jsonl"
EVIDENCE_DIR = Path(".devflow") / "evidence"
SCHEMA_VERSION = 3

MARKERS_BLOCK = ("TODO", "待补充", "（待填）", "(待填)", "未填写", "TBD")
MARKERS_WARN = ("XXX", "xxxx")

DEFAULT_THRESHOLDS = {
    "coverage": 80,
    "criticalCoverage": 100,
    "executionRate": 100,
    "passRate": 98,
    "p0": 0,
    "p1": 0,
    "p95": 300,
}

PHASES = [
    {
        "key": "requirements",
        "title": "需求收集与立项",
        "rules": ["phase-requirements.md"],
        "artifacts": [
            {
                "path": "docs/{project}-需求文档.md",
                "min_bytes": 600,
                "required": ["验收标准", "待确认"],
            }
        ],
        "partners": ["业务/产品负责人"],
    },
    {
        "key": "prd-review",
        "title": "PRD 评审",
        "rules": ["phase-prd-review.md", "phase-requirements.md"],
        "artifacts": [
            {
                "path": "docs/prd/01.PRD评审记录.md",
                "min_bytes": 500,
                "required": ["评审结论", "问题", "待确认"],
                "conclusion": "评审结论",
            }
        ],
        "signoff": True,
        "partners": ["业务/产品负责人"],
    },
    {
        "key": "prototype",
        "title": "交互原型",
        "rules": ["phase-design.md"],
        "artifacts": [
            {
                "path": "prototype/index.html",
                "min_bytes": 800,
                "required": ["<html", "<body"],
                "html": True,
            }
        ],
        "partners": ["业务/产品负责人"],
    },
    {
        "key": "ui-spec",
        "title": "视觉规范",
        "rules": ["phase-ui.md", "phase-design.md"],
        "artifacts": [
            {
                "path": "docs/ui/01.视觉规范.md",
                "min_bytes": 500,
                "required": ["色彩", "字体", "组件"],
            }
        ],
        "partners": ["业务/产品负责人"],
        "skip_flag": "ui",
    },
    {
        "key": "modules",
        "title": "功能模块梳理",
        "rules": ["phase-design.md"],
        "artifacts": [
            {
                "path": "docs/design/01.功能模块梳理.md",
                "min_bytes": 600,
                "required": ["模块", "待确认"],
            }
        ],
        "partners": [],
    },
    {
        "key": "architecture",
        "title": "技术选型与整体架构",
        "rules": ["phase-design.md"],
        "artifacts": [
            {
                "path": "docs/design/02.整体架构设计.md",
                "min_bytes": 600,
                "required": ["架构", "待确认"],
            }
        ],
        "partners": ["运维/SRE", "安全/合规"],
    },
    {
        "key": "database",
        "title": "数据库设计",
        "rules": ["phase-design.md", "database-rules.md"],
        "artifacts": [
            {
                "path": "docs/design/03.数据库设计.md",
                "min_bytes": 600,
                "required": ["表", "索引", "待确认"],
            },
            {
                "path": "scripts/sql/schema.sql",
                "min_bytes": 100,
                "required": ["CREATE TABLE"],
                "sql": True,
            },
        ],
        "partners": ["DBA"],
    },
    {
        "key": "api",
        "title": "API 接口设计",
        "rules": ["phase-design.md", "api-rules.md"],
        "artifacts": [
            {
                "path": "docs/design/04.API接口设计.md",
                "min_bytes": 600,
                "required": ["接口", "错误码", "待确认"],
            }
        ],
        "partners": ["业务/产品负责人"],
    },
    {
        "key": "review",
        "title": "设计评审与定稿",
        "rules": ["phase-review.md", "phase-design.md", "database-rules.md", "api-rules.md"],
        "artifacts": [
            {
                "path": "docs/design/05.设计方案评审结果.md",
                "min_bytes": 600,
                "required": ["评审结论", "覆盖矩阵", "问题清单", "待确认"],
                "conclusion": "评审结论",
            }
        ],
        "signoff": True,
        "partners": ["业务/产品负责人", "运维/SRE", "DBA", "安全/合规"],
    },
    {
        "key": "plan",
        "title": "排期与任务拆解",
        "rules": ["phase-plan.md", "phase-design.md"],
        "artifacts": [
            {
                "path": "docs/plan/01.排期与任务拆解.md",
                "min_bytes": 800,
                "required": ["里程碑", "任务", "依赖"],
            }
        ],
        "partners": ["业务/产品负责人"],
    },
    {
        "key": "development",
        "title": "开发实现",
        "rules": ["phase-development.md", "phase-testing.md"],
        "artifacts": [
            {
                "path": "docs/delivery/00.开发完成说明.md",
                "min_bytes": 600,
                "required": ["自测", "变更"],
            }
        ],
        "partners": [],
        "commands": True,
    },
    {
        "key": "integration",
        "title": "联调",
        "rules": ["phase-integration.md", "phase-testing.md", "api-rules.md", "database-rules.md"],
        "artifacts": [
            {
                "path": "docs/delivery/01.联调记录.md",
                "min_bytes": 600,
                "required": ["环境", "联调结论", "问题"],
                "conclusion": "联调结论",
            }
        ],
        "partners": ["运维/SRE", "DBA", "安全/合规"],
        "commands": True,
    },
    {
        "key": "testing",
        "title": "测试与准出",
        "rules": ["phase-testing.md", "phase-fix.md"],
        "artifacts": [
            {
                "path": "docs/testing/01.测试用例与步骤.md",
                "min_bytes": 800,
                "required": ["测试用例", "步骤", "预期", "录制"],
            },
            {
                "path": "docs/delivery/02.测试报告.md",
                "min_bytes": 800,
                "required": ["质量指标", "测试结论"],
                "conclusion": "测试结论",
                "metrics": True,
            }
        ],
        "signoff": True,
        "partners": [],
        "commands": True,
    },
    {
        "key": "acceptance",
        "title": "验收（UAT）",
        "rules": ["phase-acceptance.md", "phase-testing.md", "phase-fix.md"],
        "artifacts": [
            {
                "path": "docs/delivery/03.验收记录.md",
                "min_bytes": 500,
                "required": ["验收结论", "用例", "问题"],
                "conclusion": "验收结论",
            }
        ],
        "signoff": True,
        "partners": ["业务/产品负责人"],
    },
    {
        "key": "release",
        "title": "上线部署",
        "rules": ["phase-release.md", "database-rules.md", "api-rules.md"],
        "artifacts": [
            {
                "path": "docs/delivery/04.上线方案与回滚.md",
                "min_bytes": 500,
                "required": ["回滚", "监控", "上线窗口"],
            },
            {
                "path": "docs/delivery/05.上线检查单.md",
                "min_bytes": 1,
                "checklist": True,
                "min_checked": 7,
            },
        ],
        "signoff": True,
        "partners": ["运维/SRE", "DBA", "安全/合规"],
        "commands": True,
    },
    {
        "key": "operations",
        "title": "监控与复盘",
        "rules": ["phase-operations.md"],
        "artifacts": [
            {
                "path": "docs/delivery/06.复盘报告.md",
                "min_bytes": 600,
                "required": ["时间线", "根因", "改进项"],
            }
        ],
        "signoff": True,
        "partners": ["业务/产品负责人", "运维/SRE"],
    },
]

PHASE_BY_KEY = {p["key"]: p for p in PHASES}
PHASE_INDEX = {p["key"]: i for i, p in enumerate(PHASES)}


# ---------------------------------------------------------------- utilities


def now() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S%z")


def root() -> Path:
    return Path.cwd()


def safe_name(name: str) -> str:
    return re.sub(r"[/\\:*?\"<>|]+", "-", name).strip() or "project"


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def load_state() -> dict:
    path = root() / STATE_REL
    if not path.exists():
        die("未找到 .devflow/state.json，请先在项目根目录运行：devflow.py init --name \"项目名\"")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        die(f"读取 .devflow/state.json 失败：{exc}")
    version = state.get("schemaVersion")
    if version != SCHEMA_VERSION:
        die(
            f"state schemaVersion={version!r} 与当前版本 {SCHEMA_VERSION} 不兼容。"
            "本版不保留旧 state，请备份 .devflow 后重新 init（旧阶段与签核不会迁移）。"
        )
    return normalize_state(state)


def save_state(state: dict) -> None:
    path = root() / STATE_REL
    atomic_write(path, json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def append_event(event: str, phase: str = "", **fields) -> None:
    payload = {
        "at": now(),
        "event": event,
        "phase": phase,
        "actor": os.environ.get("USER") or "user",
    }
    payload.update(fields)
    path = root() / EVENTS_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def write_evidence(phase: str, name: str, content: str) -> Path:
    directory = root() / EVIDENCE_DIR
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    filename = f"{stamp}-{safe_name(phase)}-{safe_name(name)}.log"
    path = directory / filename
    path.write_text(content, encoding="utf-8")
    return path


def die(msg: str, code: int = 1) -> "None":
    print(f"错误：{msg}", file=sys.stderr)
    raise SystemExit(code)


def resolve(path_tpl: str, state: dict) -> Path:
    return root() / path_tpl.format(project=safe_name(state.get("project", "project")))


def normalize_state(state: dict) -> dict:
    state.setdefault("schemaVersion", 1)
    state.setdefault("ui", True)
    state.setdefault("phase", "requirements")
    state.setdefault("history", [])
    state.setdefault("approvals", {})
    state.setdefault("handoff", {})
    state.setdefault("changes", [])
    state.setdefault("commands", {})
    state.setdefault("stale", {})
    state.setdefault("skipped", {})
    state.setdefault("completed", {})
    thresholds = dict(DEFAULT_THRESHOLDS)
    thresholds.update(state.get("thresholds") or {})
    state["thresholds"] = thresholds
    if not isinstance(state.get("constraints"), list):
        value = state.get("constraints") or []
        state["constraints"] = [value] if isinstance(value, str) and value else []
    return state


def placeholders(state: dict) -> dict:
    project = state.get("project") or "项目"
    constraints = state.get("constraints") or []
    if isinstance(constraints, str):
        constraints = [constraints]
    return {
        "PROJECT": project,
        "BRIEF": state.get("brief") or "（未填写：请补充一句话的业务背景）",
        "FEATURES": state.get("features") or "（未填写：请补充初步设想的功能清单）",
        "CONSTRAINTS": "；".join(constraints) if constraints else "（本项目暂无额外约束）",
        "REQ_DOC": f"docs/{safe_name(project)}-需求文档.md",
        "DESIGN_DIR": "docs/design",
        "PRD_DIR": "docs/prd",
        "UI_DIR": "docs/ui",
        "PLAN_DIR": "docs/plan",
        "TESTING_DIR": "docs/testing",
        "DELIVERY_DIR": "docs/delivery",
        "PROTOTYPE_DIR": "prototype",
        "SQL_PATH": "scripts/sql/schema.sql",
        "RULES_DIR": "docs/rules",
    }


def render(text: str, state: dict) -> str:
    for key, value in placeholders(state).items():
        text = text.replace("{{%s}}" % key, value)
    return text


def phase_is_skipped(state: dict, key: str) -> bool:
    return key in state.get("skipped", {})


def phase_is_stale(state: dict, key: str) -> bool:
    return key in state.get("stale", {})


def mark_completed(state: dict, key: str) -> None:
    state.setdefault("completed", {})[key] = now()
    state.get("skipped", {}).pop(key, None)


# ---------------------------------------------------------------- checks


def clean_cell(value: str) -> str:
    return value.strip().strip("*\x60 ").strip()


def extract_conclusions(text: str, label: str) -> list[tuple[int, str]]:
    """收集所有结论候选，跳过只有标题、没有取值的行。"""
    candidates = []
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped:
            continue
        if "|" in stripped:
            cells = [clean_cell(cell) for cell in stripped.strip("|").split("|")]
            for index, cell in enumerate(cells):
                if cell == label and index + 1 < len(cells):
                    value = clean_cell(cells[index + 1])
                    if value:
                        candidates.append((lineno, value))
            continue
        body = re.sub(r"^\s*#{1,6}\s*", "", line)
        body = re.sub(r"^\s*[-*+]\s*", "", body).strip()
        match = re.match(rf"^\**{re.escape(label)}\**\s*[:：]\s*(.*)$", body)
        if not match:
            continue
        value = clean_cell(match.group(1))
        if value:
            candidates.append((lineno, value))
    return candidates


def check_conclusion(text: str, label: str) -> list[tuple[str, str]]:
    candidates = extract_conclusions(text, label)
    if not candidates:
        return [("fail", f"未找到「{label}」结论；请写成「{label}：通过」或表格行")]
    invalid = [(lineno, value) for lineno, value in candidates if value not in ("通过", "不通过")]
    if invalid:
        lineno, value = invalid[0]
        return [
            (
                "fail",
                f"第 {lineno} 行「{label}」的值是「{value}」，只允许精确写「通过」或「不通过」",
            )
        ]
    values = {value for _, value in candidates}
    if len(values) > 1:
        return [("fail", f"「{label}」出现冲突结论：{' / '.join(sorted(values))}")]
    value = candidates[0][1]
    if value == "不通过":
        return [("fail", f"{label}为「不通过」，本阶段未达到通过条件")]
    return [("ok", f"{label}：{value}")]


METRIC_ALIASES = {
    "覆盖率": "coverage",
    "行覆盖率": "coverage",
    "代码覆盖率": "coverage",
    "关键路径覆盖率": "criticalCoverage",
    "用例执行率": "executionRate",
    "执行率": "executionRate",
    "用例通过率": "passRate",
    "通过率": "passRate",
    "p0": "p0",
    "p0缺陷": "p0",
    "p0数": "p0",
    "p1": "p1",
    "p1缺陷": "p1",
    "p1数": "p1",
    "p95": "p95",
    "接口p95": "p95",
    "接口p95响应时间": "p95",
}

METRIC_LABELS = {
    "coverage": "覆盖率",
    "criticalCoverage": "关键路径覆盖率",
    "executionRate": "用例执行率",
    "passRate": "用例通过率",
    "p0": "P0 缺陷",
    "p1": "P1 缺陷",
    "p95": "接口 P95(ms)",
}

RATE_KEYS = {"coverage", "criticalCoverage", "executionRate", "passRate"}
COUNT_KEYS = {"p0", "p1"}


def parse_metric_value(metric: str, raw: str):
    value = clean_cell(raw)
    if metric in RATE_KEYS:
        match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%", value)
        if not match:
            return None, f"{METRIC_LABELS[metric]}必须写成百分比，例如 86%"
        number = float(match.group(1))
        if number < 0 or number > 100:
            return None, f"{METRIC_LABELS[metric]}必须在 0-100% 之间"
        return number, ""
    if metric in COUNT_KEYS:
        match = re.fullmatch(r"(\d+)", value)
        if not match:
            return None, f"{METRIC_LABELS[metric]}必须是非负整数，例如 0"
        return float(match.group(1)), ""
    if metric == "p95":
        match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*ms", value, re.IGNORECASE)
        if not match:
            return None, "接口 P95 只接受毫秒值，例如 210ms（不接受 0.5s 或无单位数字）"
        return float(match.group(1)), ""
    return None, f"未知指标 {metric}"


def parse_metrics(text: str) -> tuple[dict, list[str]]:
    found = {}
    errors = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [clean_cell(cell) for cell in stripped.strip("|").split("|")]
        if len(cells) < 2:
            continue
        key = re.sub(r"[\s\x60*（）()_]", "", cells[0]).lower()
        key = key.replace("ms", "")
        if key not in METRIC_ALIASES:
            continue
        metric = METRIC_ALIASES[key]
        number, error = parse_metric_value(metric, cells[1])
        if error:
            errors.append(error)
            continue
        if metric in found and found[metric] != number:
            errors.append(f"{METRIC_LABELS[metric]}出现冲突值")
            continue
        found[metric] = number
    return found, errors


def check_metrics(text: str, thresholds: dict) -> list[tuple[str, str]]:
    values, errors = parse_metrics(text)
    if errors:
        return [("fail", message) for message in errors]

    issues = []
    for metric in ("coverage", "criticalCoverage", "executionRate", "passRate", "p0", "p1", "p95"):
        if metric not in values:
            issues.append(("fail", f"质量指标表缺少「{METRIC_LABELS[metric]}」"))
    if issues:
        return issues

    checks = [
        ("coverage", ">=", float(thresholds["coverage"])),
        ("criticalCoverage", ">=", float(thresholds["criticalCoverage"])),
        ("executionRate", ">=", float(thresholds["executionRate"])),
        ("passRate", ">=", float(thresholds["passRate"])),
        ("p0", "==", float(thresholds["p0"])),
        ("p1", "==", float(thresholds["p1"])),
        ("p95", "<", float(thresholds["p95"])),
    ]
    for key, op, target in checks:
        value = values[key]
        ok = {"==": value == target, ">=": value >= target, "<": value < target}[op]
        if not ok:
            issues.append(("fail", f"{METRIC_LABELS[key]} {value:g} 不满足 {op} {target:g}"))
    return issues


def check_spec(spec: dict, state: dict) -> tuple[str, str]:
    path = resolve(spec["path"], state)
    if not path.exists():
        return "fail", "文件不存在"
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return "fail", f"读取失败：{exc}"
    size = len(raw)
    if size < spec.get("min_bytes", 1):
        return "fail", f"内容过少（{size} 字节，至少 {spec.get('min_bytes', 1)}），可能只是空壳"
    text = raw.decode("utf-8", errors="ignore")

    for marker in MARKERS_BLOCK:
        if marker in text:
            return "fail", f"含未完成标记「{marker}」"
    for marker in MARKERS_WARN:
        if marker in text:
            return "warn", f"含占位符「{marker}」，确认是否已替换为真实内容"

    missing = [item for item in spec.get("required", []) if item not in text]
    if missing:
        return "fail", "缺少必需内容：" + "、".join(f"「{item}」" for item in missing)

    if spec.get("html") and not re.search(r"<html[\s>]", text, re.IGNORECASE):
        return "fail", "不是完整的 HTML 页面（缺少 <html>）"
    if spec.get("sql") and not re.search(r"create\s+table", text, re.IGNORECASE):
        return "fail", "SQL 脚本里没有 CREATE TABLE"

    if spec.get("conclusion"):
        for level, msg in check_conclusion(text, spec["conclusion"]):
            if level == "fail":
                return level, msg

    if spec.get("checklist"):
        unchecked = []
        checked = 0
        for line in text.splitlines():
            if re.match(r"^\s*[-*]\s*\[\s\]", line):
                unchecked.append(line.strip())
            elif re.match(r"^\s*[-*]\s*\[[xX]\]", line):
                checked += 1
        if unchecked:
            return "fail", f"还有 {len(unchecked)} 项检查未勾选"
        if checked < spec.get("min_checked", 1):
            return "fail", f"已勾选项不足（{checked} 项，至少 {spec.get('min_checked', 1)} 项）"

    if spec.get("metrics"):
        issues = check_metrics(text, state["thresholds"])
        for level, msg in issues:
            if level == "fail":
                return "fail", msg

    if path.suffix == ".md" and "待确认" not in text and spec.get("required") and "待确认" not in spec.get("required", []):
        return "warn", "未见「待确认」小节，确认是否遗漏未决问题"
    return "ok", f"{size} 字节"


def write_command_evidence(
    phase: str,
    name: str,
    command: str,
    timeout: int,
    exit_code,
    duration: float,
    stdout: str,
    stderr: str,
) -> str:
    content = "\n".join(
        [
            f"time: {now()}",
            f"phase: {phase}",
            f"name: {name}",
            f"command: {command}",
            f"timeout: {timeout}s",
            f"exit: {exit_code}",
            f"duration: {duration:.3f}s",
            f"cwd: {root()}",
            "--- stdout ---",
            stdout,
            "--- stderr ---",
            stderr,
            "",
        ]
    )
    path = write_evidence(phase, name, content)
    return str(path.relative_to(root()))


def run_commands(phase: dict, state: dict) -> list[tuple[str, str, str]]:
    key = phase["key"]
    raw = state.get("commands", {}).get(key) or []
    if isinstance(raw, str):
        raw = [{"name": "check", "run": raw}]
    results = []
    if not raw:
        results.append(("info", key, "未配置命令校验（可选）"))
        return results
    for index, item in enumerate(raw, 1):
        if isinstance(item, str):
            item = {"name": f"check-{index}", "run": item}
        name = item.get("name") or f"check-{index}"
        command = item.get("run") or item.get("command")
        try:
            timeout = int(item.get("timeout", 300))
        except (TypeError, ValueError):
            results.append(("fail", name, "timeout 配置必须是整数秒"))
            continue
        if not command:
            results.append(("fail", name, "命令配置缺少 run"))
            continue
        started = time.monotonic()
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(root()),
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            duration = time.monotonic() - started
            evidence = write_command_evidence(
                key, name, command, timeout, proc.returncode, duration, proc.stdout or "", proc.stderr or ""
            )
        except subprocess.TimeoutExpired as exc:
            duration = time.monotonic() - started
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode("utf-8", errors="replace")
            evidence = write_command_evidence(
                key, name, command, timeout, "timeout", duration, stdout, stderr
            )
            append_event(
                "command",
                key,
                name=name,
                command=command,
                exit="timeout",
                duration=round(duration, 3),
                evidence=evidence,
            )
            results.append(("fail", name, f"超时（>{timeout}s）：{command}；证据 {evidence}"))
            continue
        except OSError as exc:
            duration = time.monotonic() - started
            evidence = write_command_evidence(
                key, name, command, timeout, "os-error", duration, "", str(exc)
            )
            append_event(
                "command",
                key,
                name=name,
                command=command,
                exit="os-error",
                duration=round(duration, 3),
                evidence=evidence,
            )
            results.append(("fail", name, f"无法执行：{exc}；证据 {evidence}"))
            continue
        output = re.sub(r"\s+", " ", ((proc.stdout or "") + " " + (proc.stderr or ""))).strip()
        if len(output) > 300:
            output = "..." + output[-300:]
        append_event(
            "command",
            key,
            name=name,
            command=command,
            exit=proc.returncode,
            duration=round(duration, 3),
            evidence=evidence,
        )
        if proc.returncode != 0:
            results.append(("fail", name, f"退出码 {proc.returncode}：{command} {output}；证据 {evidence}"))
        else:
            results.append(("ok", name, f"通过：{command} {output}；证据 {evidence}"))
    return results


def run_gate(
    phase: dict,
    state: dict,
    run_commands_enabled: bool = True,
    no_run: bool = False,
    allow_stale: bool = False,
):
    key = phase["key"]
    if phase_is_skipped(state, key):
        return True, [("skip", "-", f"阶段已跳过：{state['skipped'][key]}")]
    if phase_is_stale(state, key) and not allow_stale:
        return False, [
            (
                "fail",
                key,
                f"阶段已过期：{state['stale'][key].get('reason', '')}；"
                f"完成重做后运行 gate --reconfirm，或用 --force --reason 走紧急通道",
            )
        ]
    results = []
    ok = True
    for spec in phase["artifacts"]:
        level, msg = check_spec(spec, state)
        ok = ok and level != "fail"
        rel = str(resolve(spec["path"], state).relative_to(root()))
        results.append((level, rel, msg))
    if ok and phase.get("commands") and run_commands_enabled:
        if no_run and state.get("commands", {}).get(key):
            results.append(("warn", key, "已按 --no-run 跳过命令校验"))
            append_event("command_skip", key, reason="--no-run")
        else:
            for level, name, msg in run_commands(phase, state):
                ok = ok and level != "fail"
                results.append((level, name, msg))
    return ok, results


def print_results(title: str, results) -> None:
    print(title)
    width = max((len(r[1]) for r in results), default=1)
    tags = {"ok": "[OK]  ", "fail": "[FAIL]", "warn": "[WARN]", "skip": "[SKIP]", "info": "[INFO]"}
    for level, rel, msg in results:
        print(f"  {tags.get(level, '[INFO]')} {rel.ljust(width)}  {msg}")


# ---------------------------------------------------------------- context


def dedupe_lines(lines):
    seen = set()
    result = []
    for line in lines:
        if line in seen:
            continue
        seen.add(line)
        result.append(line)
    return result


def upstream_context(state: dict, key: str) -> str:
    """只把上一阶段定稿结论与更早阶段的未决问题带进下一阶段。"""
    idx = PHASE_INDEX[key]
    confirmed = []
    opened = []
    prev_idx = idx - 1
    while prev_idx >= 0 and phase_is_skipped(state, PHASES[prev_idx]["key"]):
        prev_idx -= 1
    previous = PHASES[prev_idx] if prev_idx >= 0 else None
    if previous is not None:
        item = state.get("handoff", {}).get(previous["key"], {})
        confirmed.extend(f"[{previous['key']}] {line}" for line in item.get("confirmed", []))
        opened.extend(f"[{previous['key']}] {line}" for line in item.get("open", []))

    for phase in PHASES[: max(prev_idx, 0)]:
        item = state.get("handoff", {}).get(phase["key"], {})
        opened.extend(f"[{phase['key']}] {line}" for line in item.get("open", []))

    confirmed = dedupe_lines(confirmed)
    opened = dedupe_lines(opened)
    if len(confirmed) > 8:
        omitted = len(confirmed) - 8
        confirmed = confirmed[:8] + [f"（上一阶段还有 {omitted} 条结论，已省略；按产出物路径读取）"]
    if len(opened) > 12:
        omitted = len(opened) - 12
        opened = opened[:12] + [f"（更早阶段还有 {omitted} 条未决问题，已省略）"]

    lines = ["", "【上一阶段已定稿结论】"]
    if previous is None:
        lines.append("- （暂无，第一阶段从需求开始）")
    elif confirmed:
        lines.extend(f"- {line}" for line in confirmed)
    else:
        lines.append("- （暂无，按上一阶段产出物读取）")
    lines.append("【更早阶段仍需确认的问题】")
    lines.extend(f"- {line}" for line in opened) if opened else lines.append("- （暂无）")
    if previous is not None:
        lines.append("【提示】更早阶段的已定稿结论不重复注入，需要时按文件路径读取。")
    return "\n".join(lines)


# ---------------------------------------------------------------- commands


def cmd_init(args) -> None:
    if (root() / STATE_REL).exists() and not args.force:
        die("该项目已初始化（.devflow/state.json 已存在）；如需重建请加 --force")

    project = args.name.strip()
    if not project:
        die("--name 不能为空")

    state = {
        "schemaVersion": SCHEMA_VERSION,
        "project": project,
        "brief": args.brief or "",
        "features": args.features or "",
        "constraints": [c.strip() for c in (args.constraints or []) if c.strip()],
        "ui": not args.no_ui,
        "phase": "requirements",
        "createdAt": now(),
        "history": [{"phase": "requirements", "at": now()}],
        "approvals": {},
        "handoff": {},
        "changes": [],
        "commands": {},
        "thresholds": dict(DEFAULT_THRESHOLDS),
        "stale": {},
        "skipped": {},
        "completed": {},
    }
    if args.no_ui:
        state["skipped"]["ui-spec"] = "初始化时指定 --no-ui，纯后端项目"

    created = []
    for rel in (
        "docs/rules",
        "docs/design",
        "docs/prd",
        "docs/ui",
        "docs/plan",
        "docs/testing",
        "docs/delivery",
        "docs/delivery/recordings",
        "prototype",
        "scripts/sql",
        ".devflow/prompts",
        ".devflow/evidence",
    ):
        (root() / rel).mkdir(parents=True, exist_ok=True)

    rules_src = ASSETS / "rules"
    for src in sorted(rules_src.glob("*.md")):
        dst = root() / "docs" / "rules" / src.name
        if dst.exists() and not args.force:
            print(f"  跳过（已存在）docs/rules/{src.name}")
            continue
        shutil.copyfile(src, dst)
        created.append(str(dst.relative_to(root())))

    if not args.no_agents:
        agents = root() / "AGENTS.md"
        if agents.exists() and not args.force:
            print("  跳过（已存在）AGENTS.md，可加 --force 覆盖")
        else:
            agents.write_text(render((ASSETS / "AGENTS.md").read_text(encoding="utf-8"), state), encoding="utf-8")
            created.append("AGENTS.md")

    save_state(state)
    append_event("init", "requirements", project=project)

    print(f"已初始化项目「{project}」，当前阶段：requirements（需求收集与立项）")
    if not state["ui"]:
        print("  UI：已关闭（ui-spec 阶段自动跳过）")
    if created:
        print("已创建：")
        for item in created:
            print(f"  - {item}")
    print("\n下一步：")
    print("  1. 读 docs/rules/phase-requirements.md，声明「已加载需求阶段规则」")
    print("  2. python3 <技能目录>/scripts/devflow.py prompt requirements")
    print("  3. 产出物写好后 python3 <技能目录>/scripts/devflow.py gate")


def cmd_status(args) -> None:
    state = load_state()
    key = state.get("phase", "requirements")
    phase = PHASE_BY_KEY.get(key)
    if phase is None:
        die(f"状态文件里的阶段「{key}」无效")

    print(f"项目：{state.get('project')}")
    print(f"当前阶段：{key}（{phase['title']}）")
    print(f"UI 阶段：{'启用' if state.get('ui') else '已关闭'}")
    print("阶段进度：")
    for index, item in enumerate(PHASES, 1):
        if item["key"] == key:
            mark = ">>"
        elif phase_is_stale(state, item["key"]):
            mark = "!!"
        elif phase_is_skipped(state, item["key"]):
            mark = "--"
        elif item["key"] in state.get("completed", {}) or item["key"] in state.get("approvals", {}):
            mark = "OK"
        else:
            mark = "  "
        print(f"  [{mark}] {index:02d} {item['title']}（{item['key']}）")
    if state.get("stale"):
        print("\n过期提醒：")
        for stale_key, info in state["stale"].items():
            print(f"  - {stale_key}：{info.get('reason', '')}（{info.get('at', '')}）")
    if state.get("skipped"):
        print("\n已跳过：")
        for skip_key, reason in state["skipped"].items():
            print(f"  - {skip_key}：{reason}")

    ok, results = run_gate(phase, state, run_commands_enabled=False)
    print()
    print_results("本阶段产出物：", results)
    print()
    print("规则文件：" + "、".join(f"docs/rules/{r}" for r in phase["rules"]))
    if phase.get("signoff"):
        approved = state.get("approvals", {}).get(key)
        print("人工签核：" + (f"已签核（{approved.get('by')}，{approved.get('at')}）" if approved else "待签核（gate 通过后运行 approve）"))
    if phase.get("commands"):
        specs = state.get("commands", {}).get(key) or []
        print("命令校验：" + (f"已配置 {len(specs)} 条（gate 默认执行）" if specs else "未配置（可选）"))
    if phase.get("partners"):
        print("外部协作提醒：" + "、".join(phase["partners"]))
    nxt = PHASE_INDEX[key] + 1
    if nxt < len(PHASES):
        print(f"下一阶段：{PHASES[nxt]['key']}（{PHASES[nxt]['title']}）")
    else:
        print("已是最后阶段。")
    print("门禁：" + ("通过" if ok else "未通过"))


def cmd_enter(args) -> None:
    state = load_state()
    key = args.phase
    if key not in PHASE_BY_KEY:
        die(f"未知阶段「{key}」，可选：{', '.join(PHASE_BY_KEY)}")
    phase = PHASE_BY_KEY[key]
    idx = PHASE_INDEX[key]
    cur = state.get("phase", "requirements")
    reason = (args.reason or "").strip()

    if args.force and not reason:
        die("--force 必须同时提供 --reason，说明为什么跳过门禁/签核")

    target_stale = phase_is_stale(state, key)
    if target_stale and not (args.reconfirm or args.force):
        info = state["stale"][key]
        die(
            f"阶段「{key}」已因变更过期：{info.get('reason', '')}；"
            "完成重做后加 --reconfirm，或用 --force --reason 走紧急通道"
        )
    if target_stale and args.reconfirm:
        state["stale"].pop(key, None)
        state.get("completed", {}).pop(key, None)
        state.get("approvals", {}).pop(key, None)
        append_event("reconfirm", key, reason="enter --reconfirm")
        print(f"已确认重做阶段「{key}」。")

    current_stale = phase_is_stale(state, cur) and cur != key
    if current_stale and not args.force:
        info = state["stale"][cur]
        die(
            f"当前阶段「{cur}」已过期：{info.get('reason', '')}；"
            f"完成重做后先运行 gate --reconfirm --phase {cur}，或用 --force --reason 走紧急通道"
        )

    prev_idx = idx - 1
    while prev_idx >= 0 and phase_is_skipped(state, PHASES[prev_idx]["key"]):
        prev_idx -= 1
    if prev_idx >= 0 and not args.force:
        prev = PHASES[prev_idx]
        ok, results = run_gate(prev, state, no_run=args.no_run)
        if not ok:
            print_results(f"上一阶段 {prev['key']}（{prev['title']}）门禁未通过：", results)
            die(f"先补齐上面的产出物，或使用 --force --reason 强行进入 {key}")
        if prev.get("signoff") and prev["key"] not in state.get("approvals", {}):
            die(f"上一阶段 {prev['key']} 仍需人工签核：python3 devflow.py approve --phase {prev['key']}")

    state["phase"] = key
    state.setdefault("skipped", {}).pop(key, None)
    state.setdefault("history", []).append(
        {"phase": key, "at": now(), "forced": bool(args.force), "reason": reason}
    )
    save_state(state)
    append_event(
        "enter",
        key,
        from_phase=cur,
        forced=bool(args.force),
        reason=reason,
        stale_current=current_stale,
        stale_target=target_stale,
    )
    print(f"已进入阶段：{key}（{phase['title']}）" + ("" if key == cur else f"，来自 {cur}"))
    if args.force:
        print(f"已使用 --force 跳过门禁/签核，原因：{reason}")
    if phase.get("partners"):
        print("需要对接：" + "、".join(phase["partners"]))
    print("先加载规则：" + "、".join(f"docs/rules/{r}" for r in phase["rules"]))
    print(f"再取提示词：python3 <技能目录>/scripts/devflow.py prompt {key}")


def cmd_gate(args) -> None:
    state = load_state()
    key = args.phase or state.get("phase", "requirements")
    phase = PHASE_BY_KEY.get(key)
    if phase is None:
        die(f"未知阶段「{key}」")
    stale = phase_is_stale(state, key)
    if stale and not args.reconfirm:
        info = state["stale"][key]
        print_results(
            f"阶段 {key}（{phase['title']}）门禁检查：",
            [("fail", key, f"阶段已过期：{info.get('reason', '')}；重做后运行 gate --reconfirm")],
        )
        append_event("gate", key, ok=False, reason="stale", stale=info.get("reason", ""))
        raise SystemExit(1)
    if stale:
        print(f"按 --reconfirm 重新检查过期阶段「{key}」；检查通过后才清除过期标记。")

    ok, results = run_gate(phase, state, no_run=args.no_run, allow_stale=stale)
    print_results(f"阶段 {key}（{phase['title']}）门禁检查：", results)
    print()
    if ok and stale:
        state.get("stale", {}).pop(key, None)
        append_event("reconfirm", key, reason="gate --reconfirm")
        save_state(state)
    if ok and phase.get("signoff"):
        approved = state.get("approvals", {}).get(key)
        if not approved:
            print("结论：机器检查通过；仍需人工签核。")
            print(f"  python3 <技能目录>/scripts/devflow.py approve --phase {key} --note \"签核说明\"")
            if phase.get("partners"):
                print("  签核前请确认已对接：" + "、".join(phase["partners"]))
            if key == "testing":
                print("  录制点击测试：请确认 docs/delivery/recordings/ 已提供，并由你查看后再 approve。")
        else:
            print(f"结论：通过（已签核：{approved.get('by')}，{approved.get('at')}）。")
    elif ok:
        if key == state.get("phase"):
            mark_completed(state, key)
            save_state(state)
        print("结论：通过。可以向用户汇报并请求审核。")
    else:
        print("结论：未通过。补齐 [FAIL] 项后再汇报，不要放宽门禁。")

    append_event(
        "gate",
        key,
        ok=ok,
        reconfirm=bool(stale),
        results=[{"level": level, "target": target, "message": message} for level, target, message in results],
    )

    if not ok:
        raise SystemExit(1)

    print_close_hint(state, key)

    confirmed = args.confirmed or []
    opened = args.open or []
    if confirmed or opened:
        item = state.setdefault("handoff", {}).setdefault(key, {"confirmed": [], "open": []})
        item["confirmed"].extend(confirmed)
        item["open"].extend(opened)
        save_state(state)
        print("已写入交接摘要（会出现在下一阶段提示词里）。")


def cmd_approve(args) -> None:
    state = load_state()
    key = args.phase or state.get("phase", "requirements")
    phase = PHASE_BY_KEY.get(key)
    if phase is None:
        die(f"未知阶段「{key}」")
    if not phase.get("signoff"):
        die(f"阶段「{key}」不需要人工签核")
    if key == "testing":
        print("提醒：签核前请查看 docs/delivery/recordings/ 中的录制点击测试；AI 测试结果只能作为待复核结论。")
    if phase_is_stale(state, key):
        die(f"阶段「{key}」已过期，先 --reconfirm 重做，再签核")
    ok, results = run_gate(phase, state, no_run=args.no_run)
    print_results(f"签核前检查 {key}：", results)
    if not ok:
        die("机器检查未通过，不能签核")
    by = args.by or os.environ.get("USER") or "user"
    approval = {
        "by": by,
        "at": now(),
        "note": args.note or "",
        "partners": args.partner or [],
    }
    state.setdefault("approvals", {})[key] = approval
    mark_completed(state, key)
    state.get("stale", {}).pop(key, None)
    item = state.setdefault("handoff", {}).setdefault(key, {"confirmed": [], "open": []})
    if args.note:
        item["confirmed"].append(f"签核说明：{args.note}")
    save_state(state)
    append_event("approve", key, by=by, note=args.note or "", partners=args.partner or [])
    print(f"已签核 {key}（{phase['title']}）：{by}，{approval['at']}")
    if phase.get("partners"):
        print("已记录协作方：" + ("、".join(approval["partners"]) if approval["partners"] else "未填写（可用 --partner 补充）"))
        print("提醒：本阶段应对接 " + "、".join(phase["partners"]) + "，签核前请确认相关结论已同步。")
    print_close_hint(state, key)


def cmd_change(args) -> None:
    state = load_state()
    key = args.phase
    if key not in PHASE_BY_KEY:
        die(f"未知阶段「{key}」")
    if args.affects:
        affects = [item.strip() for item in args.affects.split(",") if item.strip()]
        unknown = [item for item in affects if item not in PHASE_BY_KEY]
        if unknown:
            die("未知的 --affects 阶段：" + "、".join(unknown))
    else:
        affects = [item["key"] for item in PHASES[PHASE_INDEX[key]:]]
    if key not in affects:
        affects.insert(0, key)

    changed = {
        "phase": key,
        "reason": args.reason,
        "affects": affects,
        "at": now(),
    }
    state.setdefault("changes", []).append(changed)
    marked = []
    for affected in affects:
        if phase_is_skipped(state, affected) and affected not in state.get("completed", {}):
            continue
        state.setdefault("stale", {})[affected] = {
            "reason": f"由 {key} 变更触发：{args.reason}",
            "at": now(),
            "source": key,
        }
        state.get("completed", {}).pop(affected, None)
        state.get("approvals", {}).pop(affected, None)
        marked.append(affected)
    save_state(state)
    append_event("change", key, reason=args.reason, affects=affects, marked=marked)
    print(f"已记录变更：{key} → {args.reason}")
    print("已标记过期：" + ("、".join(marked) if marked else "无（受影响阶段均已跳过）"))
    if marked:
        print("进入这些阶段时需要 --reconfirm 重新确认。")


def cmd_migrate(args) -> None:
    path = root() / STATE_REL
    if not path.exists():
        die("未找到 .devflow/state.json，无需迁移")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        die(f"读取 .devflow/state.json 失败：{exc}")
    version = state.get("schemaVersion")
    if version == SCHEMA_VERSION:
        print(f"当前已是 schemaVersion {SCHEMA_VERSION}，无需迁移。")
        return
    die(
        f"本版不兼容旧 state（schemaVersion={version!r}）。"
        "请先备份 .devflow，再删除 state.json 后重新运行 init；旧阶段与签核不会保留。"
    )


def cmd_packet(args) -> None:
    """输出一个可直接交给 fresh subagent 的阶段启动包。"""
    state = load_state()
    key = args.phase or state.get("phase", "requirements")
    phase = PHASE_BY_KEY.get(key)
    if phase is None:
        die(f"未知阶段「{key}」")
    script = (SKILL_DIR / "scripts" / "devflow.py").resolve()
    constraints = state.get("constraints") or []
    print("你是 devflow 的独立阶段执行子 agent。")
    print(f"工作目录：{root()}")
    print(f"技能脚本：{script}")
    print(f"项目：{state.get('project')}")
    print(f"阶段：{key}（{phase['title']}）")
    print("项目约束：" + ("；".join(constraints) if constraints else "（无）"))
    print()
    print("【开始前执行】")
    print(f"  python3 {script} status")
    print(f"  python3 {script} context {key}")
    print(f"  python3 {script} rules {key}")
    print(f"  python3 {script} prompt {key}")
    print("如果 status 的当前阶段不是上面这个阶段，停止并返回，不要自行 enter。")
    print()
    print("【执行边界】")
    print("- 只做本阶段，不越阶段，不修改其他阶段已定稿的产出物。")
    print("- 不执行 approve，不进入下一阶段；需要人工签核或决策时返回给主 agent。")
    print("- 不降低门禁、不伪造测试结果、不删除「待确认」问题。")
    print("- 需要用户确认的问题先列出来，不要自行假设。")
    if key == "testing":
        print("- 先按用例文档执行；用 Playwright（微软）/browser-skill/Chrome DevTools 做真实点击，并录制到 docs/delivery/recordings/；不得自行 approve。")
    print()
    print("【完成后返回】")
    print("confirmed: 已定稿结论，最多 8 条")
    print("open: 仍需用户确认的问题")
    print("artifacts: 本阶段产出物路径")
    print("gate: 通过/失败及失败项")
    print("blockers: 需要主 agent 或用户处理的事项")
    print("不要返回长篇过程，只返回以上结构化收口。")


def cmd_context(args) -> None:
    state = load_state()
    key = args.phase or state.get("phase", "requirements")
    phase = PHASE_BY_KEY.get(key)
    if phase is None:
        die(f"未知阶段「{key}」")
    index = PHASE_INDEX[key]
    print("【devflow 阶段启动简报】")
    print(f"项目：{state.get('project')}")
    print(f"当前阶段：{key}（{phase['title']}，{index + 1}/{len(PHASES)}）")
    print(f"UI 阶段：{'启用' if state.get('ui') else '已关闭'}")
    constraints = state.get("constraints") or []
    print("项目约束：" + ("；".join(constraints) if constraints else "（无）"))
    print(upstream_context(state, key).strip())
    if phase_is_stale(state, key):
        print("状态提醒：本阶段已过期；完成重做后运行 gate --reconfirm。")
    if phase_is_skipped(state, key):
        print(f"状态提醒：本阶段已跳过（{state['skipped'][key]}）。")
    print("本阶段规则：")
    for name in phase["rules"]:
        print(f"  - docs/rules/{name}")
    print("本阶段产出物：")
    for spec in phase["artifacts"]:
        print(f"  - {resolve(spec['path'], state).relative_to(root())}")
    print("下一步：")
    print(f"  python3 <技能目录>/scripts/devflow.py prompt {key}")
    print("建议：在新会话中粘贴本简报，再开始本阶段，避免历史上下文累积。")


def next_phase_key(key: str):
    index = PHASE_INDEX[key] + 1
    return PHASES[index]["key"] if index < len(PHASES) else None


def print_close_hint(state: dict, key: str) -> None:
    if key != state.get("phase"):
        return
    nxt = next_phase_key(key)
    print()
    print("阶段收口：建议本阶段完成/签核后开新会话继续，避免上下文累积。")
    if nxt:
        print(f"  下一阶段启动简报：python3 <技能目录>/scripts/devflow.py context {nxt}")
    else:
        print("  已是最后阶段，可进入项目归档。")


def cmd_prompt(args) -> None:
    state = load_state()
    key = args.phase or state.get("phase", "requirements")
    phase = PHASE_BY_KEY.get(key)
    if phase is None:
        die(f"未知阶段「{key}」")
    src = ASSETS / "prompts" / f"{key}.md"
    if not src.exists():
        die(f"缺少提示词模板：{src}")
    text = render(src.read_text(encoding="utf-8"), state)
    text += "\n" + upstream_context(state, key) + "\n"

    out = root() / ".devflow" / "prompts" / f"{key}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")

    if args.quiet:
        print(str(out))
        return
    print(f"# 提示词已写入 {out.relative_to(root())}\n")
    print(text)


def cmd_rules(args) -> None:
    state = load_state()
    key = args.phase or state.get("phase", "requirements")
    phase = PHASE_BY_KEY.get(key)
    if phase is None:
        die(f"未知阶段「{key}」")
    print(f"进入 {key}（{phase['title']}）前应先加载：")
    for name in phase["rules"]:
        path = root() / "docs" / "rules" / name
        mark = "" if path.exists() else "  ← 文件缺失"
        print(f"  - docs/rules/{name}{mark}")


def cmd_set(args) -> None:
    state = load_state()
    field = args.field
    value = " ".join(args.value).strip()
    if field == "constraints":
        state[field] = [c.strip() for c in re.split(r"[；;]", value) if c.strip()]
    elif field in ("project", "brief", "features"):
        state[field] = value
    elif field == "ui":
        state[field] = value.lower() not in ("false", "0", "no", "off", "否")
        if not state[field]:
            state.setdefault("skipped", {})["ui-spec"] = "ui 已关闭"
        else:
            state.setdefault("skipped", {}).pop("ui-spec", None)
    else:
        die("可设置字段：project / brief / features / constraints / ui")
    save_state(state)
    print(f"已更新 {field}：{value or '（空）'}")


# ---------------------------------------------------------------- entry


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="devflow",
        description="AI 辅助开发全流程：16 阶段状态机、提示词、门禁、签核与变更控制",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="初始化项目脚手架与状态文件")
    p.add_argument("--name", required=True, help="项目名，如「云枢智学」")
    p.add_argument("--brief", default="", help="一句话业务背景")
    p.add_argument("--features", default="", help="初步功能清单（可后补）")
    p.add_argument("--constraints", action="append", default=[], help="项目特有约束，可重复")
    p.add_argument("--no-agents", action="store_true", help="不生成 AGENTS.md")
    p.add_argument("--no-ui", action="store_true", help="纯后端项目：跳过视觉规范阶段")
    p.add_argument("--force", action="store_true", help="覆盖已存在的文件与状态")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("status", help="查看当前阶段、进度与门禁")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("enter", help="切换阶段")
    p.add_argument("phase")
    p.add_argument("--force", action="store_true", help="跳过上一阶段门禁与签核（必须同时提供 --reason）")
    p.add_argument("--reason", default="", help="--force 的原因，会写入审计日志")
    p.add_argument("--reconfirm", action="store_true", help="确认重做已过期的阶段")
    p.add_argument("--no-run", action="store_true", help="进入时跳过命令校验")
    p.set_defaults(func=cmd_enter)

    p = sub.add_parser("gate", help="校验产出物、指标与命令")
    p.add_argument("--phase", default=None)
    p.add_argument("--reconfirm", action="store_true", help="确认已重做过期阶段，并在通过后清除 stale")
    p.add_argument("--no-run", action="store_true", help="跳过命令校验")
    p.add_argument("--confirmed", action="append", default=[], help="本阶段已定稿结论，可重复")
    p.add_argument("--open", action="append", default=[], help="本阶段未决问题，可重复")
    p.set_defaults(func=cmd_gate)

    p = sub.add_parser("approve", help="对需要人工签核的阶段签字")
    p.add_argument("--phase", default=None)
    p.add_argument("--by", default=None, help="签核人，默认当前系统用户")
    p.add_argument("--note", default="", help="签核说明")
    p.add_argument("--partner", action="append", default=[], help="已确认的协作方，可重复")
    p.add_argument("--no-run", action="store_true", help="签核前跳过命令校验")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("change", help="记录变更并标记下游过期")
    p.add_argument("--phase", required=True, help="发生变更的阶段")
    p.add_argument("--reason", required=True, help="变更原因")
    p.add_argument("--affects", default=None, help="受影响阶段，逗号分隔；默认当前阶段及之后")
    p.set_defaults(func=cmd_change)

    p = sub.add_parser("migrate", help="检查 state 版本；本版不兼容旧 state")
    p.set_defaults(func=cmd_migrate)

    p = sub.add_parser("context", help="输出阶段启动简报（适合新会话）")
    p.add_argument("phase", nargs="?", default=None)
    p.set_defaults(func=cmd_context)

    p = sub.add_parser("packet", help="输出 fresh subagent 的阶段启动包")
    p.add_argument("phase", nargs="?", default=None)
    p.set_defaults(func=cmd_packet)

    p = sub.add_parser("prompt", help="渲染本阶段提示词")
    p.add_argument("phase", nargs="?", default=None)
    p.add_argument("--quiet", action="store_true", help="只写文件并打印路径")
    p.set_defaults(func=cmd_prompt)

    p = sub.add_parser("rules", help="列出本阶段应加载的规则")
    p.add_argument("phase", nargs="?", default=None)
    p.set_defaults(func=cmd_rules)

    p = sub.add_parser("set", help="修改状态字段")
    p.add_argument("field")
    p.add_argument("value", nargs="+")
    p.set_defaults(func=cmd_set)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
