"""回归测试：主程序数据层（core.py）。

这里守的是 B 阶段修掉的两条真 bug，以及它们牵连到的行为：

* **BUG#1 周次解析两套实现**：core.parse_weeks_text 是自己写的一套正则，
  只认纯数字和纯 ``a-b``。于是「1-8周」（多个「周」字）、「第三至八周」
  （中文数字）、「单周/双周」全都解析不出来；上层再把「解析不出来」当成
  「这门课每周都上」，于是一门只上 8 周的课变成整学期每周都上。
  现在 core 必须和导入层共用同一套解析器（labkit.ttimport.weeks）。
* **BUG#2 开学日没有归一到周一**：学期第一周必须从周一开始，否则
  date_of_week_day 算出来的日期整体错位，课表的星期跟着错。
  界面侧（设置页）一直会归一，只有读档这条路径不归一。

只要有人把周次解析改回独立实现，或者把 monday_of 归一删掉，
这里的用例就会红。
"""
from __future__ import annotations

import unittest
from datetime import date

from campus_planner import core


class TestParseWeeksText(unittest.TestCase):
    """BUG#1：core 的周次解析必须认得导入层认得的写法。"""

    def test_plain_ranges_and_singles(self):
        self.assertEqual(core.parse_weeks_text("1-8,10-16", 18),
                         [1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 16])
        self.assertEqual(core.parse_weeks_text("1、3、5", 18), [1, 3, 5])
        self.assertEqual(core.parse_weeks_text("1-8", 18), [1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(core.parse_weeks_text("5", 18), [5])

    def test_suffix_zhou_is_accepted(self):
        """「1-16周」带个「周」字，早年解析为空 ⇒ 整门课变成每周都上。"""
        self.assertEqual(core.parse_weeks_text("1-16周", 18), list(range(1, 17)))

    def test_chinese_numbers_accepted(self):
        """「第三至八周」这种中文数字必须能解析。"""
        self.assertEqual(core.parse_weeks_text("第三至八周", 18),
                         [3, 4, 5, 6, 7, 8])

    def test_parity_words_accepted(self):
        """「单周/双周」要能展开成奇数周/偶数周。"""
        self.assertEqual(core.parse_weeks_text("单周", 18),
                         [1, 3, 5, 7, 9, 11, 13, 15, 17])
        self.assertEqual(core.parse_weeks_text("双周", 18),
                         [2, 4, 6, 8, 10, 12, 14, 16, 18])

    def test_empty_and_out_of_range(self):
        self.assertEqual(core.parse_weeks_text("", 18), [])
        self.assertEqual(core.parse_weeks_text("   ", 18), [])
        # 超出学期长度的周次**不能被裁掉**：裁掉后上层会把「空集」当成
        # 「没有周次信息」，这门课就静默变成整学期每周都上（F10-imp）。
        # 正确做法是保留周次，让它这学期不显示。
        self.assertEqual(core.parse_weeks_text("20-22", 18), [20, 21, 22])
        self.assertEqual(core.parse_weeks_text("17-20", 16), [17, 18, 19, 20])

    def test_matches_import_layer(self):
        """core 和导入层必须给出同一份周次集合。"""
        from campus_planner.labkit.ttimport import weeks as weeks_mod

        for text in ("1-16周", "1-8,10-16", "1、3、5", "第三至八周", "单周"):
            with self.subTest(text=text):
                self.assertEqual(
                    core.parse_weeks_text(text, 18),
                    sorted(weeks_mod.parse_week_expr(text, total=18).weeks),
                )


class TestWeekSpecSurvivesRealText(unittest.TestCase):
    """周次文本解析不出来时，绝不能静默变成「每周都上」。"""

    def test_custom_weeks_text_is_kept(self):
        spec = core.WeekSpec("custom", "1-16周")
        self.assertEqual(sorted(core.expand_weeks(spec, 18)), list(range(1, 17)))
        self.assertEqual(core.weeks_label(spec, 18), "1-16 周")

    def test_single_course_not_all_week(self):
        """一门只上 8 周的课，导入后不能变成 16 周都上。"""
        course = core.Course(
            core.new_id("c"), "高数", day=1, start=1, end=2,
            weeks=core.WeekSpec("custom", "1-8周"),
        )
        self.assertEqual(sorted(core.expand_weeks(course.weeks, 18)), list(range(1, 9)))

    def test_course_from_dict_keeps_custom_weeks(self):
        """从 JSON 读回的课程，周次带「周」字时不能被悄悄改成 all。"""
        raw = {
            "settings": {"term_start": "2026-09-07", "total_weeks": 18},
            "periods": [],
            "courses": [
                {"id": "c1", "name": "高数", "day": 1, "start": 1, "end": 2,
                 "weeks": {"mode": "custom", "text": "1-8周"}},
            ],
            "exams": [],
            "tasks": [],
        }
        data = core.AppData.from_dict(raw)
        self.assertEqual(data.courses[0].weeks.mode, "custom")
        self.assertEqual(sorted(core.expand_weeks(data.courses[0].weeks, 18)),
                         list(range(1, 9)))

    def test_weeks_label_single_and_double(self):
        self.assertEqual(core.weeks_label(core.WeekSpec("odd", ""), 18), "单周")
        self.assertEqual(core.weeks_label(core.WeekSpec("even", ""), 18), "双周")
        self.assertEqual(core.weeks_label(core.WeekSpec("all", ""), 18), "1-18 周")


class TestTermStartNormalised(unittest.TestCase):
    """BUG#2：开学日必须归一到周一。"""

    def test_from_dict_normalises_to_monday(self):
        raw = {
            "settings": {"term_start": "2026-09-10", "total_weeks": 18},
            "periods": [], "courses": [], "exams": [], "tasks": [],
        }
        data = core.AppData.from_dict(raw)
        self.assertEqual(data.settings.term_start, date(2026, 9, 7))
        self.assertEqual(data.settings.term_start.weekday(), 0)

    def test_date_of_week_day_accepts_any_day(self):
        """开学日写成周四，日期也必须按同一周算，不能错位一天。"""
        monday = date(2026, 9, 7)
        for term_start in (date(2026, 9, 7), date(2026, 9, 10),
                           date(2026, 9, 13)):
            with self.subTest(term_start=term_start):
                self.assertEqual(core.date_of_week_day(term_start, 1, 1), monday)
                self.assertEqual(core.date_of_week_day(term_start, 3, 7),
                                 date(2026, 9, 27))

    def test_current_week_uses_monday_anchor(self):
        monday = date(2026, 9, 7)
        for term_start in (monday, date(2026, 9, 10)):
            with self.subTest(term_start=term_start):
                self.assertEqual(core.current_week(term_start, 18, monday), 1)
                self.assertEqual(core.current_week(term_start, 18,
                                                   date(2026, 9, 13)), 1)
                self.assertEqual(core.current_week(term_start, 18,
                                                   date(2026, 9, 14)), 2)

    def test_bad_term_start_falls_back_to_monday(self):
        raw = {"settings": {"term_start": "nope"}, "periods": [],
               "courses": [], "exams": [], "tasks": []}
        data = core.AppData.from_dict(raw)
        self.assertEqual(data.settings.term_start.weekday(), 0)


if __name__ == "__main__":
    unittest.main()
