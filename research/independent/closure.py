"""在原轴上审查稀疏落点、闭合网格和孤立的跨轴笔画。"""
from math import ceil, floor
from bands import signal, transpose, walls
from geometry import Unknown, center, components, cross, evaluate, locate


def glyph(scans, axis, low, high, record):
    """每个有效窄带信号都须属于孤立、跨轴、有分支的八连通墨迹。"""
    hits = [i for i in range(low, high) if signal(scans[i], evaluate(axis, i+.5))]
    record.update(hits=hits, strokes=[])
    if not hits or hits[0] < low+4 or hits[-1] >= high-4 or len(hits) > .35*(high-low):
        raise Unknown('端点相连或墨迹范围过大')
    seen = set()
    for i in hits:
        j = floor(evaluate(axis, i+.5))
        background = min(scans[i][j-5], scans[i][j+5])
        seeds = [(i, x) for x in range(j-2, j+2) if background-scans[i][x] >= 24]
        for seed in seeds:
            if seed in seen:
                continue
            pending, area = [seed], set()
            while pending:
                y, x = pending.pop()
                if (y, x) in area or not (0 <= x < len(scans[y])) or scans[y][x] > 231:
                    continue
                if y <= low or y >= high-1 or abs(x+.5-evaluate(axis, y+.5)) > 32:
                    raise Unknown('笔画与边界或外部连通')
                area.add((y, x))
                pending.extend((y+a, x+b) for a in (-1, 0, 1) for b in (-1, 0, 1))
            seen.update(area)
            offsets = [x+.5-evaluate(axis, y+.5) for y, x in area]
            length = len({y for y, x in area})
            # 同一截面中存在夹白的两笔，区分跨轴字形与单根孤立线段。
            branches = sum((y, x-1) not in area for y, x in area)-length
            record['strokes'].append([length, min(offsets), max(offsets), branches])
            if (length > .4*(high-low) or min(offsets) > -2 or max(offsets) < 2
                    or branches < 2):
                raise Unknown('无法排除真实短线')
    return hits


def edges(scans, primary, other, log, allow_glyph):
    """保留原判，只在未决段用临时副本消除已经证实的笔画。"""
    copy = list(scans)
    cleared = set()
    while True:
        details = log['edges'] = []
        try:
            result = walls(copy, primary, other, details)
            break
        except Unknown as exc:
            if not allow_glyph or str(exc) != '局部断口或短分隔有歧义':
                raise
            last = details[-1]
            j, k = last['axis'], last['interval']
            if j in (0, len(primary)-1) or (j, k) in cleared:
                raise
            if len(cleared) >= 4:
                raise Unknown('多处歧义，停止笔画重审')
            record = dict(initial=last)
            log['glyphs'].append(record)
            a, b = (cross(primary[j], s)[1] for s in other[k:k+2])
            hits = glyph(scans, primary[j], ceil(a+4), floor(b-4), record)
            for i in hits:
                x = floor(evaluate(primary[j], i+.5))
                copy[i] = copy[i][:x-2]+b'\xff'*4+copy[i][x+2:]
            cleared.add((j, k))
    for entry in details:
        if not entry['wall']:
            continue
        j, k = entry['axis'], entry['interval']
        axis = primary[j]
        a, b = (cross(axis, s)[1] for s in other[k:k+2])
        low, high = ceil(a+4), floor(b-4)
        if cleared and entry['support'] < .85:
            # 清掉一处字形不能改变其他轴的共同断口证明。
            agreed = matched = 0
            for i in range(low, high):
                votes = [signal(scans[i], evaluate(line, i+.5)) for line in primary]
                if sum(votes)-votes[j] >= 2:
                    agreed += 1
                    matched += votes[j]
            if agreed < .35*(high-low) or matched < .85*agreed:
                raise Unknown('原图不支持共同断口')
        size = min(24, high-low)
        ends = [sum(signal(scans[i], evaluate(axis, i+.5)) for i in range(u, u+size))
                for u in (low, high-size)]
        entry.update(window=size, ends=ends)
        if min(ends) < .25*size:
            raise Unknown('边段未延续到交点附近')
    return result


def verify(pixels, raw, prior, allow_glyph, trial):
    if 'broken' in prior or prior.get('reason') != (
            '局部断口或短分隔有歧义' if allow_glyph else '闭合区域缺少预测框支持'):
        raise Unknown('没有可复核的目标拒绝')
    vs, hs = prior['vertical'], prior['horizontal']
    trial.update(vertical=vs, horizontal=hs, rect=raw['rect'])
    v_log, h_log = dict(glyphs=[]), dict(glyphs=[])
    trial.update(v=v_log, h=h_log)
    v = edges(pixels, vs, hs, v_log, allow_glyph)
    h = edges(transpose(pixels), hs, vs, h_log, allow_glyph)
    cells = trial['cells'] = components(v, h)
    x, y, w, height = raw['rect']
    targets = [locate(trial, (a+x, b+y)) for a, b in map(center, raw['boxes'])]
    distinct = len(set(targets)-{None})
    sparse = distinct < .65*len(cells)
    trial.update(originalToGrid=targets, distinct=distinct, outside=targets.count(None), sparse=sparse)
    if (not targets or targets.count(None) > .1*len(targets)
            or distinct < .55*len(targets) or not (sparse or allow_glyph)):
        raise Unknown('落点不足、重复、越界或不属稀疏')
    joints = trial['joints'] = []
    ink_joints = trial['inkJoints'] = []
    for r, horizontal in enumerate(hs):
        for c, vertical in enumerate(vs):
            if any(v[c][max(0, r-1):r+1]) and any(h[r][max(0, c-1):c+1]):
                u, t = cross(vertical, horizontal)
                if not (0 <= u < len(pixels[0]) and 0 <= t < len(pixels)):
                    raise Unknown('交点越界')
                joints.append([r, c, u, t])
                i, j = floor(u), floor(t)
                if any(min(row[max(0, i-2):i+3]) <= 231
                       for row in pixels[max(0, j-2):j+3]):
                    ink_joints.append([r, c])
    if len(joints) < .5*len(vs)*len(hs) or len(ink_joints) <= len(joints)/2:
        raise Unknown('双向交点不足')
    occupied = trial['ink'] = []
    for r, c, nr, nc in cells:
        points = [cross(vs[i], hs[j]) for i in (c, c+nc) for j in (r, r+nr)]
        left, right = ceil(max(p[0] for p in points[:2])+6), floor(min(p[0] for p in points[2:])-6)
        top, bottom = ceil(max(p[1] for p in points[::2])+6), floor(min(p[1] for p in points[1::2])-6)
        if left < right and sum(z < 128 for row in pixels[top:bottom] for z in row[left:right]) >= 12:
            occupied.append([r, c])
    if len(occupied) < 4 or any(len({p[i] for p in occupied}) < 2 for i in (0, 1)):
        raise Unknown('格内墨迹未分散')
    xs, ys = zip(*(p[2:] for p in joints))
    for values, origin, size in ((xs, x, w), (ys, y, height)):
        if max(values)-min(values) < size/2 or min(values) < origin-.1*size or max(values) > origin+1.1*size:
            raise Unknown('网格与裁片范围冲突')
    trial['adopted'] = True
