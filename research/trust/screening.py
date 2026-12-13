"""自动区只读像素和版面。没有明确的重复图案证据时保留原检出。"""
from collections import Counter
from math import ceil, floor
from re import compile

DARK = compile(rb'[\x00-\x7f]+')


def components(rows):
    """用逐行墨段追踪八邻域部件。与表线连成的大部件不参与图元投票。"""
    active = []
    limit = min(len(rows), len(rows[0])) / 4
    for y, row in enumerate(rows+[b'']):
        groups = {id(g): g for _, _, g in active}
        current = []
        for match in DARK.finditer(row):
            a, b = match.span()
            touching = {id(g): g for x, u, g in active if x <= b and a <= u}
            group = next(iter(touching.values()), [])
            for other in list(touching.values())[1:]:
                group.extend(other)
                groups.pop(id(other), None)
                for segment in active+current:
                    if segment[2] is other:
                        segment[2] = group
            group.append((a, b, y))
            current.append([a, b, group])
        for _, _, group in current:
            groups.pop(id(group), None)
        for group in groups.values():
            left = min(a for a, _, _ in group)
            right = max(b for _, b, _ in group)
            top = min(j for _, _, j in group)
            w, h = right-left, y-top
            if 3 <= min(w, h) and max(w, h) <= limit:
                ink = {(x-left, j-top) for a, b, j in group for x in range(a, b)}
                if len(ink) >= 12:
                    yield left, top, w, h, ink
        active = current


def automatic(pixels, view):
    tables = [r for r in view['layout']['regions'] if r['type'] == 5]
    if view['status'] != 'ok' or len(tables) != 1:
        return dict(accepted=False, reason='无唯一可用自动表区', evidence={})
    bounds = tables[0]['bounds']
    x, y = (max(0, floor(bounds['min'+key])) for key in 'XY')
    u, v = (min(n, ceil(bounds['max'+key])) for key, n in zip('XY', (len(pixels[0]), len(pixels))))
    if u <= x or v <= y:
        raise ValueError('自动表区为空')
    marks = Counter()
    compact = []
    total = 0
    for a, b, w, h, ink in components([row[x:u] for row in pixels[y:v]]):
        total += 1
        # 保留近邻成串的重复字形。排除空框和横贯一格的长条。
        if .2*w*h <= len(ink) <= .8*w*h and .25*h <= w <= 1.2*h:
            compact.append((a, b, w, h))
        mirror = max(sum((w-1-i, j) in ink for i, j in ink),
                     sum((i, h-1-j) in ink for i, j in ink))
        if mirror >= .9*len(ink):
            marks[w, h, len(ink)] += 1
    repeats = [(*key, n) for key, n in marks.most_common() if n >= 3]
    repeated = sum(r[-1] for r in repeats)
    aligned = 0
    for a, b, w, h in compact:
        if any(0 <= i-a-w < .4*h and abs(j-b) <= .2*h and .8*h <= k <= 1.2*h
               for i, j, _, k in compact):
            aligned += 1
            if aligned == 2:
                break
    evidence = dict(rect=[x, y, u-x, v-y], total=total, motifs=repeats, pairsUpToTwo=aligned)
    # 单一种轮廓重复也可能是整列相同数字。
    if total >= 12 and len(repeats) >= 2 and repeated >= .75*total and aligned < 2:
        return dict(accepted=False, reason='孤立对称图元占主导，缺少近邻字串', evidence=evidence)
    return dict(accepted=True, reason='未证实孤立重复图案，保留自动区域', evidence=evidence)
