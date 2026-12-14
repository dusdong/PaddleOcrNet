"""在补检范围查跨横界的连续斜迹，不要求真表含丰富字形。"""
from math import floor, ceil
from bands import aligned, transpose
from segments import STROKE


def passage(rows, start, stop, left, right):
    """跟踪同一窄带。只取原图上逐行相接且有横向位移的笔迹。"""
    paths = []
    for y in range(start, stop):
        line = rows[y]
        spans = [m.span() for m in STROKE.finditer(line, left, right)
                 if left < m.start() and m.end() < right and 2 <= len(m[0]) <= 8]
        if y == start:
            paths = [(s, s) for s in spans]
        else:
            paths = [(origin, (a, b)) for a, b in spans for origin, (x, u) in paths
                     if a < u and b > x]
            paths = sorted(set(paths))
        if not paths:
            break
    return [[a, b] for a, b in paths if abs(sum(a)-sum(b)) >= 2*max(a[1]-a[0], b[1]-b[0])]


def chart(rows, gate, retained):
    if not retained['accepted']:
        return dict(accepted=False, reason='旧过滤未放行补检', evidence={})
    x, y, w, h = gate['rect']
    patch = [row[x:x+w] for row in rows[y:y+h]]
    vs, hs = aligned(patch), aligned(transpose(patch))
    traces = []
    for i in range(1, len(hs)-1):
        mid = floor(hs[i][1])
        length = floor(min(mid-hs[i-1][1], hs[i+1][1]-mid)/3)
        if length < 12:
            continue
        for left, right in zip(vs, vs[1:]):
            a, b = ceil(left[1]+4), floor(right[1]-4)
            top = passage(patch, mid-length, mid-4, a, b)
            if not top:
                continue
            bottom = passage(patch, mid+4, mid+length, a, b)
            for first, last in top:
                for begin, end in bottom:
                    if ((sum(last)-sum(first))*(sum(end)-sum(begin)) <= 0
                            or abs(sum(begin)-sum(last)) > 2*length):
                        continue
                    # 表线自身连接整排像素，不能替代两侧同向斜迹的一致性。
                    drift = (sum(end)-sum(first))/(4*length)
                    residual = abs((sum(begin)-sum(last))/2-9*drift)
                    if residual <= max(last[1]-last[0], begin[1]-begin[0]):
                        traces.append(dict(axis=i, y=mid, depth=length, residual=residual,
                                           ends=[first, last, begin, end]))
    reject = len({p['axis'] for p in traces}) >= 2
    return dict(accepted=not reject, reason='多条横界两侧均有同向斜迹' if reject else '跨界斜迹证据不足',
                evidence=dict(rect=gate['rect'], vertical=vs, horizontal=hs, traces=traces))
