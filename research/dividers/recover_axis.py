"""原图短界提议、非平行投影和完整闭合复核。"""
from math import ceil, floor
from statistics import median

from bands import check_weak, runs, signal, spaced, transpose
from geometry import Unknown, axes, center, components, cross, evaluate, fit, locate
from gridcheck import edges, separate
from segments import closed, proposals


def perspective(vs, hs, log):
    """同组线交于同一消失点，斜率应当随截距线性变化。"""
    k, d = fit([(b, a) for a, b in vs])
    q, f = fit([(b, a) for a, b in hs])
    if abs(1-d*f) < .5 or max(abs(k), abs(q)) < 1e-6:
        raise Unknown('没有稳定的非平行投影')
    l = (q-f*k)/(1-d*f)
    m = k-d*l
    log.update(projection=[d, f, l, m])

    def rectify(x, y):
        z = 1+l*x+m*y
        if z < .5:
            raise Unknown('投影分母过小')
        return (x-d*y)/z, (y-f*x)/z

    def vertical(u):
        if 1-u*l < .5:
            raise Unknown('列回投不稳定')
        return ((d+u*m)/(1-u*l), u/(1-u*l))

    def horizontal(v):
        if 1-v*m < .5:
            raise Unknown('行回投不稳定')
        return ((f+v*l)/(1-v*m), v/(1-v*m))

    # 交点投至校正平面，以每轴的中位位置回投，量出原图残差。
    points = [[cross(a, b) for a in vs] for b in hs]
    plane = [[rectify(*p) for p in row] for row in points]
    cols = [median(x for x, _ in col) for col in zip(*plane)]
    rows = [median(y for _, y in row) for row in plane]
    errors = []
    for r, row in enumerate(plane):
        for c, (x, y) in enumerate(row):
            if (c and x <= row[c-1][0]) or (r and y <= plane[r-1][c][1]):
                raise Unknown('校正交点逆序')
            a, b = cross(vertical(cols[c]), horizontal(rows[r]))
            u, v = points[r][c]
            errors.append(max(abs(a-u), abs(b-v)))
    log.update(columns=cols, rows=rows, maxError=max(errors))
    if max(errors) > 2:
        raise Unknown('回投误差超过线带')
    return rectify, vertical


def projected_line(pixels, vs, hs, log):
    rectify, vertical = perspective(vs, hs, log)
    candidates = log['fragments'] = []
    for track in axes(pixels, len(pixels))[1]:
        if len(track) < 18:
            continue
        positions = [rectify(x, y)[0] for y, x in track]
        u = median(positions)
        if not log['columns'][0] < u < log['columns'][-1]:
            continue
        line = vertical(u)
        if not spaced(sorted(vs+[line], key=lambda p: p[1]), len(pixels), 3):
            continue
        if sum(abs(evaluate(line, y)-x) <= 1.5 for y, x in track) < .9*len(track):
            continue
        # 局部直笔也可能与投影同向，先要求轨迹触及一对相邻横线。
        cuts = [cross(line, h)[1] for h in hs]
        if any(track[0][0] <= top+5 and track[-1][0] >= bottom-5
               for top, bottom in zip(cuts, cuts[1:])):
            candidates.append(dict(u=u, ends=[track[0], track[-1]], length=len(track)))
    positions = [item['u'] for item in candidates]
    if not positions or max(positions)-min(positions) > 2:
        raise Unknown('无唯一投影短界')
    return vertical(median(positions))


def projected_mesh(pixels, vs, hs, log):
    perspective(vs, hs, log)
    log.update(vertical=vs, horizontal=hs, strokes=[], joints=[], v=dict(glyphs=[]), h=dict(glyphs=[]))
    check_weak(pixels, vs, hs, log, 'vertical')
    check_weak(transpose(pixels), hs, vs, log, 'horizontal')
    clean = separate(pixels, vs, hs, log['strokes'])
    v = edges(clean, vs, hs, log['v'], True)
    h = edges(transpose(clean), hs, vs, log['h'], True)
    for mark in log['strokes']:
        r, c = mark['joint']
        if any(v[c][r-1:r+1]+h[r][c-1:c+1]):
            raise Unknown('交点与分隔无法区分')
    log['cells'] = components(v, h)
    for r, row in enumerate(hs):
        for c, col in enumerate(vs):
            x, y = cross(col, row)
            if not (0 <= x < len(clean[0]) and 0 <= y < len(clean)):
                raise Unknown('交点越界')
            if any(v[c][max(0, r-1):r+1]) and any(h[r][max(0, c-1):c+1]):
                i, j = floor(x), floor(y)
                ink = any(min(line[max(0, i-2):i+3]) <= 231 for line in clean[max(0, j-2):j+3])
                log['joints'].append([r, c, ink])
    if sum(ink for _, _, ink in log['joints']) < .5*len(vs)*len(hs):
        raise Unknown('投影交点支持不足')
    return v


def verify(pixels, raw, prior, geo, projected, log):
    if raw['status'] != 'ok' or not prior['adopted']:
        raise Unknown('没有已采纳的原轴网格')
    vs, hs = geo['vertical'], geo['horizontal']
    if not (spaced(vs, len(pixels), 3) and spaced(hs, len(pixels[0]), 3)):
        raise Unknown('轴不足或过密')
    if projected:
        line = projected_line(pixels, vs, hs, log)
    else:
        proposals(pixels, vs, hs, log)
        if len(log['tracks']) != 1 or len(log['tracks'][0]['bands']) != 1:
            raise Unknown('非唯一单段，保留多段原判')
        line = (0., log['tracks'][0]['x'])
    index = next(i for i, (_, b) in enumerate(vs) if b > line[1])
    vs = vs[:index]+[line]+vs[index:]
    v = (projected_mesh if projected else closed)(pixels, vs, hs, log)
    walls = [r for r, wall in enumerate(v[index]) if wall]
    if not walls or (not projected and walls != [log['tracks'][0]['bands'][0]['row']]):
        raise Unknown('延续与提议不符')
    joints = {r for r, c, ink in log['joints'] if c == index and ink}
    conflicts = log['contradiction'] = []
    for r in walls:
        if not {r, r+1} <= joints:
            raise Unknown('短界端点缺少双向交点')
        low, high = [cross(line, axis)[1] for axis in hs[r:r+2]]
        hits = [signal(pixels[i], evaluate(line, i+.5)) for i in range(ceil(low+4), floor(high-4))]
        original = [cell for cell in prior['cells'] for y, x, h, w in (cell,)
                    if y <= r < y+h and x <= index-1 < x+w]
        if len(original) != 1:
            raise Unknown('原格冲突不明确')
        conflicts.append(dict(row=r, original=original[0], index=index,
                              endpoints=[cross(line, axis) for axis in hs[r:r+2]],
                              runs=runs(hits), gaps=runs(not bit for bit in hits)))
    # 消去新增边界后必须复得全部旧跨度，避免在同列的其他行顺带拆合。
    collapsed = {(r, c-int(c >= index), h, w-int(c < index < c+w))
                 for r, c, h, w in log['cells']}
    log['outsideUnchanged'] = collapsed == set(map(tuple, prior['cells']))
    if not log['outsideUnchanged']:
        raise Unknown('插列以外的原格变化')
    dx, dy, _, _ = raw['rect']
    hits = [locate(log, (dx+x, dy+y)) for x, y in map(center, raw['boxes'])]
    log.update(originalToGrid=hits, outside=hits.count(None))
    if not hits or hits.count(None) > .1*len(hits):
        raise Unknown('模型落点不足')
    log['adopted'] = True
    return dict(valid=True, cells=log['cells'])
