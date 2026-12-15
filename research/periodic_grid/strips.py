"""只验证原图同色等宽的平行线网格。所有轴、相位和短线均从像素提取。"""
from collections import Counter
from itertools import groupby
from math import gcd

from audit_grid import contacts
from bands import spaced, transpose
from geometry import Unknown, components
from ink import island
from reversible import undo
from segments import STROKE, parallel


def strips(scans):
    """按连续色带聚合，禁止仅凭灰度投影中的数字竖笔创建列。"""
    counts = Counter()
    for row in scans:
        for match in STROKE.finditer(row):
            bar = match[0]
            if 2 <= len(bar) <= 8 and len(bar) % 2 == 0 and bar.count(bar[:1]) == len(bar):
                counts[(len(bar)//2, bar[0], match.start()+len(bar)//2)] += 1
    if not counts:
        raise Unknown('没有实色线带')
    (radius, gray, _), _ = counts.most_common(1)[0]
    votes = {at: n for (r, g, at), n in counts.items() if (r, g) == (radius, gray) and n >= 10}
    long = sorted(at for at, n in votes.items() if n >= .22*len(scans))
    if not spaced([(0, x) for x in long], len(scans), 4):
        raise Unknown('完整长轴不足或过密')
    return radius, gray, long, votes


def phase(scans, main, other, radius, gray):
    """取两外缘同时消失的最长内断段。横向交点可能遮住断段的一部分。"""
    first, last = other[0]+radius, other[-1]-radius
    def gap(i):
        return all(gray not in scans[i][x-radius:x+radius] for x in (main[0], main[-1]))
    holes = []
    for flag, group in groupby(range(first, last), gap):
        if flag:
            chunk = list(group)
            holes.append([chunk[0], len(chunk)])
    if not holes:
        return None
    size = max(n for _, n in holes)
    starts = [a for a, n in holes if n == size]
    if size < 4 or len(starts) < 3:
        raise Unknown('没有足够的完整共断段')
    period = gcd(*(a-starts[0] for a in starts[1:]))
    if period <= 2*size or not any(a+period in starts for a in starts):
        raise Unknown('共同周期不唯一')
    if any((a-starts[0]) % period+n > size for a, n in holes):
        raise Unknown('局部断段偏离共同周期')
    return dict(start=starts[0], length=size, period=period, full=starts)


def on(i, rhythm):
    return rhythm is None or (i-rhythm['start']) % rhythm['period'] >= rhythm['length']


def segments(scans, x, other, radius, gray, rhythm):
    """只有所有应有墨和应留白位置均一致才承认整条边。"""
    ink = bytes([gray])*(2*radius)
    result = []
    for a, b in zip(other, other[1:]):
        visible = 0
        for i in range(a+radius, b-radius):
            row = scans[i]
            strip = row[x-radius:x+radius]
            if on(i, rhythm):
                if strip != ink or min(row[x-radius-1], row[x+radius]) <= 231:
                    break
                visible += 1
            elif min(strip) <= 231:
                break
        else:
            if visible >= 10:
                result.append(True)
                continue
        result.append(False)
    return result


def surrounded(scans, first, last, left, right):
    # 孤立细笔的两侧均须有覆盖大部分长度的近邻笔画。
    def stroke(x):
        return sum(scans[j][x] <= 231 for j in range(first, last+1)) >= .75*(last-first+1)
    return (any(stroke(x) for x in range(max(0, left-6), left)) and
            any(stroke(x) for x in range(right+1, min(len(scans[0]), right+7))))


def blank(scans, x, low, high, radius):
    """缺边处若有墨，只接受不触边、有横竖变化的局部字形。"""
    seen = set()
    for i in range(low+radius, high-radius):
        for j in range(x-radius, x+radius):
            if scans[i][j] > 231 or (j, i) in seen:
                continue
            area = island(scans, (j, i), (0, 0, len(scans[0]), len(scans)))
            xs, ys = zip(*area)
            span = max(ys)-min(ys)+1
            if (span > 32 or max(xs)-min(xs) >= 32 or min(ys) <= low+radius
                    or max(ys) >= high-radius or
                    (max(xs)-min(xs) < 4 and not surrounded(scans, min(ys), max(ys), min(xs), max(xs)))):
                raise Unknown('缺边处有独立残线或触边墨迹')
            seen.update(area)
    return len(seen)


def junctions(rows, xs, ys, v, h, radius, gray, vp, hp):
    """在边带交叠区逐像素复查，包括共断恰好遮住端点的位置。"""
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            vertical = any(v[i][max(0, j-1):j+1])
            horizontal = any(h[j][max(0, i-1):i+1])
            if not (vertical or horizontal):
                continue
            for u in range(y-radius, y+radius):
                for t in range(x-radius, x+radius):
                    dark = (vertical and on(u, vp)) or (horizontal and on(t, hp))
                    if (rows[u][t] != gray if dark else rows[u][t] <= 231):
                        raise Unknown('端点交叠区与双向证据不符')


def restore(rows, bounds, base, dashed, log):
    cols = transpose(rows)
    radius, gray, xs, votes = strips(rows)
    r, g, ys, _ = strips(cols)
    if (radius, gray) != (r, g) or min(xs[0], ys[0], len(cols)-xs[-1], len(rows)-ys[-1]) <= radius:
        raise Unknown('双向线宽、底色不一致或裁断')
    vp = phase(rows, xs, ys, radius, gray)
    hp = phase(cols, ys, xs, radius, gray)
    log.update(radius=radius, gray=gray, vPhase=vp, hPhase=hp)
    if bool(vp) != dashed or bool(hp) != dashed:
        raise Unknown('非本步双向线型')
    candidates = []
    for x in sorted(votes):
        if not xs[0] < x < xs[-1] or min(abs(x-c) for c in xs) < 18:
            continue
        support = segments(rows, x, ys, radius, gray, vp)
        if any(support):
            candidates.append((x, support))
    if len(candidates) != 1 or sum(candidates[0][1]) > 2:
        raise Unknown('缺少唯一实证短轴')
    x, support = candidates[0]
    index = next(i for i, t in enumerate(xs) if t > x)
    xs.insert(index, x)
    vs, hs = [[(0., float(t)) for t in axis] for axis in (xs, ys)]
    targets = [i for i, on_line in enumerate(support) if on_line]
    log.update(vertical=vs, horizontal=hs, index=index, targets=targets)
    if bounds:
        a, b, w, h = bounds
        if not (a <= xs[0] < xs[-1] <= a+w and b <= ys[0] < ys[-1] <= b+h):
            raise Unknown('外框越出本次表区')
    v = [segments(rows, t, ys, radius, gray, vp) for t in xs]
    h = [segments(cols, t, xs, radius, gray, hp) for t in ys]
    if not all(all(w) for w in (v[0], v[-1], h[0], h[-1])):
        raise Unknown('外框不符合原图实线或共同周期')
    log.update(vWalls=v, hWalls=h, detached=[])
    if any(not any(wall) for wall in v+h):
        raise Unknown('长轴没有完整分隔')
    junctions(rows, xs, ys, v, h, radius, gray, vp, hp)
    cells = log['cells'] = components(v, h)
    # 合并格里的字形可能同时穿过两条内部轴，窗口必须止于实边。
    for row, col, height, width in cells:
        for i in range(col+1, col+width):
            n = blank(rows, xs[i], ys[row], ys[row+height], radius)
            if n:
                log['detached'].append(['v', i, row, n])
        for j in range(row+1, row+height):
            n = blank(cols, ys[j], xs[col], xs[col+width], radius)
            if n:
                log['detached'].append(['h', j, col, n])
    if not dashed:
        contacts(rows, log, index, targets)
    if base['adopted']:
        if ([tuple(a) for a in base['vertical']] != vs[:index]+vs[index+1:]
                or [tuple(a) for a in base['horizontal']] != hs):
            raise Unknown('所插轴以外的网格改变')
        undo(cells, index, base['cells'], targets, log)
    observed, _ = parallel(rows)
    log['excluded'] = [a for _, a in observed if min(abs(a-b) for b in xs) > 2]

    for at in log['excluded']:
        if not xs[0] < at < xs[-1]:
            raise Unknown('观察到网格外的额外轴')
        for a, b in zip(ys, ys[1:]):
            blank(rows, int(at), a, b, radius)
