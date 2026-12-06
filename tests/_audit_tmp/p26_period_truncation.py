# -*- coding: utf-8 -*-
"""Probe 26: 导入的作息在保存/重载后被截断丢失（core._periods_from_list 只取前 16 条）"""
import sys, os, pathlib, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from campus_planner import core, schedule_import

data = core.blank_data()
print("用户原有作息:", len(data.periods))
imported = [{"start": f"{7 + (i+1)//60:02d}:{(i+1)%60:02d}", "end": f"{7 + (i+1)//60:02d}:{(i+1)%60+40:02d}"}
            for i in range(8)]
schedule_import.apply_import(data, {"courses": [], "periods": imported, "total_weeks": 0})
print("导入后内存里的作息数:", len(data.periods))
raw = data.to_dict()
print("落盘 JSON 里的作息条数:", len(raw["periods"]))
reloaded = core.AppData.from_dict(raw)
print("重载后作息数:", len(reloaded.periods))
print("重载后最后 4 条:", [(p.start, p.end) for p in reloaded.periods[-4:]])
print("导入的第 5..8 条原值:", imported[4:])
print("-> 导入的作息在重载后只剩前 4 条，其余被 _periods_from_list 的 [:16] 截断")
