# -*- coding: utf-8 -*-
"""Probe 27: 界面上用户手动把「学期总周数」改成 20，识别完成后是否被解析结果覆盖回 16。"""
import sys, os, pathlib
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from campus_planner.labkit.ui.import_page import ImportPage
from campus_planner.labkit.ui.kit import Kit
from campus_planner.labkit.ttimport import api

TMP = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))
p = TMP / "spin.csv"
p.write_text("课程名称,星期,节次,周次\n高数,周一,1-2节,1-16周\n", encoding="utf-8")

page = ImportPage(Kit())
page.total_spin.setValue(20)          # 用户先设成 20 周
print("   用户设置的学期周数 =", page.total_spin.value())

res = api.parse_file(p)
page._set_result(res)                # 识别完成
print("   识别后 total_spin =", page.total_spin.value())
print("   result.total_weeks =", res.total_weeks)
print("   课程周次:", [(c.name, c.mode, c.weeks_text, c.week_list) for c in res.courses])

payload = {}
def _on_applied(p):
    payload.update(p)
page.applied.connect(_on_applied)
page.on_apply()
print("   on_apply 发出的 total_weeks =", payload.get("total_weeks"))
page.deleteLater()
