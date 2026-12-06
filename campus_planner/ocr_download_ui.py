"""右下角 OCR 下载悬浮球 + 下载中心面板。

交互（用户规格）：
- 下载进行中：主窗口右下角出现一个全局可见的蓝色圆圈，里面是下载图标，
  圆圈边缘沿进度走一圈；点击打开下载中心。
- 下载中心：文件名、总进度、实时速度、阶段状态（解析版本 / 下载 / 校验 /
  解压 / 完成 / 失败），左上角返回按钮关闭面板回到原界面。
- 完成：悬浮球变成对勾，2.5 秒后自动消失，下载中心显示「安装完成」。
- 失败：悬浮球变红色感叹号，点开看错误详情与重试。
"""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QProgressBar, QSizePolicy,
    QVBoxLayout, QWidget,
)

from . import theme


def _icon_pixmap(name: str, color: str, px: int = 22) -> QPixmap:
    """用主题图标字体画一个单色图标（与主程序 icon_char 同源）。"""
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    f = theme.font(px * 0.72)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, theme.icon_char(name))
    p.end()
    return pm


class _FloatBall(QWidget):
    """右下角圆形悬浮球：环形进度 + 中心图标，点击弹下载中心。"""

    clicked = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self._progress = 0.0     # 0..1
        self._state = "run"      # run / done / error
        self.setFixedSize(52, 52)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_progress(self, frac: float) -> None:
        self._progress = max(0.0, min(1.0, frac))
        self.update()

    def set_state(self, state: str) -> None:
        self._state = state
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt 命名
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        base = QColor("#0A84FF") if theme.MODE == "light" else QColor("#4C9BFF")
        # 底圆
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(base)
        p.drawEllipse(r)
        # 环形进度
        if self._state == "run":
            pen = QPen(QColor(255, 255, 255, 210), 3.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            span = int(-360 * 16 * self._progress)
            p.drawArc(r.adjusted(5, 5, -5, -5), 90 * 16, span)
        # 中心图标
        icon = {"run": "download", "done": "check", "error": "close"}.get(self._state, "download")
        color = "#FFFFFF" if self._state != "error" else "#FFD8D8"
        pm = _icon_pixmap(icon, color, 20)
        p.drawPixmap(
            int(r.center().x() - 10), int(r.center().y() - 10), pm)
        p.end()

    def mousePressEvent(self, _event) -> None:  # noqa: N802
        self.clicked.emit()


class DownloadCenter(QWidget):
    """下载中心浮层：盖在主窗口右下角（悬浮球正上方）。"""

    closed = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("DownloadCenter")
        # 普通 QWidget 的 styleSheet 背景默认不绘制（只画子控件），
        # 必须打开 WA_StyledBackground 才会按 QSS 画自己的背景
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedSize(340, 208)
        title = QLabel("OCR 组件下载")
        title.setObjectName("DCTitle")
        self.stage_label = QLabel("准备…")
        self.stage_label.setObjectName("DCStage")
        self.file_label = QLabel("")
        self.file_label.setObjectName("DCFile")
        self.speed_label = QLabel("")
        self.speed_label.setObjectName("DCSpeed")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.btn_back = QPushButton("返回")
        self.btn_back.setObjectName("DCBack")
        self.btn_back.setFixedHeight(28)
        self.btn_back.clicked.connect(self._go_back)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.addWidget(self.btn_back)
        head.addStretch(1)
        head.addWidget(title)
        head.addStretch(1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(8)
        lay.addLayout(head)
        lay.addWidget(self.stage_label)
        lay.addWidget(self.file_label)
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addStretch(1)
        row.addWidget(self.speed_label)
        lay.addLayout(row)
        self._apply_qss()

    def _apply_qss(self) -> None:
        dark = theme.MODE == "dark"
        bg = "#1E222E" if dark else "#FFFFFF"
        border = "rgba(255,255,255,60)" if dark else "rgba(28,28,30,30)"
        text = theme.C_TEXT
        sub = theme.C_SUB
        blue = "#4C9BFF" if dark else "#0A84FF"
        self.setStyleSheet(
            f"QWidget#DownloadCenter{{background:{bg};border:1px solid {border};"
            f"border-radius:14px;}}"
            f"QLabel#DCTitle{{color:{text};font-weight:600;}}"
            f"QLabel#DCStage{{color:{text};}}"
            f"QLabel#DCFile{{color:{sub};}}"
            f"QLabel#DCSpeed{{color:{sub};}}"
            f"QPushButton#DCBack{{background:transparent;color:{blue};border:none;"
            f"padding:2px 6px;}}"
            f"QPushButton#DCBack:hover{{color:{text};}}"
            f"QProgressBar{{background:rgba(128,128,128,60);border:none;border-radius:4px;}}"
            f"QProgressBar::chunk{{background:{blue};border-radius:4px;}}"
        )

    def sync_theme(self) -> None:
        self._apply_qss()
        self.update()

    def set_stage(self, text: str) -> None:
        self.stage_label.setText(text)

    def set_file(self, name: str, idx: int, total: int) -> None:
        self.file_label.setText(f"({idx}/{total}) {name}")

    def set_progress(self, done: int, total: int) -> None:
        frac = (done / total) if total else 0.0
        self.bar.setValue(int(frac * 1000))

    def set_speed(self, bps) -> None:
        try:
            bps = float(bps)
        except (TypeError, ValueError):
            bps = 0.0
        if bps >= 1048576:
            self.speed_label.setText(f"{bps / 1048576:.1f} MB/s")
        elif bps > 0:
            self.speed_label.setText(f"{bps / 1024:.0f} KB/s")
        else:
            self.speed_label.setText("")

    def _go_back(self) -> None:
        self.hide()
        self.closed.emit()

    def popup_near(self, ball: _FloatBall) -> None:
        """在悬浮球正上方弹出。

        ball 与 self 同属一个 parent（主窗口），``ball.geometry()`` 已经是
        相对主窗口的坐标 —— 不要用 ``mapTo``（frameless/offscreen 下
        Qt 会返回全局屏幕坐标，把面板弹到窗外）。
        """
        self.sync_theme()
        win = self.parentWidget()
        gp = ball.geometry().topLeft()
        x = min(max(8, gp.x() + ball.width() - self.width()),
                max(8, win.width() - self.width() - 8))
        y = max(8, gp.y() - self.height() - 10)
        self.move(x, y)
        self.show()
        self.raise_()


class OcrDownloadHud(QObject):
    """把悬浮球 + 下载中心 + EnvInstaller 组合成一体，挂在主窗口上。

    用法::

        hud = OcrDownloadHud(main_window)
        hud.start()          # 开始安装（内部起 QThread）
        hud.ball.clicked …   # 点球弹面板已内部接好
    """

    #: 安装成功（主线程发射）；失败不发射，看 stage 显示错误
    succeeded = Signal()

    def __init__(self, window: QWidget):
        super().__init__(window)
        self._win = window
        self._thread = None
        self._worker = None
        self._done_at = 0.0
        self.ball = _FloatBall(window)
        self.ball.hide()
        self.ball.clicked.connect(self._toggle_panel)
        self.panel = DownloadCenter(window)
        self.panel.hide()
        self.panel.closed.connect(self._on_panel_closed)
        self._reposition()
        self._timer = QTimer(self)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._tick)

    # -- 布局 -------------------------------------------------------------
    def _reposition(self) -> None:
        w = self._win
        m = 18
        self.ball.move(w.width() - self.ball.width() - m,
                       w.height() - self.ball.height() - m)

    def resize_reposition(self) -> None:
        self._reposition()

    # -- 流程 -------------------------------------------------------------
    def start(self, *, force: bool = False) -> None:
        """开始安装。``force=True`` 表示**强制重装**（无视已安装标记）。

        界面上「重新下载安装组件」走的就是 force —— 旧实现没有这个开关，
        点按钮什么也没发生（M1）。
        """
        from PySide6.QtCore import QThread

        if self._thread is not None and self._thread.isRunning():
            return
        self.ball.set_state("run")
        self.ball.set_progress(0.0)
        self.ball.show()
        self.ball.raise_()
        self._reposition()
        self.panel.set_stage("准备…")
        self.panel.set_file("", 0, 0)
        self.panel.set_progress(0, 1)
        self.panel.set_speed("")
        self.panel.show()
        self.panel.popup_near(self.ball)
        # 盖过新手引导等覆盖层
        top = None
        for child in self._win.children():
            if child is not self.panel and child.isWidgetType() \
                    and child.isVisible() and child.width() >= self._win.width() - 2:
                top = child
        if top is not None:
            self.panel.raise_()
            self.ball.raise_()
        self._worker = _Worker(force=force)
        self._thread = QThread(self._win)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.stage.connect(self.panel.set_stage)
        self._worker.file.connect(self.panel.set_file)
        self._worker.progress.connect(self.panel.set_progress)
        # 进度 lambda 必须回到**主线程**才能碰 QWidget（M5）。
        # 旧实现直接连到 ball.set_progress，lambda 在工作线程里执行，
        # 于是 QWidget 被跨线程操作 —— 轻则进度不刷新，重则崩溃。
        self._worker.progress.connect(self._on_progress)
        self._worker.speed.connect(self.panel.set_speed)
        self._worker.error.connect(self._on_error)
        self._worker.done.connect(self._on_done)
        self._worker.done.connect(self._thread.quit)
        self._thread.start()
        self._timer.start()

    def cancel(self) -> None:
        if self._worker is not None:
            self._worker.installer.cancelled = True

    @Slot(int, int)
    def _on_progress(self, done: int, total: int) -> None:
        """把工作线程报的进度搬到主线程再更新圆球（M5）。"""
        self.ball.set_progress((done / total) if total else 0.0)

    # -- 内部 -------------------------------------------------------------
    def _tick(self) -> None:
        if self._done_at and time.monotonic() - self._done_at > 2.5 \
                and self.ball._state in ("done", "error"):
            self.ball.hide()
            self.panel.hide()
            self._timer.stop()
            self._done_at = 0.0

    def _on_done(self, ok: bool = True) -> None:
        """安装线程结束。

        ``ok`` 来自 :meth:`EnvInstaller.run` 的真实返回值。**失败时绝不能
        走成功态**：旧实现这里不接参数（信号却是 ``Signal(bool)``），
        于是无论安装成功还是失败都会亮「安装完成」并通知主程序
        「OCR 已就绪」——用户看到的是假的成功。
        """
        if not ok:
            # 失败原因已经由 ``error`` 信号写进面板；这里只保证状态是错误态，
            # 绝不发 ``succeeded``。
            if self.ball._state != "error":
                self.ball.set_state("error")
                self.panel.set_stage("安装未完成")
            self._done_at = time.monotonic()
            return
        self.ball.set_state("done")
        self.ball.set_progress(1.0)
        self.panel.set_stage("安装完成，截图识别已可用")
        self._done_at = time.monotonic()
        self.succeeded.emit()

    def _on_error(self, text: str) -> None:
        self.ball.set_state("error")
        self.panel.set_stage("下载失败")
        self.panel.set_file(text[:80], 0, 0)
        self._done_at = time.monotonic()

    def _toggle_panel(self) -> None:
        if self.panel.isVisible():
            self.panel.hide()
        else:
            self.panel.popup_near(self.ball)

    def _on_panel_closed(self) -> None:
        pass

    def shutdown(self) -> None:
        """关窗前停掉下载线程。

        旧实现只 ``quit()`` + ``wait(3000)``，线程还在跑就被连带销毁 ——
        Qt 会报「QThread: Destroyed while thread is still running」，
        严重时直接崩（M4）。现在：先请求取消 → 等它自己结束 → 超时再
        强制 terminate → 最后把 worker 和 thread 都 deleteLater。
        """
        self.cancel()
        thread = self._thread
        if thread is not None and thread.isRunning():
            thread.quit()
            if not thread.wait(3000):
                thread.terminate()
                thread.wait(1000)
        worker = self._worker
        self._worker = None
        self._thread = None
        for obj in (worker, thread):
            if obj is None:
                continue
            try:
                obj.deleteLater()
            except RuntimeError:
                pass


class _Worker(QObject):
    """EnvInstaller 的线程壳（installer 本身是纯 Python，无 Qt 依赖）。"""

    stage = Signal(str)
    file = Signal(str, int, int)
    progress = Signal(int, int)
    speed = Signal(float)
    error = Signal(str)
    done = Signal(bool)

    def __init__(self, *, force: bool = False):
        super().__init__()
        from . import ocr_env
        self.installer = ocr_env.EnvInstaller(
            on_stage=self.stage.emit,
            on_file=self.file.emit,
            on_progress=self.progress.emit,
            on_speed=self.speed.emit,
            on_error=self.error.emit,
            force=force,
        )

    def run(self) -> None:
        ok = self.installer.run()
        self.done.emit(ok)
