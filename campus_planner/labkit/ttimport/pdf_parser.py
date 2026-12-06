"""PDF 课表解析 —— 面向「文字型」教务系统导出 PDF（不是扫描件）。

本项目的 material 里的 PDF 已实测清楚，实现方式由三个事实决定：

1. **页面旋转 90°**（mediabox 595×842，显示 rect 842×595）。``get_text`` 的坐标
   仍在未旋转坐标系里，于是：

   * **y 轴 = 星期**：第 1 页表头中心 y = 691(一) / 587(二) / 483(三) / 379(四) / 276(五) / 172(六) / 68(日)
   * **x 轴 = 节次**：节次标号中心 x 从 84(第1节) 递增到 564(第9节)；第 2 页是「晚上」行的续页

2. **每门课的文字自带结构化字段**，形如::

       综合商务英语(3)◆
       (1-2节)1-16周/校区:下沙/场
       地:外语楼233/教师:郭虹宇
       /教学班:…

   课名、节次、周次、场地、教师**全在文字里**，正则 100% 可抽。

3. **归行只能按 y 就近到星期表头，不能按节次分列再落格**。实测分列会把同一门课的
   块拆到相邻两列（`跨境电商营销与大数据` 和 `分析` 被拆开），因为课程块横跨
   多个节次列。正确做法：**同一行（同一个星期）内的块按 x 全排序拼成一整串**，
   节次信息交给 `(X-Y节)` 锚点自己带出来。

跨页续行：第 2 页没有星期表头，此时**沿用上一页的行归属**（内容按 y 顺序继续
落到最近的已建立行），这样被分页切断的课程仍然完整。

扫描件（没有文字层）自动退化成「渲染成图再走截图 OCR」。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .models import DraftCourse, ImportResult, apply_total
from .progress import as_progress

try:  # pymupdf 在全局与 lab/.venv 都有
    import pymupdf as _fitz
except Exception:  # noqa: BLE001 - 老版本只提供 fitz 这个名字
    try:
        import fitz as _fitz  # type: ignore
    except Exception:  # noqa: BLE001
        _fitz = None

WEEKDAY_HEAD = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")

#: 表头也可能写「周一」。旧实现只认「星期一…」，表头写「周一」就报
#: 「没有星期表头」，整张课表按单列解析，全错（F23-imp）。
WEEKDAY_HEAD_ALIASES = {
    # 长写「星期一…星期天」
    "星期一": 1, "星期二": 2, "星期三": 3, "星期四": 4,
    "星期五": 5, "星期六": 6, "星期日": 7, "星期天": 7,
    # 短写「周一…周天」（旧表漏了「周一」，表头写「周一」就认不出来）。
    "周一": 1, "周二": 2, "周三": 3, "周四": 4,
    "周五": 5, "周六": 6, "周日": 7, "周天": 7,
}


#: 英文星期表头（外教课表 / 英文版教务系统）。
_WEEKDAY_ENGLISH = {
    "mon": 1, "monday": 1, "tue": 2, "tuesday": 2, "wed": 3, "wednesday": 3,
    "thu": 4, "thurs": 4, "thursday": 4, "fri": 5, "friday": 5,
    "sat": 6, "saturday": 6, "sun": 7, "sunday": 7,
}


def _weekday_index(text: str) -> int:
    """表头文字 → 星期序号（1~7），认不出来返回 0。

    同时接受「星期一」和「周一」两种写法（F23-imp）。
    """
    value = (text or "").strip()
    if not value:
        return 0
    if value in WEEKDAY_HEAD_ALIASES:
        return WEEKDAY_HEAD_ALIASES[value]
    lowered = value.lower()
    if lowered in _WEEKDAY_ENGLISH:
        return _WEEKDAY_ENGLISH[lowered]
    for name, index in WEEKDAY_HEAD_ALIASES.items():
        if name in value:
            return index
    return 0

#: 课程类型符号（◆ 理论 / ◇ 实验 / ● 实习 / ○）
_COURSE_MARK = "◆◇●○"
_MARK_CLASS = "[" + _COURSE_MARK + "]"

#: 一门课的开头：`(1-2节)` / `(6-8节)`（吃全角括号与各种连字符）
_RE_PERIOD_RANGE = re.compile(r"[(（]\s*(\d{1,2})\s*[-—–~～至]\s*(\d{1,2})\s*节\s*[)）]")
_RE_PERIOD_SINGLE = re.compile(r"[(（]\s*(\d{1,2})\s*节\s*[)）]")

#: 没有括号的节次（「1-2节 高等数学」）。教务 PDF 两种写法都有。
_RE_PERIOD_RANGE_BARE = re.compile(
    r"(?<![\d\-])(\d{1,2})\s*[-—–~～至到]\s*(\d{1,2})\s*节(?![\d])"
)
_RE_PERIOD_SINGLE_BARE = re.compile(r"(?<![\d.\-])(\d{1,2})\s*节(?![\d])")

#: 周次数字部分（后跟「周」）。用负向断言排除学分小数（`4.0`）
_RE_WEEKS_PART = re.compile(r"(?<![\d.])[\d]+(?:[,\-—–~，、]+[\d]+)*(?=\s*周)")

#: 字段抽取
_RE_PLACE = re.compile(r"(?:场地|上课地点|地点)\s*[:：]\s*([^/／]*)")
_RE_TEACHER = re.compile(r"(?:教师|老师)\s*[:：]\s*([^/／]*)")

#: 分隔字段用的是 `/`，字段名以这些词开头
_FIELD_SPLIT = re.compile(
    r"/(?=(?:教学班|教学班组成|考核方式|选课备注|课程学时组成|周学时|总学时|学分|校区|场地|教师|学时|备注))"
)

#: 硬字段（没有前导 `/`，直接粘在课名前的）
_HARD_FIELD = re.compile(
    r"(?:教学班组成|教学班|考核方式|选课备注|课程学时组成|周学时|总学时|学分)\s*[:：]"
)

#: 整块丢弃：表头、页脚、标题、时间段
_NOISE = (
    re.compile(r"^时间段"),
    re.compile(r"^节次"),
    re.compile(r"打印时间"),
    re.compile(r"学号"),
    re.compile(r"课\s*表"),          # 「严宇轩课表」这类标题
    re.compile(r"^[◆◇●○]\s*[:：]"),  # 图例
    re.compile(r"^(上午|下午|晚上)$"),
)


class PdfUnavailable(RuntimeError):
    """没有 pymupdf，或这个 PDF 解不出来。"""


@dataclass
class _Block:
    """一个文本块。"""

    page: int
    x0: float
    x1: float
    y0: float
    y1: float
    text: str

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


# --------------------------------------------------------------------------- 依赖
def available() -> tuple[bool, str]:
    """PDF 解析是否可用。"""
    if _fitz is None:
        return False, "缺少 pymupdf：py -3 -m pip install pymupdf"
    return True, f"pymupdf {getattr(_fitz, '__version__', '?')} 可用"


def _open(path: Path):
    if _fitz is None:
        raise PdfUnavailable(available()[1])
    if not path.is_file():
        raise PdfUnavailable(f"文件不存在：{path}")
    try:
        return _fitz.open(str(path))
    except Exception as exc:  # noqa: BLE001
        raise PdfUnavailable(f"打开 PDF 失败：{type(exc).__name__}: {exc}") from exc


# --------------------------------------------------------------------------- 版面
def _weekday_headers(page) -> list[tuple[int, float, float]]:
    """星期表头：``(星期, 中心 x, 中心 y)``。

    用 ``get_text("words")`` 拿独立坐标（块内顺序不可靠）。
    """
    found: list[tuple[int, float, float]] = []
    for word in page.get_text("words"):
        index = _weekday_index(word[4])
        if not index:
            continue
        found.append((index, (word[0] + word[2]) / 2, (word[1] + word[3]) / 2))
    return found


def _column_layout(headers) -> list[tuple[int, float]] | None:
    """表头是不是「横排一行、一列一天」的**列式**版式。

    真实教务 PDF 有两种版式：

    * **行式**：每个星期占一行（行首写「星期一」），课程在同一行里横排；
    * **列式**：表头横排「星期一…星期五」，每列是一门课的竖直格子。

    表头全在同一条水平线上 ⇒ 列式；否则行式。列式必须按 **x** 归星期，
    按 y 归会把所有课都算到同一���（实测：五门课全变成星期五）。
    """
    if len(headers) < 2:
        return None
    ys = [y for _day, _x, y in headers]
    if max(ys) - min(ys) > 12:
        return None
    return [(day, x) for day, x, _y in sorted(headers, key=lambda item: item[1])]


def _block_text(block) -> str:
    """块里的文字。**行与行之间要留换行** —— 换行是最可靠的字段边界。"""
    lines = [
        "".join(span["text"] for span in line.get("spans", []))
        for line in block.get("lines", [])
    ]
    return "\n".join(lines).strip()


def _is_noise(text: str) -> bool:
    """整块是不是噪声（表头 / 页脚 / 标题）。

    一个块里可能**混着**表头和正文（PDF 把「星期一」和课程排在同一个块里，
    每门课一行），所以逐行判断：只有每一行都是噪声，整块才算噪声。
    旧实现只要整块里出现「星期一」就把整块丢掉，于是这种 PDF 一门课都
    认不出来。
    """
    if not text:
        return True
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return True
    return all(_is_noise_line(line) for line in lines)


def _is_noise_line(line: str) -> bool:
    """单行是不是噪声。"""
    if re.fullmatch(r"\d{1,2}", line):  # 节次标号
        return True
    if re.fullmatch(r"(?:星期|周)[一二三四五六日天]", line):
        return True  # 星期表头
    return any(pattern.search(line) for pattern in _NOISE)


def _collect(page, number: int) -> list[_Block]:
    """收集正文块（剔除表头/页脚）。"""
    out: list[_Block] = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        text = _block_text(block)
        if _is_noise(text):
            continue
        x0, y0, x1, y1 = block["bbox"]
        out.append(_Block(page=number, x0=x0, x1=x1, y0=y0, y1=y1, text=text))
    return out


def _day_for_cy(headers, cy: float, tol: float = 18.0) -> int:
    """按 y 找这个块属于哪个星期。

    规则：**上方最近的那个星期表头**（容差 ``tol`` 像素，允许表头和内容
    在同一行上）。

    旧实现用「中点分界」（表头之间的中线），于是一行里排着两门课
    （探针里的「星期一」单独一行、两门课在下面）时，第二门课会被错挂给
    下一个星期。
    """
    if not headers:
        return 0
    above = [h for h in headers if h[2] <= cy + tol]
    if above:
        return max(above, key=lambda h: h[2])[0]
    return min(headers, key=lambda h: abs(h[2] - cy))[0]


def _row_bounds(centers: dict[int, float], height: float) -> list[tuple[int, float, float]]:
    """把星期中心排序成「行区间」``[(星期, 上界, 下界)]``。

    第 1 页实测顺序（从上到下）：日(68) 六(172) 五(276) 四(379) 三(483) 二(587) 一(691)。
    """
    ordered = sorted(centers.items(), key=lambda item: item[1])
    bounds: list[tuple[int, float, float]] = []
    for index, (day, y) in enumerate(ordered):
        upper = -1e9 if index == 0 else (ordered[index - 1][1] + y) / 2
        lower = 1e9 if index == len(ordered) - 1 else (y + ordered[index + 1][1]) / 2
        bounds.append((day, upper, lower))
    return bounds


# --------------------------------------------------------------------------- 文本工具
def _squash(text: str) -> str:
    """把换行也压成单个空格，保留**单词之间的空格**。

    旧实现把所有空白都删掉，于是「高等数学 王老师 场地:教学楼A201」被压成
    「高等数学王老师场地:教学楼A201」，字段和课名再也分不开（F11-imp）。
    空白正是字段之间最可靠的边界，必须留着。
    """
    return re.sub(r"[ \t\u3000\r\n]+", " ", text or "").strip()


#: 字段标签（带冒号）：场地 / 教师 / 周次 / 学分 …
_RE_FIELD_LABEL = re.compile(
    r"^(场地|上课地点|地点|教师|老师|周数|周次|学时|总学时|学分|备注|考核方式|教学班)\s*[:：]\s*"
)

#: 一整段周次（``1-16周`` / ``1,3,5周``）。
_RE_WEEKS_PIECE = re.compile(
    r"^\d{1,2}(?:\s*[-—–~～至到]\s*\d{1,2})?(?:\s*[,，]\s*\d{1,2}(?:\s*[-—–~～至到]\s*\d{1,2})?)*\s*周$"
)

#: 结尾挂着的人名（「王老师」）。
_RE_TEACHER_TAIL = re.compile(r"^[\u4e00-\u9fff]{1,3}老师$")

#: 地点关键词。
_PLACE_HINT = re.compile(r"(?:教学楼|教室|实验室|操场|机房|报告厅|礼堂|校区|场馆)")

_KIND_NAME = "name"
_KIND_WEEKS = "weeks"
_KIND_TEACHER = "teacher"
_KIND_PLACE = "place"
_KIND_WEEKDAY = "weekday"


def _tokenize(text: str) -> list[str]:
    """把一段文字切成「片段」。

    空白（空格 / 换行 / 制表符）是天然的字段分隔符 —— PDF 里每个字段
    通常各占一块。``/`` 也是教务系统导出的字段分隔符（「课名(1-2节)/
    教师:王老师/场地:教学楼A201/1-16周」），同样切开。

    少数 PDF 把汉字逐字断行，这时会把单字片段并回前一个片段
    （「第」「一」「教」「师」→「第一教师」）。
    """
    raw = [piece for piece in re.split(r"[\s\u3000/]+", text or "") if piece]
    merged: list[str] = []
    for piece in raw:
        if (merged and len(piece) == 1 and "\u4e00" <= piece <= "\u9fff"
                and len(merged[-1]) >= 1
                and "\u4e00" <= merged[-1][-1] <= "\u9fff"):
            merged[-1] = merged[-1] + piece
            continue
        merged.append(piece)
    return merged


def _is_weekday_token(value: str) -> bool:
    """是不是星期表头（「星期一」「周一」…）。"""
    text = (value or "").strip()
    return bool(re.fullmatch(r"(?:星期|周)[一二三四五六日天]", text))


def _classify_token(token: str) -> tuple[str, str]:
    """给一个片段定性：``(类型, 内容)``。"""
    value = token.strip()
    if _is_weekday_token(value):
        return _KIND_WEEKDAY, ""
    label = _RE_FIELD_LABEL.match(value)
    if label:
        kind_word = label.group(1)
        rest = value[label.end():].strip()
        if kind_word in ("周数", "周次"):
            return _KIND_WEEKS, rest
        if kind_word in ("教师", "老师"):
            return _KIND_TEACHER, rest
        if kind_word in ("场地", "上课地点", "地点"):
            return _KIND_PLACE, rest
        return _KIND_NAME, value
    if _RE_WEEKS_PIECE.match(value):
        return _KIND_WEEKS, value
    if _RE_TEACHER_TAIL.match(value):
        return _KIND_TEACHER, value
    if _PLACE_HINT.search(value):
        return _KIND_PLACE, value
    return _KIND_NAME, value


def _clean_name(text: str) -> str:
    """去掉课名里的噪声。"""
    value = re.sub(r"^[\d.．:：/／，,、\s]+", "", text or "")
    value = re.sub(_MARK_CLASS, "", value)
    value = value.strip(" /／、，,;；")
    # 星期表头偶尔和课名粘在一起（「星期一高等数学」）。
    value = re.sub(r"^(?:星期[一二三四五六日天]|周[一二三四五六日天])\s*", "", value)
    return value.strip()


def _strip_name(head: str) -> str:
    """从一段文本里取出课名（兼容旧调用点）。"""
    for token in reversed(_tokenize(head)):
        kind, content = _classify_token(token)
        if kind == _KIND_NAME and content:
            name = _clean_name(content)
            if name:
                return name
    return ""


def _detect_style(regions) -> str:
    """判断整篇 PDF 是「课名在前」还是「课名在后」。

    * ``"before"``：节次标记**之前**有一段以课名结尾（版式 A）；
    * ``"after"``：节次标记**之后**紧接着就是课名（版式 B）。

    判据要**成对**看：A 版式里标记之后是字段（``教师:…``），B 版式里
    标记之后是课名。混着判断会把下一门课的课名当成当前课的。
    """
    before_style = False
    after_style = False
    for before, after in regions:
        if _last_name_tokens(before) and after:
            kind, _ = _classify_token(after[0])
            if kind in (_KIND_TEACHER, _KIND_PLACE, _KIND_WEEKS):
                before_style = True
        if after:
            kind, content = _classify_token(after[0])
            if kind == _KIND_NAME and content:
                after_style = True
    if after_style and not before_style:
        return "after"
    if before_style and not after_style:
        return "before"
    # 两种迹象都有（或都没有）：以「节次标记之后紧跟课名」为准，
    # 因为课表格子（每个字段各占一行）几乎都是这种版式。
    return "after" if after_style else "before"


def _fields_after_mark(tokens) -> tuple[str, str, str, str]:
    """版式 B：从节次标记之后的片段里取课名与字段。"""
    name = ""
    teacher = ""
    place = ""
    weeks_text = ""
    for token in tokens:
        kind, content = _classify_token(token)
        if not content:
            continue
        if kind == _KIND_NAME:
            if not name:
                name = _clean_name(content)
            continue
        if kind == _KIND_TEACHER:
            teacher = teacher or content
        elif kind == _KIND_PLACE:
            place = place or content
        elif kind == _KIND_WEEKS:
            weeks_text = weeks_text or content
    return name, teacher, place, weeks_text


def _last_name_tokens(tokens) -> str:
    """从片段列表里取**最后一个**课名。"""
    for token in reversed(tokens):
        kind, content = _classify_token(token)
        if kind == _KIND_NAME and content:
            name = _clean_name(content)
            if name:
                return name
    return ""


def _scan_region(text: str) -> dict:
    """把一段文字拆成字段。

    返回 ``{"name": 课名, "teacher": ..., "place": ..., "weeks": ...}``。
    课名取**第一个**课名片段（后面跟着的字段属于下一门课）。
    """
    out = {"name": "", "teacher": "", "place": "", "weeks": ""}
    for token in _tokenize(text):
        kind, content = _classify_token(token)
        if not content:
            continue
        if kind == _KIND_WEEKS:
            out["weeks"] = out["weeks"] or content
        elif kind == _KIND_TEACHER:
            out["teacher"] = out["teacher"] or content
        elif kind == _KIND_PLACE:
            out["place"] = out["place"] or content
        elif not out["name"]:
            out["name"] = _clean_name(content)
    return out


def _last_name(text: str) -> str:
    """取一段文字里**最后**一个课名片段。"""
    for token in reversed(_tokenize(text)):
        kind, content = _classify_token(token)
        if kind == _KIND_NAME and content:
            name = _clean_name(content)
            if name:
                return name
    return ""


def _extract_weeks(tail: str) -> str:
    """抽周次文本：``1-16`` / ``13`` / ``4,16,19-20``。"""
    parts = _RE_WEEKS_PART.findall(_squash(tail))
    cleaned = [part.strip(",，、") for part in parts if part.strip(",，、")]
    if not cleaned:
        return ""
    return re.sub(r",+", ",", ",".join(cleaned)).strip(",")


def _clean_teacher(text: str) -> str:
    """教师名清理：去职称括号、被下一字段污染的部分、异常长串。"""
    text = text.strip()
    text = re.split(r"[（(，,、;/／]|校区|场地|教学班|考核方式|学分", text)[0].strip()
    if len(text) > 8 or not text:
        return ""
    return text


#: 常见中文姓氏（只取最常见的，用来判断「末尾这几个字是不是人名」）
_SURNAMES = set("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
                "戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳鲍史唐"
                "费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平"
                "黄和穆萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝"
                "董梁杜阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊"
                "胡凌霍虞万支柯昝管卢莫 _经房裘缪干解应宗丁宣邓郁单杭洪包诸左石"
                "崔吉钮龚程嵇邢滑裴陆荣翁荀羊於惠甄回家封芮羿储靳汲邴糜松井段富"
                "巫乌焦巴弓牧隗山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘钭厉戎祖武"
                "符刘景詹束龙叶幸司韶郜黎蓟薄印宿白怀蒲邰从鄂索咸籍赖卓蔺屠蒙池"
                "乔阴胥能苍双闻莘党翟谭贡劳逄姬申扶堵冉宰郦雍却璩桑桂濮牛寿通边"
                "扈燕冀郏浦尚农温别庄晏柴瞿阎充慕连茹习宦艾鱼容向古易慎戈廖庾终"
                "暨居衡步都耿满弘匡国文寇广禄阙东欧殳沃利蔚越夔隆师巩厍聂晁勾敖"
                "融冷訾辛阚那简饶空曾毋沙乜养鞠须丰巢关蒯相查后荆红游竺权逯盖益"
                "桓公庹")

#: 不是人名的常见「课程名尾字」（避免把「实训」「理论」当成人名）
_NOT_NAME_TAIL = ("实训", "理论", "实验", "实习", "劳动", "基础", "导论", "概论",
                  "实践", "课程", "双语", "写作", "阅读", "听说", "视听说")


def _teacher_tail(name: str) -> str:
    """从课程名末尾猜出教师名（2~4 字，以常见姓氏开头）。"""
    for length in (3, 2, 4):
        if len(name) <= length + 1:
            continue
        tail = name[-length:]
        if any(bad in tail for bad in _NOT_NAME_TAIL):
            continue
        if tail[0] in _SURNAMES and all("\u4e00" <= ch <= "\u9fff" for ch in tail):
            return tail
    return ""


def _looks_like_teacher_tail(name: str) -> bool:
    return bool(_teacher_tail(name))


# --------------------------------------------------------------------------- 切课
def _split_courses(text: str, weekday: int, *, source: str) -> list[DraftCourse]:
    """用 ``(X-Y节)`` 锚点把「一个星期的阅读序文本」切成课程。"""
    text = _squash(text)
    if not text:
        return []

    marks: list[tuple[int, int, int, int]] = []
    for pattern, single in (
        (_RE_PERIOD_RANGE, False),
        (_RE_PERIOD_SINGLE, True),
        (_RE_PERIOD_RANGE_BARE, False),
        (_RE_PERIOD_SINGLE_BARE, True),
    ):
        for match in pattern.finditer(text):
            first = int(match.group(1))
            last = first if single else int(match.group(2))
            marks.append((match.start(), match.end(), first, last))
    marks.sort()
    # 带括号和不带括号的写法可能命中同一段文字，只留一个。
    cleaned: list[tuple[int, int, int, int]] = []
    for mark in marks:
        if cleaned and mark[0] < cleaned[-1][1]:
            continue
        cleaned.append(mark)
    marks = cleaned
    if not marks:
        return []

    # 先把每个节次标记前后的文字切出来。
    regions: list[tuple[list[str], list[str]]] = []
    for index, (start, end, first, last) in enumerate(marks):
        head_start = marks[index - 1][1] if index else 0
        tail_end = marks[index + 1][0] if index + 1 < len(marks) else len(text)
        before = [t for t in _tokenize(text[head_start:start]) if t]
        after = [t for t in _tokenize(text[end:tail_end]) if t]
        regions.append((before, after))

    # 判断整篇文档是哪种版式（**逐门课判断会串**：A 版式里节次标记之后
    # 紧接着的是下一门课的课名，会被误认成当前课名）。
    style = _detect_style(regions)

    courses: list[DraftCourse] = []
    seen: set[tuple[str, int, int]] = set()
    for index, (start, end, first, last) in enumerate(marks):
        before, after = regions[index]
        if style == "after":
            # 版式 B：「(1-2节)课名 教师 场地:… 1-16周」
            name, teacher, place, weeks_text = _fields_after_mark(after)
        else:
            # 版式 A：「课名(1-2节)/教师:…/场地:…/1-16周」
            name = _last_name_tokens(before)
            teacher = place = weeks_text = ""
            for token in after:
                kind, content = _classify_token(token)
                if kind == _KIND_TEACHER:
                    teacher = teacher or content
                elif kind == _KIND_PLACE:
                    place = place or content
                elif kind == _KIND_WEEKS:
                    weeks_text = weeks_text or content
        if not name or len(name) < 2:
            continue
        teacher = _clean_teacher(teacher)

        low, high = (first, last) if first <= last else (last, first)
        key = (name, low, high)
        if key in seen:
            continue
        seen.add(key)

        courses.append(
            DraftCourse(
                name=name,
                teacher=teacher,
                location=place,
                day=int(weekday),
                start=low,
                end=high,
                mode="custom" if weeks_text else "all",
                weeks_text=weeks_text,
                source=source,
                raw=f"{name}|{low}-{high}|{weeks_text}|{place}|{teacher}",
            )
        )
    return courses


def _extras_start(page) -> float | None:
    """页脚「实践课程/其他课程」区块的 x 起点（x 才是阅读方向）。

    实测：这段文字出现在 y 轴末端（图例「◆: 理论」那一段所在行），
    在 x 方向上位于最右。取它的最小 x 作为分界，x 大于等于这个值的块归 extras，
    主流程里不再参与课程切分——否则里面的 `19-20周` 会被错挂到上一门课上。
    """
    xs: list[float] = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        text = _block_text(block)
        if "实践课程" in text or "其他课程" in text:
            xs.append(block["bbox"][0])
    return min(xs) if xs else None


def _is_extras_text(text: str) -> bool:
    """是不是页脚 extras 区块的文本。"""
    return ("实践课程" in text or "其他课程" in text
            or "共" in text and "周" in text
            or "◆:" in text or "◇:" in text or "图例" in text)


def _parse_extras(text: str, *, source: str) -> list[DraftCourse]:
    """解析末尾「实践课程 / 其他课程」这类不走节次表的条目。

    实测格式::

        实践课程：商务英语专业认知实践●刘瑜(共2周)/12-13周;
        其他课程：创业基础实训(文)刘宇慧(共8周)/1-8周/无;

    这些条目**没有节次**，星期与具体时间都缺：照样输出，但标 issue 让用户在
    预览里确认；教师缺失时留空。
    """
    out: list[DraftCourse] = []
    text = _squash(text)
    for block in re.split(r"(?:实践课程|其他课程)\s*[:：]", text):
        block = block.strip(" ;；")
        if not block:
            continue
        for chunk in re.split(r"[;；]", block):
            chunk = chunk.strip(" /／")
            if not chunk:
                continue
            match = re.match(r"(.+?)[(（]共\d+周[)）]", chunk)
            if not match:
                continue
            head = re.sub(_MARK_CLASS, "|", match.group(1))
            name, _, teacher = head.partition("|")
            if not teacher:
                # 「创业基础实训(文)刘宇慧」这种没有 ● 符号的：末尾 2~4 个汉字算教师。
                plain = name.strip(" /／、，,;；")
                tail = _teacher_tail(plain)
                if tail:
                    teacher = tail
                    name = plain[: len(plain) - len(tail)]
            name = name.strip(" /／、，,;；")
            teacher = _clean_teacher(teacher)
            if len(name) < 2:
                continue
            weeks_text = _extract_weeks(chunk[match.end():])
            course = DraftCourse(
                name=name,
                teacher=_clean_teacher(teacher),
                location="",
                day=1,
                start=1,
                end=2,
                mode="custom" if weeks_text else "all",
                weeks_text=weeks_text,
                source=source,
                raw=chunk,
            )
            course.issues.append("这条没有固定节次（实践/其他课程），星期与时间需确认")
            out.append(course)
    return out


# --------------------------------------------------------------------------- 主流程
def parse_pdf(path: str | Path, *, source: str = "pdf",
              progress: Any = None, total: int = 0) -> ImportResult:
    """解析文字型课表 PDF；扫描件自动退化到 OCR。

    ``progress`` 接收 :class:`labkit.ttimport.progress.Progress`，
    按页分摊回报。``total`` 是用户设定的学期总周数（0 表示未知），
    透传给周次解释与 OCR 兜底路径。
    """
    target = Path(path)
    result = ImportResult(source=source)
    doc = _open(target)
    per_day: dict[int, list[_Block]] = {}
    column_pages: set[int] = set()
    missing_header: list[int] = []
    page_count = 0
    extras_text = ""
    progress = as_progress(progress, text=f"读取 PDF {target.name}")
    try:
        page_total = max(1, len(doc))
        if progress is not None:
            progress.set(0.0, text=f"读取 PDF {target.name}")
        total_chars = 0
        for number, page in enumerate(doc, start=1):
            page_count = number
            total_chars += len((page.get_text() or "").strip())
            headers = _weekday_headers(page)
            blocks = _collect(page, number)
            height = float(page.rect.height)

            # 页脚「实践课程/其他课程」单独收走：它们不属于任何一星期，
            # 混进课程行会把 `19-20周` 这种周次错挂到上一门课上（实测踩过）。
            cut = _extras_start(page)
            if cut is not None:
                footer = [b for b in blocks if b.cx >= cut and _is_extras_text(b.text)]
                if footer:
                    extras_text += "".join(
                        b.text for b in sorted(footer, key=lambda b: (b.page, b.cx))
                    )
                    blocks = [b for b in blocks if b not in footer]

            columns = _column_layout(headers)
            if columns:
                column_pages.add(number)
                # 列式版式：表头横排，一列是一门课 —— 按 x 归星期。
                for block in blocks:
                    day = min(columns, key=lambda item: abs(item[1] - block.cx))[0]
                    per_day.setdefault(day, []).append(block)
            elif headers:
                for block in blocks:
                    day = _day_for_cy(headers, block.cy)
                    per_day.setdefault(day, []).append(block)
            else:
                # 没有表头（多为跨页续行）：沿用上一页的行归属。
                missing_header.append(number)
                known = {
                    day: sum(b.cy for b in items) / len(items)
                    for day, items in per_day.items()
                }
                for block in blocks:
                    day = min(known, key=lambda d: abs(known[d] - block.cy)) if known else 1
                    per_day.setdefault(day, []).append(block)

            if progress is not None:
                progress.advance(1.0 / page_total, text=f"第 {number}/{page_total} 页")

        result.meta["pages"] = page_count
        result.meta["textChars"] = total_chars
    finally:
        try:
            doc.close()
        except Exception:  # noqa: BLE001
            pass

    for day in sorted(per_day):
        # 列式版式：同一列里的块要**从上往下**读（y 为主）。
        # 行式版式：同一行里的块要**从左往右**读（x 为主）。
        blocks = sorted(
            per_day[day],
            key=lambda b: (b.page, b.cy, b.cx) if b.page in column_pages
            else (b.page, b.cx, b.cy),
        )
        # 块之间要留分隔符：教务 PDF 里「课名」「教师」「场地」常常各占一块，
        # 直接拼起来会变成「高等数学王老师场地:教学楼A201」，字段就再也分不开
        # （F11-imp）。
        text = "\n".join(block.text for block in blocks)
        result.courses.extend(_split_courses(text, day, source=source))

    # 页脚的实践/其他课程（已在收集阶段单独摘出，不混进任何星期）
    if extras_text:
        result.courses.extend(_parse_extras(extras_text, source=source))

    # 文字层实在解析不出东西，才退到 OCR。
    #
    # 旧实现是「总字符 < 40 ⇒ 直接转 OCR」，于是**有文字层的短 PDF**（比如
    # 一页只排了两门课的课表）也被丢给 OCR；OCR 环境没装好时用户一门课都
    # 导入不到（F12-imp）。现在先老老实实解析文字层，真的空空如也才退 OCR。
    if not result.courses and total_chars < 40:
        return _parse_via_ocr(target, result, progress=progress, total=total)

    result.meta["mode"] = "pdf-text"
    if missing_header:
        result.warnings.append(
            f"第 {'、'.join(str(n) for n in missing_header)} 页没有星期表头（跨页续行），"
            "内容已按 y 顺序并入相邻星期的课表。"
        )

    if not result.courses:
        result.warnings.append("没从 PDF 里解析出课程，可能不是标准教务课表格式。")
    apply_total(result, total)
    result.finalize()
    if progress is not None:
        progress.set(1.0, text="PDF 解析完成")
    return result


def _parse_via_ocr(path: Path, base: ImportResult, progress: Any = None,
                   total: int = 0) -> ImportResult:
    """扫描件 PDF：逐页渲染成图，走截图 OCR，再合并。"""
    from . import ocr as ocr_mod
    from ..common import paths

    if _fitz is None:
        raise PdfUnavailable(available()[1])
    base.warnings.append("这个 PDF 的文字层里没解析出课程，已改用 OCR 识别。")
    merged = ImportResult(source="pdf-ocr")
    doc = _open(path)
    progress = as_progress(progress, text=f"OCR 识别 {path.name}")
    try:
        temp_dir = paths.ensure_dir(paths.DATA_DIR / "tmp" / "pdf-ocr")
        page_total = max(1, len(doc))
        if progress is not None:
            progress.set(0.0, text=f"OCR 识别 {path.name}")
        for number, page in enumerate(doc, start=1):
            pixmap = page.get_pixmap(matrix=_fitz.Matrix(3.0, 3.0))
            temp = temp_dir / f"{path.stem}-p{number}.png"
            pixmap.save(str(temp))
            try:
                page_progress = (progress.slice(1.0 / page_total)
                                 if progress is not None else None)
                one = ocr_mod.parse_image(str(temp), progress=page_progress,
                                          total=total)
            except Exception as exc:  # noqa: BLE001
                merged.warnings.append(f"第 {number} 页 OCR 失败：{type(exc).__name__}: {exc}")
                continue
            finally:
                # 临时 PNG 用完就删。旧实现每页一张 PNG 永久留在
                # ``%APPDATA%/CampusPlanner/labkit/tmp/pdf-ocr`` 里，
                # 识别一次课表就攒下一堆垃圾（F13-imp）。
                try:
                    temp.unlink()
                except OSError:
                    pass
            for course in one.courses:
                course.source = "pdf-ocr"
                course.issues.append(f"来自 PDF 第 {number} 页的 OCR 结果")
                merged.courses.append(course)
            merged.periods.extend(one.periods)
            merged.warnings.extend(one.warnings)
    finally:
        try:
            doc.close()
        except Exception:  # noqa: BLE001
            pass
    apply_total(merged, total)
    merged.finalize()
    merged.meta["mode"] = "pdf-ocr"
    if progress is not None:
        progress.set(1.0, text="扫描版 OCR 完成")
    return merged


__all__ = ["PdfUnavailable", "available", "parse_pdf"]
