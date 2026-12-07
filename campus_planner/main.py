"""主窗口：无边框圆角窗口、侧栏导航、四个页面与数据流。"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from PySide6.QtCore import (
    QAbstractAnimation, QCoreApplication, QEvent, QPoint, QRectF, QSize, Qt, QTimer,
    QPropertyAnimation, QVariantAnimation,
)
from PySide6.QtGui import (
    QColor, QDesktopServices, QPainter, QPainterPath, QPen, QPixmap, QShortcut,
    QKeySequence,
)
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QApplication, QAbstractSpinBox, QButtonGroup, QComboBox, QDateEdit,
    QFileDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QStackedWidget, QTimeEdit, QVBoxLayout, QWidget,
)

from . import (
    core, dialogs, ocr_download_ui, onboarding, schedule_import, theme,
    tooltip_fix, widgets,
)
from .about_dialogs import AboutDialog, EulaDialog
from .pages import exams, home, schedule, settings, todo, wordbook


class TitleBar(QWidget):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self._window = window
        self.setFixedHeight(46)
        self.setStyleSheet("background: transparent;")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 0, 4, 0)
        lay.setSpacing(8)

        mark = widgets.IconBadge("cap", 30)
        lay.addWidget(mark)
        # 软件名 + 理念：软件名用大字号，理念以略小的淡灰小字附在右侧。
        brand = QWidget()
        brand.setStyleSheet("background: transparent;")
        brand_lay = QHBoxLayout(brand)
        brand_lay.setContentsMargins(0, 0, 0, 0)
        brand_lay.setSpacing(9)
        self.brand_name = QLabel(core.APP_NAME)
        self.brand_name.setFont(theme.font(18, theme.QFont.Weight.DemiBold))
        self.brand_name.setStyleSheet(f"color: {theme.C_TEXT}; background: transparent;")
        brand_lay.addWidget(self.brand_name)
        self.sub = QLabel(core.APP_SUBTITLE)
        self.sub.setFont(theme.font(11.5))
        self.sub.setStyleSheet(f"color: {theme.C_SUB}; background: transparent;")
        brand_lay.addWidget(self.sub)
        brand_lay.addStretch(0)
        lay.addWidget(brand, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addStretch(1)

        self.theme_btn = widgets.AppButton("", "moon", "ghost", "icon")
        # 主题图标用 emoji 时默认会放大 1.5 倍（27px），挤在 34px 高的按钮里偏大；
        # 这里显式压到 16px，和窗口按钮的图标比例协调。
        self.theme_btn.icon_size = 16
        self.theme_btn.setFixedSize(40, 32)
        self.theme_btn.setToolTip("切换深色 / 浅色模式")
        self.theme_btn.clicked.connect(self._window.toggle_theme)
        lay.addWidget(self.theme_btn)

        self._win_buttons = []
        for icon, tip, handler, danger in (
            ("min", "最小化", self._window.showMinimized, False),
            ("max", "最大化", self._window.toggle_max, False),
            ("close", "关闭", self._window.close, True),
        ):
            b = QPushButton(theme.icon_char(icon))
            b.setFont(theme.icon_font(9.5))
            b.setFixedSize(34, 26)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setStyleSheet(self._win_button_qss(danger))
            b.clicked.connect(handler)
            lay.addWidget(b)
            self._win_buttons.append((b, danger))

    @staticmethod
    def _win_button_qss(danger: bool) -> str:
        if danger:
            return (
                "QPushButton{background:transparent;border:none;border-radius:7px;color:" + theme.C_SUB + ";}"
                "QPushButton:hover{background:#FF3B30;color:white;}"
                "QPushButton:pressed{background:#D92D22;color:white;}"
            )
        return (
            "QPushButton{background:transparent;border:none;border-radius:7px;color:" + theme.C_SUB + ";}"
            "QPushButton:hover{background:rgba(10,40,90,16);color:" + theme.C_TEXT + ";}"
            "QPushButton:pressed{background:rgba(10,40,90,28);}"
        )

    def apply_theme(self):
        """切换主题后重新写入标题栏里被烘焙的颜色。"""
        self.brand_name.setStyleSheet(f"color: {theme.C_TEXT}; background: transparent;")
        self.sub.setStyleSheet(f"color: {theme.C_SUB}; background: transparent;")
        for b, danger in self._win_buttons:
            b.setStyleSheet(self._win_button_qss(danger))
        self.theme_btn.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            wh = self._window.windowHandle()
            if wh is not None:
                wh.startSystemMove()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._window.toggle_max()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class _FadeOverlay(QWidget):
    """主题切换用的淡出叠层：自己画，不挂 QGraphicsOpacityEffect。

    QGraphicsOpacityEffect 会让底下整棵控件树在动画期间反复重绘
    （实测 16 次），自绘 + QPainter.setOpacity 只要 2 次。
    """

    def __init__(self, pixmap: QPixmap, parent=None):
        super().__init__(parent)
        self._pm = pixmap
        self._alpha = 1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_alpha(self, value: float) -> None:
        self._alpha = float(value)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        # 目标矩形必须是 QRectF、源矩形用 QRect：Qt 的 drawPixmap 重载
        # 不接受「QRect + QRectF」这种混搭，混搭会抛 ValueError，
        # 顺带把 QPainter 的状态弄坏（后面全是 "Painter not active"）。
        p.setOpacity(self._alpha)
        p.drawPixmap(QRectF(self.rect()), self._pm, self._pm.rect())
        p.end()


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(core.APP_NAME)
        self.setWindowIcon(theme.app_icon())
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setMinimumSize(1080, 680)
        self.resize(1280, 820)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)

        self.data = core.load_data()
        # 旧版本的示例数据不再保留：升级后第一次启动回到空白状态
        if getattr(self.data, "sample", False):
            self.data = core.blank_data()
            try:
                core.save_data(self.data)
            except Exception:  # noqa: BLE001 - 清空示例失败不该挡住启动
                pass
        self.week = core.current_week(self.data.settings.term_start,
                                      self.data.settings.total_weeks)
        self._backdrop: QPixmap | None = None
        self._glass_ver = -1
        self._radius = 18
        # 内容层（侧栏 + 主卡片）离屏幕边缘留的窄边；随全屏状态变化。
        self._content_margins = (22, 14, 22, 18)
        # tooltip 黑色方框修复：给 tooltip 窗口单独上样式。
        tooltip_fix.install(QApplication.instance())
        self._toast = widgets.ToastHost(self)
        # 「识别截图」缺 OCR 组件时，导入页通过这个宿主属性请求启动下载中心
        self.setProperty("install_ocr", self._install_ocr)
        # OCR 组件下载中心（悬浮球 + 面板）；懒创建，点「识别截图」缺环境时出现
        self._ocr_hud = None
        # 页面懒加载状态
        self._page_objs: list = [None] * 8
        self._page_built = [False] * 8
        # 切主题重建课程表页时用来保住搜索词（F15-ui）
        self._kept_search = ""
        self._theme_anim: QAbstractAnimation | None = None
        self._theme_overlay: _FadeOverlay | None = None
        # 切主题时用户原来所在的页号（drop 页面会让 stack 的 index 漂移）
        self._theme_keep_index: int | None = None
        # 新手引导状态必须早于 _build()/go() 初始化：__init__ 里就会调 go(0)
        self._coach: onboarding.CoachOverlay | None = None
        self._navigating_for_coach = False

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self._save_now)
        # 保存失败状态：状态栏必须如实显示，不能一边写盘失败一边说「已保存」
        self._save_failed = False
        self._save_error = ""

        self._backdrop_timer = QTimer(self)
        self._backdrop_timer.setSingleShot(True)
        self._backdrop_timer.setInterval(16)
        self._backdrop_timer.timeout.connect(self._rebuild_backdrop)

        self._build()
        self._apply_theme(rebuild=False)
        self._bind_shortcuts()
        self.go(0)
        self._sync_chrome()
        if core.rollover_tasks(self.data.tasks):
            try:
                core.save_data(self.data)
            except OSError:
                pass
        self._day_timer = QTimer(self)
        self._day_timer.setInterval(60_000)
        self._day_timer.timeout.connect(self._check_day_rollover)
        self._day_timer.start()

    # ------------------------------------------------------------ 构建
    def _build(self):
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(22, 14, 22, 18)
        self.outer.setSpacing(10)

        self.titlebar = TitleBar(self)
        self.outer.addWidget(self.titlebar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(14)
        self.outer.addLayout(body, 1)

        # 侧栏
        self.rail = widgets.GlassCard(radius=16, alpha=190)
        self.rail.setFixedWidth(196)
        rail = QVBoxLayout(self.rail)
        rail.setContentsMargins(10, 12, 10, 12)
        rail.setSpacing(4)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: list[widgets.NavButton] = []
        self.nav_targets = [0, 1, 2, 3, 5, 6, 7]
        # 主页 / 课程表 / 待办 / 期末考试 / 词典查询 / 单词本 / 设置
        # 「课表导入」是课程表下的功能页（索引 4），不在左栏单独占一项。
        for i, (icon, label) in enumerate((("home", "主页"),
                                           ("calendar", "课程表"),
                                           ("list", "待办"),
                                           ("report", "期末考试"),
                                           ("search", "词典查询"),
                                           ("books", "单词本"),
                                           ("gear", "设置"))):
            target = self.nav_targets[i]
            b = widgets.NavButton(icon, label)
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _=False, idx=target: self.go(idx))
            self.nav_group.addButton(b, i)
            self.nav_buttons.append(b)
            rail.addWidget(b)
        rail.addSpacing(10)
        rail.addWidget(widgets.hline())
        rail.addSpacing(10)

        self.term_card = widgets.GlassCard(radius=12, alpha=158)
        tc = QVBoxLayout(self.term_card)
        tc.setContentsMargins(12, 11, 12, 12)
        tc.setSpacing(6)
        self.rail_cap = widgets.label("本学期", 11.5, theme.C_SUB, theme.QFont.Weight.DemiBold)
        tc.addWidget(self.rail_cap)
        self.term_name = QLabel()
        self.term_name.setFont(theme.font(11.5, theme.QFont.Weight.DemiBold))
        self.term_name.setWordWrap(True)
        self.term_name.setStyleSheet(f"color: {theme.C_TEXT}; background: transparent;")
        tc.addWidget(self.term_name)
        self.week_line = widgets.label("", 12, theme.C_SUB)
        tc.addWidget(self.week_line)
        self.week_bar = widgets.ProgressBar(value=0, color=theme.C_BLUE, height=5)
        tc.addWidget(self.week_bar)
        self.term_extra = widgets.label("", 11.5, theme.C_SUB)
        tc.addWidget(self.term_extra)
        rail.addWidget(self.term_card)
        rail.addStretch(1)

        self.status_label = QLabel()
        self.status_label.setFont(theme.font(12))
        self.status_label.setStyleSheet(f"color: {theme.C_SUB}; background: transparent;")
        self.status_label.setWordWrap(True)
        rail.addWidget(self.status_label)
        body.addWidget(self.rail)

        # 主区域
        self.main_card = widgets.GlassCard(radius=20, alpha=182)
        main = QVBoxLayout(self.main_card)
        main.setContentsMargins(24, 20, 24, 22)
        main.setSpacing(0)
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent;")
        for _ in range(8):
            placeholder = QWidget()
            placeholder.setStyleSheet("background: transparent;")
            self.stack.addWidget(placeholder)
        main.addWidget(self.stack)
        body.addWidget(self.main_card, 1)

    # 页面按需构建：启动时只占位，避免一次性构造所有页面拖慢显示。
    def _ensure_page(self, index: int):
        if self._page_built[index]:
            return self._page_objs[index]
        if index == 0:
            page = home.HomePage()
        elif index == 1:
            page = schedule.SchedulePage()
        elif index == 2:
            page = todo.TaskPage()
        elif index == 3:
            page = exams.ExamPage()
        elif index == 4:
            page = schedule_import.ScheduleImportPage()
        elif index == 5:
            page = wordbook.WordPageHost()
        elif index == 6:
            page = wordbook.WordbookPageHost()
        else:
            page = settings.SettingsPage()
        page.setStyleSheet("background: transparent;")
        placeholder = self.stack.widget(index)
        self.stack.removeWidget(placeholder)
        placeholder.deleteLater()
        self.stack.insertWidget(index, page)
        self._page_objs[index] = page
        self._page_built[index] = True
        self._bind_page_signals(index, page)
        # 页面刚建出来时就把**当前**周次灌进去：换周时若课程表页还没被
        # 构建，用户之后打开它看到的必须是当前周次，而不是第 1 周（F4-ui）。
        if index == 1:
            self._apply_page_data(index, page)
        return page

    def _bind_page_signals(self, index: int, page) -> None:
        if index == 0:
            page.navigate.connect(self.go)
            page.changed.connect(self._on_home_changed)
        elif index == 1:
            page.week_changed.connect(self._on_week)
            page.new_course.connect(self.new_course)
            page.edit_course.connect(self.edit_course)
            page.sample_action.connect(self._on_sample_action)
            page.import_requested.connect(lambda: self.go(4, animate=True))
        elif index == 2:
            page.changed.connect(self._on_todo_changed)
        elif index == 3:
            page.new_exam.connect(self.new_exam)
            page.edit_exam.connect(self.edit_exam)
            page.duplicate_exam.connect(self.duplicate_exam)
            page.delete_exam.connect(self.delete_exam)
            page.export_ics.connect(self.export_ics)
            page.refresh_requested.connect(self._sync_chrome)
        elif index == 4:
            page.applied.connect(self._on_import_applied)
        elif index == 5:
            # 词典查询页：共享同一份 service，收藏词条也会改单词本，
            # 所以照样要通知主窗口落盘（F17-ui）。
            page.changed.connect(self._on_wordbook_changed)
        elif index == 6:
            page.changed.connect(self._on_wordbook_changed)
        else:
            page.changed.connect(self._on_settings_changed)
            page.glass_changed.connect(self._on_glass)
            page.export_json.connect(self.export_json)
            page.import_json.connect(self.import_json)
            page.export_ics.connect(self.export_ics)
            page.clear_all.connect(self.clear_all)
            page.open_dir.connect(self.open_data_dir)
            page.about_requested.connect(self.show_about)
            page.guide_requested.connect(lambda: self.start_onboarding(force=True))
            page.eula_requested.connect(self.show_eula)
            page.theme_requested.connect(self.set_theme_mode)

    def _apply_page_data(self, index: int, page) -> None:
        if index == 1:
            page.set_data(self.data, self.week)
        else:
            page.set_data(self.data)

    @property
    def home_page(self):
        return self._ensure_page(0)

    @property
    def schedule_page(self):
        return self._ensure_page(1)

    @property
    def todo_page(self):
        return self._ensure_page(2)

    @property
    def exams_page(self):
        return self._ensure_page(3)

    @property
    def settings_page(self):
        return self._ensure_page(7)

    @property
    def import_page(self):
        return self._ensure_page(4)

    @property
    def word_page(self):
        return self._ensure_page(5)

    @property
    def wordbook_page(self):
        return self._ensure_page(6)

    # ------------------------------------------------------------ 上手引导
    def start_onboarding(self, force: bool = False):
        if self._coach is not None and self._coach.isVisible():
            return
        if self.data.settings.onboarded and not force:
            return
        steps = onboarding.build_default_steps(
            self.home_page.start_button,
            self.todo_page.input,
            self.exams_page.header.actions.itemAt(1).widget(),
        )
        self._coach = onboarding.CoachOverlay(self, steps, self)
        self._coach.set_page_handler(self._onboard_go)
        self._coach.finished.connect(self._on_onboard_done)
        self._coach.start()

    def _onboard_go(self, page: int):
        # 引导自己的步骤跳转期间，go() 不应把引导层收掉
        self._navigating_for_coach = True
        try:
            self.go(page)
        finally:
            self._navigating_for_coach = False
        self.raise_()
        if self._coach is not None:
            self._coach.raise_()

    def _on_onboard_done(self, completed: bool):
        self.data.settings.onboarded = True
        self._save_now()
        self._toast.show_message(
            "引导已完成，随时可以在设置里重新查看"
            if completed else "已跳过引导，设置里可以重新打开",
            "info", "重新引导", lambda: self.start_onboarding(force=True),
        )
        self._coach = None

    def _bind_shortcuts(self):
        # 页面索引：0 主页 / 1 课程表 / 2 待办 / 3 期末考试 / 4 课表导入 /
        # 5 词典查询 / 6 单词本 / 7 设置。Ctrl+5 与 Ctrl+, 要保持「跳设置」
        # 的老行为，指到索引 7，不是导航改版前的索引 4。
        bindings = (
            ("Ctrl+1", lambda: self.go(0)),
            ("Ctrl+2", lambda: self.go(1)),
            ("Ctrl+3", lambda: self.go(2)),
            ("Ctrl+4", lambda: self.go(3)),
            ("Ctrl+5", lambda: self.go(7)),
            ("Ctrl+N", self._new_current),
            ("Ctrl+,", lambda: self.go(7)),
            ("Left", lambda: self._key_week(-1)),
            ("Right", lambda: self._key_week(1)),
        )
        self._shortcuts = []
        for seq, handler in bindings:
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(handler)
            self._shortcuts.append(sc)

    # ------------------------------------------------------------ 背景
    def _rebuild_backdrop(self):
        dpr = self.devicePixelRatioF() or 1.0
        size = QSize(max(1, int(self.width() * dpr)), max(1, int(self.height() * dpr)))
        pm = theme.build_backdrop(size, int(self.data.settings.glass))
        pm.setDevicePixelRatio(dpr)
        self._backdrop = pm
        self._glass_ver = int(self.data.settings.glass)
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._backdrop_timer.start()
        if self._coach is not None and self._coach.isVisible():
            self._coach.setGeometry(self.rect())
        self._toast.hide_current()
        if getattr(self, "_ocr_hud", None) is not None:
            self._ocr_hud.resize_reposition()

    def showEvent(self, event):
        super().showEvent(event)
        if self._backdrop is None:
            self._rebuild_backdrop()
        if not self.data.settings.onboarded and self._coach is None:
            QTimer.singleShot(320, self._maybe_start_onboarding)

    def _maybe_start_onboarding(self):
        """延迟启动引导前再确认一次：用户已经开始用别的页面时不要打断他。"""
        if self.data.settings.onboarded or self._coach is not None:
            return
        if self.stack.currentIndex() != 0:
            # 用户已经主动切走（例如点了「导入课表」），不抢导航
            return
        self.start_onboarding()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._apply_window_radius()
            self._backdrop_timer.start()
            self.titlebar.sub.setVisible(not self._is_full_window())

    def _is_full_window(self) -> bool:
        """是否处于「全屏 / 最大化」状态：这两种状态下窗口铺满屏幕。"""
        return bool(self.windowState() & (Qt.WindowState.WindowMaximized
                                          | Qt.WindowState.WindowFullScreen))

    def _apply_window_radius(self):
        """背景层与内容层的位置。

        * **背景层**（本窗口自己画的那层毛玻璃）：普通窗口带 18px 圆角；
          全屏 / 最大化时改成直角、铺满整个屏幕 —— 屏幕边缘不该再出现圆角。
        * **内容层**（侧栏 + 主卡片）：**两种状态下都保持自己的圆角**，
          并且离屏幕边缘只留一道窄边（12px）。原来全屏时边距直接设成 0，
          卡片圆角被屏幕边界切掉，看着像贴边的一块板。
        """
        full = self._is_full_window()
        r = 0 if full else 18
        margins = (12, 10, 12, 12) if full else (22, 14, 22, 18)
        if margins != self._content_margins:
            self._content_margins = margins
            self.outer.setContentsMargins(*margins)
        if r == self._radius:
            return
        self._radius = r
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        if self._backdrop is not None:
            p.setClipPath(path)
            p.drawPixmap(0, 0, self._backdrop)
            p.setClipping(False)
        else:
            p.fillPath(path, QColor(theme.tokens()["backdrop"][1]))
        p.setPen(QPen(QColor(255, 255, 255, 210), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()

    # ------------------------------------------------------------ 导航
    def go(self, index: int, animate: bool = False):
        index = core.clamp(index, 0, 7)
        # 用户主动切换页面时，引导层必须让位：它会在自己的步骤里调 go()，
        # 若继续驱动导航，刚跳到的页面会被它下一步"抢"回主页。
        if not self._navigating_for_coach and self._coach is not None:
            self._dismiss_coach_for_navigation()
        page = self._ensure_page(index)
        self.stack.setCurrentIndex(index)
        for i, b in enumerate(self.nav_buttons):
            # 「课表导入」（索引 4）是课程表下的功能页，左栏没有单独一项，
            # 但它被打开时**课程表**那一项必须高亮，否则侧栏一个都没亮，
            # 用户不知道自己在哪（F12-ui）。
            target = self.nav_targets[i]
            b.setChecked(target == index or (index == 4 and target == 1))
        self._apply_page_data(index, page)
        self._sync_chrome()
        if animate:
            self._animate_page_in(page)

    def _dismiss_coach_for_navigation(self) -> None:
        """导航时静默收起新手引导（不算"完成"，下次启动还会提示）。"""
        coach = self._coach
        self._coach = None
        if coach is not None:
            try:
                coach.hide()
                coach.deleteLater()
            except Exception:  # noqa: BLE001 - 收引导失败不该影响导航
                pass

    def _animate_page_in(self, page: QWidget) -> None:
        """新页面淡入：课表导入等跳转走「原窗口动画」，而不是另开一个窗口。"""
        old = getattr(self, "_page_anim", None)
        if old is not None and old.state() == QAbstractAnimation.State.Running:
            old.stop()
        effect = QGraphicsOpacityEffect(page)
        effect.setOpacity(0.0)
        page.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self, duration=260)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)

        def _cleanup(e=effect):
            e.deleteLater()

        anim.finished.connect(_cleanup)
        self._page_anim = anim
        anim.start()

    def _sync_chrome(self):
        d = self.data
        self.week = core.clamp(self.week, 1, d.settings.total_weeks)
        _total_tasks, _done_tasks, pending_tasks = core.task_stats(d.tasks)
        self.nav_buttons[0].set_count(0)
        self.nav_buttons[1].set_count(len(d.courses))
        self.nav_buttons[2].set_count(pending_tasks)
        self.nav_buttons[3].set_count(len(core.upcoming_exams(d.exams)))
        self.term_name.setText(d.settings.term_name or core.default_term_name())
        self.week_line.setText(f"第 {self.week} 周 / 共 {d.settings.total_weeks} 周")
        self.week_bar.setValue(int(self.week / max(1, d.settings.total_weeks) * 100))
        self.term_extra.setText(f"{len(d.courses)} 门课程 · {len(d.exams)} 场考试 · {len(d.tasks)} 条待办")
        self._render_status()

    def _render_status(self):
        if getattr(self, "_save_failed", False):
            self.status_label.setText("● 保存失败，数据还没写盘")
            return
        pending = self._save_timer.isActive()
        if pending:
            self.status_label.setText("● 正在保存…")
            return
        self.status_label.setText(f"● 数据已保存在本机\n{core.data_path().parent.name} / data.json")

    # ------------------------------------------------------------ 主题
    def _apply_theme(self, rebuild: bool = True):
        mode = self.data.settings.theme_mode
        theme.set_theme(mode)
        if rebuild:
            # 顺序对性能影响极大（实测 661 个控件时 setStyleSheet 要 500ms+）：
            #   1) 先丢掉已建页面并**真正销毁**，控件树从几百个缩到几十个；
            #   2) 再刷全局样式表 —— setStyleSheet 的成本 ∝ 控件树大小；
            #   3) 最后重建当前页，新控件直接继承新样式，不用再刷一次。
            self._drop_pages_for_theme()
        theme.apply_global_qss()
        # 主题换了，存活的 tooltip 窗口也要跟着换色。
        tooltip_fix.refresh(QApplication.instance())
        self._glass_ver = -1
        self.titlebar.apply_theme()
        self.titlebar.theme_btn.icon_name = "sun" if theme.MODE == "dark" else "moon"
        self.titlebar.theme_btn.setToolTip(
            "切换到浅色模式" if theme.MODE == "dark" else "切换到深色模式")
        self.titlebar.theme_btn.update()
        if rebuild:
            self._rebuild_current_page()
            self._apply_chrome_theme()
            self.update()
        self._backdrop_timer.start(0)

    def _apply_chrome_theme(self):
        """侧栏与底部的静态文字颜色在构造时就写死了，切主题要重新写一遍。"""
        for lab in (self.rail_cap, self.week_line, self.term_extra):
            lab.setStyleSheet(f"color: {theme.C_SUB}; background: transparent;")
        self.term_name.setStyleSheet(f"color: {theme.C_TEXT}; background: transparent;")
        self.status_label.setStyleSheet(f"color: {theme.C_SUB}; background: transparent;")
        self.week_bar.set_color(theme.C_BLUE)
        for b in self.nav_buttons:
            b.update()
        # 侧栏的 hline / divider 不会被页面重建覆盖，这里按新主题重刷一遍。
        for frame in self.findChildren(QFrame):
            if frame.objectName() == "hline":
                frame.setStyleSheet(theme.divider_style(14))
            elif frame.objectName() == "divider":
                frame.setStyleSheet(theme.divider_style(16))
        # 已打开的对话框是独立顶层窗口，不在 stack 的页面树里，
        # 页面重建管不到它们，必须单独重刷（否则夜间下白底白字）。
        self._sync_open_dialogs()

    def _sync_open_dialogs(self) -> None:
        for top in QApplication.topLevelWidgets():
            if not isinstance(top, widgets.GlassDialog):
                continue
            try:
                top.sync_theme()
            except Exception:  # noqa: BLE001 - 单个弹窗刷新失败不该中断切主题
                pass

    def _sync_dialog_theme(self) -> None:
        """兼容旧调用名。"""
        self._sync_open_dialogs()

    def _drop_pages_for_theme(self) -> None:
        """丢掉所有已建页面，并真正销毁它们的控件。

        页面构造时把主题色写进了各自的样式表，切主题只能重建。
        这里只负责「丢掉」，重建由 :meth:`_rebuild_current_page` 负责。

        性能关键：``deleteLater()`` 只是把删除排到事件循环末尾，
        不显式处理的话，紧接着的 ``setStyleSheet`` 仍然要给几百个
        控件重算样式（实测 661 个控件 ⇒ 500ms+）。发一次 DeferredDelete
        把它们真正清掉，控件树会缩到几十个，样式表就只要几毫秒。
        """
        built = [i for i, flag in enumerate(self._page_built) if flag]
        if not built:
            return
        # 必须先记下用户原来所在的那一页：removeWidget / insertWidget
        # 会让 stack 的 index 整体漂移，drop 完再读 currentIndex 拿到的是别的页。
        self._theme_keep_index = self.stack.currentIndex()
        old = {}
        for index in built:
            old[index] = self.stack.widget(index)
        self._page_objs = [None] * 8
        self._page_built = [False] * 8
        # 先停所有页面的后台线程（课表导入 OCR / 查词 / 发音）。
        # 不先 stop 就 deleteLater，QThread 会在运行中被销毁：
        # Qt 报 "Destroyed while thread is still running"，严重时会崩。
        for index in built:
            w = old.get(index)
            if w is None:
                continue
            stop = getattr(w, "stop", None)
            if callable(stop):
                try:
                    stop()
                except Exception:  # noqa: BLE001 - 停线程失败不该阻断切主题
                    pass
        # 逐页 hide() 会让 stack 每页重排一次（实测 8 页累计 160ms）。
        # 改成整个 stack 先隐藏一次，再统一摘掉 —— 实测 201ms → 157ms。
        self.stack.hide()
        for index in built:
            w = old.get(index)
            if w is None:
                continue
            self.stack.removeWidget(w)
            # 注意：这里**不要**再调 w.setParent(None)。
            # 重新挂父对象会触发整棵子树的重新布局，实测 8 页要 137ms；
            # deleteLater() 自己就能把控件连同子控件销毁掉（实测 4ms）。
            w.deleteLater()
        for index in built:
            placeholder = QWidget()
            placeholder.setStyleSheet("background: transparent;")
            self.stack.insertWidget(index, placeholder)
        # 重建前把课程表页的搜索词**抢救出来**：切主题重建页面会丢掉
        # 用户刚输入的搜索词（F15-ui）。
        old_schedule = old.get(1)
        if old_schedule is not None:
            self._kept_search = getattr(old_schedule, "search", "") or ""
        # 真正销毁：让控件树瘦下来，后面的 setStyleSheet 才会快。
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def _rebuild_current_page(self) -> None:
        """重建当前可见页；其余页面留占位、按需重建。"""
        cur = getattr(self, "_theme_keep_index", None)
        if cur is None:
            cur = self.stack.currentIndex()
        page = self._ensure_page(cur)
        self._apply_page_data(cur, page)
        if cur == 1 and self._kept_search:
            schedule_page = self._page_objs[1]
            if schedule_page is not None:
                schedule_page.search_box.setText(self._kept_search)
                schedule_page.search = self._kept_search
        if hasattr(page, "sync_theme"):
            page.sync_theme()
        self.stack.setCurrentIndex(cur)
        # _drop_pages_for_theme 把整个 stack 隐藏了，这里放回来。
        self.stack.show()

    def _rebuild_theme_pages(self):
        """兼容旧调用名：丢掉全部页面再重建当前页。"""
        self._drop_pages_for_theme()
        self._rebuild_current_page()

    def set_theme_mode(self, mode: str):
        self._switch_theme("dark" if mode == "dark" else "light")

    def toggle_theme(self):
        # 注意：动画还在跑时**不能直接 return**。
        # 旧实现这么做，用户看到的现象就是「点一次切换后，再点按钮就没反应」。
        # 正确做法是：先把正在跑的动画停掉，然后照常切换。
        self._switch_theme("light" if theme.MODE == "dark" else "dark")
        self.toast("已切换到深色模式" if theme.MODE == "dark" else "已切换到浅色模式", "info")

    def _switch_theme(self, new_mode: str):
        """日 / 夜切换：截取当前画面，换主题后用半透明叠层淡出，
        背景与文字一起平滑过渡，而不是瞬间跳变。"""
        if theme.MODE == new_mode:
            return
        # 上一次切换的淡出动画还在跑就先停掉：否则叠层会被后面的
        # DeferredDelete 清掉，动画却还指着它，Qt 会报对象已销毁。
        self._stop_theme_anim()
        shot = None
        try:
            if self.isVisible():
                shot = self.grab()
        except Exception:
            shot = None
        self.data.settings.theme_mode = new_mode

        # 用户在设置里勾了「减少动画」就不要这层过渡。
        use_overlay = (
            shot is not None and not shot.isNull()
            and not self.data.settings.reduce_motion
        )
        overlay = None
        if use_overlay:
            # **先把旧画面挂上去**：接下来的重建要一两百毫秒，期间事件循环
            # 被占住，窗口一帧都不刷 —— 用户看到的是「卡住不动」。
            # 先盖住旧画面，重建过程就被遮住了，只剩淡出动画在动。
            overlay = _FadeOverlay(shot, self)
            overlay.setGeometry(0, 0, max(1, self.width()), max(1, self.height()))
            overlay.show()
            overlay.raise_()
            self._theme_overlay = overlay
            overlay.repaint()

        # 重建期间不要让窗口重绘：半成品的中间态被画出来比卡顿更难看。
        self.setUpdatesEnabled(False)
        try:
            self._apply_theme(rebuild=True)
            # 仅当设置页已构建时才同步分段控件，避免切换主题时顺带构造整页
            if self._page_built[7]:
                self.settings_page.sync_theme()
        finally:
            self.setUpdatesEnabled(True)

        self._save_timer.start()
        if overlay is None:
            return
        # 淡出叠层自己画：用 QGraphicsOpacityEffect 会让底层窗口在整段
        # 动画里反复重绘（实测 16 次），自绘只要 2 次。
        anim = QVariantAnimation(self)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setDuration(420)
        anim.valueChanged.connect(overlay.set_alpha)
        anim.finished.connect(self._on_theme_anim_done)
        self._theme_anim = anim
        anim.start()

    def _stop_theme_anim(self) -> None:
        """停掉正在跑的淡出动画并清引用（含叠层，避免悬空指针）。"""
        anim = self._theme_anim
        self._theme_anim = None
        if anim is not None:
            try:
                anim.stop()
            except RuntimeError:
                pass
        self._discard_theme_overlay()

    def _discard_theme_overlay(self) -> None:
        overlay = self._theme_overlay
        self._theme_overlay = None
        if overlay is None:
            return
        try:
            overlay.hide()
            overlay.deleteLater()
        except RuntimeError:
            pass

    def _on_theme_anim_done(self) -> None:
        """淡出动画自然结束：清掉动画与叠层引用。"""
        self._theme_anim = None
        self._discard_theme_overlay()

    # ------------------------------------------------------------ 保存
    def commit(self, refresh: bool = True):
        self._save_timer.start()
        self._sync_chrome()
        if refresh:
            self._refresh_pages()

    def _save_now(self) -> bool:
        """把数据写盘。返回 True 表示保存成功。

        旧实现只 catch OSError，其它异常（磁盘满、权限、序列化失败）会直接
        从 Qt 的定时器回调里抛出去，而且状态栏照样显示「数据已保存在本机」
        ——用户以为存上了，其实数据还在内存里（F2/F3-ui）。
        """
        try:
            core.save_data(self.data)
        except Exception as exc:  # noqa: BLE001 - 保存失败要兜住并提示
            self._save_failed = True
            self._save_error = str(exc)
            self.toast(f"保存失败：{exc}", "err")
            self._render_status()
            return False
        self._save_failed = False
        self._save_error = ""
        self._render_status()
        return True

    def _refresh_pages(self):
        self.week = core.clamp(self.week, 1, self.data.settings.total_weeks)
        for index, page in enumerate(self._page_objs):
            # 设置页不在此处刷新：它的 changed 信号会重新进入这里，
            # 否则每次编辑作息都会重建整页、抢走正在输入的焦点。
            if page is not None and index != 7:
                self._apply_page_data(index, page)

    def _on_settings_changed(self):
        self._on_glass(self.data.settings.glass, apply_only=True)
        # 开学日期或总周数一改，当前周次必须重新按今天算一遍；
        # 只做 clamp 的话左栏的学期进度条不会跟着动。
        self.week = core.current_week(self.data.settings.term_start,
                                      self.data.settings.total_weeks)
        self.commit(refresh=True)

    def _on_glass(self, value: int, apply_only: bool = False):
        self.data.settings.glass = int(value)
        if self._glass_ver != int(value):
            # 拖动时用 16ms 合并重绘，连续拖动近似实时
            self._backdrop_timer.start(16)
        self._save_timer.start()
        self._render_status()

    def _on_todo_changed(self):
        self._save_timer.start()
        self._sync_chrome()
        self._render_status()

    def _check_day_rollover(self):
        if core.rollover_tasks(self.data.tasks):
            self._save_timer.start()
            self._refresh_pages()
            self._sync_chrome()

    def show_about(self):
        AboutDialog(self).exec()

    def show_eula(self):
        EulaDialog(self).exec()

    def _on_week(self, week: int):
        """切换周次。

        旧实现无条件访问 ``self.schedule_page``（property 会**顺带把课程表页
        构建出来**）：用户在主页按 ← →，还没看课表就把整页建了，白白卡一下；
        而且主页上的「第 N 周」chip 还停在旧周次，侧栏与主页对不上（F4-ui）。
        """
        self.week = week
        # 只刷新**已经构建过**的课程表页；没建过就别为了换周去建它。
        page = self._page_objs[1]
        if page is not None and self._page_built[1]:
            page.set_data(self.data, self.week)
        # 主页 chip 跟着换周。
        home_page = self._page_objs[0]
        if home_page is not None:
            home_page.set_week(self.week)
        self._sync_chrome()

    # ------------------------------------------------------------ 课程
    def new_course(self, pref=None):
        pref = pref or {}
        default_day = int(pref.get("day") or core.date.today().isoweekday())
        default_period = int(pref.get("period") or 1)
        dlg = dialogs.CourseDialog(self, self.data, None, default_day, default_period)
        if dlg.exec():
            if dlg.result_course is not None:
                self.data.courses.append(dlg.result_course)
                self.data.sample = False
                self.commit()
                self.toast(f"已添加「{dlg.result_course.name}」", "ok")
            elif dlg.delete_requested:
                pass

    def edit_course(self, course):
        if course is None:
            return
        dlg = dialogs.CourseDialog(self, self.data, course, course.day, course.start)
        if not dlg.exec():
            return
        if dlg.delete_requested:
            self._delete_course(course)
            return
        result = dlg.result_course
        if result is None:
            return
        for i, c in enumerate(self.data.courses):
            if c.id == course.id:
                self.data.courses[i] = result
                break
        self.data.sample = False
        self.commit()
        self.toast("课程已保存", "ok")

    def _delete_course(self, course):
        if not widgets.ask_confirm(self, "删除课程", f"确定删除「{course.name}」吗？", "删除", True):
            return
        try:
            index = self.data.courses.index(course)
        except ValueError:
            return
        self.data.courses.pop(index)
        self.data.sample = False
        self.commit()
        self.toast("课程已删除", "warn", "撤销", lambda: self._restore_course(index, course))

    def _restore_course(self, index, course):
        self.data.courses.insert(min(index, len(self.data.courses)), course)
        self.commit()
        self.toast("已撤销删除", "ok")

    # ------------------------------------------------------------ 考试
    def new_exam(self):
        dlg = dialogs.ExamDialog(self, self.data, None)
        if dlg.exec() and dlg.result_exam is not None:
            self.data.exams.append(dlg.result_exam)
            self.data.sample = False
            self.commit()
            self.toast("考试已添加", "ok")

    def edit_exam(self, exam):
        if exam is None:
            return
        dlg = dialogs.ExamDialog(self, self.data, exam)
        if not dlg.exec():
            return
        if dlg.delete_requested:
            self._delete_exam(exam)
            return
        result = dlg.result_exam
        if result is None:
            return
        for i, e in enumerate(self.data.exams):
            if e.id == exam.id:
                self.data.exams[i] = result
                break
        self.data.sample = False
        self.commit()
        self.toast("考试已保存", "ok")

    def duplicate_exam(self, exam):
        if exam is None:
            return
        copy = core.Exam.from_dict(exam.to_dict()) if hasattr(core.Exam, "from_dict") else None
        if copy is None:
            copy = core.Exam(
                id=core.new_id("exam"), name=f"{exam.name}（副本）", type=exam.type,
                credits=exam.credits, date=exam.date, start_time=exam.start_time,
                duration=exam.duration, location=exam.location, seat=exam.seat,
                progress=exam.progress, note=exam.note,
                custom=[core.CustomField(f.label, f.value) for f in exam.custom],
                color=exam.color,
            )
        copy.id = core.new_id("exam")
        copy.name = f"{exam.name}（副本）"
        self.data.exams.append(copy)
        self.data.sample = False
        self.commit()
        self.toast("已复制考试，记得修改时间", "ok")

    def delete_exam(self, exam):
        if exam is None:
            return
        if not widgets.ask_confirm(self, "删除考试", f"确定删除「{exam.name}」吗？", "删除", True):
            return
        try:
            index = self.data.exams.index(exam)
        except ValueError:
            return
        self.data.exams.pop(index)
        self.data.sample = False
        self.commit()
        self.toast("考试已删除", "warn", "撤销", lambda: self._restore_exam(index, exam))

    def _restore_exam(self, index, exam):
        self.data.exams.insert(min(index, len(self.data.exams)), exam)
        self.commit()
        self.toast("已撤销删除", "ok")

    # ------------------------------------------------------------ 示例数据
    def _on_sample_action(self, action: str):
        if action == "clear":
            if not widgets.ask_confirm(self, "清空示例", "清空示例课程与考试，保留学期与作息设置？", "清空", True):
                return
            self.data.courses.clear()
            self.data.exams.clear()
            self.data.sample = False
            self.commit()
            self.toast("示例已清空，开始添加自己的课程吧", "ok")
        else:
            self.data.sample = False
            self.commit()
            self.toast("示例标记已移除", "ok")

    # ------------------------------------------------------------ 课表导入
    def open_import_dialog(self):
        """从课程表页「导入课表」按钮跳转。

        不再另开窗口：原窗口内动画跳到「课表导入」导航页。
        """
        self.go(4, animate=True)

    def _recompute_week_after_import(self) -> None:
        """导入之后修正当前周次（F18-ui）。

        导入可能把学期总周数改大（``apply_import`` 只增不减）。当前周次如果
        已经越界（用户原来停在第 18 周，学期被 clamp 过），必须拉回来 ——
        否则课程表页停在越界周次，导入的新课「看不见」。

        注意：**不要**把用户正在浏览的周次重置成「本周」，那会打断他。
        """
        total_now = int(self.data.settings.total_weeks or 18)
        if self.week > total_now:
            self.week = core.current_week(self.data.settings.term_start,
                                          total_now)

    def _on_import_applied(self, payload) -> None:
        try:
            added = schedule_import.apply_import(self.data, payload)
        except Exception as exc:  # noqa: BLE001 - 导入失败要提示，不能崩
            self.toast(f"导入失败：{exc}", "err")
            return
        self._recompute_week_after_import()
        self.commit()
        if added:
            self.toast(f"已导入 {added} 门课程", "ok")
        else:
            self.toast("没有新增课程（可能已经导入过）", "info")
        # 导入完成后带着动画回到课程表
        self.go(1, animate=True)

    # ------------------------------------------------------------ 单词本
    def _on_home_changed(self):
        # 主页勾掉清单 / 关闭提示这类改动也要落盘（refresh=False 免得
        # 重建整页把用户正在看的内容刷掉）。
        self.commit(refresh=False)

    def _on_wordbook_changed(self):
        # 单词本数据不进 data.json，只需保存它自己那份；refresh=False 避免
        # 重建课程表 / 待办页抢焦点。
        self.commit(refresh=False)

    # ------------------------------------------------------------ 数据
    def export_json(self):
        default = str(Path.home() / f"课表备份-{date.today():%Y%m%d}.json")
        path, _ = QFileDialog.getSaveFileName(self, "导出备份", default, "JSON 文件 (*.json)")
        if not path:
            return
        try:
            core.export_data(self.data, path)
        except OSError as exc:
            self.toast(f"导出失败：{exc}", "err")
            return
        self.toast("备份已导出", "ok")

    def import_json(self):
        path, _ = QFileDialog.getOpenFileName(self, "导入备份", str(Path.home()), "JSON 文件 (*.json)")
        if not path:
            return
        try:
            incoming = core.import_data(path)
        except (ValueError, OSError) as exc:
            self.toast(f"导入失败：{exc}", "err")
            return
        if not widgets.ask_confirm(self, "导入备份", "导入会覆盖当前课表与考试，确定继续吗？", "导入", False):
            return
        self.data = incoming
        self.week = core.current_week(self.data.settings.term_start,
                                      self.data.settings.total_weeks)
        self._save_now()
        self._refresh_pages()
        self.settings_page.set_data(self.data)
        self.go(0)
        self.toast("备份已导入", "ok")

    def export_ics(self):
        default = str(Path.home() / "课表日历.ics")
        path, _ = QFileDialog.getSaveFileName(self, "导出日历", default, "日历文件 (*.ics)")
        if not path:
            return
        try:
            core.export_ics(self.data, path)
        except OSError as exc:
            self.toast(f"导出失败：{exc}", "err")
            return
        self.toast("已导出，可导入手机日历", "ok")

    def open_data_dir(self):
        try:
            core.data_dir().mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.toast(f"无法创建数据目录：{exc}", "err")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(core.data_dir())))

    def load_sample(self):
        if not widgets.ask_confirm(self, "载入示例", "载入示例会覆盖当前数据，确定继续吗？", "载入", False):
            return
        self.data = core.sample_data()
        self.week = core.current_week(self.data.settings.term_start,
                                      self.data.settings.total_weeks)
        self._save_now()
        self._refresh_pages()
        self.settings_page.set_data(self.data)
        self.go(0)
        self.toast("示例数据已载入", "ok")

    def clear_all(self):
        if not widgets.ask_confirm(self, "清空全部数据", "将删除全部课程、考试与设置，且不可恢复。确定吗？",
                                   "全部清空", True):
            return
        self.data = core.AppData(
            version=core.DATA_VERSION, sample=False,
            settings=core.Settings(term_name=core.default_term_name()),
            periods=core.default_periods(), courses=[], exams=[],
            exam_types=list(core.DEFAULT_EXAM_TYPES),
        )
        self.week = core.current_week(self.data.settings.term_start,
                                      self.data.settings.total_weeks)
        self._save_now()
        self._refresh_pages()
        self.settings_page.set_data(self.data)
        self.go(0)
        self.toast("已清空，可以重新开始", "ok")

    # ------------------------------------------------------------ 杂项
    def toast(self, text: str, kind: str = "ok", action_label: str | None = None, on_action=None):
        self._toast.show_message(text, kind, action_label, on_action)

    def toggle_max(self):
        if self.windowState() & Qt.WindowState.WindowMaximized:
            self.setWindowState(Qt.WindowState.WindowNoState)
        else:
            self.setWindowState(Qt.WindowState.WindowMaximized)

    def _new_current(self):
        # Ctrl+N 只在有「新建」语义的页面生效：待办页聚焦输入框、考试页新建考试、
        # 课程表页新建课程。导航改版后新增的词典 / 单词本 / 课表导入 / 设置页
        # 没有新建课程的概念，不该弹新建课程对话框。
        index = self.stack.currentIndex()
        if index == 3:
            self.new_exam()
        elif index == 2:
            self.todo_page.input.setFocus()
        elif index == 1:
            self.new_course()

    def _key_week(self, delta: int):
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit, QComboBox, QAbstractSpinBox, QDateEdit, QTimeEdit)):
            return
        # 页头提示「← → 换周」写在课程表页上，主页也保留这个习惯；
        # 其余页面（词典 / 单词本 / 导入 / 设置等）不响应。
        if self.stack.currentIndex() not in (0, 1):
            return
        self._on_week(core.clamp(self.week + delta, 1, self.data.settings.total_weeks))

    # 无边框窗口拖动边缘缩放
    def _edge_at(self, pos: QPoint) -> Qt.Edge:
        edge = Qt.Edge(0)
        m = 7
        if pos.x() <= m:
            edge |= Qt.Edge.LeftEdge
        elif pos.x() >= self.width() - m:
            edge |= Qt.Edge.RightEdge
        if pos.y() <= m:
            edge |= Qt.Edge.TopEdge
        elif pos.y() >= self.height() - m:
            edge |= Qt.Edge.BottomEdge
        return edge

    def mouseMoveEvent(self, event):
        if not (self.windowState() & Qt.WindowState.WindowMaximized):
            edge = self._edge_at(event.position().toPoint())
            cursors = {
                Qt.Edge.LeftEdge: Qt.CursorShape.SizeHorCursor,
                Qt.Edge.RightEdge: Qt.CursorShape.SizeHorCursor,
                Qt.Edge.TopEdge: Qt.CursorShape.SizeVerCursor,
                Qt.Edge.BottomEdge: Qt.CursorShape.SizeVerCursor,
                Qt.Edge.LeftEdge | Qt.Edge.TopEdge: Qt.CursorShape.SizeFDiagCursor,
                Qt.Edge.RightEdge | Qt.Edge.BottomEdge: Qt.CursorShape.SizeFDiagCursor,
                Qt.Edge.RightEdge | Qt.Edge.TopEdge: Qt.CursorShape.SizeBDiagCursor,
                Qt.Edge.LeftEdge | Qt.Edge.BottomEdge: Qt.CursorShape.SizeBDiagCursor,
            }
            self.setCursor(cursors.get(edge, Qt.CursorShape.ArrowCursor))
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            edge = self._edge_at(event.position().toPoint())
            if edge and not (self.windowState() & Qt.WindowState.WindowMaximized):
                wh = self.windowHandle()
                if wh is not None:
                    wh.startSystemResize(edge)
                event.accept()
                return
        super().mousePressEvent(event)

    def _install_ocr(self) -> None:
        """「识别截图」缺环境时进入：先询问，同意后起下载中心。"""
        from PySide6.QtWidgets import QMessageBox

        from . import ocr_download_ui, ocr_env
        # 已装过（marker 在）却走到这里 = 进程内 import 失败，属于组件损坏：
        # 提示重装而不是无声再下载一遍。
        force = False
        if (ocr_env.RUNTIME_DIR / ocr_env.MARKER).is_file():
            box = QMessageBox(self)
            box.setWindowTitle("OCR 组件异常")
            box.setText("OCR 组件已安装，但本次启动加载失败。\n"
                        "可能是程序文件被安全软件改动。重新下载安装组件吗？")
            box.setStandardButtons(QMessageBox.StandardButton.Yes
                                   | QMessageBox.StandardButton.No)
            if box.exec() != QMessageBox.StandardButton.Yes:
                return
            # 已装过 ⇒ 必须**强制重装**：不然 installer 看到 marker 就直接
            # 返回 True，坏掉的组件永远修不好（M1）。
            force = True
        else:
            box = QMessageBox(self)
            box.setWindowTitle("安装 OCR 组件")
            box.setText("识别截图需要先下载 OCR 组件（约 77 MB，下载后保存在本机，"
                        "整个过程不需要联网账号）。\n现在开始下载吗？")
            box.setStandardButtons(QMessageBox.StandardButton.Yes
                                   | QMessageBox.StandardButton.No)
            box.setDefaultButton(QMessageBox.StandardButton.Yes)
            if box.exec() != QMessageBox.StandardButton.Yes:
                self.toast("已取消。可以改用「粘贴文本」或 CSV / Excel 导入课表", "info")
                return
        if self._ocr_hud is None:
            self._ocr_hud = ocr_download_ui.OcrDownloadHud(self)
            self._ocr_hud.succeeded.connect(self._on_ocr_ready)
        self.toast("正在下载 OCR 组件，可点右下角圆形图标查看进度", "info")
        self._ocr_hud.start(force=force)

    def _on_ocr_ready(self) -> None:
        """OCR 组件装好：刷新导入页的可用状态，若还在导入页提示可以直接用了。"""
        try:
            from .labkit.ui.import_page import ocr_state
            ocr_state(refresh=True)
        except Exception:  # noqa: BLE001 - 刷新失败不影响主流程
            pass
        if self.stack.currentIndex() == 4 and not getattr(self, "_navigating_for_coach", False):
            self.toast("OCR 组件安装完成，可以识别截图了", "ok")

    def closeEvent(self, event):
        if self._save_timer.isActive():
            self._save_timer.stop()
        # 词典 / 单词本 / 课表导入页面可能还有后台线程在跑，先停干净再退出
        for index in (4, 5, 6):
            page = self._page_objs[index] if index < len(self._page_objs) else None
            stop = getattr(page, "stop", None)
            if callable(stop):
                try:
                    stop()
                except Exception:  # noqa: BLE001 - 关窗时不要再抛错
                    pass
        if self._ocr_hud is not None:
            self._ocr_hud.shutdown()
        wordbook.close_service()
        # 关窗时的最后一次保存：失败必须让用户看见，否则他以为存上了，
        # 结果重启后数据全没了（F3-ui）。
        try:
            core.save_data(self.data)
        except Exception as exc:  # noqa: BLE001 - 关窗时不能再抛错，但要说清楚
            ok = False
            try:
                ok = widgets.ask_confirm(
                    self,
                    "保存失败",
                    f"课程数据没能写盘：\n{exc}\n\n"
                    "继续关闭的话，这些改动会丢失。\n"
                    "建议先取消关闭，用「导出备份」把数据另存一份。",
                    "仍然关闭",
                    False,
                )
            except Exception:  # noqa: BLE001 - 连弹窗都失败就只能关掉
                ok = True
            if not ok:
                event.ignore()
                return
        super().closeEvent(event)
