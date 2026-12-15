"""以原图孤立墨块和邻笔复核边界。坐标均从零开始。"""
from math import ceil, floor
from bands import signal, transpose
from geometry import Unknown, cross, evaluate


def island(rows, seed, bounds):
    """八连通分量须完全脱离窗口四边，触边仍可能是残线。"""
    left, top, right, bottom = bounds
    stack, seen = [seed], set()
    while stack:
        x, y = stack.pop()
        if (x, y) in seen or not (0 <= y < len(rows) and 0 <= x < len(rows[y])):
            continue
        if rows[y][x] > 231:
            continue
        if not left < x < right-1 or not top < y < bottom-1:
            raise Unknown('墨迹接触窗口边缘')
        seen.add((x, y))
        stack.extend((x+i, y+j) for i in (-1, 0, 1) for j in (-1, 0, 1))
    return seen


def box(area):
    xs, ys = zip(*area)
    return [min(xs), min(ys), max(xs), max(ys)]


def horizontal(rows, axis, left, right, mark):
    """跨轴主笔须有分支，内部短笔还须有上下相邻的平行笔画。"""
    lo, hi = ceil(cross(axis, left)[1]+4), floor(cross(axis, right)[1]-4)
    window = (lo, 0, hi, len(rows))
    columns = transpose(rows)
    hits = [x for x in range(lo, hi) if signal(columns[x], evaluate(axis, x+.5))]
    parts = []
    mark.update(hits=hits, parts=parts)
    if not hits or hits[0] < lo+4 or hits[-1] >= hi-4 or len(hits) > .35*(hi-lo):
        raise Unknown('横迹过长或靠近端点')
    seen = set()
    for x in hits:
        y = floor(evaluate(axis, x+.5))
        for j in range(y-2, y+2):
            if (x, j) in seen or rows[j][x] > 231:
                continue
            area = island(rows, (x, j), window)
            seen.update(area)
            a, b, c, d = box(area)
            distances = [v+.5-evaluate(axis, u+.5) for u, v in area]
            forks = sum((u, v-1) not in area for u, v in area)-(c-a+1)
            if max(map(abs, distances)) > 32 or c-a+1 > .4*(hi-lo):
                raise Unknown('疑似长横界或外部笔画')
            main = min(distances) <= -2 and max(distances) >= 2 and forks >= 2
            parts.append(dict(box=[a, b, c, d], forks=forks, main=main))
    anchors = [item['box'] for item in parts if item['main']]
    if not anchors or len(anchors) == len(parts):
        raise Unknown('缺少跨轴主笔或独立内笔')
    for item in parts:
        if item['main']:
            continue
        a, b, c, d = item['box']
        if not any(l < a and c < r and t < b and d < u for l, t, r, u in anchors):
            raise Unknown('短横不在跨轴字形内')
        # 上下各有一行与内笔大部分重叠，单条线或断成数段的横界不够。
        neighbors = [y for y in range(max(0, b-6), min(len(rows), d+7))
                     if (y < b or y > d) and
                     sum(v <= 231 for v in rows[y][a:c+1]) >= .75*(c-a+1)]
        if not neighbors or neighbors[0] >= b or neighbors[-1] <= d:
            raise Unknown('缺少短横两侧的邻笔')
        item['neighbors'] = neighbors
    return seen


def erase(rows, points):
    """浅复制未变行，只清理确认的孤立分量。"""
    clean = list(map(bytes, rows))
    for x, y in points:
        if isinstance(clean[y], bytes):
            clean[y] = bytearray(clean[y])
        clean[y][x] = 255
    return list(map(bytes, clean))


def capped(rows, x, lo, hi, left, right):
    """带偏心短帽的竖笔须另有邻字与其上下对齐。"""
    i = floor(x)
    hits = [y for y in range(lo, hi) if signal(rows[y], x)]
    if not hits or hits[0] < lo+4 or hits[-1] >= hi-4:
        raise Unknown('竖迹贴近端点')
    seeds = {(u, y) for y in hits for u in range(i-2, i+2) if rows[y][u] <= 231}
    bounds = (ceil(left+4), lo, floor(right-4), hi)
    area = island(rows, min(seeds), bounds)
    a, b, c, d = box(area)
    height = d-b+1
    if not seeds <= area or height > 2*(hi-lo)/3 or height < 10:
        raise Unknown('竖迹不孤立或过长')
    stem = [u for u in range(a, c+1) if all((u, y) in area for y in range(b+height//3, d+1))]
    if not stem or i not in stem or c-a+1 < 2*len(stem) or c-a+1 > height:
        raise Unknown('缺少偏心短帽')
    outside = [(u, y) for u, y in area if u not in stem]
    if max(y for _, y in outside) >= b+height//3 or min(stem)-a < len(stem):
        raise Unknown('竖迹缺少独立短帽')
    visited = set()
    for u in range(a-1, max(bounds[0], a-height)-1, -1):
        for y in range(b, d+1):
            if rows[y][u] > 231 or (u, y) in visited:
                continue
            other = island(rows, (u, y), bounds)
            visited.update(other)
            l, t, r, z = box(other)
            if (r < a-1 and r-l >= height/3 and abs(t-b) <= 2 and abs(z-d) <= 2
                    and len(other) < .8*(r-l+1)*(z-t+1)):
                return dict(box=[a, b, c, d], stem=stem, neighbor=[l, t, r, z])
    raise Unknown('缺少对齐的邻字')
