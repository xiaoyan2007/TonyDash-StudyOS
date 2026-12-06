"""CSV / Excel 课表导入。

两条策略，按数据形态自动选择：

* **规整行表**：每行一门课，列名可识别（课程名/星期/节次/周次/教师/地点/教室），
  逐行映射 —— 这是教务系统导出的 Excel 的典型形态；
* **课表格子**：表头是星期、行首是节次，每个数据格就是一门课 ——
  直接交给单格解析器，和学生自己排的课表一致。

CSV 读取**优先用标准库**，不强制依赖 pandas；Excel 用 openpyxl（主程序环境已装），
两者都缺席时给出明确提示而不是崩掉。
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from . import cell_parser, fields, text_parser
from .models import DraftCourse, ImportResult, apply_total

# --------------------------------------------------------------- 列名识别
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("课程名称", "课程名", "课程", "科目", "教学班名称", "名称", "课名",
             "coursename", "course", "name", "subject"),
    "teacher": ("教师", "老师", "任课教师", "授课教师", "任课老师", "上课教师",
                "teacher", "instructor"),
    "day": ("星期", "周几", "上课星期", "weekday", "day", "week"),
    "period": ("节次", "节", "上课节次", "时间", "上课时间", "period", "section",
               "time", "第几节"),
    "weeks": ("周次", "上课周次", "周数", "教学周", "weeks", "weeklist",
              "weekrange", "weekspan"),
    "location": ("地点", "上课地点", "教室", "上课教室", "场地", "position",
                 "room", "location", "classroom"),
    "note": ("备注", "说明", "note", "remark", "memo"),
}

DAY_WORDS = {1: ("一", "1", "mon", "周一", "星期一"), 2: ("二", "2", "tue"),
             3: ("三", "3", "wed"), 4: ("四", "4", "thu"),
             5: ("五", "5", "fri"), 6: ("六", "6", "sat"),
             7: ("日", "天", "7", "sun")}


def _norm_header(value: str) -> str:
    return re.sub(r"[\s_*（）()：:]", "", str(value or "")).lower()


def map_columns(header: list[str]) -> dict[str, int]:
    """把表头映射成 ``{字段: 列号}``。"""
    mapping: dict[str, int] = {}
    normalized = [_norm_header(h) for h in header]
    for field, aliases in COLUMN_ALIASES.items():
        for index, head in enumerate(normalized):
            if not head:
                continue
            if index in mapping.values():
                continue
            if head in aliases or any(head == _norm_header(a) for a in aliases):
                mapping[field] = index
                break
        else:
            for index, head in enumerate(normalized):
                if not head or index in mapping.values():
                    continue
                if any(_norm_header(a) in head for a in aliases if len(a) >= 2):
                    mapping[field] = index
                    break
    return mapping


def _parse_day(value: str) -> int | None:
    text = fields.clean(value)
    if not text:
        return None
    found = fields.extract_weekday(text)
    if found:
        return found
    for day, words in DAY_WORDS.items():
        for word in words:
            if text == word or text.lower() == word:
                return day
    match = re.search(r"[1-7]", text)
    if match:
        return int(match.group(0))
    return None


def _decode_bytes(raw: bytes) -> str:
    """按正确顺序把 CSV 字节解码成文本。

    旧顺序是 utf-8-sig → utf-8 → gbk → gb18030 → utf-16，**utf-8 排在
    utf-16 前面**。UTF-16LE 的字节里几乎每两个字节就有一个 NUL，utf-8 解码
    往往「成功」但得到一堆带 NUL 的乱码 —— 于是 UTF-16（无 BOM）的课表
    整体导入失败，一门课都进不来（F14-imp）。

    现在先看 BOM：有没有 BOM 就用它指明的编码；没有 BOM 时用「NUL 字节
    占比」判断是不是 UTF-16，再排 utf-8 / gbk / gb18030。
    """
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace")
    if raw.startswith(b"\xff\xfe"):
        return raw.decode("utf-16-le", errors="replace")
    if raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16-be", errors="replace")
    # 无 BOM：UTF-16 的 ASCII 内容每字节一个 NUL
    sample = raw[:4096]
    if sample:
        zeros = sample.count(0)
        if zeros and zeros * 4 >= len(sample):
            try:
                return raw.decode("utf-16-le")
            except UnicodeDecodeError:
                pass
    for encoding in ("utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _rows_from_csv(path: Path) -> list[list[str]]:
    raw = path.read_bytes()
    text = _decode_bytes(raw)
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
    except csv.Error:
        dialect = csv.excel
    # newline="" 很重要：否则 csv 模块会把单元格里的换行当成记录结束，
    # 报 "new-line character seen in unquoted field"。
    reader = csv.reader(io.StringIO(text, newline=""), dialect)
    return [[c.strip() for c in row] for row in reader if any(c.strip() for c in row)]


def _rows_from_excel(path: Path) -> list[list[str]]:
    try:
        import openpyxl  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "读取 Excel 需要 openpyxl：请先安装（py -3 -m pip install openpyxl）"
        ) from exc
    book = openpyxl.load_workbook(path, data_only=True, read_only=True)
    sheet = book[book.sheetnames[0]]
    rows: list[list[str]] = []
    for row in sheet.iter_rows(values_only=True):
        cells = ["" if v is None else str(v).strip() for v in row]
        if any(cells):
            rows.append(cells)
    book.close()
    return rows


def rows_from_file(path: Path) -> list[list[str]]:
    """按扩展名读取为二维字符串表。"""
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm", ".xltx"):
        return _rows_from_excel(path)
    if suffix == ".xls":
        raise RuntimeError("旧版 .xls 请先另存为 .xlsx 或 CSV。")
    if suffix in (".csv", ".txt", ".tsv"):
        return _rows_from_csv(path)
    # 未知扩展名：先当 CSV 试，失败再试 Excel
    try:
        return _rows_from_csv(path)
    except Exception:
        return _rows_from_excel(path)


def _is_grid_shape(rows: list[list[str]]) -> tuple[int, list[tuple[int, int]]] | None:
    """识别「课表格子」形态；返回 ``(表头行号, [(列号, 星期), …])``。

    **必须带上列号**：表头第一列常常是「节次」这种非星期列，如果只按
    ``enumerate(days)`` 把第 n 个星期当成第 n 列，整张表就会**整体右移
    一天**（F7-imp）。返回列号才能把星期和它真正的列对上。
    """
    for index, row in enumerate(rows[:8]):
        days = [fields.extract_weekday(cell) for cell in row]
        hit = sum(1 for d in days if d)
        if hit >= 2 and len(row) <= hit + 2:
            return index, [(col, day) for col, day in enumerate(days) if day]
    return None


def _align_offset(header_row: list[str], day_cols: list[tuple[int, int]],
                  data_row: list[str]) -> int:
    """数据行相对表头的列偏移（-1 / 0 / +1）。

    课表格子的列对齐有三种常见形态：

    * 表头有「节次」列、数据行也有节次列 → 偏移 0；
    * 表头只有星期、数据行第 1 格是节次（多出来的一列）→ 偏移 +1；
    * 表头有「节次」列、数据行第 1 格直接是课程（节次并进单元格）→ 偏移 -1。

    靠「数据行第 1 格像不像节次」来判，比靠列数猜稳得多。
    """
    if not day_cols:
        return 0
    label_like = bool(fields.extract_periods(data_row[0], allow_bare=True)) if data_row else False
    if not label_like and len(data_row) == 1:
        label_like = bool(re.fullmatch(r"\d{1,2}", data_row[0].strip()))
    header_first = day_cols[0][0]
    if label_like:
        # 数据行第 1 格是节次
        return 1 if header_first == 0 else 0
    # 数据行第 1 格是课程：表头第 0 列是星期时直接对齐，否则往前挪一格
    return 0 if header_first == 0 else -1


#: 溢出的列是不是「周次碎片」：只允许数字、范围、顿号逗号和「周」字。
_RE_WEEK_FRAGMENT = re.compile(r"^\d{1,2}(?:\s*[-~～至到]\s*\d{1,2})?$")


def _looks_like_week_fragment(text: str) -> bool:
    """判断一个单元格是不是被逗号切开的周次碎片（如 ``3`` / ``6-10周``）。"""
    value = fields.clean(text).replace("周", "").strip()
    if not value:
        return True
    return bool(_RE_WEEK_FRAGMENT.match(value))


def _rejoin_weeks_columns(rows: list[list[str]], mapping: dict[str, int]) -> list[list[str]]:
    """把 CSV 未加引号的周次列重新接回去（F6-imp）。

    教务系统导出的 CSV 常写成 ``高数,周一,1-2,1,3,5周`` —— 周次里的逗号
    没加引号，csv 解析器会把它切成三列，于是周次只剩第一个「1」
    （原实现是 ``or raw_weeks`` 兜底，兜底拿到的也是被切碎的第一格）。

    修法：只有当「周次」是**表头最后一列**、且多出来的格子全都像周次碎片
    （纯数字或数字范围）时，才把它们接回周次列。判断保守一点是为了不
    把教师名、地点误吞进周次里。
    """
    weeks_index = mapping.get("weeks")
    if weeks_index is None or len(rows) < 2:
        return rows
    header_len = len(rows[0])
    if weeks_index != header_len - 1:
        # 周次不在最后一列：多出来的格子可能属于后面的列，不敢动
        return rows
    out = [rows[0]]
    for row in rows[1:]:
        if len(row) <= header_len:
            out.append(row)
            continue
        extra = row[header_len:]
        if not all(_looks_like_week_fragment(cell) for cell in extra):
            out.append(row)
            continue
        merged = list(row[:header_len])
        parts = [merged[weeks_index]] + extra
        merged[weeks_index] = ",".join(p for p in parts if p.strip())
        out.append(merged)
    return out


def parse_rows(rows: list[list[str]], *, source: str = "excel",
               total: int = 0) -> ImportResult:
    """解析二维表（Excel/CSV 共用）。"""
    result = ImportResult(source=source, meta={"rows": len(rows)})
    if not rows:
        result.warnings.append("文件里没有数据。")
        return result

    grid = _is_grid_shape(rows)
    mapping = map_columns(rows[0])
    rows = _rejoin_weeks_columns(rows, mapping)

    if grid and not ({"name", "day"} <= set(mapping)):
        header_index, day_cols = grid
        for row in rows[header_index + 1:]:
            label = row[0] if row else ""
            # 节次列常写成「1-2」「3」，不带「节」字（allow_bare=True），
            # 否则整行课会被丢掉（F15-imp）。
            periods = fields.extract_periods(label, allow_bare=True)
            if periods is None and re.fullmatch(r"\d{1,2}", label.strip()):
                periods = (int(label.strip()), int(label.strip()))
            if periods is None:
                continue
            low, high = periods
            offset = _align_offset(rows[header_index], day_cols, row)
            for col, day in day_cols:
                position = col + offset
                if position < 0 or position >= len(row):
                    continue
                text = row[position]
                if fields.is_noise(text):
                    continue
                course = cell_parser.parse_cell(
                    text, day=day, start=low, end=high, source=source, raw=text,
                )
                if course is not None:
                    result.courses.append(course)
        result.meta["mode"] = "grid"
        apply_total(result, total)
        result.finalize()
        return result

    if not mapping:
        result.warnings.append(
            "认不出表头列名（需要「课程名/星期/节次/周次」之类）。"
            "如果这是课表格子，请确保表头有「星期一…星期日」。"
        )
        return result

    for row in rows[1:]:
        def cell(field: str) -> str:
            index = mapping.get(field)
            if index is None or index >= len(row):
                return ""
            return fields.clean(row[index])

        name = cell("name")
        if not name or fields.is_noise(name):
            continue
        day = _parse_day(cell("day"))
        periods = fields.extract_periods(cell("period"), allow_bare=True)
        raw_weeks = cell("weeks")
        # 「周次」列常写成 1-16 / 1-16周 / 1-15周(单)，这里同时取周次与单双周
        parity = fields.extract_parity(raw_weeks)
        weeks_text = fields.clean_weeks_text(
            fields.extract_weeks_text(raw_weeks) or raw_weeks)
        location = cell("location")
        teacher = cell("teacher")
        # 教师列要真的过滤一下：旧实现写成
        # ``teacher if fields.looks_like_teacher(teacher) else teacher``，
        # 两个分支一模一样，过滤完全无效（F17-imp）。这里只丢**明显不是
        # 姓名**的内容（纯数字、纯符号），中文姓名与含拉丁字母的名字都保留。
        if teacher and not fields.looks_like_teacher(teacher) \
                and not re.search(r"[A-Za-z]", teacher):
            teacher = ""

        course = DraftCourse(
            name=name,
            teacher=teacher,
            location=location,
            day=int(day or 1),
            start=int(periods[0]) if periods else 1,
            end=int(periods[1]) if periods else (int(periods[0]) if periods else 1),
            mode="custom" if (weeks_text or parity) else "all",
            weeks_text=weeks_text,
            parity=parity,
            note=cell("note"),
            source=source,
            raw=" | ".join(row),
        )
        if day is None:
            course.issues.append("缺少星期，已默认周一")
        result.courses.append(course)

    result.meta["mode"] = "table"
    result.meta["columns"] = sorted(mapping)
    apply_total(result, total)
    result.finalize()
    return result


def parse_file(path: Path, *, source: str = "", total: int = 0) -> ImportResult:
    """读取并解析 CSV/Excel 文件。

    ``total`` 是用户设定的学期总周数（0 表示未知）：透传给
    :func:`parse_rows`，让「1-16周」这类文本按真实学期长度解释，
    也避免解析器擅自把学期缩成 16 周（F1-imp）。
    """
    path = Path(path)
    if not path.is_file():
        result = ImportResult(source=source or "file")
        result.warnings.append(f"文件不存在：{path}")
        return result
    try:
        rows = rows_from_file(path)
    except Exception as exc:
        result = ImportResult(source=source or path.suffix.lstrip("."))
        result.warnings.append(str(exc))
        return result
    result = parse_rows(rows, source=source or path.suffix.lstrip(".").lower(),
                        total=total)
    result.meta["file"] = str(path)
    return result


def parse_delimited_text(text: str, *, source: str = "csv", total: int = 0) -> ImportResult:
    """把一段制表符/逗号分隔的文本当作表格解析（用户直接粘贴表格时用）。"""
    lines = [line for line in str(text or "").splitlines() if line.strip()]
    if not lines:
        return ImportResult(source=source)
    delimiter = "\t" if "\t" in lines[0] else ","
    rows = [[c.strip() for c in line.split(delimiter)] for line in lines]
    return parse_rows(rows, source=source, total=total)


__all__ = [
    "parse_file", "parse_rows", "parse_delimited_text", "rows_from_file",
    "map_columns", "COLUMN_ALIASES", "text_parser",
]
