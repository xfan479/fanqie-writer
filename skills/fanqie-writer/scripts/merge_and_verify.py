#!/usr/bin/env python3
"""番茄小说 10 章合并打包与全量校验脚本（零外部依赖）

功能：
1. 自动扫描正文目录中的章节文件（支持 第001章_标题.md / 第1章_标题.txt 等命名），按章号升序排列
2. 校验章号连续性（防漏章、重号）
3. 合并前逐章调用 audit_chapter.py 的硬红线审计（任一章节 FAIL 默认阻断打包，可用 --force 覆盖）
4. 自动清洗多余空行、行尾空格与误加的 Markdown 标题前缀，输出标准 UTF-8 合并上传包
5. 兼容检测本地 fanqie-auto-uploader 的 prepare_upload.py，给出一步联调指令
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from audit_chapter import audit_single_file, count_net_chars, read_text_auto  # noqa: E402

FILE_CHAPTER_RE = re.compile(r"第(\d+)章")


def extract_chapter_number(path: Path) -> int | None:
    m = FILE_CHAPTER_RE.search(path.name)
    if m:
        return int(m.group(1))
    first_line = read_text_auto(path).strip().splitlines()[:1]
    if first_line:
        m2 = FILE_CHAPTER_RE.search(first_line[0])
        if m2:
            return int(m2.group(1))
    return None


def clean_chapter_content(raw: str) -> str:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.strip() for ln in text.split("\n")]
    non_empty = [ln for ln in lines if ln]
    if not non_empty:
        return ""
    header = re.sub(r"^#+\s*", "", non_empty[0])
    body = non_empty[1:]
    return header + "\n\n" + "\n\n".join(body)


def emit_utf8(payload: dict) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if os.name == "nt":
        sys.stdout.buffer.write(text.encode("utf-8") + b"\n")
    else:
        print(text)


def main() -> int:
    parser = argparse.ArgumentParser(description="番茄小说分章合并打包与连号/红线校验")
    parser.add_argument("source_dir", help="包含单章文件的正文目录（如 第1卷/正文）")
    parser.add_argument("--start", type=int, default=1, help="起始章号（默认 1）")
    parser.add_argument("--end", type=int, default=9999, help="结束章号（默认不限）")
    parser.add_argument("--output", required=True, help="合并输出的 UTF-8 TXT 路径")
    parser.add_argument("--historical-fictional", action="store_true", help="开启架空古言真实朝代词检查")
    parser.add_argument("--force", action="store_true", help="即使有章节未过硬红线也强制打包（不推荐）")
    args = parser.parse_args()

    src_dir = Path(args.source_dir).expanduser().resolve()
    if not src_dir.is_dir():
        sys.stderr.write(f"正文目录不存在：{src_dir}\n")
        return 2

    indexed: dict[int, list[Path]] = {}
    for p in src_dir.iterdir():
        if not p.is_file() or p.suffix.lower() not in (".md", ".txt"):
            continue
        num = extract_chapter_number(p)
        if num is None:
            continue
        if args.start <= num <= args.end:
            indexed.setdefault(num, []).append(p)

    if not indexed:
        sys.stderr.write(f"目录 {src_dir} 在第 {args.start}-{args.end} 章范围内未匹配到任何章节文件。\n")
        return 2

    duplicates = {k: [str(x.name) for x in v] for k, v in indexed.items() if len(v) > 1}
    sorted_nums = sorted(indexed.keys())
    expected = list(range(sorted_nums[0], sorted_nums[-1] + 1))
    missing = [n for n in expected if n not in indexed]

    if duplicates or missing:
        emit_utf8({
            "ok": False,
            "error": "章节编号校验失败（存在重号或漏章）",
            "duplicates": duplicates,
            "missing_chapters": missing,
        })
        return 1

    audit_results = []
    failed_chapters = []
    merged_blocks = []
    chapter_stats = []

    for num in sorted_nums:
        fp = indexed[num][0]
        res = audit_single_file(fp, historical_fictional=args.historical_fictional)
        audit_results.append(res)
        if res["status"] == "FAIL":
            failed_chapters.append({"chapter": num, "file": fp.name, "fails": res["fails"]})
        cleaned = clean_chapter_content(read_text_auto(fp))
        merged_blocks.append(cleaned)
        chapter_stats.append({
            "chapter": num,
            "title": res.get("header", fp.stem),
            "net_chars": res.get("metrics", {}).get("net_chars", count_net_chars(cleaned)),
            "status": res["status"],
        })

    if failed_chapters and not args.force:
        emit_utf8({
            "ok": False,
            "error": "存在未通过红线审计的章节，已阻断打包（请先返修或显式传入 --force）",
            "failed_chapters": failed_chapters,
        })
        return 1

    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n\n\n".join(merged_blocks) + "\n", encoding="utf-8")

    total_chars = sum(c["net_chars"] for c in chapter_stats)
    result = {
        "ok": True,
        "output": str(out_path),
        "chapter_range": f"{sorted_nums[0]}-{sorted_nums[-1]}",
        "total_chapters": len(chapter_stats),
        "total_net_chars": total_chars,
        "average_chars": round(total_chars / len(chapter_stats), 1),
        "failed_chapters_bypassed": failed_chapters if args.force else [],
        "chapters": chapter_stats,
    }

    uploader_script = Path(r"D:\Knowledge\Ien_Knowledge\番茄小说\Skill\fanqie-auto-uploader\scripts\prepare_upload.py")
    if uploader_script.exists():
        result["next_prepare_upload_cmd"] = f'python "{uploader_script}" "{out_path}"'

    emit_utf8(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
