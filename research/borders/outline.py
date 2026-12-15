"""投影网格在裁片外的真实接触。所有墨迹均取自原图。"""
from math import ceil, floor
from bands import transpose
from geometry import Unknown, cross, evaluate


def side(scans, axis, start, end, outward, proof):
    """逐扫描线记录轴两旁最近的实墨截面，两相邻截面须共享列。"""
    spans = proof['spans'] = []
    first, last = ceil(start-.5), floor(end-.5)
    proof['start'] = first
    if first < 0 or last >= len(scans) or first >= last:
        raise Unknown('外边截断或逆序')
    previous = None
    for i in range(first, last+1):
        line = scans[i]
        center = evaluate(axis, i+.5)-.5
        a, b = floor(center), ceil(center)
        if a < 0 or b >= len(line):
            raise Unknown('外边越画布')
        hit = {x for x in (a, b) if line[x] <= 231}
        if not hit or previous is not None and not previous.intersection(hit):
            proof['breakAt'] = i
            raise Unknown('轴向实墨不连通')
        lo, hi = min(hit), max(hit)
        j = lo if outward < 0 else hi
        while 0 <= j < len(line) and line[j] <= 231:
            j += outward
        if not 0 <= j < len(line):
            raise Unknown('外侧墨带被画布截断')
        spans.append([lo, hi, j])
        previous = hit
    return {(i, x) for i, (a, b, _) in enumerate(spans, first) for x in range(a, b+1)}


def verify(rows, trial, crop, detail):
    """V 到达裁片拒绝点前已证实唯一投影短界、原图交点与双向闭合。"""
    vs, hs = trial['vertical'], trial['horizontal']
    corners = [[cross(v, h) for v in (vs[0], vs[-1])] for h in (hs[0], hs[-1])]
    detail.update(corners=corners, crop=crop, sides={}, turns=[])
    x, y, w, h = crop
    # 原表区至少覆盖内侧交点。防止借用旁表的外框。
    for v in vs[1:-1]:
        for line in hs[1:-1]:
            u, z = cross(v, line)
            if not (x <= u < x+w and y <= z < y+h):
                raise Unknown('裁片未含全部内部交点')
    vertical, horizontal = [], []
    columns = transpose(rows)
    for j, d in ((0, -1), (-1, 1)):
        a = detail['sides']['left' if j == 0 else 'right'] = {}
        b = detail['sides']['top' if j == 0 else 'bottom'] = {}
        vertical.append(side(rows, vs[j], corners[0][j][1], corners[1][j][1], d, a))
        horizontal.append(side(columns, hs[j], corners[j][0][0], corners[j][1][0], d, b))
    for r, path in enumerate(horizontal):
        for c, other in enumerate(vertical):
            shared = sorted((a, b) for a, b in path if (b, a) in other)
            detail['turns'].append(dict(at=corners[r][c], contact=shared))
            if not shared:
                raise Unknown('横竖外边没有共用原图墨点')
    for key in ('vertical', 'horizontal', 'cells', 'contacts', 'projection', 'maxError'):
        detail[key] = trial[key]
