# 规则层：怎么改、怎么对齐

规则分两层，作用不同，别混在一起改。

## 常驻层：AGENTS.md

- 位置：项目根目录。
- 作用：告诉 AI「16 个阶段是什么、什么阶段该读什么规则、什么绝对不能做、怎么过门禁」。每次会话都会加载。
- 原则：**只放进场券和红线**，不写具体规范。写长了会挤占上下文，也会让 AI 忽略真正重要的约束。
- 生成：devflow.py init 写入，项目名与项目约束（第 4 节）自动填好。

## 按需层：docs/rules/*.md

| 文件 | 何时加载 |
|---|---|
| phase-requirements.md | 需求收集与 PRD 评审 |
| phase-prd-review.md | PRD 评审 |
| phase-design.md | 设计链（原型/模块/架构/库/接口/评审/排期） |
| phase-ui.md | 视觉规范 |
| phase-plan.md | 排期与任务拆解 |
| phase-review.md | 设计评审与定稿 |
| phase-development.md | 开发实现（Java + Vue3 + 通用规范） |
| phase-testing.md | 测试与准出；development 也会提前加载 |
| phase-fix.md | testing / acceptance 中的缺陷修复循环 |
| phase-integration.md | 联调 |
| phase-acceptance.md | 验收 UAT |
| phase-release.md | 上线部署 |
| phase-operations.md | 监控与复盘 |
| database-rules.md | 涉及库设计或改表 |
| api-rules.md | 涉及接口设计或改接口 |

设计意图：**小而多**，一次只读相关的那份，避免把 500 行规范塞进每次对话。

## 阶段 → 规则映射（以状态机为准）

| 阶段 | 规则 |
|---|---|
| requirements | phase-requirements |
| prd-review | phase-prd-review、phase-requirements |
| prototype | phase-design |
| ui-spec | phase-ui、phase-design |
| modules | phase-design |
| architecture | phase-design |
| database | phase-design、database-rules |
| api | phase-design、api-rules |
| review | phase-review、phase-design、database-rules、api-rules |
| plan | phase-plan、phase-design |
| development | phase-development、phase-testing |
| integration | phase-integration、phase-testing、api-rules、database-rules |
| testing | phase-testing、phase-fix |
| acceptance | phase-acceptance、phase-testing、phase-fix |
| release | phase-release、database-rules、api-rules |
| operations | phase-operations |

用 devflow.py rules <阶段> 可以列出当前阶段应加载的文件；文件缺失时命令会标出。

## 改规则的正确姿势

1. **先改项目，再改规则**：项目里真实踩过的坑才值得写进规则，不要从别处抄一堆没用的条款。
2. **一条规则一个可验收动作**：「金额用 DECIMAL」可验收；「代码要优雅」不可验收。
3. **技术栈相关的内容集中在一处**：换框架时只改 phase-development.md，不要散落在各个文件。
4. **团队约定放 AGENTS.md 第 4 节**：物理外键、日志格式、目录命名这类项目特有约束，用 devflow.py set constraints "..." 维护，会进入后续渲染的提示词；AGENTS.md 是 init 时生成的静态副本，改了约束后需手工同步第 4 节，或重新 init --force（会覆盖项目对 AGENTS.md 的定制，慎用）。
5. **规则与提示词冲突时，以规则为准**：提示词是任务，规则是底线。
6. **门禁相关文案不要随便改**：阶段提示词会要求产出物包含特定章节（如「评审结论」「待确认」），改了提示词要同步检查 scripts/devflow.py 的 required/conclusion/checklist/metrics。

## 常见问题

- **规则没生效**：AI 没读。在 AGENTS.md 里已有「进入阶段先读规则并声明」，但模型仍可能跳过；用 devflow.py rules <阶段> 显式列出来，比让它自己找可靠。
- **规则太长**：拆成领域文件，或删掉无法验收的条目。
- **多项目复用**：把 docs/rules/ 当成项目资产纳进版本库，团队共用；AGENTS.md 里只留本项目差异。
- **升级技能后规则没更新**：init 默认不覆盖已存在的 docs/rules；需要合并时对比 assets/rules 与项目副本，或加 --force 重建（会覆盖项目定制，慎用）。
