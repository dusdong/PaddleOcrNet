"""按每条线实际可见的长度联合拟合消失点，隔点留样检验。"""
from statistics import median
from math import floor

from bands import transpose
from contact_grid.measure import samples
from geometry import Unknown, evaluate, fit


def bundle(groups):
    # 同向线过共同消失点，斜率为截距的一次函数 d+k*b。
    # 对各线消去均值后拟合，短轴只按可见段的离差平方和参与。
    moments = []
    for group in groups:
        n = len(group)
        x = sum(u for u, _ in group)/n
        y = sum(v for _, v in group)/n
        xx = sum((u-x)**2 for u, _ in group)
        xy = sum((u-x)*(v-y) for u, v in group)
        moments.append((x, y, xx, xy))
    k = d = 0.
    for _ in range(8):
        s = t = u = v = w = 0.
        for x, y, xx, xy in moments:
            scale = 1+k*x
            if scale < .5:
                raise Unknown('消失点靠近原图')
            b = (y-d*x)/scale
            weight = xx/(scale*scale)
            s += weight
            t += weight*b
            u += weight*b*b
            v += xy/(scale*scale)
            w += xy*b/(scale*scale)
        det = s*u-t*t
        if det <= 0:
            raise Unknown('共点线束不可解')
        k, d = (s*w-t*v)/det, (v*u-t*w)/det
    return [((d+k*y)/(1+k*x), (y-d*x)/(1+k*x)) for x, y, _, _ in moments]


def transitions(scans, axes, log):
    if len(axes) < 4 or max(a for a, _ in axes)-min(a for a, _ in axes) < .001:
        raise Unknown('没有足够的非平行轴')
    groups = []
    for axis in axes:
        group = []
        for x, center in samples(scans, axis):
            line = scans[floor(x)]
            left = right = floor(evaluate(axis, x))
            while line[left] == 0:
                left -= 1
            while line[right] == 0:
                right += 1
            if (max(line[left], line[right]) == 255 or
                    min(line[left-1], line[right+1]) != 255):
                continue
            group.append((x, left+.5, right+.5, line[left]/255, line[right]/255, center))
        groups.append(group)
    log['support'] = list(map(len, groups))
    if min(log['support']) < 16 or sum(n >= len(scans)*.25 for n in log['support']) < 4:
        raise Unknown('双侧过渡样本或长轴不足')
    # 仅考虑黑白高反差、偶数宽窄线。用训练截面估计共同的未变形半宽。
    widths = [r-l+1-a-b for g in groups for _, l, r, a, b, _ in g[::2]]
    radius = log['radius'] = round(median(widths)/2)
    if not 1 <= radius <= 4 or abs(median(widths)-2*radius) > .8:
        raise Unknown('无法确认共同线宽')
    lines = bundle([[(x, y) for x, *_, y in g[::2]] for g in groups])
    return groups, fit([(b, a) for a, b in lines])


def estimate(data, axes, along, across, log):
    # 黑线两侧各有一个灰阶过渡点。用原线距和齐次分母反算中心，
    # 消除直接对两侧灰度积分时随线宽变化的偏移。
    def center(x, l, r, a, b, _):
        u = (log['radius']-.5+a)*(1+along*x+across*l)
        v = (log['radius']-.5+b)*(1+along*x+across*r)
        if min(u, v) <= 0:
            raise Unknown('线段跨过投影极点')
        return x, (l*v+r*u)/(u+v)

    groups = [[center(*p) for p in g] for g in data]
    training = [g[::2] for g in groups]
    lines = bundle(training)
    # 个别截面碰到邻笔，左右过渡仍可能完整。只在训练段内按灰阶量化精度剔除离群点。
    clean = []
    for line, group in zip(lines, training):
        bias = median(y-evaluate(line, x) for x, y in group)
        kept = [(x, y) for x, y in group if abs(y-evaluate(line, x)-bias) <= 1/255]
        if len(kept)*2 < len(group):
            raise Unknown('过渡线心未形成稳定支撑')
        clean.append(kept)
    log['retained'] = list(map(len, clean))
    lines = bundle(clean)
    if any(abs(evaluate(p, x)-evaluate(q, x)) > .5
           for p, q, g in zip(lines, axes, groups) for x in (g[0][0], g[-1][0])):
        raise Unknown('可见线段偏移过大')

    def loss(options):
        return sum(abs(evaluate(line, x)-y) for line, g in zip(options, groups)
                   for x, y in g[1::2])

    log.update(before=loss(axes), after=loss(lines))
    if log['after'] >= log['before']:
        raise Unknown('留样总偏差未下降')
    return lines


def refine(rows, base, log):
    if not base['adopted']:
        raise Unknown('无采纳轴')
    log.update(vSample={}, hSample={})
    vs, hs = base['vertical'], base['horizontal']
    vertical, (k, d) = transitions(rows, vs, log['vSample'])
    horizontal, (m, n) = transitions(transpose(rows), hs, log['hSample'])
    if log['vSample']['radius'] != log['hSample']['radius'] or abs(d*n) >= .5:
        raise Unknown('线宽不一致或消失方向过近')
    # 两个消失点确定原图的消失线，齐次分母归一为 1+p*x+q*y。
    p, q = (m-n*k)/(1-d*n), (k-d*m)/(1-d*n)
    log['denominator'] = [p, q]
    log['vertical'] = estimate(vertical, vs, q, p, log['vSample'])
    log['horizontal'] = estimate(horizontal, hs, p, q, log['hSample'])
    log['cells'] = base['cells']
