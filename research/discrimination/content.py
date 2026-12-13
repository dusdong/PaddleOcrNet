"""旧门控接受后，核格内墨迹是否类似成行排布的多笔画内容。"""
from math import floor
from bands import aligned, runs, transpose


def patterns(area, evidence):
    xs, ys = ([floor(b) for _, b in aligned(rows)] for rows in (area, transpose(area)))
    samples = evidence['samples'] = []
    for r, (top, bottom) in enumerate(zip(ys, ys[1:])):
        for c, (left, right) in enumerate(zip(xs, xs[1:])):
            interior = [row[left+6:right-6] for row in area[top+6:bottom-6]]
            ink = [(i, row) for i, row in enumerate(interior) if min(row) < 128]
            if not ink:
                continue
            height = ink[-1][0]-ink[0][0]+1
            if not 8 <= height <= (bottom-top)*.6 or len(ink) < .8*height:
                continue
            strokes = [len(runs(z < 128 for z in row)) for _, row in ink]
            if min(strokes) == max(strokes):
                continue  # 等高平行柱条也能产生多个墨段。
            width = sum(min(col) < 128 for col in transpose([row for _, row in ink]))
            if width >= .6*height and max(strokes) >= 3 and sum(strokes) >= 2*height:
                samples.append([r, c, height, width, sum(strokes)])
    # 同一字号允许高矮字差异。不同格的墨迹不能全是同一个符号。
    for height in sorted({s[2] for s in samples}):
        group = [s for s in samples if height <= s[2] <= height*1.3]
        if (len(group) >= 4 and all(len({s[k] for s in group}) >= 2 for k in (0, 1))
                and len({tuple(s[2:]) for s in group}) >= 3):
            evidence['height'] = height
            return True
    return False


def retain(pixels, decision):
    evidence = {}
    if not decision['accepted']:
        return dict(accepted=False, reason='旧门控未接受', evidence=evidence)
    x, y, w, h = evidence['rect'] = decision['rect']
    accepted = patterns([row[x:x+w] for row in pixels[y:y+h]], evidence)
    return dict(accepted=accepted, reason='多笔画内容跨行列重复' if accepted else '内容分布不足',
                evidence=evidence)
