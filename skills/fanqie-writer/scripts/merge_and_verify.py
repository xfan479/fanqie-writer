#!/usr/bin/env python3
"""番茄小说 10 章合并打包与全量校验脚本（零外部依赖）

功能：
1. 自动扫描正文目录中的章节文件（支持 第001章_标题.md / 第1章_标题.txt 等命名），按章号升序排列
2. 校验章号连续性（防漏章、重号）
3. 合并前逐章调用 audit_chapter.py 的硬红线审计（任一章节 FAIL 默认阻断打包，可用 --force 覆盖）
4. 自动清洗多余空行、行尾空格与误加的 Markdown 标题前缀，输出标准 UTF-8 合并上传包
5. 可选联调 fanqie-auto-uploader 的 prepare_upload.py（--uploader 或环境变量 FANQIE_UPLOADER_SCRIPT），给出一步联调指令
6. 共用 audit_chapter.py 的阈值配置（fanqie.config.json / 命令行参数），支持中文数字章号文件名，无法解析章号的文件会在结果中列出

退出码：0 = 打包成功；1 = 校验失败（漏章/重号/红线 FAIL）；2 = 参数/路径/配置错误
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

from audit_chapter import (  # noqa: E402
    add_threshold_args,
    audit_single_file,
    count_net_chars,
    load_settings,
    parse_chapter_number,
    read_text_auto,
    threshold_overrides,
)

UPLOADER_ENV = "FANQIE_UPLOADER_SCRIPT"


def extract_chapter_number(path: Path) -> int | None:
    num = parse_chapter_number(path.name)
    if num is not None:
        return num
    first_line = read_text_auto(path).strip().splitlines()[:1]
    if first_line:
        return parse_chapter_number(first_line[0])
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
    add_threshold_args(parser)
    parser.add_argument("--force", action="store_true", help="即使有章节未过硬红线也强制打包（不推荐）")
    parser.add_argument("--uploader", help=f"fanqie-auto-uploader 的 prepare_upload.py 路径（也可用环境变量 {UPLOADER_ENV}）")
    args = parser.parse_args()

    src_dir = Path(args.source_dir).expanduser().resolve()
    if not src_dir.is_dir():
        sys.stderr.write(f"正文目录不存在：{src_dir}\n")
        return 2

    try:
        settings, cfg = load_settings(src_dir, args.config, threshold_overrides(args))
    except ValueError as exc:
        sys.stderr.write(f"{exc}\n")
        return 2

    indexed: dict[int, list[Path]] = {}
    skipped_files: list[str] = []
    for p in src_dir.iterdir():
        if not p.is_file() or p.suffix.lower() not in (".md", ".txt"):
            continue
        num = extract_chapter_number(p)
        if num is None:
            skipped_files.append(p.name)
            continue
        if args.start <= num <= args.end:
            indexed.setdefault(num, []).append(p)

    if not indexed:
        sys.stderr.write(f"目录 {src_dir} 在第 {args.start}-{args.end} 章范围内未匹配到任何章节文件。\n")
        if skipped_files:
            sys.stderr.write(f"以下文件无法解析章号已跳过：{', '.join(sorted(skipped_files))}\n")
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
            "skipped_files": sorted(skipped_files),
        })
        return 1

    audit_results = []
    failed_chapters = []
    merged_blocks = []
    chapter_stats = []

    for num in sorted_nums:
        fp = indexed[num][0]
        res = audit_single_file(fp, **settings)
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
            "skipped_files": sorted(skipped_files),
        })
        return 1

    out_path = Path(args.output).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n\n\n".join(merged_blocks) + "\n", encoding="utf-8")

    total_chars = sum(c["net_chars"] for c in chapter_stats)
    result = {
        "ok": True,
        "output": str(out_path),
        "config": str(cfg) if cfg else None,
        "chapter_range": f"{sorted_nums[0]}-{sorted_nums[-1]}",
        "total_chapters": len(chapter_stats),
        "total_net_chars": total_chars,
        "average_chars": round(total_chars / len(chapter_stats), 1),
        "failed_chapters_bypassed": failed_chapters if args.force else [],
        "skipped_files": sorted(skipped_files),
        "chapters": chapter_stats,
    }

    uploader_raw = args.uploader or os.environ.get(UPLOADER_ENV)
    if uploader_raw:
        uploader_script = Path(uploader_raw).expanduser()
        if uploader_script.is_file():
            result["next_prepare_upload_cmd"] = f'"{sys.executable}" "{uploader_script}" "{out_path}"'
        else:
            result["uploader_warning"] = f"未找到 prepare_upload.py：{uploader_script}"

    emit_utf8(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
