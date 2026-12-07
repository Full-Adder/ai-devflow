# devflow

把「AI 辅助开发全流程」从一篇文档，变成一套**能跑**的东西：脚手架 + 16 阶段提示词 + 状态机 + 门禁 + 签核 + 变更控制。

## 为什么不是「一个超长提示词」

原流程本身是对的，但直接当提示词用有四个问题：

1. **AI 会跳阶段**。你让它「设计数据库」，它顺手把接口和代码也写了；或者反过来，需求还没定就开始选型。
2. **规则会被忽略**。8000 字的 AGENTS.md 塞给模型，真正重要的那 6 条红线反而被稀释。
3. **交付链断裂**。很多技能只规划到「开发实现」，联调、测试、验收、上线、复盘全靠人脑记。
4. **每开一个新项目就要重抄一遍**。目录、规则文件、提示词占位符，全靠手工。

devflow 的解法：**规则分两层按需加载，阶段写进状态文件，产出物写进固定路径，推进前跑门禁，关键节点要签核。**

## 安装

仓库名是 ai-devflow，技能标识是 devflow（由 SKILL.md 的 frontmatter 决定，跟目录名无关）。
直接克隆到 DSH 的用户技能目录，装完即全局可用：

~~~bash
git clone https://github.com/Full-Adder/ai-devflow.git ~/.dsh/skills/devflow
~~~

已有安装想更新：

~~~bash
git -C ~/.dsh/skills/devflow pull
~~~

然后在对话里说「用 devflow 开一个新项目」或「进入数据库设计阶段」就会触发。
技能目录带 watcher，改完不需要重启；若当前会话没识别到，新开一个会话。

技能目录位置也可换成 ~/.agents/skills/ 或项目内的 .dsh/skills/。

不想用 git 的话，下载 zip 解压到同名目录即可。

## 5 分钟上手

在**你的项目根目录**执行：

~~~bash
# 1. 初始化：生成 AGENTS.md、docs/rules/*、目录、状态文件
python3 ~/.dsh/skills/devflow/scripts/devflow.py init \
  --name "云枢智学" \
  --brief "面向学员的在线学习、刷题与 AI 面试系统" \
  --constraints "禁止创建物理外键"

# 2. 看现在在哪
python3 ~/.dsh/skills/devflow/scripts/devflow.py status

# 3. 取本阶段提示词（已填好项目名与路径）
python3 ~/.dsh/skills/devflow/scripts/devflow.py prompt requirements

# 4. 产出物写好后校验
python3 ~/.dsh/skills/devflow/scripts/devflow.py gate

# 5. 需要签核的阶段签字（PRD 评审/设计评审/测试/验收/上线/复盘）
python3 ~/.dsh/skills/devflow/scripts/devflow.py approve --note "确认通过"

# 6. 通过后进入下一阶段
python3 ~/.dsh/skills/devflow/scripts/devflow.py enter prd-review
~~~

## 上下文与多会话

推荐**每个阶段一个会话**，不要让 16 个阶段的历史堆在一个窗口里：

1. 阶段结束时用 gate --confirmed / --open 收口，再 approve。
2. 开新会话，先运行 devflow.py context <阶段>，只带启动简报。
3. 再 rules / prompt，按当前阶段工作。

context 只保留上一阶段的已定稿结论，以及更早阶段仍未关闭的问题；更早阶段的结论不再重复注入，需要时按文件路径读取。gate/approve 通过后会提示下一阶段的 context 命令。

### 子 agent 模式

如果宿主支持子 agent，可以让主 agent 只做编排，每阶段交给 fresh subagent：

1. 主 agent 先进入本阶段，运行 `devflow.py packet <阶段>`。
2. 把 packet 输出原样交给新子 agent；子 agent 只做本阶段，不 approve。
3. 子 agent 返回 confirmed / open / artifacts / gate / blockers。
4. 主 agent 运行 gate --confirmed ... --open ...，用户审核（testing 还要看录制）。
5. 主 agent 运行 approve / enter。

要点：

- 用 fresh `subagent`，不要用 `subagent_fork`；fork 会继承完整对话。
- 子 agent 和主 agent 不要并行写同一个 state.json，阶段必须串行。
- 子 agent 没有用户决策权，需要拍板的问题必须回到主 agent。

## 命令

| 命令 | 作用 |
|---|---|
| init --name ... [--brief] [--features] [--constraints] [--no-agents] [--no-ui] [--force] | 生成脚手架与状态 |
| status | 当前阶段、16 阶段进度、产出物、签核、过期与跳过状态 |
| enter <阶段> [--force --reason] [--reconfirm] [--no-run] | 切换阶段，上一阶段门禁/签核未过会拒绝 |
| context [阶段] | 输出阶段启动简报：项目、约束、上一阶段结论、未决问题、规则与产出物路径 |
| packet [阶段] | 输出 fresh subagent 的启动包：边界、执行命令、返回格式 |
| prompt [阶段] [--quiet] | 渲染提示词到 .devflow/prompts/<阶段>.md 并打印，自动带上游结论 |
| gate [--phase] [--reconfirm] [--no-run] [--confirmed ...] [--open ...] | 校验产出物、指标、命令；stale 阶段失败，重做后用 --reconfirm |
| approve [--phase] [--by] [--note] [--partner ...] [--no-run] | 对需要人工签核的阶段签字，签核前会再跑机器检查 |
| change --phase <阶段> --reason <原因> [--affects a,b] | 记录变更，当前阶段及之后标 stale |
| migrate | 检查 state 版本；本版不兼容旧 state |
| rules [阶段] | 列出该阶段应先加载的规则文件 |
| set <brief/features/constraints/project/ui> <值> | 更新状态，constraints 用「；」分隔 |

阶段 key 顺序：

~~~text
requirements → prd-review → prototype → ui-spec → modules → architecture → database → api
→ review → plan → development → integration → testing → acceptance → release → operations
~~~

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

## 生成的项目结构

~~~text
你的项目/
├── AGENTS.md                    # 常驻：16 阶段契约 + 红线 + 项目约束
├── docs/
│   ├── rules/                   # 按需加载的规范（15 份）
│   │   ├── phase-requirements.md
│   │   ├── phase-prd-review.md
│   │   ├── phase-design.md
│   │   ├── phase-ui.md
│   │   ├── phase-plan.md
│   │   ├── phase-review.md
│   │   ├── phase-development.md
│   │   ├── phase-testing.md
│   │   ├── phase-fix.md
│   │   ├── phase-integration.md
│   │   ├── phase-acceptance.md
│   │   ├── phase-release.md
│   │   ├── phase-operations.md
│   │   ├── database-rules.md
│   │   └── api-rules.md
│   ├── <项目>-需求文档.md
│   ├── prd/
│   │   └── 01.PRD评审记录.md
│   ├── ui/
│   │   └── 01.视觉规范.md
│   ├── plan/
│   │   └── 01.排期与任务拆解.md
│   ├── testing/
│   │   └── 01.测试用例与步骤.md
│   ├── design/
│   │   ├── 01.功能模块梳理.md
│   │   ├── 02.整体架构设计.md
│   │   ├── 03.数据库设计.md
│   │   ├── 04.API接口设计.md
│   │   └── 05.设计方案评审结果.md
│   └── delivery/
│       ├── 00.开发完成说明.md
│       ├── 01.联调记录.md
│       ├── 02.测试报告.md
│       ├── 03.验收记录.md
│       ├── 04.上线方案与回滚.md
│       ├── 05.上线检查单.md
│       ├── 06.复盘报告.md
│       └── recordings/          # 录制点击测试：视频/截图序列 + 操作日志
├── prototype/                   # 可点击原型
├── scripts/sql/schema.sql       # 建表脚本
└── .devflow/
    ├── state.json               # 阶段、签核、变更、阈值（schemaVersion=3）
    ├── events.jsonl             # gate/approve/enter/change/command 审计事件
    ├── evidence/<命令>.log      # 命令完整输出、退出码、耗时
    └── prompts/<阶段>.md        # 渲染后的提示词
~~~

## 门禁规则

- **结构/关键字级**：文件存在、最小字节、无 TODO/待补充/TBD、必须包含关键章节。它不是语义审查，不能证明内容真实。
- **结论**：评审/联调/测试/验收结论只接受精确值「通过」或「不通过」；「通过（附条件）」「有条件通过」「打回」都会失败；行内和表格两种写法都支持。
- **指标**：testing 读取 Markdown 表格「指标 | 实际 | 目标 | 结论」的第二列；覆盖率/通过率必须带 %，P95 只接受 ms（不接受 0.5s 或无单位数字）。
- **测试用例先行**：testing 必须先写 docs/testing/01.测试用例与步骤.md（用例ID、模块、步骤、预期、是否录制），确认后再执行；有 UI 优先用 Playwright（微软）/ browser-skill 做真实点击。
- **录制点击测试**：有 UI 的项目在 testing 阶段必须实际点击/输入/提交，并把录制或截图序列 + 操作日志放到 docs/delivery/recordings/；签核前由人查看录制，AI 不得自行 approve。纯后端项目写「不适用（原因）」。
- **检查单**：release 的上线检查单不能有未勾选项，且至少勾选 7 项。
- **命令**：state.json 的 commands 中配置的命令会实际执行；非零退出或超时即失败；默认超时 300 秒；完整输出写入 .devflow/evidence/。
- **签核**：6 个签核阶段必须 approve；gate 通过只代表机器检查通过。
- **stale**：被 change 标记的阶段不能 gate 通过、不能 enter；重做后 gate --reconfirm，目标阶段 enter --reconfirm。
- **跳过**：init --no-ui 会把 ui-spec 标 skipped；status 显示跳过原因。

## 已知限制

- 门禁是结构/关键字级，不是语义审查；「通过」不等于事实正确。
- 不做产出物 hash 漂移检测：签核后文件被修改不会自动发现，重要变更必须手动 change。
- state.json 中的命令会自动执行，且命令来自仓库内容；只应在可信仓库中使用，或把命令校验放到外部 CI。
- 单仓库单工作流：一个 state.json 只表达一条主线，不支持多团队并行阶段；子 agent 也必须串行推进。
- schemaVersion=3 不兼容旧 state；旧项目需备份后重新 init。

配置命令示例（写入 .devflow/state.json 的 commands）：

~~~json
{
  "commands": {
    "development": [
      {"name": "unit-test", "run": "mvn -q test", "timeout": 300}
    ],
    "testing": [
      {"name": "coverage", "run": "mvn -q verify"}
    ],
    "release": [
      {"name": "smoke", "run": "bash scripts/smoke.sh"}
    ]
  }
}
~~~

## 变更与兼容

### 变更

~~~bash
python3 devflow.py change --phase api --reason "新增导出接口" --affects api,review,development
~~~

默认把当前阶段及之后标 stale，并清除 completed/approvals。stale 阶段不能 gate 通过、不能 enter；完成重做后运行 gate --reconfirm，目标阶段用 enter --reconfirm。

### 旧项目兼容

本版 schemaVersion=3，**不兼容旧 state**。旧项目请先备份 .devflow，再删除 .devflow/state.json 并重新 init；旧阶段与签核不会迁移。

~~~bash
python3 devflow.py migrate
~~~

migrate 只检查版本并给出重 init 提示，不会伪造迁移记录。

## 技能内部结构

| 文件 | 用途 |
|---|---|
| SKILL.md | 触发入口：铁律、工作循环、16 阶段表 |
| references/phases.md | 每阶段的目的/输入/动作/产出/门禁/常见失败 |
| references/review.md | 评审四向矩阵与输出要求 |
| references/lifecycle.md | 16 阶段与企业 12 阶段对照、环境/分支/提测/准出/上线清单、踩坑 |
| references/rules.md | 规则层怎么改 |
| assets/AGENTS.md | 常驻规则模板（含 {{PROJECT}}、{{CONSTRAINTS}}） |
| assets/rules/*.md | 15 份按需规则 |
| assets/prompts/*.md | 16 份阶段提示词 |
| scripts/devflow.py | 状态机与门禁（仅标准库） |
| tests/test_devflow.py | 结论、指标、stale/force、命令证据、schema 回归测试 |

## 自检

~~~bash
python3 -m py_compile scripts/devflow.py
python3 -m unittest discover -s tests -v
~~~

测试覆盖结论解析、指标单位、stale/force、命令证据和 schema 版本。建议再在临时目录跑一遍 init → 写入产出物 → gate → approve → enter → change。

## 定制

- **换技术栈**：改 assets/rules/phase-development.md。
- **加阶段**：在 scripts/devflow.py 的 PHASES 里加一项，并在 assets/prompts/ 加同名 .md、assets/rules/ 加对应规则。
- **调门禁**：改 PHASES[*].artifacts 的 min_bytes/required/conclusion/checklist/metrics。
- **调质量阈值**：直接改 state.json 的 thresholds（set 命令暂不管理阈值）。
- **改规则**：直接改 docs/rules/ 下的项目副本；升级技能时注意合并。

## 相对原文的修正

- 原文 AGENTS.md 里夹了导出残留的 **（如 ****   - 设计阶段 →、**# 全局开发规则），已清理。
- 原文 API 阶段要求「必须遵循 CLAUDE.md 中的规范」，但其余部分指向 docs/rules/api-rules.md；统一为后者，避免两个事实来源。
- 原文目录树列了 frontend-rules.md 却又说 Vue3 规范在 phase-development.md 第 2 节；已去掉重复文件，Vue3 规范只保留一处。
- 原文评审提示词里「禁止创建物理外键」是项目特有约束，硬编码在提示词里换项目就会失效；改为 --constraints 注入，并同步到 AGENTS.md 与各阶段提示词。
- 原文各处用 XXXX、云枢智学 混着写，已全部占位符化。
- 原文只到「开发实现」，现已补齐联调、测试、验收、上线、复盘，并把「开发」的假门禁改为独立的开发完成说明。

## 贡献者

- **Full-Adder** — 项目发起人与维护者。
- **DeepSeek** — AI 编程助手（DeepSeek Harness），参与需求梳理、流程设计、代码实现、测试与文档编写。

完整列表见 [CONTRIBUTORS.md](CONTRIBUTORS.md)。

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
