"""oh-story 集成回归测试：覆盖 story-deslop 脚本与伏笔/双时间线追踪全生命周期（需 Node.js 18+）"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRACK_SCRIPTS = ROOT / "skills" / "fanqie-writer" / "scripts"
DESLOP_SCRIPTS = ROOT / "skills" / "story-deslop" / "scripts"
NODE_BIN = shutil.which("node")

_PLACES = ["前厅", "廊下", "偏院", "茶房", "耳房", "门槛边", "花厅", "书阁", "天井", "账房", "西厢", "回廊", "角门", "水榭", "库房", "南窗"]
_PROPS = ["红木账册", "青瓷茶盏", "铜锁钥匙", "紫檀算盘", "田契封袋", "乌木镇纸", "白瓷药碗", "银票折页", "竹简名录", "雕花木匣", "黄铜印章", "蓝布包袱", "象牙筹码", "松烟墨锭", "铁皮钱箱", "青石砚台"]
_SPEAKERS = ["林秋", "周管事", "孙嬷嬷", "陈账房", "小桃", "赵婆子", "钱师傅", "郑大夫", "吴掌柜", "沈护院", "冯婆子", "许小厮"]
_VERBS = ["拎起", "按住", "掀开", "翻出", "推过", "扣住", "摊开", "拨亮", "塞回", "掂了掂", "抖开", "收进袖口"]
_ENDINGS = ["堂下众人面面相觑", "屋外忽然刮过一阵风", "柜台边落下一枚铜钱", "门缝里探进半张脸", "窗台上的烛芯爆了个灯花", "门槛外传来急促脚步声", "案上的茶水早凉透了", "檐角滴下两颗残雨", "屏风后传出一声轻咳", "院门吱呀一声开了半扇"]


def make_clean_chapter(header: str, target_chars: int = 2200) -> str:
    paras: list[str] = []
    idx = 0
    while sum(len(p) for p in paras) < target_chars:
        p1 = _PLACES[idx % len(_PLACES)]
        p2 = _PLACES[(idx + 7) % len(_PLACES)]
        prop = _PROPS[(idx * 3 + 1) % len(_PROPS)]
        spk = _SPEAKERS[(idx * 5 + 2) % len(_SPEAKERS)]
        other = _SPEAKERS[(idx * 5 + 5) % len(_SPEAKERS)]
        verb = _VERBS[(idx * 7 + 3) % len(_VERBS)]
        end = _ENDINGS[(idx * 3 + 4) % len(_ENDINGS)]
        num = idx + 1
        amt = 120 + num * 17
        if idx % 2 == 0:
            paras.append(
                f"“{p1}那笔{amt}两的旧账，{other}打算怎么填平？”{spk}{verb}{prop}，顺手指向第{num}页红批，{end}。"
            )
        else:
            paras.append(
                f"{other}刚走到{p2}，见{spk}正拿着{prop}核对第{num}箱货单，脚下一顿，赶忙把{amt}两的收条往袖袋里藏，{end}。"
            )
        idx += 1
    return f"# {header}\n\n" + "\n\n".join(paras) + "\n"


def run_node(script: Path, *args: str) -> tuple[int, str, str]:
    assert NODE_BIN is not None
    proc = subprocess.run(
        [NODE_BIN, str(script), *args],
        capture_output=True,
        env=dict(os.environ, PYTHONUTF8="1"),
    )
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


@unittest.skipUnless(NODE_BIN, "未检测到 node，跳过 Node.js 集成测试")
class OhStoryIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.book = Path(self._td.name) / "测试书"
        (self.book / "正文").mkdir(parents=True)
        (self.book / "大纲").mkdir(parents=True)
        (self.book / ".story" / "work").mkdir(parents=True)

    def tearDown(self) -> None:
        self._td.cleanup()

    def test_deslop_scripts_flag_ai_patterns_and_normalize_punctuation(self) -> None:
        slop = self.book / "正文" / "第001章_测试.md"
        slop.write_text(
            "# 第1章 测试\n\n"
            "与其说他在发怒，不如说他在权衡利弊。某种程度上，这正是命运的齿轮开始转动的信号。\n\n"
            "他看着窗外... 心里很乱--\n",
            encoding="utf-8",
        )
        code, out, err = run_node(
            DESLOP_SCRIPTS / "check-ai-patterns.js",
            "--check", "--mode=long", "--json", "--fail-on=review_required", str(slop),
        )
        self.assertEqual(code, 1, f"AI 腔应触发非零退出码: {out} {err}")
        findings = json.loads(out)
        self.assertTrue(len(findings) >= 1)

        code2, _, err2 = run_node(DESLOP_SCRIPTS / "normalize-punctuation.js", "--mode=long", str(slop))
        self.assertEqual(code2, 0, err2)
        cleaned = slop.read_text(encoding="utf-8")
        self.assertIn("……", cleaned)
        self.assertNotIn("...", cleaned)

    def test_degeneration_check_on_clean_and_repeated_chapter(self) -> None:
        ch = self.book / "正文" / "第001章_干净.md"
        ch.write_text(make_clean_chapter("第1章 干净"), encoding="utf-8")
        code, out, err = run_node(
            DESLOP_SCRIPTS / "check-degeneration.js",
            "--check", "--json", "--fail-on=review_required", str(ch),
        )
        self.assertEqual(code, 0, f"{out} {err}")

        rep = self.book / "正文" / "第002章_复读.md"
        rep.write_text(
            "# 第2章 复读\n\n" + "\n\n".join(["林秋按住桌角，茶盏磕出一声脆响，满堂鸦雀无声。"] * 8) + "\n",
            encoding="utf-8",
        )
        code2, out2, _ = run_node(
            DESLOP_SCRIPTS / "check-degeneration.js",
            "--check", "--json", "--fail-on=blocking", str(rep),
        )
        self.assertEqual(code2, 1, f"复读应触发 blocking: {out2}")

    def test_tracking_init_check_draft_commit_and_verify(self) -> None:
        # 1. 准备区间细纲与第 1 章正文
        (self.book / "大纲" / "细纲_第001-010章.md").write_text(
            "## 第 1 章 抢账本\n"
            "- 字数目标：2200\n"
            "- 字数范围：2000-2600\n"
            "- 核心冲突：林秋当众扣住假账本。\n",
            encoding="utf-8",
        )
        (self.book / "正文" / "第001章_抢账本.md").write_text(
            make_clean_chapter("第1章 抢账本"), encoding="utf-8"
        )

        # 2. 初始化追踪状态
        init_json = self.book / ".story" / "work" / "init.json"
        init_json.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "book_title": "测试书",
                    "last_chapter": 0,
                    "context": {
                        "position": {
                            "volume": "第一卷",
                            "volume_start_chapter": 1,
                            "story_time": "景元三年秋",
                            "scene": "前厅",
                        },
                        "long_term_constraints": ["全架空地名官职"],
                        "active_character_names": ["林秋"],
                        "continuity_risks": [],
                        "recent_chapters": [],
                        "next_chapter_commitments": ["第1章当众扣住假账本"],
                    },
                    "character_snapshots": {
                        "林秋": {
                            "identity": "庶女，十六岁",
                            "location": "前厅",
                            "goal": "拿回母亲嫁妆账本",
                            "state": "冷静隐忍",
                            "abilities_resources": ["真账本抄件"],
                            "relationships": ["柳氏：敌对"],
                            "knowledge": ["柳氏做了两套账"],
                            "open_threads": ["追查库房亏空"],
                        }
                    },
                    "foreshadow": [],
                    "timeline_events": [],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        code, out, err = run_node(
            TRACK_SCRIPTS / "tracking_commit.js",
            "init", "--project", str(self.book), "--input", str(init_json),
        )
        self.assertEqual(code, 0, f"init 失败: {out} {err}")
        self.assertTrue((self.book / "追踪" / "_tracking-state.json").is_file())

        # 3. storyctl chapter check（同时验证 storyctl 能正确定位 ../story-deslop/scripts/*.js）
        code, out, err = run_node(
            TRACK_SCRIPTS / "storyctl.js",
            "chapter", "check", "--project", str(self.book), "--chapter", "1",
        )
        self.assertEqual(code, 0, f"chapter check 失败: {out} {err}")
        chk = json.loads(out)
        self.assertNotEqual(chk.get("verdict"), "tool_unavailable", out)
        self.assertEqual(chk.get("tool_errors", []), [], out)

        # 4. 生成草稿并填写 delta + 伏笔 F001 + 双时间线 E001
        code, out, err = run_node(
            TRACK_SCRIPTS / "tracking_commit.js",
            "draft", "--project", str(self.book), "--chapter", "1",
        )
        self.assertEqual(code, 0, f"draft 失败: {out} {err}")
        draft_file = self.book / ".story" / "work" / "第001章" / "tracking.json"
        self.assertTrue(draft_file.is_file())
        draft = json.loads(draft_file.read_text(encoding="utf-8"))
        draft["chapter_title"] = "抢账本"
        draft["delta"] = {
            "result": "林秋当众扣住柳氏的假账本，柳氏当场失态",
            "character_changes": [{"name": "林秋", "change": "夺下前厅账本并亮出抄件"}],
            "foreshadow_changes": [
                {
                    "action": "upsert",
                    "id": "F001",
                    "summary": "账本夹页里藏着城南当铺的暗印",
                    "planted_chapter": 1,
                    "planned_resolution_chapter": 8,
                    "status": "已埋",
                    "importance": "高",
                }
            ],
            "timeline_events": [
                {
                    "action": "upsert",
                    "id": "E001",
                    "story_time": "景元三年秋·午时",
                    "objective_fact": "柳氏暗中典当了原配玉佩",
                    "reader_knowledge": "林秋发现账本里少了三千两，但尚未查明去向",
                    "reveal_status": "部分揭示",
                    "reveal_chapter": 1,
                    "characters": ["林秋", "柳氏"],
                }
            ],
            "constraints": ["三日内须完成对账"],
            "next_chapter_commitments": ["第2章亮出暗印线索"],
        }
        draft["context"] = {
            "position": {
                "volume": "第一卷",
                "volume_start_chapter": 1,
                "story_time": "景元三年秋·午时",
                "scene": "前厅",
            },
            "long_term_constraints": ["全架空地名官职", "三日内须完成对账"],
            "active_character_names": ["林秋"],
            "continuity_risks": [],
        }
        draft["character_snapshots"] = {
            "林秋": {
                "identity": "庶女，十六岁",
                "location": "前厅",
                "goal": "追查暗印与三千两去向",
                "state": "占得上风",
                "abilities_resources": ["真账本抄件", "柳氏假账本"],
                "relationships": ["柳氏：彻底撕破脸"],
                "knowledge": ["柳氏做了两套账", "账本夹页有城南当铺暗印"],
                "open_threads": ["核对城南当铺暗印"],
            }
        }
        draft_file.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")

        # 5. 提交入账（若命中软 review_required 则携带 --ack-all）
        commit_args = [
            "chapter", "commit",
            "--project", str(self.book),
            "--chapter", "1",
            "--input", str(draft_file),
            "--ack-all", "集成测试样本确认",
        ]
        code, out, err = run_node(TRACK_SCRIPTS / "storyctl.js", *commit_args)
        self.assertEqual(code, 0, f"chapter commit 失败: {out} {err}")

        # 6. 校验派生视图与零漂移
        self.assertIn("F001", (self.book / "追踪" / "伏笔.md").read_text(encoding="utf-8"))
        self.assertIn("林秋", (self.book / "追踪" / "上下文.md").read_text(encoding="utf-8"))
        self.assertIn("城南当铺", (self.book / "追踪" / "伏笔.md").read_text(encoding="utf-8"))
        self.assertTrue((self.book / "追踪" / "时间线" / "作者真相.md").is_file())
        self.assertTrue((self.book / "追踪" / "时间线" / "读者已知.md").is_file())

        code, out, err = run_node(
            TRACK_SCRIPTS / "tracking_commit.js",
            "check", "--project", str(self.book), "--strict",
        )
        self.assertEqual(code, 0, f"tracking check --strict 失败: {out} {err}")


if __name__ == "__main__":
    unittest.main()
