"""课表导入对话框 —— 把 lab 的课表识别能力接进主程序的课表选项卡。

为什么单独一个文件
------------------
``labkit.ui.ImportPage`` 是从 lab 原样搬过来的识别界面，它只负责「选文件 /
粘贴文本 / 识别截图 / 预览勾选」，**不碰主程序的数据模型**。这个模块负责两件事：

1. 用主程序的 ``GlassDialog`` 把它装起来（视觉与主程序一致）；
2. 把 ``applied`` 载荷翻译成 :class:`campus_planner.core.Course` /
   :class:`campus_planner.core.Period`，写进 :class:`core.AppData`。

这样 ``labkit`` 里没有一行代码依赖主程序的数据结构，回滚时只要删掉这个文件。
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from . import core
from .labkit.ui import ImportPage
from .labkit.ui.kit import Kit
from .pages import common
from .widgets import GlassDialog

# ``api.parse_many`` 只在真正调用时才懒加载 ``merge``，而它跑在后台线程里；
# 新拷贝的文件首次读取可能被系统实时扫描拖慢数秒，界面会一直停在「准备中…」。
# 这里在主进程启动时就先导入，让首次打开对话框不必付这笔钱。

__all__ = [
    "CourseImportDialog", "ScheduleImportPage", "apply_import", "to_courses",
]


def to_courses(items, total_weeks: int = 0) -> list[core.Course]:
    """把 ``ImportPage.applied`` 里的课程载荷转成 :class:`core.Course`。

    字段映射与 :func:`core._course_from_dict` 保持一致（同样的裁剪与兜底），
    但走的是 lab 侧的 ``to_core_kwargs()`` 字段名。
    """
    courses: list[core.Course] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()[:60]
        if not name:
            continue
        try:
            day = core.clamp(int(item.get("day") or 1), 1, 7)
            start = max(1, int(item.get("start") or 1))
            end = max(start, int(item.get("end") or start))
        except (TypeError, ValueError):
            day, start, end = 1, 1, 2
        weeks = core.WeekSpec.from_dict(item.get("weeks"))
        if weeks.mode == "custom" and not weeks.text.strip():
            # 只说了「自定义周次」却没有任何文本：退回整学期。
            # **有文本时必须原样保留**：文本写「17-20 周」而当前学期只有 16 周，
            # 那是这学期不显示，不是「每周都上」（F10-imp）。
            weeks = core.WeekSpec("all", "")
        try:
            color = core.clamp(int(item.get("color") or 1), 1, 8)
        except (TypeError, ValueError):
            color = 1
        courses.append(core.Course(
            id=core.new_id("c"),
            name=name,
            teacher=str(item.get("teacher") or "").strip()[:40],
            location=str(item.get("location") or "").strip()[:40],
            day=day, start=start, end=end, weeks=weeks, color=color,
            note=str(item.get("note") or "").strip()[:300],
        ))
    return courses


def _week_signature(course: core.Course, total: int) -> frozenset[int]:
    """课程「上周哪些周」的指纹。

    用来判断两条记录是不是**同一门课**：同名同节次但周次不同的两条
    （比如「高数 1-8周」与「高数 9-16周」）是**两门不同的课**，旧实现
    只按 (名, 星期, 节次) 去重，第二条会被直接丢掉（F3-imp）。
    """
    try:
        return frozenset(core.expand_weeks(course.weeks, total))
    except Exception:  # noqa: BLE001 - 周次文本坏掉时不该让整次导入失败
        return frozenset()


def apply_import(data: core.AppData, payload: dict) -> int:
    """把一份 ``applied`` 载荷写进 ``data``，返回**新增**的课程数。

    规则：

    * 「同一天 + 同一节次 + 同名 + **同一组周次**」视为同一门课，不重复添加；
      若已存在，则用新记录里**非空**的教师/地点补上旧的空缺；
    * 作息表按 ``(start, end)`` 去重，并且**按节次序号插入**到正确位置
      —— 主程序是按「第几节」索引作息的（F4-imp），追加到末尾会让
      课程显示成完全错误的时间；
    * 学期总周数**只增不减**：导入结果不得把用户已经设好的 20 周学期
      缩成 16 周，那会让第 17~20 周的课凭空消失（F1-imp）。
    """
    total = int(payload.get("total_weeks") or 0)

    # 学期总周数：取「用户设置」与「识别结果」里更大的那个，
    # 绝不用更小的值覆盖用户的设置。
    semester = int(data.settings.total_weeks or 0)
    if total > semester:
        data.settings.total_weeks = total
        semester = total
    elif total and total < semester:
        # 识别结果比用户设置短：保留用户的学期长度，否则后半学期的课会消失
        total = semester

    existing: dict[tuple, core.Course] = {}
    for course in data.courses:
        key = (course.name.strip(), int(course.day), int(course.start),
               int(course.end), _week_signature(course, semester))
        existing.setdefault(key, course)

    added = 0
    for course in to_courses(payload.get("courses"), total):
        key = (course.name.strip(), int(course.day), int(course.start),
               int(course.end), _week_signature(course, semester))
        kept = existing.get(key)
        if kept is not None:
            # 同一门课：教师/地点补全（空的那一边用另一边填上）
            if not kept.teacher and course.teacher:
                kept.teacher = course.teacher
            if not kept.location and course.location:
                kept.location = course.location
            continue
        data.courses.append(course)
        existing[key] = course
        added += 1

    _apply_periods(data, payload.get("periods") or [])
    return added


def _apply_periods(data: core.AppData, items: list) -> None:
    """把导入的作息并进 ``data.periods``。

    **按节次序号落位**，而不是追加到末尾：主程序的
    :meth:`core.Course.time_text` 是按 ``periods[start-1]`` 取时间的，
    源表第 13 节的 19:00 若被追加到表尾，课程就会显示成 08:05（F4-imp）。

    规则：

    * 带节次序号 ``period`` 的条目 → 放到对应槽位（序号 1 = 第 1 节），
      槽位原本有值就以导入的为准（导入表才是这次课表的权威作息）；
    * 不带序号的条目 → 只能在末尾追加，并按 ``(start, end)`` 去重。
    """
    indexed: dict[int, core.Period] = {}
    tail: list[core.Period] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        start = core.norm_hhmm(str(item.get("start") or ""), fallback="")
        end = core.norm_hhmm(str(item.get("end") or ""), fallback="")
        if not start or not end:
            continue
        try:
            index = int(item.get("period") or 0)
        except (TypeError, ValueError):
            index = 0
        if index >= 1:
            indexed[index] = core.Period(start, end)
        else:
            tail.append(core.Period(start, end))

    for index in sorted(indexed):
        period = indexed[index]
        while len(data.periods) < index:
            # 中间缺的槽位用默认作息补上，避免节次整体前移
            data.periods.append(core.Period("08:00", "08:45"))
        data.periods[index - 1] = period

    known = {(p.start, p.end) for p in data.periods}
    for period in tail:
        if (period.start, period.end) in known:
            continue
        data.periods.append(period)
        known.add((period.start, period.end))


class CourseImportDialog(GlassDialog):
    """在主程序的对话框里装一个 ``ImportPage``。

    点「导入到课表」→ 发出 ``applied``（载荷见 :func:`apply_import`）并关闭。
    """

    applied = Signal(object)

    def __init__(self, parent=None, width: int = 760):
        super().__init__(
            parent, width=width,
            title="导入课表",
            subtitle="Excel / CSV / 截图 / 粘贴文本都能识别，勾选后一键导入",
            icon="upload",
        )
        self._page = ImportPage(Kit(), toast=None)
        # GlassDialog 已经把卡片分成 head / error / body / footer，
        # 识别页直接塞进 body，标题栏和关闭按钮都由它自己提供。
        self.body_layout.addWidget(self._page)
        self._page.applied.connect(self._on_applied)

    def _on_applied(self, payload) -> None:
        self.applied.emit(payload)
        self.accept()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        # 页面可能正在跑 OCR / PDF 解析，关掉窗口时把后台线程停掉
        self._page.stop()
        super().closeEvent(event)


class ScheduleImportPage(QWidget):
    """课表导入页 —— 主程序内的导航页（不再是另开的模态窗口）。

    与 :class:`CourseImportDialog` 共用同一个 :class:`ImportPage`，区别只是它
    不套对话框外壳：有主程序自己的 ``PageHeader``，并且识别完成后由主窗口决定
    往哪儿跳（一般是带着动画回到课程表）。
    """

    applied = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: transparent;")
        self.data = None
        self._kit = Kit()
        self._page: ImportPage | None = None
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        root.addWidget(common.PageHeader(
            "", "课表导入",
            hint="Excel / CSV / 截图 / 粘贴文本都能识别，勾选后一键导入"))
        self._page = ImportPage(self._kit, toast=None)
        self._page.applied.connect(self.applied)
        root.addWidget(self._page, 1)

    def set_data(self, data, *args) -> None:
        self.data = data

    def refresh(self) -> None:
        fn = getattr(self._page, "refresh", None)
        if callable(fn):
            try:
                fn()
            except Exception:  # noqa: BLE001 - 刷新失败不该影响其他页
                pass

    def sync_theme(self) -> None:
        """切主题：优先让 ImportPage 就地重刷，避免重建丢掉已识别的结果。"""
        fn = getattr(self._page, "sync_theme", None)
        if callable(fn):
            try:
                fn()
                return
            except Exception:  # noqa: BLE001 - 就地刷新失败再退回重建
                pass
        # 兜底：ImportPage 没有 sync_theme 时整页重建
        self.stop()
        old = self._page
        self._page = ImportPage(self._kit, toast=None)
        self._page.applied.connect(self.applied)
        root = self.layout()
        index = root.indexOf(old)
        root.removeWidget(old)
        old.setParent(None)
        old.deleteLater()
        if index < 0:
            index = root.count()
        root.insertWidget(index, self._page, 1)

    def stop(self) -> None:
        if self._page is not None:
            self._page.stop()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self.stop()
        super().closeEvent(event)
