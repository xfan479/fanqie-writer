<div align="center">
  <img src="assets/logo.png" alt="fanqie-writer logo" width="128" />
  <h1>番茄爆款写作插件 (<code>fanqie-writer</code>)</h1>
  <p>将《AI 写小说全流程工作流（SOP 2.0）》升级为适配 <strong>2026 番茄小说推荐算法 + 合规防封标准</strong> 的 <strong>SOP 3.3 插件套件（v1.3.0）</strong>：集成新人/小号黑马 Outlier 共识对标、<strong>选题精算</strong>、<strong>结构化伏笔与双时间线事务追踪</strong>、<strong><code>story-deslop</code> 三层网文去 AI 味精修（含 31 类 AI 腔/文本退化/标点校验）</strong>、个人语言指纹锚定与 EAAR 单变量复盘。</p>
  <p><strong>AI 写作就是试错成本很低，现在基本每一本都必定签约！</strong></p>
</div>

## 实战反馈

- **作品动态漫改编通知**（多本作品被选中改编漫剧，按合同比例结算版权收益分成）：

<img src="assets/manga-adaptation-notice.jpg" alt="作品动态漫改编通知" width="760" />

- **番茄作家提现中心收入账单**（持续月度稿费实发记录）：

<img src="assets/royalty-income.jpg" alt="番茄作家提现中心收入账单" width="360" />

## 为什么同流程 100 人里只有少数人出大结果？

1. **同质化内卷**：多人拆同一批榜书、共用固定句式与节奏模板，在番茄赛马池里同构次品会被算法快速淘汰。
2. **珍稀评估机会被半成品消耗**：新规下验证/推荐评估机会有限，带着前 3 章弱钩子或轻微 AI 机械味发书，极易在 8–10 万字前折戟。
3. **缺少确定性量化质检**：纯靠大模型口头自查过于宽容，必须结合脚本硬指标审计 + 独立盲审 Agent。
4. **合规与原创度风险**：融梗过线、真实历史敏感名、擦边描写、批量机械水文都会触发机审/编辑降权或封禁。

## 插件组件

| 组件 | 路径 | 作用 |
| :--- | :--- | :--- |
| **核心工作流 Skill** | `skills/fanqie-writer/SKILL.md` | SOP 3.3 全链路 8 步闭环（新人小号黑马 Outlier 共识对标、选题精算与差异化三选二卡口、结构化伏笔/双时间线追踪、多书名 A/B 包、EAAR 单变量复盘） |
| **网文去 AI 味 Skill** | `skills/story-deslop/` | 表达层 / 用笔层 / 单场局部因果三层精修流程 + 零依赖 Node.js 18+ 扫描器（`check-ai-patterns.js` 31 类 AI 腔、`check-degeneration.js` 复读/打转/截断检测、`normalize-punctuation.js` 标点排版清洗），支持 `.deslop-whitelist` 白名单 |
| **伏笔与双时间线追踪** | `skills/fanqie-writer/scripts/tracking_commit.js` + `storyctl.js` | 零依赖 Node.js 18+ 事务引擎：以 `追踪/_tracking-state.json` 为唯一主数据，自动派生 7 栏 `上下文.md`、`伏笔.md`（F001 起埋设/回收）、`角色状态/`、`逐章记录/`、`时间线/`（作者真相 vs 读者已知）并校验 `body_sha256` 漂移；协议见 `references/tracking-protocol.md` |
| **常驻写作纪律 Rule** | `rules/AGENTS.md` | 仅在写小说任务中生效：极简读档、逐章事务入账与 5 章换窗、去 AI 味与合规防封底线、双引擎脚本审计 |
| **毒舌责编 Agent** | `agents/fanqie-editor.md` | 独立盲审子 Agent，按 2026 番茄编辑与读者视角挑刺（前 100/300 字第一页、黄金三章、四维深层去 AI 味与防二次 AI 味、黑马共识度与同质化毒点） |
| **章节量化审计脚本** | `skills/fanqie-writer/scripts/audit_chapter.py` | 零依赖 Python 脚本：检测字数、单段上限、AI 硬/软黑名单、阈值化「不是…，而是…」、四维底层伪人逻辑、二次 AI 味拦截、叙述心理直白词（对白免误杀）、句长观察、对话占比、前 300 字钩子与合规红线 |
| **10 章打包校验脚本** | `skills/fanqie-writer/scripts/merge_and_verify.py` | 零依赖合并 `第XXX章_标题.md` / `第一章_标题.md` 为上传包，核对连号/字数/去重/全批审计，列出无法识别章号的文件，可选联调 `prepare_upload.py`（`--uploader`） |
| **审计阈值配置** | 书目录下 `fanqie.config.json`（可选） | 按书覆盖字数/段长/软黑名单阈值、追加禁词或放行词，示例见 `SKILL.md` Step 5.3 |
| **回归测试** | `tests/` + `.github/workflows/tests.yml` | 标准库 unittest（覆盖 Python 审计/打包 + Node.js 伏笔追踪与去 AI 味全链路），GitHub Actions 在 Windows / macOS / Linux 上自动跑 |
| **算法与参考资料库** | `skills/fanqie-writer/references/` | 2026 算法漏斗阈值、合规防封细则、男女频完整标签库、`topic-selection.md` 选题精算手册、`tracking-protocol.md` 追踪协议及 `tracking-example/` 5 章真实追踪示例 |

## 安装方式（支持 Windows / macOS / Linux & 网页端 Gemini）

本插件为纯 Markdown + 零外部依赖脚本，**Windows、macOS、Linux 全平台通用**：
- 番茄红线审计 & 10 章打包校验：需本机 **Python 3.10+**
- 伏笔/双时间线追踪 & `story-deslop` 深度去 AI 味扫描：需本机 **Node.js 18+**（零 npm 依赖，不联网）

### 方式一：本地安装到 Antigravity 插件目录（推荐）
1. 前往本仓库 [Releases](https://github.com/xfan479/fanqie-writer/releases) 下载最新版本压缩包（或直接 `git clone` 本仓库）。
2. 解压到 Antigravity 插件目录：
   - **macOS / Linux**：`~/.gemini/config/plugins/fanqie-writer`
   - **Windows**：`%USERPROFILE%\.gemini\config\plugins\fanqie-writer`
3. 重启或在 Antigravity 中重新加载插件即可生效。

### 方式二：直接导入网页端 Gemini 使用
- 也可以直接把下载的插件压缩包导入**网页端 Gemini**，模型选择 **Neon**，即可直接按插件内的 SOP 3.3 流程创作（注：网页端仅作提示词参考，无法自动执行本地 Python / Node.js 审计与追踪脚本）。

## 快速使用

1. **新书立项**：直接说“用番茄写作插件帮我拆标并立项新书”，附上对标书名/链接或你想写的方向。插件会先提炼情绪底盘、再出 3 个正交选题（10 件套 + 前 300 字首屏样稿 + 六维评分），过责编盲审后才让你三选一。
2. **推进细纲与正文**：写每批章节时自动读取 `追踪/上下文.md`（或旧书状态账本）+ 核心设定 + 细纲；写完跑 `audit_chapter.py` 与 `storyctl.js chapter check`，并通过 `tracking_commit.js` + `storyctl.js chapter commit` 事务记录伏笔与双时间线。
3. **网文去 AI 味精修**：直接说“帮我给第 X 章去 AI 味”即可触发内置的 `story-deslop` Skill，按表达/用笔/单场局部因果三层精修并规范标点。
4. **盲审把关**：前 3 章、第 10 章（申签前）、第 40 章（点推荐前）触发 `fanqie-editor` 独立毒舌复审。
5. **打包上传**：每满 10 章运行 `merge_and_verify.py` 生成干净的 UTF-8 TXT 并校验通过。

## 发布与首秀决断节奏（严控沉没成本）

| 阶段 | 累计字数（约章数） | 实操动作 | 核心目标 |
| :--- | :--- | :--- | :--- |
| **建书申签** | `0 → 2 万字`（第 1–10 章） | 填好书名+简介+封面，先发第 1 章过机审，首日发满 10 章触发自动签约申请 | 快速拿签约资格，锁定文风 |
| **攒字冲推** | `2 → 8 万字`（第 11–40 章） | 分 3 天发完，每天 2 万字左右 | 尽快凑够 8 万字推荐线 |
| **点推荐** | `8 万字`（第 40 章） | 满足“有封面 + 满 8 万字 + 近 3 天日更 ≥ 4000 字”，后台点推荐 | 进入初始测试池 |
| **首秀大考** | `10 万字`（第 50 章） | 进入 14 天首秀流量池，盯死**前 3 章完读率**与 **10 万字综合完读率** | 数据决断：好则开第 2 卷，差则切书 |
| **稳定全勤** | `10 万字+` | 每天定时发布 2–3 章（`≥ 4000 字` 拿 600 档全勤，`≥ 6000 字` 拿 800 档全勤），卡 **12:00** 或 **20:00** | 稳吃推荐流与听书分成 |

## 数据诊断与切书 / 完结收尾

- **核心指标线**：
  - **前 3 章完读率 ≥ 30%**：开篇合格（若 `< 30%`，立刻按黄金三章标准重磨前 3 章冲突与第一页钩子）。
  - **10 万字综合完读率**：`≥ 15%` 及格、`≥ 20%` 有小爆潜质、`≥ 30%` 大爆苗子。
- **果断切书线**：首秀 14 天内若展现极低、日收益不足一瓶红牛 → 不恋战、不硬凑 300 章，直接用下方收尾方式 10 章快速完结拿完本，开下一本新书（番茄单号每月最多开 3 本新书）。
- **完结收尾思路（最后 10 章）**：读取 `02-核心设定集` + `追踪/伏笔.md`（或 `00-动态状态账本`）+ `03-五卷总纲`，生成最后 10 章收尾细纲（前 8 章推进终局清算每章留钩、第 9 章总爆发解决核心矛盾、**第 10 章不留任何钩子、不写“全文完”，用一个极具生活余韵或巅峰定格的具体画面收尾**）。

## 致谢与开源协议

- 本项目主体采用 [MIT License](LICENSE)。
- 伏笔/双时间线事务追踪引擎与 `story-deslop` 去 AI 味模块集成了 [zenstory-ai/oh-story](https://github.com/zenstory-ai/oh-story)（v0.14.0，MIT License），完整第三方许可声明见 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。
