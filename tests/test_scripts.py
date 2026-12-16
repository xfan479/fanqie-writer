"""fanqie-writer 脚本回归测试（仅用标准库，运行：python -m unittest discover -s tests -v）"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "fanqie-writer" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import audit_chapter as ac  # noqa: E402

PARA_DIALOG = "“你把账本放下。”林秋按住桌角，指节发白，柳氏的笑僵在脸上，茶盏磕出一声脆响。"
PARA_DESC = "院里的风卷着槐花往廊下扑，丫鬟端着铜盆一路小跑，盆沿的水晃出来，打湿了青石。"


def make_body(extra: str = "", target: int = 2200) -> str:
    paras: list[str] = []
    while sum(len(p) for p in paras) < target:
        paras.extend([PARA_DIALOG, PARA_DESC])
    if extra:
        paras.append(extra)
    return "\n\n".join(paras)


def write_chapter(folder: Path, filename: str, header: str, extra: str = "") -> Path:
    path = folder / filename
    path.write_text(f"{header}\n\n{make_body(extra)}\n", encoding="utf-8")
    return path


def run_script(name: str, *args: str, env: dict[str, str] | None = None) -> tuple[int, str, str]:
    full_env = dict(os.environ, PYTHONUTF8="1")
    if env:
        full_env.update(env)
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        capture_output=True,
        env=full_env,
    )
    return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")


class ChapterNumberTests(unittest.TestCase):
    def test_chinese_and_arabic_numbers(self) -> None:
        cases = {
            "1": 1, "012": 12, "１２": 12, "十": 10, "十二": 12, "二十": 20,
            "一百零五": 105, "两千": 2000, "一万零一": 10001, "三百二十一": 321,
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(ac.chinese_to_int(raw), expected)

    def test_parse_from_filename_and_header(self) -> None:
        self.assertEqual(ac.parse_chapter_number("第005章_开局.md"), 5)
        self.assertEqual(ac.parse_chapter_number("第五章 风起"), 5)
        self.assertIsNone(ac.parse_chapter_number("序章.md"))

    def test_collect_files_sorted_by_number(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for name in ("第10章_a.md", "第2章_b.md", "第一章_c.md"):
                (d / name).write_text("x", encoding="utf-8")
            self.assertEqual([p.name for p in ac.collect_files(d)], ["第一章_c.md", "第2章_b.md", "第10章_a.md"])


class AuditRuleTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.dir = Path(self._td.name)

    def tearDown(self) -> None:
        self._td.cleanup()

    def audit(self, extra: str, **kwargs) -> dict:
        path = write_chapter(self.dir, "第002章_测试.md", "第2章 测试标题", extra)
        return ac.audit_single_file(path, **kwargs)

    def test_clean_chapter_has_no_fail(self) -> None:
        self.assertEqual(self.audit("")["fails"], [])

    def test_psych_words_inside_dialogue_are_allowed(self) -> None:
        res = self.audit("“我觉得你说得对，我想了一夜。”她把茶盏推过去。")
        self.assertEqual(res["details"]["psych_hits"], [])

    def test_psych_words_inside_inner_voice_are_allowed(self) -> None:
        res = self.audit("【我觉得这老太太要坏事。】她垂下眼，指尖掐进掌心。")
        self.assertEqual(res["details"]["psych_hits"], [])

    def test_psych_words_in_narration_fail(self) -> None:
        res = self.audit("她觉得这事不对劲。")
        self.assertEqual(len(res["details"]["psych_hits"]), 1)
        self.assertEqual(res["status"], "FAIL")

    def test_soft_blacklist_single_hit_is_warning(self) -> None:
        res = self.audit("物理老师推门进来，手里攥着点名册。")
        self.assertEqual(res["details"]["blacklist_hits"], [])
        self.assertEqual(len(res["details"]["soft_blacklist_hits"]), 1)
        self.assertEqual(res["fails"], [])

    def test_soft_blacklist_over_threshold_fails(self) -> None:
        res = self.audit("他瞬间抬头，瞬间起身，瞬间拔刀。")
        self.assertTrue(any("软黑名单" in f for f in res["fails"]))

    def test_allow_words_exempts_soft_and_hard(self) -> None:
        res = self.audit("物理物理物理，宛如一场梦。", allow_words=["物理", "宛如"])
        self.assertEqual(res["details"]["soft_blacklist_hits"], [])
        self.assertEqual(res["details"]["blacklist_hits"], [])

    def test_hard_blacklist_and_extra_words_fail(self) -> None:
        res = self.audit("她嘴角勾起，像只偷腥的猫。", extra_blacklist=["偷腥"])
        rules = {h["rule"] for h in res["details"]["blacklist_hits"]}
        self.assertEqual(rules, {"黑名单:嘴角勾起", "黑名单:偷腥"})
        self.assertEqual(res["status"], "FAIL")

    def test_sweet_zone_is_configurable(self) -> None:
        res = self.audit("", sweet_min=2000, sweet_max=2600)
        self.assertFalse(any("甜点区" in w for w in res["warnings"]))

    def test_first_chapter_detected_from_chinese_header(self) -> None:
        path = write_chapter(self.dir, "开篇.md", "第一章 开局")
        res = ac.audit_single_file(path)
        self.assertEqual(res["chapter_no"], 1)
        self.assertIsNotNone(res["metrics"]["ch1_first_page"])


class ConfigTests(unittest.TestCase):
    def test_config_discovered_from_parent_and_cli_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            book = Path(td)
            chapters = book / "第1卷" / "正文"
            chapters.mkdir(parents=True)
            (book / ac.CONFIG_FILENAME).write_text(
                json.dumps({"_note": "测试", "min_chars": 1500, "sweet_min": 1600}), encoding="utf-8"
            )
            settings, cfg = ac.load_settings(chapters, overrides={"max_chars": 3000, "hard_para_len": None})
            self.assertEqual(cfg, book / ac.CONFIG_FILENAME)
            self.assertEqual(settings["min_chars"], 1500)
            self.assertEqual(settings["max_chars"], 3000)
            self.assertEqual(settings["hard_para_len"], 125)

    def test_invalid_config_raises(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / ac.CONFIG_FILENAME
            cfg.write_text(json.dumps({"min_char": 1}), encoding="utf-8")
            with self.assertRaises(ValueError):
                ac.load_settings(Path(td))
            cfg.write_text(json.dumps({"min_chars": 3000}), encoding="utf-8")
            with self.assertRaises(ValueError):
                ac.load_settings(Path(td))


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.src = self.root / "正文"
        self.src.mkdir()

    def tearDown(self) -> None:
        self._td.cleanup()

    def test_audit_cli_exit_codes(self) -> None:
        write_chapter(self.src, "第001章_a.md", "第1章 开局")
        code, out, err = run_script("audit_chapter.py", str(self.src))
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["failed"], 0)
        code, _, err = run_script("audit_chapter.py", str(self.src), "--min-chars", "3000")
        self.assertEqual(code, 2, "min_chars > sweet_min 应判为配置错误")
        self.assertIn("min_chars", err)

    def test_merge_handles_chinese_numerals_and_reports_skipped(self) -> None:
        write_chapter(self.src, "第一章_a.md", "第一章 开局")
        write_chapter(self.src, "第002章_b.md", "第2章 交锋")
        write_chapter(self.src, "第三章_c.md", "第三章 反杀")
        (self.src / "作者的话.md").write_text("感谢追更", encoding="utf-8")
        out_txt = self.root / "待上传.txt"
        code, out, err = run_script("merge_and_verify.py", str(self.src), "--output", str(out_txt))
        self.assertEqual(code, 0, out + err)
        data = json.loads(out)
        self.assertEqual(data["total_chapters"], 3)
        self.assertEqual(data["skipped_files"], ["作者的话.md"])
        self.assertTrue(out_txt.read_text(encoding="utf-8").startswith("第一章 开局"))

    def test_merge_detects_missing_chapter(self) -> None:
        write_chapter(self.src, "第001章_a.md", "第1章 开局")
        write_chapter(self.src, "第003章_c.md", "第3章 反杀")
        code, out, _ = run_script("merge_and_verify.py", str(self.src), "--output", str(self.root / "o.txt"))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["missing_chapters"], [2])

    def test_merge_blocks_fail_and_reports_uploader_warning(self) -> None:
        write_chapter(self.src, "第001章_a.md", "第1章 开局", "她觉得一切仿佛是梦。")
        code, out, _ = run_script("merge_and_verify.py", str(self.src), "--output", str(self.root / "o.txt"))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["failed_chapters"][0]["chapter"], 1)

        code, out, err = run_script(
            "merge_and_verify.py", str(self.src), "--output", str(self.root / "o.txt"), "--force",
            env={"FANQIE_UPLOADER_SCRIPT": str(self.root / "不存在.py")},
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertIn("uploader_warning", data)
        self.assertNotIn("next_prepare_upload_cmd", data)


if __name__ == "__main__":
    unittest.main()
