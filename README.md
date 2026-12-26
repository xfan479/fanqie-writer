<div align="center">
  <img src="assets/logo.png" alt="fanqie-writer logo" width="128" />
  <h1>番茄爆款写作插件 (<code>fanqie-writer</code> · SOP 4.0 精简长跑版)</h1>
  <p>面向 2026 番茄小说长篇完本创作的轻量化工作流套件：职责清晰分离，无规则冲突、无常驻膨胀。</p>
</div>

## 架构分工（零冲突设计）

| 组件 | 路径 | 职责 |
| :--- | :--- | :--- |
| **核心工作流 Skill** | `skills/fanqie-writer/SKILL.md` | 轻立项 → 核心设定 → 五卷总纲 → 10 章滚动细纲 → 正文 → 双引擎质检 → 盲审 → 10 章打包与完本收尾 |
| **常驻精简规则 Rule** | `rules/AGENTS.md` | 极简 5 条红线（< 1 KB）：极简读档、5 章换窗、追踪入账、质检分工与合规底线 |
| **毒舌责编 Agent** | `agents/fanqie-editor.md` | 第 3 / 10 / 40 章独立盲审，定位首屏流失、三层复述、节奏憋屈与逻辑穿帮 |
| **番茄硬红线审计** | `skills/fanqie-writer/scripts/audit_chapter.py` | 零依赖 Python：只查首行格式、字数、竖屏段长、第 1 章首屏、架空穿帮与合规词（不与去味脚本打架） |
| **10 章合并打包** | `skills/fanqie-writer/scripts/merge_and_verify.py` | 零依赖 Python：验连号、过红线审计、输出干净 UTF-8 上传 TXT |
| **去 AI 味与防退化** | `skills/story-deslop/` | 零依赖 Node.js 18+：31 类 AI 腔（`check-ai-patterns.js`）+ 复读/截断/工程词/审查拼音检测（`check-degeneration.js`）+ 标点清洗（`normalize-punctuation.js`）+ 三层精修指南 |
| **完本长跑事务追踪** | `skills/fanqie-writer/scripts/tracking_commit.js` | 零依赖 Node.js 18+：以 `追踪/_tracking-state.json` 为主库，自动派生 7 栏 `上下文.md`、`伏笔.md`、角色快照与双时间线，支持从第 0 章起步或半路 `last_chapter: N` 导入 |
| **参考资料库** | `skills/fanqie-writer/references/` | 算法漏斗与防封手册、男女频标签库、轻量立项手册、追踪协议 |

## 依赖要求

- Python 3.10+（番茄红线审计 & 10 章合并打包）
- Node.js 18+（`tracking_commit.js` 事务追踪 & `story-deslop` 去味/退化/标点脚本，零外部 npm 依赖）

## 致谢与开源协议

- 主体采用 [MIT License](LICENSE)。
- 伏笔/双时间线事务追踪引擎与 `story-deslop` 模块集成自 [zenstory-ai/oh-story](https://github.com/zenstory-ai/oh-story)（MIT License），详见 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。
