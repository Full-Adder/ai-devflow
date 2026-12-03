#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""devflow — AI 辅助开发全流程的状态机、提示词渲染与门禁校验。

在目标项目根目录执行。只依赖 Python 3 标准库。

常用命令：
  init    生成 AGENTS.md / docs/rules / 目录结构 / 状态文件
  status  当前阶段与产出物清单
  enter   切换阶段（上一阶段门禁未过会拒绝）
  prompt  渲染并输出本阶段提示词
  gate    校验本阶段产出物
  rules   列出本阶段应先加载的规则文件
  set     修改 state.json 中的字段（brief / features / constraints / project）
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS = SKILL_DIR / "assets"
STATE_REL = Path(".devflow") / "state.json"

MARKERS_BLOCK = ("TODO", "待补充", "（待填）", "(待填)", "未填写", "TBD")
MARKERS_WARN = ("XXX", "xxxx")

PHASES = [
    {
        "key": "requirements",
        "title": "需求分析",
        "rules": ["phase-requirements.md"],
        "artifacts": ["docs/{project}-需求文档.md"],
        "min_bytes": 600,
    },
    {
        "key": "prototype",
        "title": "产品原型",
        "rules": ["phase-design.md"],
        "artifacts": ["prototype/index.html"],
        "min_bytes": 800,
    },
    {
        "key": "modules",
        "title": "功能模块梳理",
        "rules": ["phase-design.md"],
        "artifacts": ["docs/design/01.功能模块梳理.md"],
        "min_bytes": 600,
    },
    {
        "key": "architecture",
        "title": "技术选型与整体架构",
        "rules": ["phase-design.md"],
        "artifacts": ["docs/design/02.整体架构设计.md"],
        "min_bytes": 600,
    },
    {
        "key": "database",
        "title": "数据库设计",
        "rules": ["phase-design.md", "database-rules.md"],
        "artifacts": ["docs/design/03.数据库设计.md", "scripts/sql/schema.sql"],
        "min_bytes": 600,
    },
    {
        "key": "api",
        "title": "API 接口设计",
        "rules": ["phase-design.md", "api-rules.md"],
        "artifacts": ["docs/design/04.API接口设计.md"],
        "min_bytes": 600,
    },
    {
        "key": "review",
        "title": "整体评审与定稿",
        "rules": ["phase-design.md", "database-rules.md", "api-rules.md"],
        "artifacts": ["docs/design/05.设计方案评审结果.md"],
        "min_bytes": 600,
    },
    {
        "key": "development",
        "title": "开发实现",
        "rules": ["phase-development.md", "phase-testing.md"],
        "artifacts": ["docs/design/05.设计方案评审结果.md"],
        "min_bytes": 600,
        "rule_gate": "review",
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


def load_state() -> dict:
    path = root() / STATE_REL
    if not path.exists():
        die("未找到 .devflow/state.json，请先在项目根目录运行：devflow.py init --name \"项目名\"")
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(state: dict) -> None:
    path = root() / STATE_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def die(msg: str, code: int = 1) -> "None":
    print(f"错误：{msg}", file=sys.stderr)
    raise SystemExit(code)


def resolve(path_tpl: str, state: dict) -> Path:
    return root() / path_tpl.format(project=safe_name(state.get("project", "project")))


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
        "PROTOTYPE_DIR": "prototype",
        "SQL_PATH": "scripts/sql/schema.sql",
        "RULES_DIR": "docs/rules",
    }


def render(text: str, state: dict) -> str:
    values = placeholders(state)
    for key, value in values.items():
        text = text.replace("{{%s}}" % key, value)
    return text


# ---------------------------------------------------------------- checks


def check_artifact(path: Path, min_bytes: int) -> tuple[str, str]:
    """返回 (级别, 说明)。级别：ok / fail / warn。"""
    if not path.exists():
        return "fail", "文件不存在"
    try:
        raw = path.read_bytes()
    except OSError as exc:  # pragma: no cover - 权限等少见情况
        return "fail", f"读取失败：{exc}"
    size = len(raw)
    if size < min_bytes:
        return "fail", f"内容过少（{size} 字节，至少 {min_bytes}），可能只是空壳"
    text = raw.decode("utf-8", errors="ignore")
    for marker in MARKERS_BLOCK:
        if marker in text:
            return "fail", f"含未完成标记「{marker}」"
    for marker in MARKERS_WARN:
        if marker in text:
            return "warn", f"含占位符「{marker}」，确认是否已替换为真实内容"
    if path.suffix == ".md" and "待确认" not in text:
        return "warn", "未见「待确认」小节，确认是否遗漏未决问题"
    return "ok", f"{size} 字节"


def run_gate(phase: dict, state: dict) -> tuple[bool, list[tuple[str, str, str]]]:
    results = []
    ok = True
    for tpl in phase["artifacts"]:
        path = resolve(tpl, state)
        level, msg = check_artifact(path, phase.get("min_bytes", 1))
        ok = ok and level != "fail"
        rel = path.relative_to(root())
        results.append((level, str(rel), msg))
    return ok, results


def print_results(title: str, results) -> None:
    print(title)
    width = max(len(r[1]) for r in results)
    for level, rel, msg in results:
        tag = {"ok": "[OK]  ", "fail": "[FAIL]", "warn": "[WARN]"}[level]
        print(f"  {tag} {rel.ljust(width)}  {msg}")


# ---------------------------------------------------------------- commands


def cmd_init(args) -> None:
    if (root() / STATE_REL).exists() and not args.force:
        die("该项目已初始化（.devflow/state.json 已存在）；如需重建请加 --force")

    project = args.name.strip()
    if not project:
        die("--name 不能为空")

    state = {
        "project": project,
        "brief": args.brief or "",
        "features": args.features or "",
        "constraints": [c.strip() for c in (args.constraints or []) if c.strip()],
        "phase": "requirements",
        "createdAt": now(),
        "history": [{"phase": "requirements", "at": now()}],
    }

    created = []
    for rel in ("docs/rules", "docs/design", "prototype", "scripts/sql", ".devflow/prompts"):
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

    print(f"已初始化项目「{project}」，当前阶段：requirements（需求分析）")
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
    ok, results = run_gate(phase, state)
    print_results("本阶段产出物：", results)
    print()
    print("规则文件：" + "、".join(f"docs/rules/{r}" for r in phase["rules"]))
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

    if idx > 0 and not args.force:
        prev = PHASES[idx - 1]
        ok, results = run_gate(prev, state)
        if not ok:
            print_results(f"上一阶段 {prev['key']}（{prev['title']}）门禁未通过：", results)
            die(f"先补齐上面的产出物，或使用 --force 强行进入 {key}")

    state["phase"] = key
    state.setdefault("history", []).append({"phase": key, "at": now()})
    save_state(state)
    print(f"已进入阶段：{key}（{phase['title']}）" + ("" if key == cur else f"，来自 {cur}"))
    print("先加载规则：" + "、".join(f"docs/rules/{r}" for r in phase["rules"]))
    print(f"再取提示词：python3 <技能目录>/scripts/devflow.py prompt {key}")


def cmd_gate(args) -> None:
    state = load_state()
    key = args.phase or state.get("phase", "requirements")
    phase = PHASE_BY_KEY.get(key)
    if phase is None:
        die(f"未知阶段「{key}」")
    ok, results = run_gate(phase, state)
    print_results(f"阶段 {key}（{phase['title']}）门禁检查：", results)
    print()
    if ok:
        print("结论：通过。可以向用户汇报并请求审核。")
    else:
        print("结论：未通过。补齐 [FAIL] 项后再汇报，不要放宽门禁。")
        raise SystemExit(1)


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
    else:
        die("可设置字段：project / brief / features / constraints")
    save_state(state)
    print(f"已更新 {field}：{value or '（空）'}")


# ---------------------------------------------------------------- entry


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="devflow",
        description="AI 辅助开发全流程：阶段切换、提示词渲染与产出物门禁",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="初始化项目脚手架与状态文件")
    p.add_argument("--name", required=True, help="项目名，如「云枢智学」")
    p.add_argument("--brief", default="", help="一句话业务背景")
    p.add_argument("--features", default="", help="初步功能清单（可后补）")
    p.add_argument("--constraints", action="append", default=[], help="项目特有约束，可重复")
    p.add_argument("--no-agents", action="store_true", help="不生成 AGENTS.md")
    p.add_argument("--force", action="store_true", help="覆盖已存在的文件与状态")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("status", help="查看当前阶段与产出物")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("enter", help="切换阶段")
    p.add_argument("phase")
    p.add_argument("--force", action="store_true", help="跳过上一阶段门禁")
    p.set_defaults(func=cmd_enter)

    p = sub.add_parser("gate", help="校验产出物")
    p.add_argument("--phase", default=None)
    p.set_defaults(func=cmd_gate)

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
