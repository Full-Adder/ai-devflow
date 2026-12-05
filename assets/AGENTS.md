# 全局开发规则（Global Development Rules）

> 项目：{{PROJECT}}
> 本文件是项目 AI 开发行为的**常驻入口层**，所有阶段均适用。
> 详细规则位于 docs/rules/，**仅在进入对应阶段或涉及对应领域时加载**，不得在未触发时主动读取全文。

---

## 0. 元规则：阶段、状态机与规则加载契约

0.1 项目采用 16 阶段状态机，阶段顺序固定：

requirements（需求收集与立项）→ prd-review（PRD 评审）→ prototype（交互原型）→ ui-spec（视觉规范）→ modules（功能模块梳理）→ architecture（技术选型与整体架构）→ database（数据库设计）→ api（API 接口设计）→ review（设计评审与定稿）→ plan（排期与任务拆解）→ development（开发实现）→ integration（联调）→ testing（测试与准出）→ acceptance（验收 UAT）→ release（上线部署）→ operations（监控与复盘）。

0.2 当前阶段由用户显式声明，AI 不得自行推断阶段跳转。阶段以 .devflow/state.json 为准；开工前先运行 devflow.py status，不要凭记忆判断。

0.3 进入新阶段时，**首先读取该阶段对应的规则文件**，并声明「已加载 XX 阶段规则」，再开始该阶段工作。对应关系：

- requirements → docs/rules/phase-requirements.md
- prd-review → docs/rules/phase-prd-review.md、phase-requirements.md
- prototype → docs/rules/phase-design.md
- ui-spec → docs/rules/phase-ui.md、phase-design.md
- modules → docs/rules/phase-design.md
- architecture → docs/rules/phase-design.md
- database → docs/rules/phase-design.md、database-rules.md
- api → docs/rules/phase-design.md、api-rules.md
- review → docs/rules/phase-review.md、phase-design.md、database-rules.md、api-rules.md
- plan → docs/rules/phase-plan.md、phase-design.md
- development → docs/rules/phase-development.md、phase-testing.md
- integration → docs/rules/phase-integration.md、phase-testing.md、api-rules.md、database-rules.md
- testing → docs/rules/phase-testing.md、phase-fix.md
- acceptance → docs/rules/phase-acceptance.md、phase-testing.md、phase-fix.md
- release → docs/rules/phase-release.md、database-rules.md、api-rules.md
- operations → docs/rules/phase-operations.md

0.4 同一会话内阶段切换时，必须重新确认阶段并重新加载对应规则，不得沿用上一阶段的未确认假设。

0.5 如果用户未声明阶段，默认只执行**只读分析**和**提问确认**，不写文件、不改代码、不执行破坏性命令。

0.6 任何「不确定」的决策，优先提问；提问遵循**逐轮、具体、说明影响**，不得批量抛出。

0.7 阶段推进必须通过门禁：

- 产出物写入约定路径 → 运行 devflow.py gate；
- 需要签核的阶段（prd-review、review、testing、acceptance、release、operations）必须运行 devflow.py approve；
- 上一阶段门禁与签核通过后，才能运行 devflow.py enter 进入下一阶段；
- stale 阶段不能 gate 通过，也不能 enter；完成重做后运行 gate --reconfirm，目标阶段用 enter --reconfirm；
- --force 仅用于紧急情况，必须同时提供 --reason，原因会写入 .devflow/events.jsonl；
- 不得绕过 gate 直接宣称完成。

0.8 需求、设计、契约发生变更时，运行 devflow.py change 记录原因与影响范围，不要把变更藏在代码里。

---

## 1. 按需领域规则（不常驻，涉及即读）

| 触发条件 | 必须读取的文件 |
|---|---|
| 涉及数据库设计或修改 | docs/rules/database-rules.md |
| 涉及 API 接口设计或修改 | docs/rules/api-rules.md |
| 涉及前端组件 / 页面开发 | docs/rules/phase-development.md 第 2 节（Vue3 规范） |
| 涉及 Java 后端开发 | docs/rules/phase-development.md 第 1 节（Java 规范） |
| 缺陷修复 | docs/rules/phase-fix.md |

读取后声明「已加载 XX 领域规则」，再执行相关修改。

---

## 2. 全局红线（任何阶段均禁止）

- 禁止在未加载对应阶段规则的情况下进行该阶段的写操作。
- 禁止将未经确认的推断当作既定事实写入代码或文档。
- 禁止一次性抛出所有问题；禁止「你想要什么」这类空泛提问。
- 禁止无测试宣称完成；禁止跳过测试或降低质量门禁。
- 禁止向前端或日志输出 SQL 详情、堆栈、内部路径、密钥。
- 禁止在循环中执行无必要的大批量单条查询（N+1）。
- 禁止擅自增加需求文档中未定义的业务功能。
- 禁止在评审结论未通过、测试未准出、验收未通过时进入上线阶段。
- 禁止在没有回滚方案的情况下执行不可逆的数据库变更或上线操作。

---

## 3. 阶段交接与上下文

3.1 每个阶段结束时输出四件事：结论摘要、产出物路径、待确认问题、下一步建议。

3.2 gate 通过时，用 --confirmed 记录本阶段已定稿的结论，用 --open 记录仍需确认的问题；这些摘要会出现在下一阶段提示词里。

3.3 下一阶段开始时先读上游产出物；交接摘要只是索引，不能替代原文。

3.4 不要为了让门禁通过而删除「待确认」章节或编造指标。门禁只能检查文件结构、关键字、结论词和指标格式，不能证明内容真实；通过门禁不等于事实正确。

3.5 当前版本不记录产出物 hash，签核后文件被修改不会被自动发现。重要变更必须运行 change；不要依赖门禁替你发现上游漂移。

3.6 每阶段完成/签核后建议开新会话继续：先运行 context <阶段> 获取启动简报，再 rules/prompt。不要在一个会话里连续跑完 16 个阶段；阶段收口靠 handoff、产出物和 state.json，不靠聊天历史。

3.7 如果使用子 agent：每阶段用 packet <阶段> 生成启动包，交给 fresh subagent；子 agent 只做本阶段且不得 approve。主 agent 负责 gate、请求用户审核、approve 和 enter。不要用会继承完整对话的 fork 子 agent，也不要让多个子 agent 并行写同一个 state.json。

---

## 4. 项目特有约束

{{CONSTRAINTS}}
