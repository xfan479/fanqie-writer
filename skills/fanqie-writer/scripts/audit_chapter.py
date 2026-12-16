#!/usr/bin/env python3
"""番茄小说章节硬红线与四维深层去AI味/合规量化审计器（零外部依赖 · SOP 3.1）

检查维度：
1. 首行格式校验（「第X章 标题」，无 Markdown # 前缀）
2. 净字数甜点区检查（目标 2100-2350，硬区间 2000-2600）
3. 手机竖屏段落长度检查（>110 警告，>125 红线 FAIL）
4. 连续无对话纯描写块检查（>220 字告警）
5. AI 高频黑名单词清零 + 阈值化排比翻案句式（「不是…而是…」单章 ≥2 次 FAIL，1 次 WARN 核查虚空立靶）
6. 四维深层伪人逻辑与二次 AI 味检测（占位符逻辑/虚空立靶/单字无参照比较/承诺陪伴导师腔/重动词抽象宾语/情绪跳步/翻译腔/失真小数/二次 AI 味 FAIL）
7. 心理直白说明词（作者替角色思考）清零检查
8. 句长节奏观察（仅作观察，防硬砍短句长出二次 AI 味）与听书拗口长句检查
9. 对话占比与段首重复率检查
10. 第 1 章“首页见山”（前 100 字入场 + 第 300 字首屏钩子）专项检查
11. 弱“态度宣告”章末钩子预警
12. 基础合规防封与（可选）架空朝代穿帮检查

可选配置：在书目录（或其上 4 级内任一目录）放置 fanqie.config.json 覆盖默认阈值，
命令行参数优先于配置文件。可用键见 DEFAULT_SETTINGS。

退出码：0 = 全部通过（PASS / WARN）；1 = 存在红线失败项（FAIL）；2 = 参数/路径/配置错误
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

CN_NUM_CHARS = "0-9０-９零〇一二三四五六七八九十百千万两"
CHAPTER_HEADER_RE = re.compile(rf"^第[{CN_NUM_CHARS}]+章\s+\S+")
CHAPTER_NUM_RE = re.compile(rf"第([{CN_NUM_CHARS}]+)章")
DIALOGUE_RE = re.compile(r"[“\"「『]([^”\"」』]+)[”\"」』]")
INNER_VOICE_RE = re.compile(r"【[^】\n]*】")

CONFIG_FILENAME = "fanqie.config.json"
DEFAULT_SETTINGS: dict[str, Any] = {
    "min_chars": 2000,
    "max_chars": 2600,
    "sweet_min": 2100,
    "sweet_max": 2350,
    "warn_para_len": 110,
    "hard_para_len": 125,
    "soft_blacklist_fail": 3,
    "historical_fictional": False,
    "extra_blacklist": [],
    "allow_words": [],
}
SENTENCE_SPLIT_RE = re.compile(r"[。！？!?…\n]+")

# 硬黑名单：命中 1 次即 FAIL
AI_BLACKLIST = [
    "极其",
    "极度",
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

# 软黑名单：有正常用法（物理老师/瞬间移动/顶级食材），单章累计 ≥ soft_blacklist_fail 次才 FAIL，否则 WARN
SOFT_BLACKLIST = [
    "物理",
    "瞬间",
    "顶级",
]

# 阈值化排比翻案句式（单章 2200 字内 1 次 WARN 核查虚空立靶，≥2 次 FAIL）
AI_PATTERN_THRESHOLD = [
    ("排比翻案(不是…而是…)", re.compile(r"不是[^。！？\n]{1,22}[，,]?\s*而是")),
    ("排比套话(不仅…更是…)", re.compile(r"不仅[^。！？\n]{1,22}[，,]?\s*更是")),
    ("排比套话(既是…又是…)", re.compile(r"既是[^。！？\n]{1,22}[，,]?\s*又是")),
]

# 四维深层伪人逻辑与二次 AI 味检测
SECONDARY_AI_PATTERNS = [
    ("二次AI味(我认+不是…是…)", re.compile(r"我认[。！!，, ]*(?:这)?不是[^，。！？\n]{1,16}[，, ]*(?:而)?是")),
    ("二次AI味(装酷定义反差)", re.compile(r"不是[^，。！？\n]{1,10}[“\"「]?写[”\"」]?出来的.{0,6}是[^，。！？\n]{1,10}[“\"「]?长[”\"」]?出来的")),
]

PROMISE_MENTOR_PATTERNS = [
    ("承诺认错腔", re.compile(r"(?:这账我认|我先接住|这话我收下了)")),
    ("空心陪伴腔", re.compile(r"(?:睡吧[，, ]*我守着|你去[，, ]*我跟|我不拦你[，, ]*也不催你)")),
    ("导师点评爹味", re.compile(r"(?:这句话稳|接得漂亮|这话我不接|是别人告诉你的[，, ]*还是你自己想明白的)")),
]

EMOTION_LEAP_PATTERNS = [
    ("情绪跳步(怕，但更怕)", re.compile(r"[怕痛累苦恨][，, ]*但更(?:怕|多的是|痛|深的是)")),
    ("情绪跳步(难过/累+升华)", re.compile(r"(?:难过[，, ]*但更多的是释然|累[，, ]*但值得)")),
    ("情绪跳步(不是不X，是Y)", re.compile(r"不是不[爱想怕恨懂][，, ]*是")),
]

DEEP_PSEUDO_PATTERNS = [
    ("占位符逻辑句", re.compile(r"(?:中间一环|最终落点|两头都不沾|连起来的那条线|在逻辑上却)")),
    ("虚空立靶否定", re.compile(r"(?:没有[^，。！？\n]{1,14}[，, ]*不等于|别把顺序读反|看似[^，。！？\n]{1,14}实则)")),
    ("无参照质感比较", re.compile(r"(?:比刚才[稳轻重沉平直]|比之前那版[稳轻重沉平直])")),
    ("重动词配抽象宾语", re.compile(r"(?:死死锁住|掰开揉碎|一刀切开.{0,4}(?:表象|表面|真相)|戳人肺管子)")),
    ("失真精度小数", re.compile(r"(?<!\d)\d+\.[1-46-9]\s*秒")),
]

TRANSLATIONESE_PATTERNS = [
    ("翻译腔(对于…来说)", re.compile(r"对于[^，。！？\n]{1,12}来说")),
    ("翻译腔(当…时)", re.compile(r"当[^，。！？\n]{2,18}时[，, ]")),
    ("书面冗余(基于/进行)", re.compile(r"基于[^，。！？\n]{1,12}(?:进行|开展|实现)")),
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


_CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000}


def chinese_to_int(raw: str) -> int | None:
    """把「12」「１２」「十二」「一百零五」「两千」等章号转为整数，无法解析返回 None。"""
    if not raw:
        return None
    if raw.isdigit():
        return int(raw)
    total = section = number = 0
    for ch in raw:
        if ch in _CN_DIGITS:
            number = _CN_DIGITS[ch]
        elif ch in _CN_UNITS:
            unit = _CN_UNITS[ch]
            if unit == 10000:
                total += (section + number) * unit
                section = 0
            else:
                section += (number or 1) * unit
            number = 0
        else:
            return None
    return total + section + number


def parse_chapter_number(text: str) -> int | None:
    """从文件名或首行中解析「第X章」章号（支持阿拉伯/全角/中文数字）。"""
    m = CHAPTER_NUM_RE.search(text or "")
    return chinese_to_int(m.group(1)) if m else None


def strip_dialogue(para: str) -> str:
    """去掉引号对白与【】心声，只保留叙述文字（角色台词里说「我觉得」是正常口语）。"""
    return INNER_VOICE_RE.sub("【】", DIALOGUE_RE.sub("“”", para))


def find_config(start: Path) -> Path | None:
    cur = start if start.is_dir() else start.parent
    for _ in range(5):
        cand = cur / CONFIG_FILENAME
        if cand.is_file():
            return cand
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def load_settings(
    target: Path,
    config_path: str | None = None,
    overrides: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], Path | None]:
    """合并默认值 → fanqie.config.json → 命令行覆盖值。配置非法时抛 ValueError。"""
    settings = dict(DEFAULT_SETTINGS)
    cfg: Path | None
    if config_path:
        cfg = Path(config_path).expanduser().resolve()
        if not cfg.is_file():
            raise ValueError(f"配置文件不存在：{cfg}")
    else:
        cfg = find_config(target)
    if cfg:
        try:
            data = json.loads(read_text_auto(cfg))
        except json.JSONDecodeError as exc:
            raise ValueError(f"配置文件不是合法 JSON：{cfg}（{exc}）") from exc
        if not isinstance(data, dict):
            raise ValueError(f"配置文件顶层必须是对象：{cfg}")
        data = {k: v for k, v in data.items() if not str(k).startswith("_")}
        unknown = sorted(set(data) - set(DEFAULT_SETTINGS))
        if unknown:
            raise ValueError(f"配置文件含未知键 {unknown}，可用键：{sorted(DEFAULT_SETTINGS)}")
        settings.update(data)
    for key, value in (overrides or {}).items():
        if value is not None:
            settings[key] = value
    if not (settings["min_chars"] <= settings["sweet_min"] <= settings["sweet_max"] <= settings["max_chars"]):
        raise ValueError("字数阈值需满足 min_chars ≤ sweet_min ≤ sweet_max ≤ max_chars")
    if settings["warn_para_len"] > settings["hard_para_len"]:
        raise ValueError("段长阈值需满足 warn_para_len ≤ hard_para_len")
    return settings, cfg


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
    sweet_min: int = 2100,
    sweet_max: int = 2350,
    soft_blacklist_fail: int = 3,
    extra_blacklist: list[str] | None = None,
    allow_words: list[str] | None = None,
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
    elif not (sweet_min <= net_chars <= sweet_max):
        warnings.append(f"净正文 {net_chars} 字（在红线内，甜点区建议 {sweet_min}-{sweet_max} 字）")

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

    # AI 黑名单词 + 阈值化排比翻案 + 四维深层伪人逻辑与二次 AI 味检查
    allow = set(allow_words or [])
    hard_words = [w for w in dict.fromkeys(AI_BLACKLIST + list(extra_blacklist or [])) if w and w not in allow]
    blacklist_hits: list[dict[str, Any]] = []
    for kw in hard_words:
        blacklist_hits.extend(find_snippets(body_paras, re.compile(re.escape(kw)), f"黑名单:{kw}"))
    soft_blacklist_hits: list[dict[str, Any]] = []
    for kw in SOFT_BLACKLIST:
        if kw in allow:
            continue
        soft_blacklist_hits.extend(find_snippets(body_paras, re.compile(re.escape(kw)), f"软黑名单:{kw}"))
    if len(soft_blacklist_hits) >= soft_blacklist_fail:
        fails.append(f"软黑名单词（物理/瞬间/顶级）单章累计 {len(soft_blacklist_hits)} 处（红线 < {soft_blacklist_fail} 处）")
    elif soft_blacklist_hits:
        warnings.append(f"软黑名单词出现 {len(soft_blacklist_hits)} 处，核查是否为 AI 腔用法（正常名词用法可加入 allow_words）")
    # 破折号滥用检查
    dash_count = body_text.count("——")
    if dash_count > 12:
        warnings.append(f"破折号「——」偏多（共 {dash_count} 处，建议 ≤ 12 处，防机械腔）")
    if blacklist_hits:
        fails.append(f"命中 AI 高频黑名单 {len(blacklist_hits)} 处")

    pattern_hits: list[dict[str, Any]] = []
    for label, pat in AI_PATTERN_THRESHOLD:
        pattern_hits.extend(find_snippets(body_paras, pat, label))
    if len(pattern_hits) >= 2:
        fails.append(f"单章排比/翻案句式超标（共 {len(pattern_hits)} 处，硬红线单章 < 2 处）")
    elif pattern_hits:
        warnings.append(f"单章出现 1 处「{pattern_hits[0]['match']}」：核查是否虚空立靶（反驳没人说过的观点）")

    secondary_ai_hits: list[dict[str, Any]] = []
    for label, pat in SECONDARY_AI_PATTERNS:
        secondary_ai_hits.extend(find_snippets(body_paras, pat, label))
    if secondary_ai_hits:
        fails.append(f"命中二次 AI 味装酷短句模板 {len(secondary_ai_hits)} 处，必须拆骨架重写")

    promise_mentor_hits: list[dict[str, Any]] = []
    for label, pat in PROMISE_MENTOR_PATTERNS:
        promise_mentor_hits.extend(find_snippets(body_paras, pat, label))
    if len(promise_mentor_hits) >= 2:
        fails.append(f"单章命中空心承诺腔/陪伴腔/导师爹味 {len(promise_mentor_hits)} 处（缺乏铺垫极其出戏）")
    elif promise_mentor_hits:
        warnings.append(f"检测到 1 处承诺腔/陪伴腔/导师爹味（{promise_mentor_hits[0]['match']}），建议改为自然具体行动")

    emotion_leap_hits: list[dict[str, Any]] = []
    for label, pat in EMOTION_LEAP_PATTERNS:
        emotion_leap_hits.extend(find_snippets(body_paras, pat, label))
    if len(emotion_leap_hits) >= 2:
        fails.append(f"单章情绪跳步过密（{len(emotion_leap_hits)} 处「怕，但更怕/不是不…是…」）：角色当众自我解剖，补真实停顿或嘴硬动作")
    elif emotion_leap_hits:
        warnings.append(f"检测到 1 处情绪跳步（{emotion_leap_hits[0]['match']}），建议补角色消化情绪的微动作")

    deep_pseudo_hits: list[dict[str, Any]] = []
    for label, pat in DEEP_PSEUDO_PATTERNS:
        deep_pseudo_hits.extend(find_snippets(body_paras, pat, label))
    if len(deep_pseudo_hits) >= 3:
        fails.append(f"单章深层伪人表达（占位符逻辑/虚空立靶/无参照比较/重动词抽象宾语）累计 {len(deep_pseudo_hits)} 处超标")
    elif deep_pseudo_hits:
        warnings.append(f"检测到 {len(deep_pseudo_hits)} 处深层伪人表达（占位符逻辑/虚空立靶/重动词抽象宾语/失真小数），建议拆骨架重写")

    trans_hits: list[dict[str, Any]] = []
    for label, pat in TRANSLATIONESE_PATTERNS:
        trans_hits.extend(find_snippets(body_paras, pat, label))
    if len(trans_hits) >= 3:
        warnings.append(f"单章翻译腔/书面结构偏密（共 {len(trans_hits)} 处「对于…来说/当…时/基于…进行」），建议改回口语顺叙")

    # 心理直白说明词检查
    # 只查叙述文字：对白与【】心声里角色说「我觉得/我想」属于正常口语
    narration_paras = [strip_dialogue(p) for p in body_paras]
    psych_hits: list[dict[str, Any]] = []
    for pat in PSYCH_TELLING_PATTERNS:
        psych_hits.extend(find_snippets(narration_paras, pat, "心理直白词"))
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
        warnings.append(f"【仅作观察】句长方差偏低（σ={std_sent_len}）：先查是否连续多句骨架雷同；切忌为了拉高方差硬砍成装酷短句（易长出二次 AI 味）")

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
    chapter_no = parse_chapter_number(header) if header_ok else None
    if chapter_no is None:
        chapter_no = parse_chapter_number(path.name)
    is_ch1 = chapter_no == 1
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
        "chapter_no": chapter_no,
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
            "deep_ai_count": len(secondary_ai_hits) + len(promise_mentor_hits) + len(emotion_leap_hits) + len(deep_pseudo_hits),
            "dash_count": dash_count,
            "ch1_first_page": ch1_check,
        },
        "details": {
            "hard_long_paras": hard_long_paras,
            "blacklist_hits": blacklist_hits,
            "soft_blacklist_hits": soft_blacklist_hits,
            "pattern_hits": pattern_hits,
            "secondary_ai_hits": secondary_ai_hits,
            "promise_mentor_hits": promise_mentor_hits,
            "emotion_leap_hits": emotion_leap_hits,
            "deep_pseudo_hits": deep_pseudo_hits,
            "translationese_hits": trans_hits,
            "psych_hits": psych_hits,
            "compliance_hits": compliance_hits,
            "historical_hits": historical_hits,
            "throttle_hits": throttle_hits,
        },
    }


def collect_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    candidates = [p for p in target.iterdir() if p.is_file() and p.suffix.lower() in (".md", ".txt")]

    def sort_key(p: Path) -> tuple[int, str]:
        num = parse_chapter_number(p.name)
        return (num if num is not None else 10**9, p.name)

    # 按章号排序，避免未补零时「第10章」排在「第2章」前面
    return sorted(candidates, key=sort_key)


def render_markdown(reports: list[dict[str, Any]], config_path: Path | None = None) -> str:
    lines = ["# 番茄小说章节量化审计报告", ""]
    passed = sum(1 for r in reports if r["status"] != "FAIL")
    failed = len(reports) - passed
    lines.append(f"- **审计章节数**：{len(reports)}（通过 {passed} / 未通过 {failed}）")
    lines.append(f"- **阈值配置**：{config_path if config_path else '内置默认值'}")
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
                ("soft_blacklist_hits", "软黑名单命中明细"),
                ("secondary_ai_hits", "二次 AI 味命中明细"),
                ("pattern_hits", "排比/翻案句式明细"),
                ("promise_mentor_hits", "承诺/陪伴/导师腔明细"),
                ("emotion_leap_hits", "情绪跳步明细"),
                ("deep_pseudo_hits", "深层伪人表达明细"),
                ("translationese_hits", "翻译腔/书面结构明细"),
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


def add_threshold_args(parser: argparse.ArgumentParser) -> None:
    """审计与打包脚本共用的阈值参数（默认 None = 取配置文件或内置默认值）。"""
    parser.add_argument("--config", help=f"阈值配置文件路径（默认向上查找 {CONFIG_FILENAME}）")
    parser.add_argument("--min-chars", type=int, help="单章最低净字数（默认 2000）")
    parser.add_argument("--max-chars", type=int, help="单章最高净字数（默认 2600）")
    parser.add_argument("--sweet-min", type=int, help="甜点区下限（默认 2100）")
    parser.add_argument("--sweet-max", type=int, help="甜点区上限（默认 2350）")
    parser.add_argument("--warn-para", type=int, help="单段字数告警线（默认 110）")
    parser.add_argument("--hard-para", type=int, help="单段字数硬上限（默认 125）")
    parser.add_argument("--soft-fail", type=int, help="软黑名单单章 FAIL 阈值（默认 3）")
    parser.add_argument("--historical-fictional", action="store_true", default=None, help="开启全架空古言/历史穿帮词检测")


def threshold_overrides(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "min_chars": args.min_chars,
        "max_chars": args.max_chars,
        "sweet_min": args.sweet_min,
        "sweet_max": args.sweet_max,
        "warn_para_len": args.warn_para,
        "hard_para_len": args.hard_para,
        "soft_blacklist_fail": args.soft_fail,
        "historical_fictional": args.historical_fictional,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="番茄小说章节硬红线与去AI味量化审计脚本")
    parser.add_argument("target", help="单个章节文件（.md/.txt）或包含章节的正文目录")
    add_threshold_args(parser)
    parser.add_argument("--markdown", action="store_true", help="输出 Markdown 报告（默认输出 JSON）")
    args = parser.parse_args()

    target = Path(args.target).expanduser().resolve()
    if not target.exists():
        sys.stderr.write(f"路径不存在：{target}\n")
        return 2

    try:
        settings, cfg = load_settings(target, args.config, threshold_overrides(args))
    except ValueError as exc:
        sys.stderr.write(f"{exc}\n")
        return 2

    files = collect_files(target)
    if not files:
        sys.stderr.write(f"未找到可审计的 .md/.txt 章节文件：{target}\n")
        return 2

    reports = [audit_single_file(f, **settings) for f in files]

    if args.markdown:
        emit_utf8(render_markdown(reports, cfg))
    else:
        summary = {
            "config": str(cfg) if cfg else None,
            "total": len(reports),
            "passed": sum(1 for r in reports if r["status"] != "FAIL"),
            "failed": sum(1 for r in reports if r["status"] == "FAIL"),
            "reports": reports,
        }
        emit_utf8(json.dumps(summary, ensure_ascii=False, indent=2))

    return 1 if any(r["status"] == "FAIL" for r in reports) else 0


if __name__ == "__main__":
    raise SystemExit(main())
