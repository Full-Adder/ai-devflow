---
name: devflow
description: 企业级 AI 辅助开发全流程编排：需求收集→PRD 评审→原型→视觉规范→模块→架构→数据库→API→设计评审→排期→开发→联调→测试→验收→上线→复盘，共 16 阶段，带结构/关键字级门禁、人工签核、命令证据、变更控制与审计日志，防止 AI 跳阶段直接写代码。
whenToUse: 用户要启动一个新项目/新模块的完整设计与交付流程，或说「进入需求阶段 / 进入数据库设计阶段 / 开始下一阶段 / 准备上线 / 做复盘」，或要把 AI 开发流程规范化落地到某个仓库。
---

# devflow — AI 辅助开发全流程

把「AI 辅助开发」从一个很长的提示词，变成一套**有阶段、有产出物、有门禁、有签核**的流程。

本技能提供四样东西：

- **脚手架**：一条命令在目标仓库生成 AGENTS.md、docs/rules/*、docs/design/、docs/prd/、docs/ui/、docs/plan/、docs/testing/、docs/delivery/、prototype/、scripts/sql/。
- **提示词**：16 个阶段各一份模板，自动填好项目名、路径、项目约束，并带上游已定稿结论。
- **状态与门禁**：.devflow/state.json 记录当前阶段、签核、变更与过期状态；产出物不达标就不许推进。
- **变更与审计**：需求/设计变更可标记下游过期；gate/approve/enter/change 写入 events.jsonl；本版不兼容旧 state。

## 铁律（任何阶段都成立）

1. **阶段由用户显式声明**，AI 不自行推断或跳转；每次开工先运行 status，并声明「当前阶段: X」。
2. **进入阶段先加载规则**：读 docs/rules/ 下对应文件，并声明「已加载 X 阶段规则」。
3. **不越阶段产出**：设计阶段不写业务代码；开发阶段不改已确认的需求与契约；上线阶段不写新功能。
4. **不确定就问**：逐轮、具体、说明「为什么问」、给候选与倾向；禁止一次抛一堆，禁止「你想要什么」。
5. **完成 = 产出物落盘 + 门禁通过 +（需要时）人工签核**，不是「我说我写完了」。
6. **不伪造门禁**：不删「待确认」、不编指标、不降低阈值、不跳过失败用例来让流程变绿。
7. **变更要留痕**：需求、设计、契约变更必须运行 change，记录原因与影响范围。

## 工作循环

一次只推进一个阶段，在目标仓库根目录执行：

1. python3 <技能目录>/scripts/devflow.py status — 当前阶段、进度、产出物缺口、签核状态。
2. python3 <技能目录>/scripts/devflow.py context <阶段> — 新会话先拿启动简报（上一阶段结论 + 未决问题 + 路径）。
3. python3 <技能目录>/scripts/devflow.py rules <阶段> — 列出本阶段应先加载的规则。
4. 读 docs/rules/<阶段规则>，向用户声明已加载。
5. python3 <技能目录>/scripts/devflow.py prompt <阶段> — 渲染提示词到 .devflow/prompts/<阶段>.md，并带上游结论。
6. 按提示词执行，把产出物写到约定路径。
7. python3 <技能目录>/scripts/devflow.py gate — 校验产出物、质量指标与配置的命令。
8. 需要签核的阶段：python3 <技能目录>/scripts/devflow.py approve --note "签核说明"。
9. python3 <技能目录>/scripts/devflow.py enter <下一阶段> — 上一阶段门禁/签核未过会拒绝。
10. 如果阶段被 change 标为 stale：gate 会拒绝；完成重做后运行 gate --reconfirm，目标阶段用 enter --reconfirm。

**会话建议**：每个阶段尽量开一个新会话；阶段结束时 gate/approve 会提示下一阶段的 context 命令。不要在一个会话里连续跑完 16 阶段。

## 16 阶段与产出

| # | 阶段 | key | 产出物 | 签核 | 命令 |
|---|---|---|---|---|---|
| 1 | 需求收集与立项 | requirements | docs/<项目>-需求文档.md |  |  |
| 2 | PRD 评审 | prd-review | docs/prd/01.PRD评审记录.md | ✓ |  |
| 3 | 交互原型 | prototype | prototype/index.html |  |  |
| 4 | 视觉规范 | ui-spec | docs/ui/01.视觉规范.md |  |  |
| 5 | 功能模块梳理 | modules | docs/design/01.功能模块梳理.md |  |  |
| 6 | 技术选型与整体架构 | architecture | docs/design/02.整体架构设计.md |  |  |
| 7 | 数据库设计 | database | docs/design/03.数据库设计.md + scripts/sql/schema.sql |  |  |
| 8 | API 接口设计 | api | docs/design/04.API接口设计.md |  |  |
| 9 | 设计评审与定稿 | review | docs/design/05.设计方案评审结果.md | ✓ |  |
| 10 | 排期与任务拆解 | plan | docs/plan/01.排期与任务拆解.md |  |  |
| 11 | 开发实现 | development | docs/delivery/00.开发完成说明.md + 代码/测试 |  | ✓ |
| 12 | 联调 | integration | docs/delivery/01.联调记录.md |  | ✓ |
| 13 | 测试与准出 | testing | docs/testing/01.测试用例与步骤.md + docs/delivery/02.测试报告.md + docs/delivery/recordings/ | ✓ | ✓ |
| 14 | 验收（UAT） | acceptance | docs/delivery/03.验收记录.md | ✓ |  |
| 15 | 上线部署 | release | docs/delivery/04.上线方案与回滚.md + 05.上线检查单.md | ✓ | ✓ |
| 16 | 监控与复盘 | operations | docs/delivery/06.复盘报告.md | ✓ |  |

说明：

- **签核**：机器检查通过后仍需用户运行 approve；签核会记录签核人、时间、说明与协作方。
- **命令**：state.json 的 commands 中配置的命令会在 gate/approve 时实际执行；非零退出或超时即门禁失败；--no-run 可临时跳过。
- **ui-spec**：纯后端项目在 init 时加 --no-ui，该阶段自动标记 skipped，gate 直接通过，status 显示「已跳过」。
- **结论**：prd-review、review、integration、testing、acceptance 的结论只接受「通过」；「打回 / 不通过 / 有条件通过 / 驳回」都会被门禁拒绝。
- **指标**：testing 的质量指标表必须是「指标 | 实际 | 目标 | 结论」；覆盖率/通过率必须带 %，P95 只接受 ms（例如 210ms，不接受 0.5s 或无单位数字）；默认阈值覆盖率 ≥80%、关键路径 100%、执行率 100%、通过率 ≥98%、P0/P1=0、P95<300ms，可在 state.json 的 thresholds 覆盖。
- **测试用例先行**：先写 docs/testing/01.测试用例与步骤.md（ID、模块、步骤、预期、是否录制），确认后再执行；有 UI 优先用 Playwright（微软）/ browser-skill 做真实点击。
- **录制点击测试**：有 UI 的项目必须实际点击/输入/提交并录制或保存截图序列，产物放 docs/delivery/recordings/；签核前由人查看录制，AI 不得自行 approve。纯后端项目写「不适用（原因）」。
- **检查单**：release 的 05.上线检查单.md 使用 Markdown 复选框，至少 7 项且不能有未勾选项。

## 首次使用

~~~bash
python3 <技能目录>/scripts/devflow.py init \
  --name "云枢智学" \
  --brief "面向学员的在线学习、刷题与 AI 面试系统" \
  --constraints "禁止创建物理外键；金额统一用 DECIMAL"
~~~

init 会创建目录、写入 AGENTS.md（含项目名与约束）、复制 docs/rules/*、初始化 .devflow/state.json。
若仓库里已有 AGENTS.md，用 --no-agents 跳过，避免覆盖。

## 作为 Agent 执行时

- 用户没给阶段 → 先 status，把当前阶段和缺口告诉用户，**不要自己选**。
- 一个阶段内不要一次性生成全部文档；先按提示词问清关键决策，再落盘。
- gate 报 [FAIL] 时，补齐产出物而不是放宽门禁；报 [WARN] 时可继续但要向用户说明。
- 阶段结束时输出四件事：结论摘要 / 产出物路径 / 待确认问题 / 下一步建议。
- gate 通过时可用 --confirmed / --open 记录交接摘要，下一阶段 prompt 会自动带出。
- 需要对接业务、运维、DBA、安全时，在汇报里显式提醒；不要因为自己是单人开发就省略协作确认。
- 阶段结束用 --confirmed / --open 收口；建议开新会话，用 context 简报接续，而不是把上一阶段长对话带进下一阶段。
- 如果宿主支持子 agent：每阶段用 packet <阶段> 生成启动包，交给 fresh subagent；不要让子 agent approve；主 agent 负责 gate/approve/enter。不要用 subagent_fork（它会继承完整对话）。

## 子 agent 模式（可选）

如果宿主支持子 agent，推荐把每一阶段交给一个**全新上下文的子 agent**，主 agent 只做编排和签核：

1. 主 agent 先 `enter <阶段>`，确保 state 指向当前阶段。
2. 运行 `python3 <技能目录>/scripts/devflow.py packet <阶段>`，把输出原样交给子 agent。
3. 子 agent 只做本阶段，不 approve；完成后返回 confirmed / open / artifacts / gate / blockers。
4. 主 agent 运行 gate --confirmed ... --open ...，把待确认问题交给用户。
5. 用户审核产出物（testing 还必须看录制）后，主 agent 运行 approve / enter。

注意：

- 用 fresh subagent，不要用 subagent_fork；fork 会把完整对话带进去，失去上下文隔离。
- 子 agent 与主 agent 不要并行写同一个 state.json；阶段必须串行。
- 子 agent 没有用户决策权；需要拍板的问题必须返回主 agent 询问用户。

## 变更与已知限制

- 变更：python3 <技能目录>/scripts/devflow.py change --phase <阶段> --reason "原因" [--affects a,b]。当前阶段一定会被标为 stale，默认把之后阶段也标为 stale，并清除完成与签核。
- 重做：完成重做后运行 gate --reconfirm；目标阶段用 enter --reconfirm。stale 阶段 gate 和 enter 都会失败，不能用 --force 静默绕过。
- 紧急通道：enter --force 必须同时提供 --reason；原因写入 .devflow/events.jsonl。
- 旧版兼容：本版 schemaVersion=3，不兼容旧 state；旧项目需备份 .devflow 后重新 init，旧阶段与签核不会迁移。
- 审计：gate/approve/enter/change/command 写入 .devflow/events.jsonl；命令完整输出写入 .devflow/evidence/。
- 已知限制：本版不做产出物 hash 漂移检测，签核后文件被修改不会被自动发现；重要变更必须手动 change。
- 状态事实来源：schemaVersion、phase、approvals、handoff、changes、stale、skipped、completed、thresholds；不要手工改 phase。

## 参考文件（按需加载）

| 需要什么 | 读哪个 |
|---|---|
| 每个阶段的目的、动作、门禁细节、常见失败 | references/phases.md |
| 评审阶段的四向一致性检查清单 | references/review.md |
| 16 阶段与企业 12 阶段交付标准的对照、环境/分支/提测/准出/上线清单、踩坑 | references/lifecycle.md |
| 规则层怎么改、怎么和团队约定对齐 | references/rules.md |
| 完整说明、安装与定制 | README.md |
