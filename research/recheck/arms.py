"""在确认网格前找孤立的跨轴墨迹。仅擦试算副本，保留来源与形状。"""
from math import ceil, floor
from bands import signal
from geometry import cross, evaluate


def shape(rows, line, low, high, left, right):
    hits = [i for i in range(low, high) if signal(rows[i], evaluate(line, i+.5))]
    if not hits or hits[0] < low+4 or hits[-1] >= high-4:
        return
    seeds = set()
    for i in hits:
        j = floor(evaluate(line, i+.5))
        seeds.update((x, i) for x in range(j-2, j+2) if rows[i][x] <= 231)
    pending, area = [min(seeds)], set()
    while pending:
        x, y = pending.pop()
        if (x, y) in area or not 0 <= x < len(rows[y]) or rows[y][x] > 231:
            continue
        if (y <= low or y >= high-1 or abs(x+.5-evaluate(line, y+.5)) > 32 or
                not evaluate(left, y+.5)+4 < x+.5 < evaluate(right, y+.5)-4):
            return
        area.add((x, y))
        pending.extend((x+i, y+j) for i in (-1, 0, 1) for j in (-1, 0, 1))
    xs, ys = zip(*area)
    if not seeds <= area or max(ys)-min(ys)+1 > 2*(high-low)/3:
        return
    # 轴两侧各跨五列，且交叉笔画上下都见纵向窄带。直段、横杠均不够。
    arms = []
    for y in range(hits[0]+4, hits[-1]-3):
        x = floor(evaluate(line, y+.5))
        if all((j, y) in area for j in range(x-5, x+5)):
            arms.append(y)
    if not arms:
        return
    return area, dict(hits=hits, armRows=arms, bounds=[min(xs), min(ys), max(xs), max(ys)],
                      runs=sum((x-1, y) not in area for x, y in area)-len(set(ys)))


def separate(rows, vs, hs, marks):
    clean = list(map(bytes, rows))
    for j, line in enumerate(vs[1:-1], 1):
        for r, (a, b) in enumerate(zip(hs, hs[1:])):
            lo, hi = ceil(cross(line, a)[1]+4), floor(cross(line, b)[1]-4)
            if lo < 0 or hi > len(rows):
                continue
            found = shape(rows, line, lo, hi, vs[j-1], vs[j+1])
            if found:
                area, detail = found
                marks.append(dict(detail, axis=j, row=r, window=[lo, hi]))
                for x, y in area:
                    if isinstance(clean[y], bytes):
                        clean[y] = bytearray(clean[y])
                    clean[y][x] = 255
    return list(map(bytes, clean))
