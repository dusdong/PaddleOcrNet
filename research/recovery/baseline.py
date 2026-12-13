"""复用固定的跨度解码和网格恢复，原图轴先精确转换再求交。"""
from fractions import Fraction
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from table.run import head, require
from decode import constrained
from geometry import recover


def cross(v, h):
    a, b = map(Fraction, v)
    k, c = map(Fraction, h)
    if a*k == 1:
        return None
    y = (k*b+c)/(1-a*k)
    return [str(a*y+b), str(y)]


def export(grid, geo, reason):
    boxes = []
    if geo['adopted']:
        vs, hs = geo['vertical'], geo['horizontal']
        for cell in grid['cells']:
            r, c, h, w = cell
            points = [cross(vs[i], hs[j]) for i, j in
                      [(c, r), (c+w, r), (c+w, r+h), (c, r+h)]]
            boxes.append(dict(cell=cell, box=None if None in points else points))
    return dict(valid=grid['valid'], cells=grid['cells'], adopted=geo['adopted'],
                boxes=boxes, reason=reason)


def original(pixels, raw):
    prob = head(raw, 'prob', 50)
    head(raw, 'loc', 8)
    steps = []
    for t in range(len(prob)//50):
        best = max(range(50), key=lambda i: prob[50*t+i])
        if t and best == 49:
            break
        if best not in (0, 49):
            steps.append(t)
            require(raw['vocab'][best] == raw['tokens'][len(steps)-1], '解码步不符')
    require(len(steps) == len(raw['tokens']), '标签数量不符')
    d, _ = constrained(raw['tokens'], raw['vocab'], steps, prob)
    return recover(pixels, raw['rect'], raw['boxes'], d)
