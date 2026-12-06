#!/usr/bin/env python3
"""番茄小说章节硬红线与去AI味/合规量化审计器（零外部依赖）

检查维度：
1. 首行格式校验（「第X章 标题」，无 Markdown # 前缀）
2. 净字数甜点区检查（目标 2100-2350，硬区间 2000-2600）
3. 手机竖屏段落长度检查（>110 警告，>125 红线 FAIL）
4. 连续无对话纯描写块检查（>220 字告警）
5. AI 高频黑名单词清零检查
6. 心理直白说明词（作者替角色思考）清零检查
7. 句长节奏多样性（Burstiness）与听书拗口长句检查
8. 对话占比与段首重复率检查
9. 第 1 章“首页见山”（前 100 字入场 + 第 300 字首屏钩子）专项检查
10. 弱“态度宣告”章末钩子预警
11. 基础合规防封与（可选）架空朝代穿帮检查

退出码：0 = 全部通过（PASS / WARN）；1 = 存在红线失败项（FAIL）
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import sys
from pathlib import Path
from typing import Any

CHAPTER_HEADER_RE = re.compile(r"^第[0-9零一二三四五六七八九十百千万两]+章\s+\S+")
CHAPTER_NUM_RE = re.compile(r"^第([0-9]+)章")
DIALOGUE_RE = re.compile(r"[“\"「『]([^”\"」』]+)[”\"」』]")
SENTENCE_SPLIT_RE = re.compile(r"[。！？!?…\n]+")

AI_BLACKLIST = [
    "极其",
    "极度",
    "物理",
    "瞬间",
    "顶级",
    "恐怖如斯",
    "倒吸一口凉气",
    "倒吸了一口凉气",
    "死寂",
    "一潭死水",
    "嘴角勾起",
    "勾起一抹",
    "眼底闪过一丝",
    "眼中闪过一丝",
    "不易察觉",
    "宛如",
    "仿佛",
    "总而言之",
    "毫无疑问",
    "空气中弥漫着",
    "时间仿佛静止",
    "石破天惊",
    "血液冻结",
    "理智烧成灰烬",
    "大理石青砖",
]

AI_PATTERN_BLACKLIST = [
    ("排比套话(不是…而是…)", re.compile(r"不是[^，。！？\n]{1,18}而是")),
    ("排比套话(不仅…更是…)", re.compile(r"不仅[^，。！？\n]{1,18}更是")),
    ("排比套话(既是…又是…)", re.compile(r"既是[^，。！？\n]{1,18}又是")),
]

PSYCH_TELLING_PATTERNS = [
    re.compile(r"[她他我]想[了着道，,：:]"),
    re.compile(r"[她他我]觉得"),
    re.compile(r"[她他我]判断"),
    re.compile(r"[她他我]意识到"),
    re.compile(r"[她他我]突然明白"),
    re.compile(r"[她他我]终于明白"),
    re.compile(r"心中暗[道想忖]"),
    re.compile(r"心里暗[道想忖]"),
    re.compile(r"内心[权衡分析盘算]"),
    re.compile(r"脑[海子]里闪过"),
    re.compile(r"在心里[默默暗暗]?[想算盘]"),
]

WEAK_ENDING_PATTERNS = [
    re.compile(r"(绝不|绝不会|绝对不会|不会轻易)放过"),
    re.compile(r"(走着瞧|等着瞧|拭目以待)"),
    re.compile(r"一定要拿回来"),
    re.compile(r"复仇才刚刚开始"),
    re.compile(r"属于[她他我]的一切"),
]

# 高危合规初筛词（覆盖低俗露骨描写与明显违禁危险引导，防触红线）
COMPLIANCE_HIGH_RISK = [
    re.compile(r"(自杀方法|如何自杀|割腕教程|制作炸药|自制炸弹|配制毒药|制毒配方)"),
    re.compile(r"(下体|阴茎|阴道|龟头|淫水|肉棒|嫩穴|抽插)"),
]

REAL_HISTORICAL_DYNASTIES = [
    "大唐", "大宋", "大明", "大清", "汉朝", "唐朝", "宋朝", "明朝", "清朝",
    "乾隆", "康熙", "雍正", "朱元璋", "李世民", "嬴政", "景泰帝",
    "长安城", "紫禁城", "盛京",
]

THROTTLE_SENSITIVE_WORDS = [
    "造反", "谋反", "狗皇帝", "掀翻龙椅", "砍翻皇城", "发卖官窑",
]


def read_text_auto(path: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def count_net_chars(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


def find_snippets(paragraphs: list[str], pattern: re.Pattern[str], label: str) -> list[dict[str, Any]]:
    hits = []
    for idx, para in enumerate(paragraphs, start=1):
        for m in pattern.finditer(para):
            start = max(0, m.start() - 12)
            end = min(len(para), m.end() + 12)
            hits.append({
                "para": idx,
                "rule": label,
                "match": m.group(0),
                "snippet": para[start:end],
            })
    return hits


def audit_single_file(
    path: Path,
    min_chars: int = 2000,
    max_chars: int = 2600,
    warn_para_len: int = 110,
    hard_para_len: int = 125,
    historical_fictional: bool = False,
) -> dict[str, Any]:
    raw = read_text_auto(path).replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.strip() for ln in raw.split("\n")]
    non_empty = [ln for ln in lines if ln]

    fails: list[str] = []
    warnings: list[str] = []

    if not non_empty:
        return {
            "file": str(path),
            "status": "FAIL",
            "fails": ["文件为空"],
            "warnings": [],
            "metrics": {},
        }

    header = non_empty[0]
    header_ok = bool(CHAPTER_HEADER_RE.match(header)) and not header.startswith("#")
    if not header_ok:
        fails.append(f"首行标题不合规范（需「第X章 标题」且无#）：{header[:40]}")

    body_paras = non_empty[1:] if header_ok else non_empty
    body_text = "\n".join(body_paras)
    net_chars = count_net_chars(body_text)

    if net_chars < min_chars:
        fails.append(f"净正文过短：{net_chars} 字（红线 ≥ {min_chars} 字）")
    elif net_chars > max_chars:
        fails.append(f"净正文超长：{net_chars} 字（红线 ≤ {max_chars} 字）")
    elif not (2100 <= net_chars <= 2350):
        warnings.append(f"净正文 {net_chars} 字（在红线内，甜点区建议 2100-2350 字）")

    # 单段长度检查
    hard_long_paras = []
    warn_long_paras = []
    for i, p in enumerate(body_paras, start=1):
        plen = count_net_chars(p)
        if plen > hard_para_len:
            hard_long_paras.append({"para": i, "len": plen, "preview": p[:28] + "…"})
        elif plen > warn_para_len:
            warn_long_paras.append({"para": i, "len": plen, "preview": p[:28] + "…"})
    if hard_long_paras:
        fails.append(f"存在 {len(hard_long_paras)} 个超长段（> {hard_para_len} 字），破坏竖屏阅读节奏")
    if warn_long_paras:
        warnings.append(f"存在 {len(warn_long_paras)} 个偏长段（{warn_para_len + 1}-{hard_para_len} 字）")

    # 连续无对话纯描写块检查
    pure_desc_run = 0
    long_desc_blocks = 0
    for p in body_paras:
        has_dial = bool(DIALOGUE_RE.search(p)) or ("【" in p and "】" in p)
        if has_dial:
            pure_desc_run = 0
        else:
            pure_desc_run += count_net_chars(p)
            if pure_desc_run > 220:
                long_desc_blocks += 1
                pure_desc_run = 0
    if long_desc_blocks > 0:
        warnings.append(f"检测到 {long_desc_blocks} 处连续 >220 字无对话/无心声纯描写块，建议切入动作或台词")

    # AI 黑名单词检查
    blacklist_hits: list[dict[str, Any]] = []
    for kw in AI_BLACKLIST:
        blacklist_hits.extend(find_snippets(body_paras, re.compile(re.escape(kw)), f"黑名单:{kw}"))
    for label, pat in AI_PATTERN_BLACKLIST:
        blacklist_hits.extend(find_snippets(body_paras, pat, label))
    # 破折号滥用检查
    dash_count = body_text.count("——")
    if dash_count > 12:
        warnings.append(f"破折号「——」偏多（共 {dash_count} 处，建议 ≤ 12 处，防机械腔）")
    if blacklist_hits:
        fails.append(f"命中 AI 高频黑名单 {len(blacklist_hits)} 处")

    # 心理直白说明词检查
    psych_hits: list[dict[str, Any]] = []
    for pat in PSYCH_TELLING_PATTERNS:
        psych_hits.extend(find_snippets(body_paras, pat, "心理直白词"))
    if psych_hits:
        fails.append(f"命中作者替角色思考/心理直白词 {len(psych_hits)} 处（请改用身体动作或外部观察）")

    # 合规红线初筛
    compliance_hits: list[dict[str, Any]] = []
    for pat in COMPLIANCE_HIGH_RISK:
        compliance_hits.extend(find_snippets(body_paras, pat, "高危合规红线"))
    if compliance_hits:
        fails.append(f"触发平台内容安全高危红线 {len(compliance_hits)} 处，必须立即清理")

    historical_hits: list[dict[str, Any]] = []
    if historical_fictional:
        for kw in REAL_HISTORICAL_DYNASTIES:
            historical_hits.extend(find_snippets(body_paras, re.compile(re.escape(kw)), f"真实历史词:{kw}"))
        if historical_hits:
            fails.append(f"架空设定模式下检测到 {len(historical_hits)} 处真实历史朝代/名物词，请替换为架空词表")

    throttle_hits: list[dict[str, Any]] = []
    for kw in THROTTLE_SENSITIVE_WORDS:
        throttle_hits.extend(find_snippets(body_paras, re.compile(re.escape(kw)), f"隐性限流/错词:{kw}"))
    if throttle_hits:
        warnings.append(f"检测到 {len(throttle_hits)} 处番茄推流高敏/常识错词（如造反/狗皇帝/发卖官窑），易触发隐性限流或读者出戏")

    # 对话占比与听书节奏
    dial_chars = sum(count_net_chars(m.group(1)) for m in DIALOGUE_RE.finditer(body_text))
    dialogue_ratio = round(dial_chars / net_chars, 3) if net_chars else 0.0
    if dialogue_ratio < 0.20:
        warnings.append(f"对话占比较低（{dialogue_ratio:.1%}），建议提升至 30%-55% 以适配番茄听书与爽文节奏")

    # 句长多样性 (Burstiness) 与拗口长句
    sentences = [count_net_chars(s) for s in SENTENCE_SPLIT_RE.split(body_text) if count_net_chars(s) >= 2]
    avg_sent_len = round(statistics.mean(sentences), 1) if sentences else 0.0
    std_sent_len = round(statistics.pstdev(sentences), 1) if len(sentences) > 1 else 0.0
    long_sentences = [s for s in sentences if s > 48]
    if len(long_sentences) >= 4:
        warnings.append(f"存在 {len(long_sentences)} 句超长句（>48 字），朗读听书易卡顿，建议拆分短句")
    if sentences and std_sent_len < 6.0:
        warnings.append(f"句长方差偏低（σ={std_sent_len}），文本节奏过于均质像机器切片，建议拉大短句与中句交替")

    # 段首重复率检测
    consecutive_same_start = 0
    max_same_start_run = 1
    prev_start = ""
    for p in body_paras:
        head = p[:1]
        if head in ("“", "\"", "「", "【"):
            prev_start = ""
            consecutive_same_start = 0
            continue
        if head == prev_start and head:
            consecutive_same_start += 1
            max_same_start_run = max(max_same_start_run, consecutive_same_start)
        else:
            prev_start = head
            consecutive_same_start = 1
    if max_same_start_run >= 3:
        warnings.append(f"出现连续 {max_same_start_run} 段以同一字开头，建议变化起手动作打破模板感")

    # 章末弱“态度宣告”检查
    tail_text = "\n".join(body_paras[-2:]) if len(body_paras) >= 2 else body_text
    weak_ending_hits = []
    for pat in WEAK_ENDING_PATTERNS:
        m = pat.search(tail_text)
        if m:
            weak_ending_hits.append(m.group(0))
    if weak_ending_hits:
        warnings.append(f"章末疑似弱「态度宣告」结尾（{', '.join(weak_ending_hits)}），建议改为信息/危机/奖励/反转钩")

    # 第 1 章专项：首页见山检查（前 100 字 + 第 300 字）
    ch1_check = None
    m_num = CHAPTER_NUM_RE.match(header)
    is_ch1 = (m_num and m_num.group(1) == "1") or header.startswith("第一章") or "第001章" in path.name
    if is_ch1:
        compact = re.sub(r"\s+", "", body_text)
        first_100 = compact[:100]
        page1_tail = compact[220:360]
        has_dialogue_100 = any(ch in first_100 for ch in ("“", "\"", "「", "【", "？", "！"))
        has_hook_300 = any(ch in page1_tail for ch in ("？", "！", "“", "【", "——"))
        ch1_check = {
            "first_100_has_tension_or_dialogue": has_dialogue_100,
            "around_300_has_page_turn_hook": has_hook_300,
        }
        if not has_dialogue_100:
            warnings.append("【第1章首页检查】前 100 字未见对话/心声/强标点冲突，警惕慢热劝退")
        if not has_hook_300:
            warnings.append("【第1章首屏检查】第 220-360 字区间缺少明显对话或悬念张力，请核对手机第一页翻页钩")

    status = "FAIL" if fails else ("WARN" if warnings else "PASS")
    return {
        "file": str(path),
        "header": header,
        "status": status,
        "fails": fails,
        "warnings": warnings,
        "metrics": {
            "net_chars": net_chars,
            "paragraph_count": len(body_paras),
            "max_para_len": max((count_net_chars(p) for p in body_paras), default=0),
            "dialogue_ratio": dialogue_ratio,
            "avg_sentence_len": avg_sent_len,
            "sentence_len_std": std_sent_len,
            "dash_count": dash_count,
            "ch1_first_page": ch1_check,
        },
        "details": {
            "hard_long_paras": hard_long_paras,
            "blacklist_hits": blacklist_hits,
            "psych_hits": psych_hits,
            "compliance_hits": compliance_hits,
            "historical_hits": historical_hits,
            "throttle_hits": throttle_hits,
        },
    }


def collect_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    files = sorted(
        [p for p in target.iterdir() if p.is_file() and p.suffix.lower() in (".md", ".txt")],
        key=lambda p: p.name,
    )
    return files


def render_markdown(reports: list[dict[str, Any]]) -> str:
    lines = ["# 番茄小说章节量化审计报告", ""]
    passed = sum(1 for r in reports if r["status"] != "FAIL")
    failed = len(reports) - passed
    lines.append(f"- **审计章节数**：{len(reports)}（通过 {passed} / 未通过 {failed}）")
    lines.append("")
    lines.append("| 文件 | 状态 | 净字数 | 最大段长 | 对话占比 | 句长σ | 失败项 | 警告项 |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in reports:
        m = r.get("metrics", {})
        icon = {"PASS": "✅ PASS", "WARN": "🟡 WARN", "FAIL": "🔴 FAIL"}[r["status"]]
        lines.append(
            f"| {Path(r['file']).name} | {icon} | {m.get('net_chars', 0)} | "
            f"{m.get('max_para_len', 0)} | {m.get('dialogue_ratio', 0):.1%} | "
            f"{m.get('sentence_len_std', 0)} | {len(r['fails'])} | {len(r['warnings'])} |"
        )
    for r in reports:
        if r["fails"] or r["warnings"]:
            lines.append("")
            lines.append(f"### {Path(r['file']).name}（{r['status']}）")
            for f in r["fails"]:
                lines.append(f"- 🔴 **FAIL**：{f}")
            for w in r["warnings"]:
                lines.append(f"- 🟡 **WARN**：{w}")
            d = r.get("details", {})
            for key, title in [
                ("blacklist_hits", "黑名单命中明细"),
                ("psych_hits", "心理直白词明细"),
                ("compliance_hits", "合规高危词明细"),
                ("historical_hits", "真实历史词明细"),
                ("throttle_hits", "隐性限流/错词明细"),
            ]:
                items = d.get(key) or []
                if items:
                    lines.append(f"  - **{title}**：")
                    for it in items[:10]:
                        lines.append(f"    - 第 {it['para']} 段 `{it['match']}` → `…{it['snippet']}…`")
            if d.get("hard_long_paras"):
                lines.append("  - **超长段明细（>125字）**：")
                for lp in d["hard_long_paras"][:10]:
                    lines.append(f"    - 第 {lp['para']} 段（{lp['len']} 字）：`{lp['preview']}`")
    return "\n".join(lines)


def emit_utf8(text: str) -> None:
    if os.name == "nt":
        sys.stdout.buffer.write(text.encode("utf-8") + b"\n")
    else:
        print(text)


def main() -> int:
    parser = argparse.ArgumentParser(description="番茄小说章节硬红线与去AI味量化审计脚本")
    parser.add_argument("target", help="单个章节文件（.md/.txt）或包含章节的正文目录")
    parser.add_argument("--min-chars", type=int, default=2000, help="单章最低净字数（默认 2000）")
    parser.add_argument("--max-chars", type=int, default=2600, help="单章最高净字数（默认 2600）")
    parser.add_argument("--hard-para", type=int, default=125, help="单段字数硬上限（默认 125）")
    parser.add_argument("--historical-fictional", action="store_true", help="开启全架空古言/历史穿帮词检测")
    parser.add_argument("--markdown", action="store_true", help="输出 Markdown 报告（默认输出 JSON）")
    args = parser.parse_args()

    target = Path(args.target).expanduser().resolve()
    if not target.exists():
        sys.stderr.write(f"路径不存在：{target}\n")
        return 2

    files = collect_files(target)
    if not files:
        sys.stderr.write(f"未找到可审计的 .md/.txt 章节文件：{target}\n")
        return 2

    reports = [
        audit_single_file(
            f,
            min_chars=args.min_chars,
            max_chars=args.max_chars,
            hard_para_len=args.hard_para,
            historical_fictional=args.historical_fictional,
        )
        for f in files
    ]

    if args.markdown:
        emit_utf8(render_markdown(reports))
    else:
        summary = {
            "total": len(reports),
            "passed": sum(1 for r in reports if r["status"] != "FAIL"),
            "failed": sum(1 for r in reports if r["status"] == "FAIL"),
            "reports": reports,
        }
        emit_utf8(json.dumps(summary, ensure_ascii=False, indent=2))

    return 1 if any(r["status"] == "FAIL" for r in reports) else 0


if __name__ == "__main__":
    raise SystemExit(main())
