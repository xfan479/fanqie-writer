# 结构化伏笔与双时间线追踪协议（`tracking_commit.js`）

> 谁读：新书初始化追踪、完本中途导入追踪、或 `tracking_commit.js` 报错时读；常规写章不预读。

## 一、目录对齐（与 `fanqie-writer` 保持一致）

规划阶段只建设定与大纲；启用结构化追踪后自动生成 `追踪/`（**禁止手改 `追踪/` 下任何文件**，全部由脚本从 `_tracking-state.json` 确定性派生）：

```text
《书名》/
├── 02-核心设定集.md
├── 03-五卷总纲.md
├── 大纲/                # 细纲_第001-010章.md ...
├── 正文/                # 第001章_标题.md ...
├── 追踪/                # 脚本自动派生：_tracking-state.json、上下文.md(7栏)、伏笔.md、角色状态/、逐章记录/、时间线/
└── .story/work/         # 临时工作目录（init.json、第NNN章/tracking.json），提交后自动清理
```

## 二、初始化方式（支持新书从 0 起步，也支持完本长跑半路导入）

将下面 JSON 写入 `{书目录}/.story/work/init.json` 后运行 `init`，成功后删临时文件：
- **新书从第 1 章起步**：`last_chapter` 填 `0`，`recent_chapters` 为 `[]`。
- **前 40 章用轻账本，起量后半路切入**：`last_chapter` 填当前已写完的章号 `N`，填入当前活跃角色快照、未回收伏笔与未揭示时间线，`recent_chapters` 填近 3 章 `{"chapter": N, "summary": "一句概要"}`，即可无缝衔接后续第 `N+1` 章起的长跑追踪。

```json
{
  "schema_version": 1,
  "book_title": "示例书名",
  "last_chapter": 0,
  "context": {
    "position": { "volume": "第一卷", "volume_start_chapter": 1, "story_time": "开篇时间", "scene": "开篇地点" },
    "long_term_constraints": ["全书核心约束"],
    "active_character_names": [],
    "continuity_risks": [],
    "recent_chapters": [],
    "next_chapter_commitments": ["第1章核心动作与钩子"]
  },
  "character_snapshots": {},
  "foreshadow": [],
  "timeline_events": []
}
```

## 三、纯净版 4 条命令（Node.js 18+，零依赖）

```bash
# 1. 初始化（仅 _tracking-state.json 不存在时执行一次）
node ~/.gemini/config/plugins/fanqie-writer/skills/fanqie-writer/scripts/tracking_commit.js init --project "<书目录>" --input "<书目录>/.story/work/init.json"

# 2. 为第 N 章生成追踪草稿（预填 expected_state_revision；若第 N 章已提交，自动进入 revision 修订模式）
node ~/.gemini/config/plugins/fanqie-writer/skills/fanqie-writer/scripts/tracking_commit.js draft --project "<书目录>" --chapter N

# 3. 提交第 N 章净变化并自动重建 追踪/ 下全部 Markdown 视图
node ~/.gemini/config/plugins/fanqie-writer/skills/fanqie-writer/scripts/tracking_commit.js commit --project "<书目录>" --input "<书目录>/.story/work/第NNN章/tracking.json"

# 4. 定期跑防漂移一致性校验（改过旧正文或换卷时必跑）
node ~/.gemini/config/plugins/fanqie-writer/skills/fanqie-writer/scripts/tracking_commit.js check --project "<书目录>" [--strict]
```

> **说明**：修改已提交旧章正文后，`check` 会提示 `body_sha256` 漂移；只需对该章重跑 `draft`（自动生成 `mode: "revision"`，覆盖已有草稿加 `--force`）再 `commit` 即可消除漂移。跳章提交可加 `--allow-gap`。

## 四、逐章事务 JSON 结构与约束

```json
{
  "schema_version": 1,
  "mode": "append",
  "chapter": 1,
  "chapter_title": "章名",
  "expected_state_revision": 0,
  "delta": {
    "result": "一句话本章结果",
    "character_changes": [{ "name": "主角名", "change": "本章净变化" }],
    "foreshadow_changes": [
      {
        "action": "upsert",
        "id": "F001",
        "summary": "伏笔内容",
        "planted_chapter": 1,
        "planned_resolution_chapter": null,
        "status": "已埋",
        "importance": "高"
      }
    ],
    "timeline_events": [
      {
        "action": "upsert",
        "id": "E001",
        "story_time": "时间",
        "objective_fact": "作者真相",
        "reader_knowledge": "读者当前所知",
        "reveal_status": "已揭示",
        "reveal_chapter": 1,
        "characters": ["主角名"]
      }
    ],
    "constraints": ["新约束"],
    "next_chapter_commitments": ["下章承诺"]
  },
  "context": {
    "position": { "volume": "第一卷", "volume_start_chapter": 1, "story_time": "章末时间", "scene": "章末地点" },
    "long_term_constraints": ["全部长期约束"],
    "active_character_names": ["活跃核心角色"],
    "continuity_risks": ["连续性风险"]
  },
  "character_snapshots": {
    "主角名": {
      "identity": "身份",
      "location": "位置",
      "goal": "目标",
      "state": "状态",
      "abilities_resources": ["能力/资产"],
      "relationships": ["关系"],
      "knowledge": ["已知"],
      "open_threads": ["未结"]
    }
  }
}
```

- `context`：`init` 收 6 项；`commit` 只收前 4 项（`recent_chapters` 与 `next_chapter_commitments` 由脚本自动汇总，手填会报 exit 2）。
- `character_snapshots` 中的角色须同见于 `character_changes`（单句过场配角可不建快照）；`active_character_names` 仅列已有快照的角色（≤ 20）。
- 删改旧约束写入 `delta.retired_context_items`；角色退场写入 `delta.retired_characters`（仅 `append` 模式可用，且不同笔修改该角色快照）。
- `timeline_events`：`reveal_status` 取 `未揭示 | 部分揭示 | 已揭示`，未揭示时 `reveal_chapter` 须为 `null`。
- **完本长跑防漂技巧**：核心角色年龄/职级锚进 `identity`；易混人名称谓放进 `continuity_risks`；每逢换卷盘点一次 `long_term_constraints` 与未收高优伏笔，及时让不再出场的老配角退场。
