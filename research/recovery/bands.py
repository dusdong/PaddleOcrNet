"""局部平行线投影与跨区线段支持。坐标以像素中心为准。"""
from itertools import groupby
from math import ceil, floor
from statistics import median
from geometry import (Unknown, axes, center, check_fragments, components, cross,
                      evaluate, fit, locate)


def transpose(pixels):
    return [bytes(row) for row in zip(*pixels)]


def runs(bits):
    return [sum(1 for _ in g) for state, g in groupby(bits) if state]


def aligned(scans):
    """两侧邻带作背景。用投影找弱线与断线，不以全局灰度分割图像。"""
    columns = transpose(scans)
    profile = [sum(row)/len(row) for row in columns]
    marked = [min(profile[i-5], profile[i+5])-level >= 12
              if 5 <= i < len(profile)-5 else False for i, level in enumerate(profile)]
    found = []
    for on, group in groupby(range(len(marked)), marked.__getitem__):
        strip = list(group)
        if not on or not 2 <= len(strip) <= 8:
            continue
        mid = (strip[0]+strip[-1]+1)/2
        hits = [signal(scan, mid) for scan in scans]
        if sum(n for n in runs(hits) if n >= 10) >= len(scans)*0.18:
            found.append((0., mid))
    return found


def signal(scan, pos):
    i = floor(pos)
    if not 5 <= i < len(scan)-5:
        return False
    # 中心带至少两点同时获得双侧对比，压低单像素孤立噪声。
    bg = min(scan[i-5], scan[i+5])
    return sum(bg-v >= 24 for v in scan[i-2:i+2]) >= 2


def spaced(axes, extent, minimum):
    return minimum <= len(axes) <= 64 and all(
        evaluate(b, t)-evaluate(a, t) >= 18
        for a, b in zip(axes, axes[1:]) for t in (0, extent))


def lattice(area, evidence):
    """只在版面给出的局部画布内寻找交点和分散内容。"""
    vs, hs = aligned(area), aligned(transpose(area))
    evidence.update(vertical=len(vs), horizontal=len(hs))
    if not spaced(vs, len(area), 4) or not spaced(hs, len(area[0]), 4):
        return False
    xs, ys = [[floor(b) for _, b in family] for family in (vs, hs)]
    if xs[-1]-xs[0] < len(area[0])/2 or ys[-1]-ys[0] < len(area)/2:
        return False
    columns = transpose(area)
    joints = []
    for y in ys:
        for x in xs:
            # 交点可能被横、竖其中一条覆盖，分别核两方向的近端延续。
            def reaches(scans, a, b):
                return any(sum(signal(row, a) for row in scans[max(0,u):max(0,u+16)]) >= 6
                           for u in (b-20, b+4))
            if reaches(area, x, y) and reaches(columns, y, x):
                joints.append([x, y])
    ink = []
    for r, (top, bottom) in enumerate(zip(ys, ys[1:])):
        for c, (left, right) in enumerate(zip(xs, xs[1:])):
            if sum(v < 128 for row in area[top+6:bottom-6] for v in row[left+6:right-6]) >= 12:
                ink.append((r,c))
    evidence.update(joints=len(joints), occupied=len(ink))
    return (len(joints) >= len(xs)*len(ys)/2 and len(ink) >= 4
            and all(len({cell[i] for cell in ink}) >= 2 for i in (0,1)))


def check_weak(scans, primary, other, trial, direction):
    """强度投影可能遗漏短轴，保留局部两侧有对比的窄轨迹做断片否决。"""
    mask = []
    for row in scans:
        narrow = bytearray(b'\xff'*len(row))
        for i in range(5,len(row)-5):
            if row[i]+24 <= min(row[i-5],row[i+5]):
                narrow[i] = 0
        mask.append(bytes(narrow))
    _, fragments = axes(mask,len(mask))
    check_fragments(primary,other,fragments,trial,direction)


def walls(scans, primary, other, log):
    signals = [[signal(row, evaluate(axis, i+0.5)) for i,row in enumerate(scans)]
               for axis in primary]
    votes = [sum(t) for t in zip(*signals)]
    result = []
    for j, axis in enumerate(primary):
        cuts = [cross(axis, line)[1] for line in other]
        edges = []
        for k, (a,b) in enumerate(zip(cuts, cuts[1:])):
            low, high = ceil(a+4), floor(b-4)
            if low < 0 or high > len(scans) or high-low < 10:
                raise Unknown('线带可见长度不足')
            hit = signals[j][low:high]
            lengths = runs(hit)
            support = sum(hit)/len(hit)
            # 只承认其它轴也出现的间断，不能因一条残线跨越缺口就连成墙。
            agreed = [n >= 2+int(v) for n,v in zip(votes[low:high],hit)]
            shared = sum(u and v for u,v in zip(agreed,hit))/max(1,sum(agreed))
            detail = dict(axis=j, interval=k, support=support, shared=shared,
                          longest=max(lengths,default=0))
            log.append(detail)
            quarter = len(hit)//4
            interior = not any(hit[:quarter]) and not any(hit[-quarter:])
            if support >= .85 or (support >= .4 and shared >= .85 and
                                  sum(agreed) >= len(hit)*.35 and detail['longest'] >= 10):
                wall = True
            elif (support <= .18 or (interior and support <= .4)) and detail['longest'] < 8 and not (
                    any(hit[:4]) and any(hit[-4:])):
                wall = False
            else:
                raise Unknown('局部断口或短分隔有歧义')
            if j in (0,len(primary)-1) and not wall:
                raise Unknown('外边不闭合')
            detail['wall'] = wall
            edges.append(wall)
        result.append(edges)
    return result


def rescue(pixels, rect, boxes, prior, geo):
    if geo['adopted'] or 'broken' in geo:
        return prior, geo
    cols = transpose(pixels)
    trial = dict(adopted=False, verticalEvidence=[], horizontalEvidence=[])
    try:
        vs, hs = geo.get('vertical',[]), geo.get('horizontal',[])
        if not (spaced(vs,len(pixels),3) and spaced(hs,len(cols),3)):
            vs, hs = aligned(pixels), aligned(cols)
        trial.update(vertical=vs,horizontal=hs)
        if not (spaced(vs,len(pixels),3) and spaced(hs,len(cols),3)):
            raise Unknown('证据不足以确定两组轴')
        check_weak(pixels,vs,hs,trial,'vertical')
        check_weak(cols,hs,vs,trial,'horizontal')
        v = walls(pixels,vs,hs,trial['verticalEvidence'])
        h = walls(cols,hs,vs,trial['horizontalEvidence'])
        cells = components(v,h)
        trial['cells'] = cells
        x,y = rect[:2]
        targets = [locate(trial,(a+x,b+y)) for a,b in map(center,boxes)]
        covered = len(set(targets)-{None})
        trial['originalToGrid'] = targets
        if (targets.count(None) > .1*len(boxes) or covered < .65*len(cells)
                or covered < .55*len(boxes)):
            raise Unknown('闭合区域缺少预测框支持')
        trial['adopted'] = True
        return dict(valid=True,cells=cells),trial
    except Unknown as exc:
        trial['reason'] = str(exc)
        return prior, trial


def refine(scans, primary, other):
    refined = []
    for axis in primary:
        cuts = [cross(axis, line)[1] for line in other]
        samples = []
        for a,b in zip(cuts,cuts[1:]):
            for i in range(max(0,ceil(a+6)), min(len(scans),floor(b-6))):
                t, row = i+0.5, scans[i]
                estimate = evaluate(axis,t)
                x = floor(estimate)
                if not signal(row,estimate):
                    continue
                bg = min(row[x-5],row[x+5])
                weights = [max(0,bg-v) for v in row[x-4:x+5]]
                pos = x+.5+sum((u-4)*v for u,v in enumerate(weights))/sum(weights)
                if abs(pos-estimate) <= .75:
                    samples.append((t,pos))
        if len(samples) < 24:
            raise Unknown('有效灰度剖面不足')
        # 邻近字形会给对称线带引入孤立的偏心剖面。先按相对原轴的
        # 偏移中位数和中位绝对偏差剔除离群点，再拟合，避免整体被拉偏。
        delta = [pos-evaluate(axis,t) for t,pos in samples]
        middle = median(delta)
        radius = 4*median(abs(v-middle) for v in delta)
        stable = [p for p,v in zip(samples,delta) if abs(v-middle) <= radius]
        first = fit(stable)
        clean = [(t,p) for t,p in stable if abs(evaluate(first,t)-p) <= .25]
        if len(clean) < max(24,len(samples)*.8) or clean[-1][0]-clean[0][0] < (cuts[-1]-cuts[0])*.25:
            raise Unknown('剖面中心不稳定或集中于局部')
        new = fit(clean)
        if any(abs(evaluate(new,t)-evaluate(axis,t)) > .75 for t in cuts):
            raise Unknown('拟合偏离原轴')
        refined.append(new)
    return refined


def subpixel(pixels, geo):
    if not geo['adopted']:
        return geo,'无已采纳轴，沿用 R'
    try:
        vs, hs = geo['vertical'],geo['horizontal']
        v = refine(pixels,vs,hs)
        h = refine(transpose(pixels),hs,vs)
        return dict(adopted=True,vertical=v,horizontal=h), '按剖面重估同一组轴'
    except Unknown as exc:
        return geo, str(exc)+'，沿用 R'
