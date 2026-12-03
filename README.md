# devflow

把「AI 辅助开发全流程」从一篇文档，变成一套**能跑**的东西：脚手架 + 阶段提示词 + 状态机 + 门禁。

## 为什么不是「一个超长提示词」

原流程本身是对的，但直接当提示词用有三个问题：

1. **AI 会跳阶段**。你让它「设计数据库」，它顺手把接口和代码也写了；或者反过来，需求还没定就开始选型。
2. **规则会被忽略**。8000 字的 AGENTS.md 塞给模型，真正重要的那 6 条红线反而被稀释。
3. **每开一个新项目就要重抄一遍**。目录、规则文件、提示词占位符，全靠手工。

devflow 的解法：**规则分两层按需加载，阶段写进状态文件，产出物写进固定路径，推进前跑门禁。**

## 安装

仓库名是 `ai-devflow`，技能标识是 `devflow`（由 `SKILL.md` 的 frontmatter 决定，跟目录名无关）。
直接克隆到 DSH 的用户技能目录，装完即全局可用：

```bash
git clone https://github.com/Full-Adder/ai-devflow.git ~/.dsh/skills/devflow
```

已有安装想更新：

```bash
git -C ~/.dsh/skills/devflow pull
```

然后在对话里说「用 devflow 开一个新项目」或「进入数据库设计阶段」就会触发。
技能目录带 watcher，改完不需要重启；若当前会话没识别到，新开一个会话。

技能目录位置也可换成 `~/.agents/skills/` 或项目内的 `.dsh/skills/`。

不想用 git 的话，下载 zip 解压到同名目录即可。

## 5 分钟上手

在**你的项目根目录**执行：

```bash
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

# 5. 通过后进入下一阶段
python3 ~/.dsh/skills/devflow/scripts/devflow.py enter prototype
```

## 命令

| 命令 | 作用 |
|---|---|
| `init --name ... [--brief] [--features] [--constraints] [--no-agents] [--force]` | 生成脚手架与状态 |
| `status` | 当前阶段、产出物、门禁结果、下一阶段 |
| `enter <阶段> [--force]` | 切换阶段，上一阶段门禁未过会拒绝 |
| `prompt [阶段] [--quiet]` | 渲染提示词到 `.devflow/prompts/<阶段>.md` 并打印 |
| `gate [--phase]` | 校验产出物，有阻塞项则退出码 1 |
| `rules [阶段]` | 列出该阶段应先加载的规则文件 |
| `set <brief/features/constraints/project> <值>` | 更新状态，`constraints` 用 `；` 分隔 |

阶段 key 顺序：`requirements → prototype → modules → architecture → database → api → review → development`。

## 生成的项目结构

```
你的项目/
├── AGENTS.md                    # 常驻：阶段契约 + 红线 + 项目约束
├── docs/
│   ├── rules/                   # 按需加载的规范
│   │   ├── phase-requirements.md
│   │   ├── phase-design.md
│   │   ├── phase-development.md
│   │   ├── phase-testing.md
│   │   ├── phase-fix.md
│   │   ├── database-rules.md
│   │   └── api-rules.md
│   ├── <项目>-需求文档.md
│   └── design/
│       ├── 01.功能模块梳理.md
│       ├── 02.整体架构设计.md
│       ├── 03.数据库设计.md
│       ├── 04.API接口设计.md
│       └── 05.设计方案评审结果.md
├── prototype/                   # 可点击原型
├── scripts/sql/schema.sql       # 建表脚本
└── .devflow/
    ├── state.json               # 当前阶段、项目名、约束
    └── prompts/<阶段>.md        # 渲染后的提示词
```

## 技能内部结构

| 文件 | 用途 |
|---|---|
| `SKILL.md` | 触发入口：铁律、工作循环、阶段表 |
| `references/phases.md` | 每阶段的目的/动作/门禁/常见失败 |
| `references/review.md` | 评审四向矩阵与输出要求 |
| `references/lifecycle.md` | 12 阶段企业级参考、提测/准出/上线清单、踩坑 |
| `references/rules.md` | 规则层怎么改 |
| `assets/AGENTS.md` | 常驻规则模板（含 `{{PROJECT}}`、`{{CONSTRAINTS}}`） |
| `assets/rules/*.md` | 7 份按需规则 |
| `assets/prompts/*.md` | 8 份阶段提示词 |
| `scripts/devflow.py` | 状态机与门禁（仅标准库） |

## 相对原文的修正

- 原文 AGENTS.md 里夹了导出残留的 `**`（如 `****   - 设计阶段 →`、`**# 全局开发规则`），已清理。
- 原文 API 阶段要求「必须遵循 CLAUDE.md 中的规范」，但其余部分指向 `docs/rules/api-rules.md`；统一为后者，避免两个事实来源。
- 原文目录树列了 `frontend-rules.md` 却又说 Vue3 规范在 `phase-development.md` 第 2 节；已去掉重复文件，Vue3 规范只保留一处。
- 原文评审提示词里「禁止创建物理外键」是项目特有约束，硬编码在提示词里换项目就会失效；改为 `--constraints` 注入，并同步到 AGENTS.md 与各阶段提示词。
- 原文各处用 `XXXX`、`云枢智学` 混着写，已全部占位符化。
- 补了 `development` 阶段提示词（原文只到评审定稿），并在 `references/lifecycle.md` 里接上联调→上线→复盘。

## 定制

- **换技术栈**：改 `assets/rules/phase-development.md`。
- **加阶段**：在 `scripts/devflow.py` 的 `PHASES` 里加一项，并在 `assets/prompts/` 加同名 `.md`。
- **调门禁**：改 `PHASES[*].min_bytes`，或改 `check_artifact()` 里的标记与规则。
