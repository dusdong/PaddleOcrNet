"""对原拒绝的交点和斜网格中的候选漏列作独立复核。"""
from math import ceil, floor
from bands import check_weak, signal, spaced, transpose
from geometry import Unknown, axes, center, components, cross, evaluate, locate
from closure import edges


def crossing(pixels, x, y, radius):
    """寻找跨过交点的孤立分支。实线延续、触及边界或纯直段都不作为字形。"""
    i, j = floor(x), floor(y)
    if radius < 10 or min(i, j, len(pixels[0])-i-1, len(pixels)-j-1) <= radius:
        return set()
    seeds = [(a, b) for a in range(i-2, i+2) for b in range(j-2, j+2)
             if pixels[b][a] <= 231]
    if not seeds:
        return set()
    pending, area = [seeds[0]], set()
    while pending:
        a, b = pending.pop()
        if (a, b) in area or pixels[b][a] > 231:
            continue
        if abs(a-i) >= radius or abs(b-j) >= radius:
            return set()
        area.add((a, b))
        pending.extend((a+u, b+v) for u in (-1, 0, 1) for v in (-1, 0, 1))
    if not set(seeds) <= area:
        return set()
    for points, origin in ((area, i), ({(b, a) for a, b in area}, j)):
        coords = {a for a, _ in points}
        if min(coords) > origin-5 or max(coords) < origin+4:
            return set()
        if sum((a, b-1) not in points for a, b in points)-len(coords) < 3:
            return set()
    return area


def separate(pixels, vs, hs, record):
    # 只处理短墨段跨越内部交点的情形，要求横向、纵向同时缺少真实线延续。
    clean = list(map(bytearray, pixels))
    for r in range(1, len(hs)-1):
        for c in range(1, len(vs)-1):
            x, y = cross(vs[c], hs[r])
            extent = min(min(abs(evaluate(vs[c+d], y)-x), abs(evaluate(hs[r+d], x)-y))
                         for d in (-1, 1))
            area = crossing(pixels, x, y, min(32, floor(extent*.4)))
            if not area:
                continue
            for a, b in area:
                clean[b][a] = 255
            record.append(dict(joint=[r, c], center=[x, y], ink=len(area),
                               bounds=[[min(s), max(s)] for s in zip(*area)]))
    return list(map(bytes, clean))


def column(pixels, vs, hs, height, cells, log):
    if not any(a for a, _ in vs):
        raise Unknown('原列与画布平行')
    candidates, _ = axes(pixels, height*.6)
    extra = []
    for line in candidates:
        for i, (a, b) in enumerate(zip(vs, vs[1:]), 1):
            if (min(a[0], b[0])-.01 <= line[0] <= max(a[0], b[0])+.01 and
                    spaced([a, line, b], len(pixels), 3)):
                extra.append((i, line))
    log['interior'] = extra
    if len(extra) != 1:
        raise Unknown('没有唯一的内部候选列')
    index, line = extra[0]
    spans = log['contradiction'] = []
    cuts = [cross(line, h)[1] for h in hs]
    for r, (a, b) in enumerate(zip(cuts, cuts[1:])):
        lo, hi = ceil(a+4), floor(b-4)
        if lo < 0 or hi > len(pixels) or hi-lo < 10:
            raise Unknown('候选列截断')
        support = sum(signal(pixels[i], evaluate(line, i+.5)) for i in range(lo, hi))/(hi-lo)
        if support >= .85:
            # 候选轴位于原来一列内部，明确列出穿越的旧格，不能只记总分。
            crossed = [cell for cell in cells for y, x, nr, nc in (cell,)
                       if y <= r < y+nr and x <= index-1 < x+nc]
            if len(crossed) != 1:
                raise Unknown('无法定位原格')
            spans.append(dict(row=r, support=support, original=crossed[0]))
    if len(spans) < 2:
        raise Unknown('原格内部没有多段独立分隔')
    return vs[:index]+[line]+vs[index:], index


def outside(cells, index, inserted):
    """仅比较旧候选列以外的格，扣除插入的列号增量。"""
    return {(r, c-inserted if c >= index+inserted else c, h, w)
            for r, c, h, w in cells if c+w <= index-1 or c >= index+inserted}


def rebuild(pixels, raw, prior, change, log):
    vs, hs = prior['vertical'], prior['horizontal']
    x, y, _, height = raw['rect']
    index = None
    if change:
        vs, index = column(pixels, vs, hs, height, prior['cells'], log)
    elif 'broken' in prior or prior.get('reason') != '局部断口或短分隔有歧义':
        raise Unknown('没有可重审的局部歧义')
    log.update(vertical=vs, horizontal=hs, rect=raw['rect'], strokes=[])
    clean = separate(pixels, vs, hs, log['strokes'])
    if not change and not log['strokes']:
        raise Unknown('未证实跨交点孤立笔画')
    for scans, first, second, direction in ((pixels, vs, hs, 'vertical'),
                                             (transpose(pixels), hs, vs, 'horizontal')):
        check_weak(scans, first, second, log, direction)
    v = edges(clean, vs, hs, log.setdefault('v', dict(glyphs=[])), True)
    h = edges(transpose(clean), hs, vs, log.setdefault('h', dict(glyphs=[])), True)
    for mark in log['strokes']:
        r, c = mark['joint']
        if any(v[c][r-1:r+1]+h[r][c-1:c+1]):
            raise Unknown('笔画处仍有分隔延续')
    cells = log['cells'] = components(v, h)
    joints = log['joints'] = []
    for r, row in enumerate(hs):
        for c, col in enumerate(vs):
            if any(v[c][max(0, r-1):r+1]) and any(h[r][max(0, c-1):c+1]):
                u, t = cross(col, row)
                if not (0 <= u < len(pixels[0]) and 0 <= t < len(pixels)):
                    raise Unknown('交点越界')
                i, j = floor(u), floor(t)
                ink = any(min(line[max(i-2, 0):i+3]) <= 231 for line in clean[max(j-2, 0):j+3])
                joints.append([r, c, ink])
    if len(joints) < .5*len(vs)*len(hs) or sum(p[2] for p in joints) <= len(joints)/2:
        raise Unknown('实墨交点不足')
    if change:
        log['outsideUnchanged'] = outside(prior['cells'], index, 0) == outside(cells, index, 1)
        if not log['outsideUnchanged']:
            raise Unknown('候选列以外发生无独立依据的变化')
        supported = {r for r, c, ink in joints if c == index and ink}
        proven = log['verifiedRuns'] = []
        for span in log['contradiction']:
            r = span['row']
            if v[index][r] and {r, r+1} <= supported:
                proven.append(r)
        if len(proven) < 2:
            raise Unknown('漏列缺少横向交点支持')
    hits = [locate(log, (x+a, y+b)) for a, b in map(center, raw['boxes'])]
    log.update(originalToGrid=hits, distinct=len(set(hits)-{None}), outside=hits.count(None))
    if not hits or hits.count(None) > .1*len(hits):
        raise Unknown('落点缺失或越界')
    log['adopted'] = True
    return dict(valid=True, cells=cells)
