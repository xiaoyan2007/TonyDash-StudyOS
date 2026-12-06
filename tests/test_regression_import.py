"""课表导入链路的回归测试网。

这些用例全部来自 2026-12 的全量审计：每一节 docstring 里写明了
「当年坏在哪、现在必须保证什么」，防止有人把修复改回去。

覆盖的缺陷编号：

* A2 / F1-imp —— 学期总周数在导入链路上被截断，用户手输的 20 周被盖回 16 周
* A3 / F3-imp —— 同名同节次但周次不同的两门课，第二门被当成重复丢掉
* A4 / F4-imp —— 导入的作息被追加到表尾，课程显示成完全错误的时间
* A5 / F5-imp —— 「1、3、5周」里的顿号被当噪声删掉，整门课静默变成每周都上
* A6 / F7-imp —— 课表格的星期列整体右移一天（周一的内容记到周二）
* F8-imp —— 合并同���课程时周次被取交集 / 覆盖而不是并集
* F18 —— 「1-16周」被回判成「每周都上」，学期一改长课程就被放大
"""

from __future__ import annotations

import shutil
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from campus_planner import core, schedule_import  # noqa: E402
from campus_planner.labkit.ttimport import (  # noqa: E402
    api, fields, merge, models, tabular, text_parser,
)

TMP_ROOT = Path(__file__).resolve().parent / "_tmp"
TMP_ROOT.mkdir(exist_ok=True)


def _tmp_dir() -> Path:
    d = TMP_ROOT / ("r" + uuid.uuid4().hex[:8])
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_csv(directory: Path, name: str, text: str, encoding: str = "utf-8") -> Path:
    path = directory / name
    path.write_text(text, encoding=encoding, newline="")
    return path


def _course_kwargs(name="高数", day=1, start=1, end=2, weeks=None, teacher="", location=""):
    return {
        "name": name,
        "teacher": teacher,
        "location": location,
        "day": day,
        "start": start,
        "end": end,
        "weeks": weeks or {"mode": "all", "text": ""},
        "color": 1,
        "note": "",
    }


class TestTotalWeeksChain(unittest.TestCase):
    """A2 / F1-imp：学期总周数必须原样传到结果里。"""

    def setUp(self):
        self.dir = _tmp_dir()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_parse_file_carries_total(self):
        path = _write_csv(self.dir, "a.csv", "课程名称,星期,节次,周次\n高数,周一,1-2节,1-16周\n")
        result = api.parse_file(path, total=20)
        self.assertEqual(result.total_weeks, 20)

    def test_tabular_parse_file_carries_total(self):
        path = _write_csv(self.dir, "b.csv", "课程名称,星期,节次,周次\n高数,周一,1-2节,1-16周\n")
        self.assertEqual(tabular.parse_file(path, total=20).total_weeks, 20)

    def test_text_parser_carries_total(self):
        result = text_parser.parse_text("高数\t周一\t1-2节\t1-16周", total=20)
        self.assertEqual(result.total_weeks, 20)

    def test_parse_clipboard_carries_total(self):
        result = api.parse_clipboard("高数\t周一\t1-2节\t1-16周", total=20)
        self.assertEqual(result.total_weeks, 20)

    def test_total_zero_is_left_to_guessing(self):
        """total=0 表示「用户没填」，此时才允许推断，别硬塞 16。"""
        path = _write_csv(self.dir, "c.csv", "课程名称,星期,节次,周次\n高数,周一,1-2节,1-8周\n")
        result = api.parse_file(path, total=0)
        self.assertEqual(result.total_weeks, 8)

    def test_guess_total_weeks_uses_explicit_weeks_only(self):
        """推断学期长度时只能看「写出来的周次」，不能拿「每周都上」当 16 周。"""
        all_course = models.DraftCourse(name="a", mode="all")
        self.assertEqual(models.guess_total_weeks([all_course]), 16)
        explicit = models.DraftCourse(name="b", mode="custom", weeks_text="1-8",
                                      week_list=list(range(1, 9)))
        self.assertEqual(models.guess_total_weeks([explicit]), 8)
        both = models.DraftCourse(name="c", mode="custom", weeks_text="1-20",
                                  week_list=list(range(1, 21)))
        self.assertEqual(models.guess_total_weeks([both]), 20)

    def test_apply_total_ignores_non_positive(self):
        result = models.ImportResult()
        models.apply_total(result, 0)
        self.assertEqual(result.total_weeks, 0)
        models.apply_total(result, 18)
        self.assertEqual(result.total_weeks, 18)

    def test_apply_import_does_not_shrink_semester(self):
        """用户已经设了 20 周学期，导入结果只说 16 周 —— 不能把学期缩回去。"""
        data = core.AppData()
        data.settings.total_weeks = 20
        added = schedule_import.apply_import(data, {
            "courses": [_course_kwargs()],
            "periods": [],
            "total_weeks": 16,
        })
        self.assertEqual(added, 1)
        self.assertEqual(data.settings.total_weeks, 20)

    def test_apply_import_can_extend_semester(self):
        """反过来：导入结果比用户设置长时，应当采纳更长的那个。"""
        data = core.AppData()
        data.settings.total_weeks = 16
        schedule_import.apply_import(data, {
            "courses": [_course_kwargs()],
            "periods": [],
            "total_weeks": 20,
        })
        self.assertEqual(data.settings.total_weeks, 20)


class TestCustomWeeksSurvive(unittest.TestCase):
    """F18 / BUG#1 放大点：「1-16周」不能被回判成「每周都上」。"""

    def test_range_stays_custom(self):
        result = api.parse_clipboard("高数\t周一\t1-2节\t1-16周", total=20)
        self.assertEqual(len(result.courses), 1)
        course = result.courses[0]
        self.assertEqual(course.mode, "custom")
        self.assertEqual(course.weeks_text, "1-16")

    def test_range_is_not_widened_to_whole_semester(self):
        """学期改成 20 周后，「1-16周」仍然是 1-16 周，不是 1-20 周。"""
        result = api.parse_clipboard("高数\t周一\t1-2节\t1-16周", total=20)
        course = result.courses[0]
        self.assertNotIn(17, course.week_list)
        self.assertNotIn(20, course.week_list)
        self.assertEqual(max(course.week_list), 16)

    def test_to_core_kwargs_keeps_custom_text(self):
        course = models.DraftCourse(name="高数", mode="custom", weeks_text="1-16",
                                    week_list=list(range(1, 17)))
        kwargs = course.to_core_kwargs()
        self.assertEqual(kwargs["weeks"]["mode"], "custom")
        self.assertEqual(kwargs["weeks"]["text"], "1-16")


class TestDuplicateKeyIncludesWeeks(unittest.TestCase):
    """A3 / F3-imp：同名同节次但周次不同 = 两门不同的课。"""

    def test_second_half_not_dropped(self):
        data = core.AppData()
        data.settings.total_weeks = 16
        first = _course_kwargs(weeks={"mode": "custom", "text": "1-8"})
        second = _course_kwargs(weeks={"mode": "custom", "text": "9-16"})
        added = schedule_import.apply_import(data, {
            "courses": [first], "periods": [], "total_weeks": 16,
        })
        added += schedule_import.apply_import(data, {
            "courses": [second], "periods": [], "total_weeks": 16,
        })
        self.assertEqual(added, 2)
        self.assertEqual(len(data.courses), 2)

    def test_same_course_still_deduped(self):
        data = core.AppData()
        payload = {"courses": [_course_kwargs()], "periods": [], "total_weeks": 18}
        schedule_import.apply_import(data, payload)
        schedule_import.apply_import(data, payload)
        self.assertEqual(len(data.courses), 1)

    def test_existing_course_gets_teacher_filled_in(self):
        data = core.AppData()
        schedule_import.apply_import(data, {
            "courses": [_course_kwargs()], "periods": [], "total_weeks": 18,
        })
        schedule_import.apply_import(data, {
            "courses": [_course_kwargs(teacher="王老师", location="教三 201")],
            "periods": [], "total_weeks": 18,
        })
        self.assertEqual(len(data.courses), 1)
        self.assertEqual(data.courses[0].teacher, "王老师")
        self.assertEqual(data.courses[0].location, "教三 201")


class TestPeriodAlignment(unittest.TestCase):
    """A4 / F4-imp：作息按「第几节」落位，不是追加到表尾。"""

    def test_period_slot_positions_are_respected(self):
        data = core.AppData()
        data.periods = [core.Period("08:00", "08:45") for _ in range(12)]
        schedule_import._apply_periods(data, [
            {"start": "19:00", "end": "19:40", "period": 13},
            {"start": "19:50", "end": "20:30", "period": 14},
        ])
        self.assertEqual(data.periods[12].start, "19:00")
        self.assertEqual(data.periods[13].end, "20:30")

    def test_course_time_text_uses_imported_period(self):
        data = core.AppData()
        data.periods = [core.Period("08:00", "08:45") for _ in range(12)]
        schedule_import.apply_import(data, {
            "courses": [_course_kwargs(start=13, end=14)],
            "periods": [{"start": "19:00", "end": "19:40", "period": 13},
                        {"start": "19:50", "end": "20:30", "period": 14}],
            "total_weeks": 18,
        })
        course = data.courses[0]
        self.assertEqual(course.time_text(data.periods), "19:00–20:30")

    def test_periods_without_index_are_appended(self):
        data = core.AppData()
        data.periods = [core.Period("08:00", "08:45")]
        schedule_import._apply_periods(data, [{"start": "19:00", "end": "19:40"}])
        self.assertEqual(len(data.periods), 2)
        self.assertEqual(data.periods[1].start, "19:00")

    def test_build_periods_keeps_slot_index(self):
        """api.build_periods 必须带上节次序号，否则导入页无法还原作息位置。"""
        result = models.ImportResult(periods=[
            {"period": 13, "start": "19:00", "end": "19:40",
             "startMinute": 1140, "endMinute": 1180},
        ])
        built = api.build_periods(result)
        self.assertEqual(built[0]["period"], 13)
        self.assertEqual(built[0]["start"], "19:00")


class TestWeekSeparators(unittest.TestCase):
    """A5 / F5-imp：顿号 / 点是**分隔符**，不是噪声。"""

    def test_clean_weeks_text_keeps_dunhao(self):
        self.assertEqual(fields.clean_weeks_text("1、3、5周"), "1,3,5")
        self.assertEqual(fields.clean_weeks_text("1.3.5周"), "1,3,5")
        self.assertEqual(fields.clean_weeks_text("10-12,14-16周"), "10-12,14-16")

    def test_dunhao_csv_is_not_collapsed_into_one_number(self):
        """旧实现会把「1、3、5」压成「135」→ 第 135 周越界 → 整门课变成每周都上。"""
        self.assertNotEqual(fields.clean_weeks_text("1、3、5周"), "135")

    def test_dunhao_csv_keeps_three_weeks(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "d.csv"
            path.write_text("课程名称,星期,节次,周次\n体育,周一,1-2节,1、3、5周\n",
                            encoding="utf-8", newline="")
            result = tabular.parse_file(path)
        self.assertEqual(len(result.courses), 1)
        course = result.courses[0]
        self.assertEqual(course.mode, "custom")
        self.assertEqual(course.week_list, [1, 3, 5])


class TestWeekdayColumnAlignment(unittest.TestCase):
    """A6 / F7-imp：课表格的星期不能整体右移一天。"""

    def setUp(self):
        self.dir = _tmp_dir()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_grid_with_leading_period_column(self):
        path = _write_csv(self.dir, "g1.csv",
                          "节次,周一,周二,周三,周四,周五\n"
                          "1-2节,高数,英语,体育,思政\n")
        result = tabular.parse_file(path)
        by_name = {c.name: c.day for c in result.courses}
        self.assertEqual(by_name.get("高数"), 1)
        self.assertEqual(by_name.get("英语"), 2)
        self.assertEqual(by_name.get("体育"), 3)
        self.assertEqual(by_name.get("思政"), 4)

    def test_grid_without_leading_period_column(self):
        path = _write_csv(self.dir, "g2.csv",
                          "周一,周二,周三,周四,周五\n"
                          "1-2节,高数,英语,体育,思政\n")
        result = tabular.parse_file(path)
        by_name = {c.name: c.day for c in result.courses}
        self.assertEqual(by_name.get("高数"), 1)
        self.assertEqual(by_name.get("英语"), 2)

    def test_pasted_matrix_with_leading_period_column(self):
        result = text_parser.parse_text(
            "节次\t周一\t周二\t周三\n1-2节\t高数\t英语\t体育\n", source="paste")
        by_name = {c.name: c.day for c in result.courses}
        self.assertEqual(by_name.get("高数"), 1)
        self.assertEqual(by_name.get("英语"), 2)
        self.assertEqual(by_name.get("体育"), 3)

    def test_pasted_matrix_without_leading_period_column(self):
        result = text_parser.parse_text(
            "周一\t周二\t周三\n1-2节\t高数\t英语\t体育\n", source="paste")
        by_name = {c.name: c.day for c in result.courses}
        self.assertEqual(by_name.get("高数"), 1)
        self.assertEqual(by_name.get("英语"), 2)


class TestMergeWeekUnion(unittest.TestCase):
    """F8-imp：合并同节次同名课程时，周次要取**并集**。"""

    def test_all_plus_custom_keeps_every_week(self):
        a = models.ImportResult(total_weeks=16, courses=[
            models.DraftCourse(name="高数", day=1, start=1, end=2, mode="all")])
        b = models.ImportResult(total_weeks=16, courses=[
            models.DraftCourse(name="高数", day=1, start=1, end=2, mode="custom",
                               weeks_text="1-8", week_list=list(range(1, 9)))])
        merged = merge.merge_results([a, b])
        self.assertEqual(len(merged.courses), 1)
        self.assertEqual(sorted(merged.courses[0].week_list), list(range(1, 17)))

    def test_odd_plus_even_becomes_all(self):
        a = models.ImportResult(total_weeks=16, courses=[
            models.DraftCourse(name="高数", day=1, start=1, end=2, mode="odd")])
        b = models.ImportResult(total_weeks=16, courses=[
            models.DraftCourse(name="高数", day=1, start=1, end=2, mode="even")])
        merged = merge.merge_results([a, b])
        self.assertEqual(len(merged.courses), 1)
        self.assertEqual(sorted(merged.courses[0].week_list), list(range(1, 17)))


if __name__ == "__main__":
    unittest.main()
