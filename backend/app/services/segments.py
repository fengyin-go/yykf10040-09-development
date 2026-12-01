"""分段区间运算：所有工程量都按现场段落（半开区间 [start, end)，单位：米）记账。

设计要点（对应 S11 交割规则）：
- 相交的实测回报按现场段落取并集记量，绝不按回报长度累加；
- 重传/重复回报通过业务去重键幂等，不产生新段落；
- 区间端点（第 4 米、第 7 米等）只作为切分点，零长度端点不重复计长。
"""
from __future__ import annotations

from typing import Iterable, Sequence

Segment = tuple[int, int]


def as_segment(value: Sequence[float] | Segment) -> Segment:
    """把 [start, end] 规整为整数半开区间，非法区间抛 ValueError。"""
    start, end = int(value[0]), int(value[1])
    if end <= start:
        raise ValueError(f"段落起点必须小于终点：{value!r}")
    return start, end


def segment_length(segment: Sequence[float]) -> int:
    start, end = as_segment(segment)
    return end - start


def merge_segments(segments: Iterable[Sequence[float]]) -> list[Segment]:
    """合并相交或首尾相接的区间，返回有序、互不相交的区间列表。"""
    items = sorted(
        (int(start), int(end))
        for start, end in segments
        if int(end) > int(start)
    )
    merged: list[list[int]] = []
    for start, end in items:
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        elif end > merged[-1][1]:
            merged[-1][1] = end
    return [(start, end) for start, end in merged]


def union_length(segments: Iterable[Sequence[float]]) -> int:
    """并集总长（去重后的现场段落长度）。"""
    return sum(end - start for start, end in merge_segments(segments))


def intersect_segments(a: Sequence[float], b: Sequence[float]) -> Segment | None:
    """两个区间的交集；仅端点相接时返回 None（零长度不计）。"""
    a0, a1 = as_segment(a)
    b0, b1 = as_segment(b)
    start, end = max(a0, b0), min(a1, b1)
    return (start, end) if end > start else None


def subtract_segment(base: Sequence[float], cut: Sequence[float]) -> list[Segment]:
    """从 base 中减去 cut 覆盖的部分，返回剩余区间（可能两段）。"""
    b0, b1 = as_segment(base)
    c0, c1 = as_segment(cut)
    result: list[Segment] = []
    if c0 > b0:
        result.append((b0, min(c0, b1)))
    if c1 < b1:
        result.append((max(c1, b0), b1))
    return [(s, e) for s, e in result if e > s]


def partition_by_cuts(endpoints: Iterable[float], *, low: int = 0, high: int | None = None) -> list[Segment]:
    """按所有切分端点把 [low, high] 切成 elementary 段落。"""
    cuts = sorted({int(round(float(p))) for p in endpoints})
    bounds = [low, *cuts]
    if high is not None:
        bounds.append(int(high))
    ordered = sorted(set(bounds))
    return [(a, b) for a, b in zip(ordered, ordered[1:]) if b > a]


def covers(segment: Sequence[float], point_or_interval: Sequence[float]) -> bool:
    """segment 是否完整覆盖 point_or_interval。"""
    s0, s1 = as_segment(segment)
    p0, p1 = as_segment(point_or_interval)
    return s0 <= p0 and p1 <= s1


def format_range(segment: Sequence[float]) -> str:
    start, end = as_segment(segment)
    return f"第{start}至{end}米"
