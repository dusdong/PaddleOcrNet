"""仅在独立的临时副本上审查缺损，保留原像素作证。"""
from math import ceil, floor
from bands import signal


def branch(rows, x, low, high):
    """窄带命中须全部来自同一跨轴分支，单根短线和接触端点都保留。"""
    i = floor(x)
    hits = [y for y in range(low, high) if signal(rows[y], x)]
    if not hits or hits[0] < low+4 or hits[-1] >= high-4:
        return
    seeds = {(j, y) for y in hits for j in range(i-2, i+2) if rows[y][j] <= 231}
    area, pending = set(), [min(seeds)]
    while pending:
        j, y = pending.pop()
        if (j, y) in area or not 0 <= j < len(rows[y]) or rows[y][j] > 231:
            continue
        if y <= low or y >= high-1 or abs(j+.5-x) > 32:
            return
        area.add((j, y))
        pending.extend((j+a, y+b) for a in (-1, 0, 1) for b in (-1, 0, 1))
    xs, ys = zip(*area)
    branches = sum((j-1, y) not in area for j, y in area)-len(set(ys))
    if (seeds <= area and min(xs) <= i-5 and max(xs) >= i+4 and branches >= 3
            and max(ys)-min(ys)+1 <= 2*(high-low)/3):
        return area, dict(hits=hits, forks=branches, bounds=[min(xs), min(ys), max(xs), max(ys)])


def isolate(rows, axes, hs, marks):
    copy = list(map(bytes, rows))
    for j, (_, x) in enumerate(axes[1:-1], 1):
        for r, ((_, a), (_, b)) in enumerate(zip(hs, hs[1:])):
            low, high = ceil(a+4), floor(b-4)
            item = branch(rows, x, low, high)
            if not item:
                continue
            area, detail = item
            if not axes[j-1][1]+4 < detail['bounds'][0] < detail['bounds'][2] < axes[j+1][1]-4:
                continue
            marks.append(dict(detail, axis=j, x=x, row=r, endpoints=[a, b],
                              clear=[detail['hits'][0]-low, high-1-detail['hits'][-1]]))
            for i, y in area:
                if isinstance(copy[y], bytes):
                    copy[y] = bytearray(copy[y])
                copy[y][i] = 255
    return list(map(bytes, copy))


def bridge(rows, clean, axes, hs, x, targets, gaps):
    """三轴同区间缺墨且两端实墨一致。仅做局部闭合假设，不增加远轴票。"""
    copy = list(clean)
    left = max(a for _, a in axes if a < x)
    right = min(a for _, a in axes if a > x)
    near = [left, x, right]
    for r in targets:
        lo, hi = ceil(hs[r][1]+4), floor(hs[r+1][1]-4)
        missing = [[i for i in range(lo, hi) if not signal(rows[i], p)] for p in near]
        hole = missing[1]
        if not hole or missing[0] != hole or missing[2] != hole:
            continue
        start, end = hole[0], hole[-1]+1
        if (len(hole) != end-start or len(hole) < 4 or len(hole) > (hi-lo)/3
                or min(start-lo, hi-end) < 10):
            continue
        far = [p for _, p in axes if p not in near and all(signal(row, p) for row in rows[lo:hi])]
        if len(far) < 2:
            continue
        if any(min(rows[i][floor(p)-2:floor(p)+2]) <= 231 for i in hole for p in near):
            continue
        gaps.append(dict(axes=near, far=far, row=r, window=[lo, hi],
                         interval=[start, end], runs=[start-lo, hi-end]))
        # 只借用断口上沿四像素中心带作闭合试算，真实端点、交点和其它边不补。
        for i in hole:
            row = bytearray(clean[i])
            for p in near:
                j = floor(p)
                row[j-2:j+2] = rows[start-1][j-2:j+2]
            copy[i] = bytes(row)
    return copy
