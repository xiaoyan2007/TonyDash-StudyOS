"""多来源课表合并：把「PDF / 多张照片 / Excel / 粘贴文本」解析出的课程
**合并成同一张课表**。

这是本需求的落点：「可以同时识别多张图片，把提取的信息整合为同一张课表」。

合并规则（每一条都对应真实会遇到的情况）：

1. **同一天 + 同一节次 + 同名** → 视为同一门课，合并周次（取并集），
   教师/地点非空的那个胜出（避免某张图恰好没识别到）；
2. **同名但节次不同** → 两个条目（例如同一门课周一第 1-2 节、周三第 3-4 节）；
3. **同名但星期不同** → 同上，各自保留；
4. 教师/地点在某条缺省时，用另一条补上（用户明确要求「缺省留空」，
   但**能补的时候应该补**，所以这里是「有就用有」）。

重复的判定必须用**周次集合**而不是文本，否则 `1-16周` 和 `1-16` 会被当成不同。
"""

from __future__ import annotations

from . import weeks as weeks_mod
from .models import DraftCourse, ImportResult


def _week_set(course: DraftCourse, total: int) -> set[int]:
    if course.week_list:
        return set(course.week_list)
    if course.mode in ("odd", "even", "all"):
        return weeks_mod.expand(course.mode, "", total)
    return set()


def merge_results(results: list[ImportResult], *, source: str = "merged") -> ImportResult:
    """把多个 :class:`ImportResult` 合并成一个。"""
    merged = ImportResult(source=source)
    total = max((r.total_weeks for r in results if r.total_weeks), default=0)

    for result in results:
        merged.warnings.extend(result.warnings)
        merged.periods.extend(result.periods)
        # 每个输入只登记一条来源记录；之前写成按 result.meta 的每个键追加，
        # 会把同一个输入重复登记多次（pdf 3 条、照片各 4 条）。
        merged.meta.setdefault("sources", []).append(
            {"source": result.source, "mode": (result.meta or {}).get("mode")}
        )
        merged.courses.extend(result.courses)

    merged.total_weeks = total or merged.total_weeks
    merged.resolve_weeks()
    _merge_duplicates(merged)
    merged.finalize()
    return merged


def _merge_duplicates(result: ImportResult) -> int:
    """合并「同天 + 同节次 + 同名」的重复课程，返回合并数量。

    与 :meth:`ImportResult.dedupe` 的区别：dedupe 按 ``key`` 做严格相等，
    这里额外做了「教师/地点互补」和「周次合并」。

    周次必须按**集合**合并，而且要用 :func:`_week_set` 把「每周都上」
    展开成完整集合：``all`` 模式的 ``week_list`` 是空的，直接并集会把
    「1-16 周」的课和「1-8 周」的课合并成只剩 1-8 周（F8-imp）。
    """
    by_key: dict[tuple, DraftCourse] = {}
    removed = 0
    total = result.total_weeks
    for course in result.courses:
        key = (course.name.strip(), int(course.day), int(course.start), int(course.end))
        kept = by_key.get(key)
        if kept is None:
            by_key[key] = course
            continue

        # 周次并集（按集合，不按文本）
        union = _week_set(kept, total) | _week_set(course, total)
        if union:
            kept.week_list = sorted(union)
            # 只要有一方写了**显式周次**（自定义文本或单双周），合并后就必须
            # 继续保留「显式」语义（F2-imp / F8-imp）。旧实现无条件调用
            # ``infer_mode`` 回判：并集恰好等于整个学期时，课程被改成
            # 「每周都上」且原始周次文本被清空 —— 用户随后把学期从 16 周
            # 改成 20 周，这门课就被放大成 1-20 周（明明源表只写 1-16 周）。
            explicit = (
                kept.mode in ("custom", "odd", "even")
                or course.mode in ("custom", "odd", "even")
                or kept.parity in ("odd", "even")
                or course.parity in ("odd", "even")
            )
            if explicit:
                kept.mode = "custom"
                kept.weeks_text = weeks_mod.compress_ranges(union)
            else:
                mode, text = weeks_mod.infer_mode(kept.week_list, total)
                kept.mode = mode
                kept.weeks_text = text
            kept.parity = ""
        # 教师/地点：非空者胜出；两边都有且不同则保留更长的那个
        for field in ("teacher", "location"):
            mine = getattr(kept, field, "").strip()
            other = getattr(course, field, "").strip()
            if not mine and other:
                setattr(kept, field, other)
            elif mine and other and mine != other and len(other) > len(mine):
                setattr(kept, field, other)
        removed += 1

    if removed:
        result.courses = list(by_key.values())
        result.warnings.append(f"合并了 {removed} 条重复课程（同天同节次同名）。")
    return removed


__all__ = ["merge_results"]
