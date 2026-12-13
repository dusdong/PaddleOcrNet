"""从相邻笔画的轮廓差异辨别字串和规则铺排的图块。"""
from collections import Counter
from math import ceil, floor
from screening import components


def profile(w, h, ink):
    """两方向逐截面计数，夹白后的墨段另计。"""
    horizontal = Counter(y for x, y in ink if (x-1, y) not in ink)
    vertical = Counter(x for x, y in ink if (x, y-1) not in ink)
    return (w, h, len(ink), sum(horizontal.values()), sum(vertical.values()),
            max(horizontal.values()), max(vertical.values()))


def inspect_region(pixels, view):
    regions = [r for r in view['layout']['regions'] if r['type'] == 5]
    if view['status'] != 'ok' or len(regions) != 1:
        return dict(accepted=False, reason='无唯一可用自动区', evidence={})
    bounds = regions[0]['bounds']
    x, y = (max(0, floor(bounds['min'+k])) for k in 'XY')
    u, v = (min(size, ceil(bounds['max'+k])) for k, size in zip('XY', (len(pixels[0]), len(pixels))))
    marks = sorted((a, b, profile(w, h, ink)) for a, b, w, h, ink in
                   components([row[x:u] for row in pixels[y:v]]) if w <= 2*h)
    counts = Counter(m[2] for m in marks)
    pairs = []
    for i, (left, top, p) in enumerate(marks):
        w, h = p[:2]
        for j in range(i+1, len(marks)):
            a, b, q = marks[j]
            gap = a-left-w
            if gap > h/2:
                break
            if not (h/24 <= gap and abs(q[1]-h) <= h/3 and abs(b-top) <= h/3):
                continue
            # 细边框围出的大片空白不可当作字号近似的并排字。
            if any(8*z[2] < z[0]*z[1] or z[0] > 1.5*z[1] for z in (p, q)):
                continue
            if max(*p[-2:], *q[-2:]) >= 3 and p != q:
                pairs.append((i, j))
    evidence = dict(rect=[x, y, u-x, v-y], count=len(marks), distinct=len(counts),
                    modes=counts.most_common(3), pairs=[[marks[i][:2], marks[j][:2]] for i, j in pairs])
    area = sum(p[2] for _, _, p in marks)
    joined = {i for pair in pairs for i in pair}
    lettering = sum(marks[i][2][2] for i in joined)
    distinct = {marks[i][2] for i in joined}
    evidence.update(ink=area, pairedInk=lettering, pairedProfiles=len(distinct))
    # 允许重复单字的上方还有一行标题，不把字形完全相同当成图案证据。
    repeated = False
    if len(counts) > 1:
        common = counts.most_common(1)[0][0]
        other = [(b, b+p[1]) for _, b, p in marks if p != common]
        first = min(b for _, b, p in marks if p == common)
        last = max(b for _, b, p in marks if p == common)
        repeated = (last-first >= 2*common[1] and max(y for _, y in other) <= first
                    and max(y for _, y in other)-min(b for b, _ in other) <= 2*common[1])
    evidence['singleWithHeading'] = repeated
    if len(marks) < 8 or len(counts) == 1 or repeated:
        return dict(accepted=True, reason='稀疏输入或单一重复内容', evidence=evidence)
    if len(pairs) >= 4 and len(distinct) >= 8 and 4*lettering >= area:
        return dict(accepted=True, reason='多种轮廓并排且有足够墨量', evidence=evidence)
    return dict(accepted=False, reason='图块占主导或字串过少', evidence=evidence)
