"""原图分量归属、外角采样和共断证据。"""
from math import ceil, floor, gcd
from ink_grid import run as previous
from bands import signal, transpose
from geometry import Unknown
from ink import island, box, erase
from mesh import interrupted


CAP_FAILURES = ('缺少偏心短帽', '竖迹缺少独立短帽')


def foot(rows, x, lo, hi, left, right):
    """孤立中竖须落在一条双侧底笔上，并有侧腿或内横。"""
    i = floor(x)
    seeds = {(u, y) for y in range(lo, hi) if signal(rows[y], x)
             for u in range(i-2, i+2) if rows[y][u] <= 231}
    if not seeds:
        raise Unknown('没有竖迹')
    area = island(rows, min(seeds), (ceil(left+4), lo, floor(right-4), hi))
    if not seeds <= area:
        raise Unknown('另有独立竖迹')
    a, b, c, d = box(area)
    h, w = d+1-b, c+1-a
    if (b < lo+4 or d >= hi-4 or not 12 <= h <= .8*(hi-lo)
            or not .6*h <= w <= 1.5*h or min(x-a, c+1-x) < w*.3):
        raise Unknown('底笔范围或端部不符')
    lines = [{u for u, v in area if v == y} for y in range(b, d+1)]
    bars = [j for j, line in enumerate(lines) if len(line) >= .8*w
            and max(line)-min(line)+1 == len(line)]
    if not bars or bars[0] < h*.75 or bars[-1] < h-3:
        raise Unknown('缺少连续底横')
    middle = lines[1:bars[0]]
    if not all(line & {i-1, i, i+1} for line in middle):
        raise Unknown('中竖未连到底横')
    legs = sum(min(line) < x-w*.3 and max(line) > x+w*.3 for line in middle)
    arms = [j for j, line in enumerate(lines[:bars[0]]) if .2*h <= j <= .7*h
            and max(line)-min(line)+1 == len(line) and .38*w <= len(line) <= .72*w]
    if legs < .45*h and not arms:
        raise Unknown('只有底横和竖线')
    return area, dict(bounds=[a, b, c, d], bars=bars, legs=legs, arms=arms)


def bottom(rows, bounds, result, log):
    """仅重试 W 已在孤立字形处停下的竞争，不清除任何接触端点。"""
    ev = result['evidence']
    review = ev['W']['review']
    base = ev['F']
    marks = log['feet'] = []
    clean = rows
    while True:
        vs, hs = review['baseVertical'], review['baseHorizontal']
        suspects = [(t['x'], band['row']) for t in review['tracks'] for band in t['bands']
                    if band.get('contacts') == [None, None] and not {'arms', 'cap'} & band.keys()]
        if len(suspects) != 1 or len(marks) >= 4:
            raise Unknown('没有唯一待核的底笔')
        x, r = suspects[0]
        left = max(v for _, v in vs if v < x)
        right = min(v for _, v in vs if v > x)
        area, proof = foot(rows, x, ceil(hs[r][1]+4), floor(hs[r+1][1]-4), left, right)
        marks.append(dict(x=x, row=r, **proof))
        clean = erase(clean, area)
        review = log['trial'] = {}
        try:
            previous.compete(clean, base, review)
        except Unknown as exc:
            if str(exc) not in CAP_FAILURES:
                raise
            continue
        break
    for key in ('baseVertical', 'baseHorizontal'):
        if list(map(tuple, review[key])) != list(map(tuple, ev['W']['review'][key])):
            raise Unknown('清理改变原轴')
    j = review['index']
    if any(m['row'] not in review['targets'] or
           m['bounds'][0]-3 <= review['x'] <= m['bounds'][2]+3 for m in marks):
        raise Unknown('底笔不同行或靠近真实短界')
    previous.contacts(rows, review, j, review['targets'])
    if not base['adopted']:
        previous.prior.verify(rows, dict(review, projection=None, maxError=None), bounds, review)
    log.update(log.pop('trial'))


def turn(rows, vertical, horizontal):
    """共享像素之外仅允许两个实际端截面上的正交相邻黑点。"""
    common = sorted(vertical & horizontal)
    if common:
        return dict(shared=common)
    pairs = [[p, q] for p in sorted(vertical) for q in sorted(horizontal)
             if abs(p[0]-q[0])+abs(p[1]-q[1]) == 1
             and rows[p[1]][p[0]] == rows[q[1]][q[0]] == 0]
    if not pairs:
        raise Unknown('外角断开或仅有对角接触')
    return dict(adjacent=pairs)


def corner(rows, bounds, result, log):
    trial = result['evidence']['V']['review']
    # 重验完整裁片和四边。只有四边均已通过才可能在共像素检查处退出。
    try:
        previous.prior.verify(rows, trial, bounds, log)
    except Unknown as exc:
        if str(exc) != '横竖外边没有共用原图墨点':
            raise
    else:
        raise Unknown('已有共点证据')
    turns = log['turns'] = []
    for r, name in enumerate(('top', 'bottom')):
        h = log['sides'][name]
        for c, key in enumerate(('left', 'right')):
            v = log['sides'][key]
            y = (len(v['spans'])-1)*r
            x = (len(h['spans'])-1)*c
            a, b, _ = v['spans'][y]
            l, u, _ = h['spans'][x]
            turns.append(turn(rows, {(i, y+v['start']) for i in range(a, b+1)},
                              {(x+h['start'], i) for i in range(l, u+1)}))
    for key in ('vertical', 'horizontal', 'cells', 'contacts', 'projection', 'maxError'):
        log[key] = trial[key]


def pattern(scans, axes, other):
    """只以两端有墨的多处共断估计周期。"""
    witnesses = []
    gaps = interrupted(scans, axes, other, witnesses)
    size = max((b-a for a, b in gaps), default=0)
    full = [a for a, b in gaps if b-a == size]
    if len(full) < 3 or len(full)*4 < len(gaps)*3:
        raise Unknown('完整共断段不足')
    start = full[0]
    period = gcd(*(a-start for a in full[1:]))
    if period < 2*size or start+period not in full:
        raise Unknown('没有可见的相邻周期')
    if any((a-start) % period + b-a > size for a, b in gaps):
        raise Unknown('局部断段偏离周期')
    return dict(period=period, start=start, length=size, gaps=gaps, witnesses=witnesses)


def match(scans, axes, coord, indices, phase):
    holes = []
    for i in indices:
        gap = (i-phase['start']) % phase['period'] < phase['length']
        if signal(scans[i], coord) == gap:
            raise Unknown('端部或短界有独立缺口或额外墨迹')
        if gap:
            if sum(not signal(scans[i], v) for _, v in axes if v != coord) < 2:
                raise Unknown('同位缺墨缺少邻轴')
            holes.append(i)
    if not holes or len(holes)*2 >= len(indices):
        raise Unknown('缺少共断或连续支撑不足')
    return holes


def dashed(rows, result, log):
    trials = result['evidence']['Y'].get('trials', [])
    if len(trials) != 1 or trials[0]['reason'] != '原图短界与横轴没有连续墨路':
        raise Unknown('非唯一闭合后端部拒绝')
    t, = trials
    if not t['closed'] or t['gaps'] or any(s['missingOnShared'] for s in t['raw']):
        raise Unknown('有试填或独立缺损')
    vs, hs = t['vertical'], t['horizontal']
    previous.merged(t['branches'], t['cells'])
    cols = transpose(rows)
    v = log['vPhase'] = pattern(rows, vs, hs)
    h = log['hPhase'] = pattern(cols, hs, vs)
    checks = log['checks'] = []
    for band in t['raw']:
        (x, a), (_, b) = band['endpoints']
        # 交叉处两向墨迹可相互覆盖。仅核交点外的短界和横轴两侧。
        vertical = match(rows, vs, x, range(ceil(a+4), floor(b-4)), v)
        i = floor(x)
        ends = [*range(i-24, i-4), *range(i+4, i+24)]
        if ends[0] < vs[0][1] or ends[-1] >= vs[-1][1]:
            raise Unknown('短界距外框过近')
        sides = [match(cols, hs, y, ends, h) for y in (a, b)]
        checks.append(dict(row=band['row'], vertical=vertical, horizontal=sides))
    for key in ('vertical', 'horizontal', 'cells', 'branches', 'index', 'joints'):
        log[key] = t[key]
