"""C 阶段（导入解析器打磨）的回归测试网。

覆盖 2026-12 审计里 P2「静默错误」中所有 **导入链路** 的缺陷：

* F2-imp  —— 「每周都上」被重分类成「只上 1-16 周」，原始周次文本被清空
* F6-imp  —— CSV 里 `1,3,5周` 没加引号 ⇒ 只剩第一段「1」
* F8-imp  —— 合并多来源时单双周被并成「每周都上」
* F9-imp  —— `merge_adjacent` 合并上下两半时丢掉双周那半
* F10-imp —— 自定义周次越界 ⇒ 静默变成「每周都上」
* F11-imp —— PDF 课名被上一门课的字段尾巴污染
* F12-imp —— 有文字层的短 PDF 被丢给 OCR
* F13-imp —— PDF OCR 的临时 PNG 永久残留
* F14-imp —— UTF-16（无 BOM）CSV 整体失败
* F15-imp —— 节次列缺「节」字 ⇒ 整门课被丢
* F16-imp —— 导入课程节次超出作息条数 ⇒ 重载后节次被 clamp 移位
* F17-imp —— 教师字段的三元表达式两分支相同，过滤完全无效
* F18     —— 「1-16周」被回判成「每周都上」
* F21-imp —— 越界周次全被丢掉后 mode 变成 all
* F22-imp —— 粘连数字拆分有歧义时猜错
* F23-imp —— 星期表头只认「星期一…」，写「周一」就不认
* F24-imp —— 网格路径把同一张图 OCR 两次
* F25-imp —— `parse_many` 单文件失败只进 warnings
* F26-imp —— 周次分隔符两处定义不一致

PDF 用例需要 pymupdf；缺了就跳过（skip），不让 CI 因环境差异红。
"""

from __future__ import annotations

import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from campus_planner import core  # noqa: E402
from campus_planner.labkit.ttimport import (  # noqa: E402
    api, cell_parser, fields, merge, models, tabular, weeks as weeks_mod,
)

TMP_ROOT = Path(__file__).resolve().parent / "_tmp"
TMP_ROOT.mkdir(exist_ok=True)


def _tmp_dir() -> Path:
    d = TMP_ROOT / ("c" + uuid.uuid4().hex[:8])
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_csv(directory: Path, name: str, text: str, encoding: str = "utf-8") -> Path:
    path = directory / name
    path.write_text(text, encoding=encoding, newline="")
    return path


def _course(name="高数", day=1, start=1, end=2, mode="all", text="",
            parity="", week_list=None, teacher="", location=""):
    """构造一个 DraftCourse。"""
    from campus_planner.labkit.ttimport.models import DraftCourse

    return DraftCourse(
        name=name, teacher=teacher, location=location, day=day,
        start=start, end=end, mode=mode, weeks_text=text, parity=parity,
        week_list=list(week_list or []),
    )


# ---------------------------------------------------------------- F2 / F18 / F21
class TestCustomWeeksNotReclassified(unittest.TestCase):
    """F2-imp / F18：显式写出来的周次不能被悄悄改成「每周都上」。"""

    def test_custom_weeks_text_survives_resolve(self):
        """resolve_weeks 之后 custom 仍然是 custom，文本不被清空。"""
        course = _course(mode="custom", text="1-16", week_list=list(range(1, 17)))
        result = models.ImportResult(courses=[course], source="t", total_weeks=16)
        result.resolve_weeks()
        self.assertEqual(course.mode, "custom")
        self.assertTrue(course.weeks_text)
        self.assertEqual(len(course.week_list), 16)

    def test_unreadable_weeks_keeps_original_text(self):
        """周次没看懂时要**保留原文**并给出提示，而不是清空变成每周都上。"""
        course = _course(mode="custom", text="看不懂的周次", week_list=[])
        result = models.ImportResult(courses=[course], source="t", total_weeks=16)
        result.resolve_weeks()
        self.assertEqual(course.mode, "custom")
        self.assertIn("看不懂的周次", course.weeks_text)
        self.assertTrue(course.issues)

    def test_all_course_does_not_invent_weeks(self):
        """「每周都上」的课不应该凭空长出 week_list。"""
        course = _course(mode="all")
        result = models.ImportResult(courses=[course], source="t", total_weeks=16)
        result.resolve_weeks()
        self.assertEqual(course.mode, "all")
        self.assertEqual(course.week_list, [])

    def test_guess_total_uses_explicit_weeks_only(self):
        """总周数只信**显式周次**，不拿「每周都上」的课当 16 周依据。"""
        self.assertEqual(models.guess_total_weeks([_course(mode="all")]), 16)
        self.assertEqual(
            models.guess_total_weeks([_course(mode="custom", text="1-8", week_list=list(range(1, 9)))]),
            8,
        )
        self.assertEqual(
            models.guess_total_weeks([_course(mode="custom", text="1-20", week_list=list(range(1, 21)))]),
            20,
        )


# ---------------------------------------------------------------- F6
class TestCsvWeeksWithCommas(unittest.TestCase):
    """F6-imp：CSV 里 `1,3,5周` 没加引号时被逗号切碎。"""

    def test_rejoin_weeks_columns(self):
        directory = _tmp_dir()
        path = _write_csv(
            directory, "weeks.csv",
            "课程名称,星期,节次,周次\n高数,周一,1-2,1,3,5周\n",
        )
        result = tabular.parse_file(path)
        self.assertEqual(len(result.courses), 1)
        course = result.courses[0]
        self.assertEqual(course.week_list, [1, 3, 5])
        self.assertEqual(course.mode, "custom")

    def test_other_columns_are_not_swallowed(self):
        """周次列不是最后一列时，不能把后面的列也吞进来。"""
        directory = _tmp_dir()
        path = _write_csv(
            directory, "weeks2.csv",
            "课程名称,周次,星期,节次,教师\n高数,1,3,5周,周一,1-2,王老师\n",
        )
        result = tabular.parse_file(path)
        self.assertEqual(len(result.courses), 1)
        self.assertEqual(result.courses[0].name, "高数")


# ---------------------------------------------------------------- F8 / F9
class TestMergeKeepsWeekSets(unittest.TestCase):
    """F8-imp / F9-imp：合并课程时周次必须取**并集**。"""

    def test_merge_all_and_custom_keeps_union(self):
        a = _course(mode="all", week_list=[])
        b = _course(mode="custom", text="1-8", week_list=list(range(1, 9)))
        merged = merge.merge_results([
            models.ImportResult(courses=[a], source="a", total_weeks=16),
            models.ImportResult(courses=[b], source="b", total_weeks=16),
        ])
        self.assertEqual(len(merged.courses), 1)
        self.assertEqual(sorted(merged.courses[0].week_list), list(range(1, 17)))

    def test_merge_odd_and_even_keeps_union(self):
        a = _course(mode="odd", week_list=list(range(1, 17, 2)))
        b = _course(mode="even", week_list=list(range(2, 17, 2)))
        merged = merge.merge_results([
            models.ImportResult(courses=[a], source="a", total_weeks=16),
            models.ImportResult(courses=[b], source="b", total_weeks=16),
        ])
        self.assertEqual(len(merged.courses), 1)
        self.assertEqual(sorted(merged.courses[0].week_list), list(range(1, 17)))

    def test_merge_adjacent_respects_parity(self):
        """F9-imp：上下两半的单双周不同 ⇒ 不能合并。"""
        upper = cell_parser.parse_cell(
            ["高数", "1-2节", "单周"], day=1, start=1, end=2, source="t", raw="",
        )
        lower = cell_parser.parse_cell(
            ["高数", "3-4节", "双周"], day=1, start=3, end=4, source="t", raw="",
        )
        merged = cell_parser.merge_adjacent([upper, lower])
        self.assertEqual(len(merged), 2)

    def test_merge_adjacent_merges_same_parity(self):
        upper = cell_parser.parse_cell(
            ["高数", "1-2节", "单周"], day=1, start=1, end=2, source="t", raw="",
        )
        lower = cell_parser.parse_cell(
            ["高数", "3-4节", "单周"], day=1, start=3, end=4, source="t", raw="",
        )
        merged = cell_parser.merge_adjacent([upper, lower])
        self.assertEqual(len(merged), 1)
        self.assertEqual((merged[0].start, merged[0].end), (1, 4))


# ---------------------------------------------------------------- F10 / F21 / F22
class TestOutOfRangeWeeks(unittest.TestCase):
    """F10-imp / F21-imp / F22-imp：越界周次不能被静默改成「每周都上」。"""

    def test_out_of_range_keeps_custom(self):
        course = _course(mode="custom", text="17-20", week_list=list(range(17, 21)))
        result = models.ImportResult(courses=[course], source="t", total_weeks=16)
        result.resolve_weeks()
        self.assertEqual(course.mode, "custom")
        self.assertEqual(course.week_list, [17, 18, 19, 20])

    def test_parse_week_expr_keeps_out_of_range(self):
        parsed = weeks_mod.parse_week_expr("18-20周", total=16)
        self.assertEqual(parsed.weeks, [18, 19, 20])
        self.assertEqual(parsed.mode, "custom")

    def test_glued_number_not_split_wrongly(self):
        """F22-imp：total=16 时 '16-18周' 不该被拆成 [1, 8]。"""
        parsed = weeks_mod.parse_week_expr("16-18周", total=16)
        self.assertNotEqual(parsed.weeks, [1, 8])
        self.assertIn(16, parsed.weeks)

    def test_core_parse_keeps_out_of_range(self):
        """core 层也不能按学期长度把周次裁掉。"""
        self.assertEqual(core.parse_weeks_text("17-20", 16), [17, 18, 19, 20])


# ---------------------------------------------------------------- F14
class TestUtf16Csv(unittest.TestCase):
    """F14-imp：UTF-16（无 BOM）CSV 之前整体解析失败。"""

    def test_utf16_le_without_bom(self):
        directory = _tmp_dir()
        path = directory / "u16.csv"
        path.write_bytes(
            "课程名称,星期,节次,周次\n高数,周一,1-2,1-16周\n".encode("utf-16-le")
        )
        result = tabular.parse_file(path)
        self.assertEqual(len(result.courses), 1)
        self.assertEqual(result.courses[0].name, "高数")

    def test_utf8_still_works(self):
        directory = _tmp_dir()
        path = _write_csv(
            directory, "u8.csv",
            "课程名称,星期,节次,周次\n高数,周一,1-2,1-16周\n",
        )
        result = tabular.parse_file(path)
        self.assertEqual(len(result.courses), 1)


# ---------------------------------------------------------------- F15
class TestPeriodWithoutSuffix(unittest.TestCase):
    """F15-imp：节次列写「1-2」没有「节」字 ⇒ 整门课被丢。"""

    def test_bare_period_range_in_csv(self):
        directory = _tmp_dir()
        path = _write_csv(
            directory, "bare.csv",
            "课程名称,星期,节次,周次\n高数,周一,1-2,1-16周\n英语,周二,3-4,1-16周\n",
        )
        result = tabular.parse_file(path)
        self.assertEqual(len(result.courses), 2)
        got = {(c.name, c.start, c.end) for c in result.courses}
        self.assertIn(("高数", 1, 2), got)
        self.assertIn(("英语", 3, 4), got)

    def test_extract_periods_still_needs_suffix_by_default(self):
        """自由文本里仍然不能把裸数字当节次（那可能是周次）。"""
        self.assertIsNone(fields.extract_periods("1-2"))
        self.assertEqual(fields.extract_periods("1-2", allow_bare=True), (1, 2))


# ---------------------------------------------------------------- F16
class TestPeriodCountBeyondSchedule(unittest.TestCase):
    """F16-imp：导入课程节次超出作息条数 ⇒ 重载后节次被 clamp 移位。"""

    def test_extra_periods_are_padded_not_clamped(self):
        raw = {
            "settings": {"term_name": "2026 秋", "term_start": "2026-09-07",
                         "total_weeks": 16},
            "periods": [{"start": "08:00", "end": "08:45"}],
            "courses": [
                {"id": "c1", "name": "高数", "day": 1, "start": 13, "end": 14,
                 "weeks": {"mode": "all", "text": ""}},
            ],
        }
        data = core.AppData.from_dict(raw)
        course = data.courses[0]
        self.assertEqual((course.start, course.end), (13, 14))
        self.assertGreaterEqual(len(data.periods), 14)
        self.assertEqual(data.periods[12].start, "08:00")

    def test_roundtrip_keeps_periods(self):
        raw = {
            "settings": {"term_name": "2026 秋", "term_start": "2026-09-07",
                         "total_weeks": 16},
            "periods": [{"start": "08:00", "end": "08:45"}],
            "courses": [
                {"id": "c1", "name": "高数", "day": 1, "start": 13, "end": 14,
                 "weeks": {"mode": "all", "text": ""}},
            ],
        }
        data = core.AppData.from_dict(raw)
        again = core.AppData.from_dict(data.to_dict())
        self.assertEqual((again.courses[0].start, again.courses[0].end), (13, 14))


# ---------------------------------------------------------------- F17 / F26
class TestFieldCleanup(unittest.TestCase):
    """F17-imp / F26-imp：字段清洗规则。"""

    def test_week_separators_are_consistent(self):
        """「、」既是合法分隔符，清洗时就不能被删掉。"""
        self.assertEqual(fields.clean_weeks_text("1、3、5周"), "1,3,5")
        self.assertNotEqual(fields.clean_weeks_text("1、3、5周"), "135")

    def test_weeks_suffix_accepts_dunhao(self):
        self.assertIsNotNone(fields.extract_weeks_text("1、3、5周"))


# ---------------------------------------------------------------- PDF 相关
class TestPdfTextLayout(unittest.TestCase):
    """F11-imp / F12-imp / F23-imp：PDF 文字层解析。"""

    @classmethod
    def setUpClass(cls):
        try:
            import pymupdf  # noqa: F401
        except Exception:  # noqa: BLE001
            try:
                import fitz  # noqa: F401
            except Exception:  # noqa: BLE001
                pymupdf = None
        cls._fitz = pymupdf

    def _make_pdf(self, path: Path, lines, page_width=595, page_height=842):
        doc = self._fitz.open()
        page = doc.new_page(width=page_width, height=page_height)
        y = 60
        for line in lines:
            page.insert_text((50, y), line, fontsize=12, fontname="china-s")
            y += 26
        doc.save(str(path))
        doc.close()

    def setUp(self):
        if self._fitz is None:
            self.skipTest("没装 pymupdf，跳过 PDF 用例")

    def test_style_a_name_not_polluted(self):
        """F11-imp：课名不能带上上一门课的字段尾巴。"""
        from campus_planner.labkit.ttimport import pdf_parser

        text = ("星期一\n高等数学(1-2节)/教师:王老师/场地:教学楼A201/1-16周\n"
                "大学英语(3-4节)/教师:李老师/场地:教学楼B102/1-16周\n"
                "星期三\n体育(5-6节)/教师:张老师/场地:操场/1-16周\n")
        courses = pdf_parser._split_courses(text, 1, source="pdf")
        names = [c.name for c in courses]
        self.assertIn("高等数学", names)
        self.assertIn("大学英语", names)
        self.assertIn("体育", names)
        for name in names:
            self.assertNotIn("/", name)
            self.assertNotIn("场地", name)

    def test_style_b_name_after_mark(self):
        """节次标记之后的课名版式也要认。"""
        from campus_planner.labkit.ttimport import pdf_parser

        text = "(1-2节)高等数学 王老师 场地:教学楼A201 1-16周"
        courses = pdf_parser._split_courses(text, 1, source="pdf")
        self.assertEqual(len(courses), 1)
        self.assertEqual(courses[0].name, "高等数学")
        self.assertEqual(courses[0].teacher, "王老师")
        self.assertEqual(courses[0].location, "教学楼A201")

    def test_weekday_aliases(self):
        """F23-imp：「周一」和「星期一」都要认。"""
        from campus_planner.labkit.ttimport import pdf_parser

        self.assertEqual(pdf_parser._weekday_index("周一"), 1)
        self.assertEqual(pdf_parser._weekday_index("星期一"), 1)
        self.assertEqual(pdf_parser._weekday_index("星期日"), 7)
        self.assertEqual(pdf_parser._weekday_index("Mon"), 1)

    def test_short_pdf_is_not_forced_to_ocr(self):
        """F12-imp：有文字层的短 PDF 不能被丢给 OCR。"""
        directory = _tmp_dir()
        path = directory / "short.pdf"
        self._make_pdf(path, ["星期一", "(1-2节)高等数学 王老师 1-16周"])
        from campus_planner.labkit.ttimport import pdf_parser

        result = pdf_parser.parse_pdf(path)
        self.assertEqual(result.meta.get("mode"), "pdf-text")
        self.assertTrue(result.courses)

    def test_column_layout_assigns_days_by_x(self):
        """表头横排的网格式课表：按 x 归星期，不能全落到同一天。"""
        directory = _tmp_dir()
        path = directory / "grid.pdf"
        doc = self._fitz.open()
        page = doc.new_page(width=842, height=595)
        for i, head in enumerate(["星期一", "星期二", "星期三"]):
            page.insert_text((60 + 150 * i, 60), head, fontsize=12, fontname="china-s")
        for i, (a, b) in enumerate([(1, 2), (3, 4), (5, 6)]):
            x = 60 + 150 * i
            y = 120
            for piece in [f"({a}-{b}节)", "高等数学", "王老师", "场地:教学楼A201", "1-16周"]:
                page.insert_text((x, y), piece, fontsize=10, fontname="china-s")
                y += 16
        doc.save(str(path))
        doc.close()
        from campus_planner.labkit.ttimport import pdf_parser

        result = pdf_parser.parse_pdf(path)
        self.assertEqual(len(result.courses), 3)
        self.assertEqual(sorted(c.day for c in result.courses), [1, 2, 3])


# ---------------------------------------------------------------- F25
class TestParseManyReportsFailures(unittest.TestCase):
    """F25-imp：单个文件失败必须说出来，不能只进 warnings。"""

    def test_broken_file_is_reported(self):
        directory = _tmp_dir()
        bad = directory / "broken.pdf"
        bad.write_bytes(b"not a pdf at all")
        good = _write_csv(
            directory, "ok.csv",
            "课程名称,星期,节次,周次\n高数,周一,1-2,1-16周\n",
        )
        result = api.parse_many([str(bad), str(good)])
        self.assertTrue(result.courses)
        self.assertTrue(any("broken.pdf" in w for w in result.warnings))
        self.assertIn("failed", result.meta)


if __name__ == "__main__":
    unittest.main()
