"""在斜网格上用双侧半高边缘估计轴心。"""
from math import ceil, floor
from bands import signal, transpose
from geometry import Unknown, evaluate, fit, cross


def midpoint(row, estimate):
    if not signal(row, estimate):
        return None
    x = floor(estimate)
    level = (min(row[x-5], row[x+5])+min(row[x-2:x+2]))/2
    cuts = []
    for i in range(x-5, x+5):
        if (row[i] >= level) != (row[i+1] >= level):
            cuts.append(i+.5+(level-row[i])/(row[i+1]-row[i]))
    if len(cuts) == 2 and 1.5 <= cuts[1]-cuts[0] <= 8:
        return sum(cuts)/2
    return None


def estimate(scans, primary, other, log):
    result = []
    for axis in primary:
        cuts = [cross(axis, s)[1] for s in other]
        samples = []
        for a, b in zip(cuts, cuts[1:]):
            for i in range(max(0, ceil(a+6)), min(len(scans), floor(b-6))):
                pos = evaluate(axis, i+.5)
                mid = midpoint(scans[i], pos)
                if mid is not None and abs(mid-pos) <= .75:
                    samples.append((i+.5, mid))
        detail = dict(samples=len(samples))
        log.append(detail)
        if len(samples) < 24:
            raise Unknown('半高双边样本不足')
        first = fit(samples)
        clean = [(t, p) for t, p in samples if abs(p-evaluate(first, t)) <= .25]
        detail['inliers'] = len(clean)
        if len(clean) < max(24, .8*len(samples)) or clean[-1][0]-clean[0][0] < .25*(cuts[-1]-cuts[0]):
            raise Unknown('半高双边缺乏连续支持')
        revised = fit(clean)
        if any(abs(evaluate(revised, t)-evaluate(axis, t)) > .75 for t in cuts):
            raise Unknown('重估偏离原轴')
        result.append(revised)
    return result


def perspective(pixels, geo):
    vs, hs = geo['vertical'], geo['horizontal']
    result = dict(adopted=True, vertical=vs, horizontal=hs, vFit=[], hFit=[])
    if not any(a for a, _ in vs+hs):
        return result, '轴与画布平行，沿用 J'
    try:
        v = estimate(pixels, vs, hs, result['vFit'])
        h = estimate(transpose(pixels), hs, vs, result['hFit'])
    except Unknown as exc:
        return result, str(exc)+'，沿用 J'
    return dict(result, vertical=v, horizontal=h), '双侧半高边缘重估'
