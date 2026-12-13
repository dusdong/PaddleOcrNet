"""按行区间找列界，再用整张图复核。"""
from collections import defaultdict
from math import ceil, floor
import re

from bands import aligned, check_weak, runs, signal, spaced, transpose
from geometry import Unknown, center, components, locate
from gridcheck import edges, outside, separate

STROKE = re.compile(rb'[\x00-\xe7]+')


def parallel(pixels):
    return aligned(pixels), aligned(transpose(pixels))


def proposals(pixels, vs, hs, record):
    if any(a != 0 for a, _ in vs+hs):
        raise Unknown('非平行投影，未作插列推断')
    if not (spaced(vs, len(pixels), 3) and spaced(hs, len(pixels[0]), 3)):
        raise Unknown('轴不足或过密')
    support = defaultdict(list)
    for r, (top, bottom) in enumerate(zip(hs, hs[1:])):
        low, high = ceil(top[1]+4), floor(bottom[1]-4)
        if low < 0 or high > len(pixels) or high-low < 10:
            raise Unknown('行区间不可见')
        found = defaultdict(list)
        for i in range(low, high):
            row = pixels[i]
            for m in STROKE.finditer(row):
                if 2 <= len(m[0]) <= 8:
                    x = (m.start()+m.end())/2
                    if vs[0][1] < x < vs[-1][1] and signal(row, x):
                        found[x].append(i)
        for x, indices in found.items():
            if len(indices) < .4*(high-low) or min(abs(x-b) for _, b in vs) < 18:
                continue
            hits = set(indices)
            lengths = runs(i in hits for i in range(low, high))
            if max(lengths) >= 10:
                support[x].append(dict(row=r, visible=len(hits), length=high-low,
                                       runs=lengths, gaps=runs(i not in hits for i in range(low, high)),
                                       ends=[indices[0]-low, high-1-indices[-1]]))
    record['tracks'] = [dict(x=x, bands=bands) for x, bands in support.items()]
    return [x for x, bands in support.items() if len(bands) >= 2]


def closed(pixels, vs, hs, record):
    record.update(vertical=vs, horizontal=hs, strokes=[], v=dict(glyphs=[]), h=dict(glyphs=[]))
    check_weak(pixels, vs, hs, record, 'vertical')
    check_weak(transpose(pixels), hs, vs, record, 'horizontal')
    clean = separate(pixels, vs, hs, record['strokes'])
    v = edges(clean, vs, hs, record['v'], True)
    h = edges(transpose(clean), hs, vs, record['h'], True)
    for mark in record['strokes']:
        r, c = mark['joint']
        if any(v[c][r-1:r+1]+h[r][c-1:c+1]):
            raise Unknown('交点与真分隔不能区分')
    joints = record['joints'] = []
    for r, (_, y) in enumerate(hs):
        for c, (_, x) in enumerate(vs):
            if any(v[c][max(0, r-1):r+1]) and any(h[r][max(0, c-1):c+1]):
                i, j = floor(x), floor(y)
                if not (0 <= i < len(clean[0]) and 0 <= j < len(clean)):
                    raise Unknown('交点越界')
                ink = any(min(line[max(0, i-2):i+3]) <= 231 for line in clean[max(0, j-2):j+3])
                joints.append([r, c, ink])
    if len(joints) < .5*len(vs)*len(hs) or sum(j[2] for j in joints) <= len(joints)/2:
        raise Unknown('交点支持不足')
    record['cells'] = components(v, h)
    return v


def validate_insert(record, v, index):
    x = record['vertical'][index][1]
    joints = {r for r, c, ink in record['joints'] if c == index and ink}
    bands = next(item['bands'] for item in record['tracks'] if item['x'] == x)
    proven = [b['row'] for b in bands if v[index][b['row']] and {b['row'], b['row']+1} <= joints]
    record['verifiedRuns'] = proven
    if len(proven) < 2:
        raise Unknown('短界未见两段双端实墨支持')
    return proven


def recover(pixels, raw, prior, geo, record):
    vs, hs = (geo['vertical'], geo['horizontal']) if prior['adopted'] else parallel(pixels)
    candidates = proposals(pixels, vs, hs, record)
    if len(candidates) != 1:
        raise Unknown('没有唯一独立的短列界')
    x, = candidates
    index = next(i for i, (_, pos) in enumerate(vs) if pos > x)
    vs = vs[:index]+[(0., x)]+vs[index:]
    v = closed(pixels, vs, hs, record)
    proven = validate_insert(record, v, index)
    if prior['adopted']:
        record['contradiction'] = [
            dict(row=r, original=cell) for r in proven for cell in prior['cells']
            if cell[0] <= r < cell[0]+cell[2] and cell[1] <= index-1 < cell[1]+cell[3]]
        record['outsideUnchanged'] = outside(prior['cells'], index, 0) == outside(record['cells'], index, 1)
        if len(record['contradiction']) != len(proven) or not record['outsideUnchanged']:
            raise Unknown('矛盾不明确或插列影响其他格')
    dx, dy, _, _ = raw['rect']
    hits = [locate(record, (dx+a, dy+b)) for a, b in map(center, raw['boxes'])]
    record.update(originalToGrid=hits, outside=hits.count(None), distinct=len(set(hits)-{None}))
    if not hits or hits.count(None) > len(hits)*.1:
        raise Unknown('模型落点不可核')
    record['adopted'] = True
    return dict(valid=True, cells=record['cells'])


def abstain(pixels, result):
    """独立从原图重找平行网格，原输出即使没有框也可检查拓扑。"""
    evidence = {}
    if not result['valid']:
        return dict(reject=False, reason='无有效网格，不计拒答', evidence=evidence)
    try:
        vs, hs = parallel(pixels)
        extra = proposals(pixels, vs, hs, evidence)
        if len(extra) > 1:
            raise Unknown('多个候选短界')
        if extra:
            vs = sorted(vs+[(0., extra[0])])
        if any(len(t['bands']) == 1 for t in evidence['tracks']):
            raise Unknown('仍有单段列界待核')
        # 投影遗漏短轴会让一张正确表看似多行或多列，缺轴本身不能用作反证。
        rows = max(r+h for r, _, h, _ in result['cells'])
        cols = max(c+w for _, c, _, w in result['cells'])
        evidence.update(claimed=[rows, cols], projected=[len(hs)-1, len(vs)-1])
        if rows >= len(hs) or cols >= len(vs):
            raise Unknown('不能排除短轴投影缺失')
        v = closed(pixels, vs, hs, evidence)
        if extra:
            validate_insert(evidence, v, vs.index((0., extra[0])))
    except Unknown as exc:
        return dict(reject=False, reason=f'未证实矛盾，{exc}', evidence=evidence)
    claimed = {tuple(p) for p in result['cells']}
    observed = {tuple(p) for p in evidence['cells']}
    evidence.update(onlyGrid=sorted(claimed-observed), onlyImage=sorted(observed-claimed))
    reject = claimed != observed
    return dict(reject=reject, reason='与原图闭合网格冲突' if reject else '原图闭合网格一致',
                evidence=evidence)
