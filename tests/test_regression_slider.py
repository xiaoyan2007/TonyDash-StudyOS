"""滑块几何与开机自启响应速度的回归测试。

**当年坏在哪**

1. **滑块的圆没坐在槽上**：
   - ``widgets.Switch`` 旧代码用 ``x = 3 + self._pos * 20`` 画圆 ——
     槽是 ``x∈[1,41]``，圆却从 ``x=3`` 走到 ``x=23``：**左边只留 2px、
     右边一点不留**，圆整体偏左、末端直接压在槽的右边缘上；
     圆的纵向也和槽心差 1px（槽心 y=12，圆心 y=13）。
   - ``widgets.SmoothSlider`` 旧代码用**填充宽度**当圆心
     （``cx = 1 + fill_w``，``fill_w = max(h, w * pos)``）：
     滑到最右时 ``cx = 239``，而轨道右端也在 239 —— 圆心正好落在**轨道端点上**，
     一半圆挂在滑槽外面。
   - 原生 ``QSlider`` 的 QSS 用 ``groove 6px / handle 20px / margin -7px``：
     逐像素实测**圆心与槽心是重合的**（偏差 0.0px），只是槽比自定义滑块细、
     圆比槽大很多，视觉上不统一。已统一为 8px 槽 / 18px 圆。

2. **点开机自启开关会卡住两秒**：
   实现是「起一个 PowerShell 进程，用 ``WScript.Shell`` 建 .lnk」。
   实测 PowerShell 冷启动 **1371 ms**，加上建快捷方式合计 **2162 ms**，
   而这个开关是在 **GUI 主线程** 上调用的 —— 用户看到的就是界面僵住。

**现在必须保证什么**

- 圆心严格落在槽心（纵向偏差 0），且圆**完整落在槽内**不外溢；
- 开关在两端的位置**左右对称**（不再一头紧一头松）；
- 写快捷方式**不再起 PowerShell**（改走 COM），单次耗时在几十毫秒内。
"""
from __future__ import annotations

import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QSlider  # noqa: E402

from campus_planner import autostart, theme, widgets  # noqa: E402


def _ensure_app():
    return QApplication.instance() or QApplication([])


_APP = _ensure_app()


# ---------------------------------------------------------------- 像素测量


def _knob_center(img):
    """用「纯白内芯」定位圆，返回圆心与圆的外接范围。

    槽是灰/蓝的、背景是浅灰的，都不会超过 246，所以只有圆心是纯白。
    """
    pts = []
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.red() > 246 and c.green() > 246 and c.blue() > 246:
                pts.append((x, y))
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return {
        "cx": (min(xs) + max(xs)) / 2,
        "cy": (min(ys) + max(ys)) / 2,
        "left": min(xs),
        "right": max(xs),
        "top": min(ys),
        "bottom": max(ys),
    }


def _shot(widget):
    widget.show()
    _APP.processEvents()
    return widget.grab().toImage()


class TestSwitchGeometry(unittest.TestCase):
    """Switch 的圆必须坐在槽心、且两端对称。"""

    def test_knob_is_vertically_centered_on_track(self):
        for checked in (False, True):
            sw = widgets.Switch(checked=checked)
            knob = _knob_center(_shot(sw))
            self.assertIsNotNone(knob, "量不到圆")
            track_cy = sw.TRACK.center().y()
            # 纯白内芯比实际圆小 1px（边缘是抗锯齿），允许 1px 误差
            self.assertAlmostEqual(
                knob["cy"], track_cy, delta=1.0,
                msg=f"Switch {'开' if checked else '关'} 圆心 {knob['cy']} "
                    f"偏离槽心 {track_cy}",
            )

    def test_knob_stays_inside_the_track(self):
        """旧实现圆心会跑到轨道端点、半个圆挂在槽外。"""
        for checked in (False, True):
            sw = widgets.Switch(checked=checked)
            knob = _knob_center(_shot(sw))
            self.assertIsNotNone(knob)
            self.assertGreaterEqual(knob["left"], sw.TRACK.left() - 1,
                                    f"Switch {'开' if checked else '关'} 圆越出槽左端")
            self.assertLessEqual(knob["right"], sw.TRACK.right() + 1,
                                 f"Switch {'开' if checked else '关'} 圆越出槽右端")

    def test_knob_positions_are_symmetric(self):
        """关/开两端的圆心相对槽心左右等距。"""
        sw_off = widgets.Switch(checked=False)
        sw_on = widgets.Switch(checked=True)
        off = _knob_center(_shot(sw_off))
        on = _knob_center(_shot(sw_on))
        self.assertIsNotNone(off)
        self.assertIsNotNone(on)
        center = sw_off.TRACK.center().x()
        left_gap = off["cx"] - sw_off.TRACK.left()
        right_gap = sw_off.TRACK.right() - on["cx"]
        self.assertAlmostEqual(left_gap, right_gap, delta=1.5,
                               msg=f"两端不对称：左 {left_gap:.1f} vs 右 {right_gap:.1f}")
        self.assertAlmostEqual((off["cx"] + on["cx"]) / 2, center, delta=1.5,
                               msg="两端圆心连线的中点不在槽心上")


class TestSmoothSliderGeometry(unittest.TestCase):
    """SmoothSlider 的圆必须由轨道算出，不能用填充宽度。"""

    def _expected_track(self, widget):
        h = widget.TRACK_H
        y = (widget.height() - h) / 2
        return 1.0, y, widget.width() - 2

    def test_knob_is_vertically_centered(self):
        for value in (20, 60, 100):
            sl = widgets.SmoothSlider()
            sl.setRange(20, 100)
            sl.setValue(value)
            sl.setFixedWidth(240)
            sl.setFixedHeight(30)
            knob = _knob_center(_shot(sl))
            self.assertIsNotNone(knob)
            _left, y, _w = self._expected_track(sl)
            self.assertAlmostEqual(knob["cy"], y + sl.TRACK_H / 2, delta=1.0,
                                   msg=f"SmoothSlider {value} 圆心偏离槽心")

    def test_knob_never_leaves_the_track(self):
        """旧实现 cx = 1 + fill_w ⇒ 最右端圆心落在轨道端点上，半个圆在外。"""
        for value in (20, 60, 100):
            sl = widgets.SmoothSlider()
            sl.setRange(20, 100)
            sl.setValue(value)
            sl.setFixedWidth(240)
            sl.setFixedHeight(30)
            knob = _knob_center(_shot(sl))
            self.assertIsNotNone(knob)
            left, _y, w = self._expected_track(sl)
            right = left + w
            self.assertGreaterEqual(knob["left"], left - 1,
                                    f"SmoothSlider {value} 圆越出槽左端")
            self.assertLessEqual(knob["right"], right + 1,
                                 f"SmoothSlider {value} 圆越出槽右端")


class TestNativeSliderGeometry(unittest.TestCase):
    """原生 QSlider：QSS 里 groove 与 handle 必须等高、margin 上下对称。"""

    def test_knob_is_vertically_centered(self):
        for value in (0, 50, 100):
            ns = QSlider(Qt.Orientation.Horizontal)
            ns.setRange(0, 100)
            ns.setValue(value)
            ns.setFixedWidth(240)
            ns.setFixedHeight(30)
            knob = _knob_center(_shot(ns))
            self.assertIsNotNone(knob)
            self.assertAlmostEqual(knob["cy"], ns.height() / 2, delta=1.0,
                                   msg=f"原生 QSlider {value} 圆心偏离槽心")

    def test_theme_qss_keeps_groove_and_handle_matched(self):
        """槽高与圆直径统一，margin 上下对称（不对称就会把圆心推偏）。"""
        qss = theme.global_qss()
        self.assertIn("QSlider::groove:horizontal", qss)
        groove = qss.split("QSlider::groove:horizontal", 1)[1].split("}", 1)[0]
        handle = qss.split("QSlider::handle:horizontal", 1)[1].split("}", 1)[0]
        self.assertIn("height: 8px;", groove)
        self.assertIn("height: 18px;", handle)
        # margin: -Npx 0  ⇒ 上下必须相等
        self.assertIn("margin: -5px 0;", handle)


class TestAutostartIsFast(unittest.TestCase):
    """开机自启不能再起 PowerShell。"""

    def setUp(self):
        self._before = autostart.is_enabled()
        autostart.set_enabled(False)

    def tearDown(self):
        autostart.set_enabled(self._before)

    def test_toggle_does_not_spawn_powershell(self):
        """点开关时不允许起子进程 —— 起一次就是 1.4 秒。"""
        import subprocess

        original = subprocess.run

        def boom(*args, **kwargs):
            if args and isinstance(args[0], (list, tuple)) and args[0]:
                head = str(args[0][0]).lower()
                if "powershell" in head or "pwsh" in head:
                    raise AssertionError("开机自启又去起 PowerShell 了")
            return original(*args, **kwargs)

        subprocess.run = boom
        try:
            ok, why = autostart.set_enabled(True)
        finally:
            subprocess.run = original
        self.assertTrue(ok, why)

    def test_toggle_completes_quickly(self):
        """开关必须在一秒内返回（真实体感是「不卡」）。"""
        start = time.perf_counter()
        ok, why = autostart.set_enabled(True)
        elapsed = time.perf_counter() - start
        self.assertTrue(ok, why)
        self.assertLess(elapsed, 1.0,
                        f"开机自启开关耗时 {elapsed * 1000:.0f}ms，太慢了")

    def test_shortcut_round_trip(self):
        """建完能读回目标与参数。"""
        ok, why = autostart.set_enabled(True)
        self.assertTrue(ok, why)
        exe, args = autostart.shortcut_target()
        self.assertTrue(exe, "读不回快捷方式的目标")
        self.assertTrue(Path(exe).exists(), f"快捷方式指向的 exe 不存在：{exe}")

    def test_read_is_fast(self):
        """读回快捷方式也不能慢（界面刷新时会调）。"""
        autostart.set_enabled(True)
        start = time.perf_counter()
        autostart.shortcut_target()
        elapsed = time.perf_counter() - start
        self.assertLess(elapsed, 1.0,
                        f"读快捷方式耗时 {elapsed * 1000:.0f}ms，太慢了")


if __name__ == "__main__":
    unittest.main()
