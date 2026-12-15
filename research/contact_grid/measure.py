"""从正交截面度量窄线中心和窗棂的双向亮边。"""
from collections import Counter
from math import floor
from statistics import median

from bands import transpose
from geometry import Unknown, evaluate, fit


def ridges(scans):
    # 在深色框的同一侧寻找比两侧底色都亮的窄带，按长边的实际覆盖投票。
    counts = Counter()
    lines = scans[::4]
    for line in lines:
        for i in range(7, len(line)-4):
            if (line[i] >= 220 and line[i-1] < 220 and line[i+1] >= 220
                    and max(line[i-7:i-5]) < 90 and 100 <= line[i+3] <= 210
                    and line[i+1]-line[i+3] >= 20):
                counts[i] += 1
    return [[x, n] for x, n in sorted(counts.items()) if n*3 >= len(lines)]


def pane(rows, symbol):
    if not symbol['accepted']:
        return dict(accepted=False, attempted=False, reason='未通过原自动筛查')
    x, y, w, h = symbol['evidence']['rect']
    part = [line[x:x+w] for line in rows[y:y+h]]
    vertical, horizontal = ridges(part), ridges(transpose(part))
    window = min(len(vertical), len(horizontal)) >= 3
    return dict(attempted=True, accepted=not window, vertical=vertical, horizontal=horizontal,
                reason='双向重复的暗框亮边' if window else '未见双向重复亮边')


def samples(scans, axis):
    """用左右过渡区的灰度差积分，对称取线心，丢弃交叉点与不干净的底色。"""
    points = []
    for i, line in enumerate(scans):
        x = evaluate(axis, i+.5)
        j = floor(x)
        if j < 5 or j+5 >= len(line) or line[j] or line[j-5] != 255 or line[j+5] != 255:
            continue
        left, right = line[j-4:j], line[j+1:j+5]
        if any(a < b for a, b in zip(left, left[1:])) or any(a > b for a, b in zip(right, right[1:])):
            continue
        center = j+.5+(sum(left)-sum(right))/510
        if abs(center-x) <= .5:
            points.append((i+.5, center))
    return points


def refine(scans, axes, log):
    """由长线求同向消失点，短轴沿同一方向族重定位，隔行留样检查。"""
    if len(axes) < 4 or max(a for a, _ in axes)-min(a for a, _ in axes) < .001:
        raise Unknown('没有显著的非平行轴')
    groups = [samples(scans, line) for line in axes]
    log['support'] = list(map(len, groups))
    if min(log['support']) < 18:
        raise Unknown('线心样本不足')
    long = [fit(g[::2]) for g in groups if len(g) >= len(scans)*.35]
    if len(long) < 4:
        raise Unknown('长轴不足')
    k, d = fit([(b, a) for a, b in long])
    log['family'] = [k, d]
    proposed = []
    for axis, group in zip(axes, groups):
        b = median((y-d*x)/(1+k*x) for x, y in group[::2])
        new = (d+k*b, b)
        if max(abs(evaluate(new, z)-evaluate(axis, z)) for z in (0, len(scans))) > .5:
            raise Unknown('原轴偏移过大')
        proposed.append(new)
    def loss(lines):
        return sum(abs(evaluate(line, x)-y) for line, group in zip(lines, groups)
                   for x, y in group[1::2])
    log.update(before=loss(axes), after=loss(proposed))
    if log['after'] >= log['before']:
        raise Unknown('留样线心偏差没有下降')
    return proposed


def locate(rows, base, log):
    if not base['adopted']:
        raise Unknown('没有完整原轴')
    log.update(vSample={}, hSample={})
    log['vertical'] = refine(rows, base['vertical'], log['vSample'])
    log['horizontal'] = refine(transpose(rows), base['horizontal'], log['hSample'])
    log['cells'] = base['cells']
