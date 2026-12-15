"""只在旧交付范围内复核已采纳列、横臂与非平行投影。"""
from hashlib import sha256
from math import floor, ceil
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from strokes import run as legacy
from geometry import Unknown, cross
from audit_grid import inspect

old = legacy.old
filter_image = legacy.filter_image


def coverage(rows, auto, extra, result):
    count = sum(r['type'] == 5 for r in auto['layout']['regions'])
    if count == 1 and auto['status'] == 'ok':
        return 'region', auto['rect']
    if count == 0 and auto['status'] == 'no-table':
        if extra and legacy.prior.retain(rows, result['gate'])['accepted']:
            return 'region', extra['rect']
        if not result['gate']['accepted'] and result['Y']['adopted']:
            return 'absent', None
    return 'none', None


def extent(rows, detail, bounds):
    points = [cross(v, h) for v in detail['vertical'] for h in detail['horizontal']]
    xs, ys = zip(*points)
    x, y = floor(min(xs)), floor(min(ys))
    right, bottom = ceil(max(xs)), ceil(max(ys))
    if x < 0 or y < 0 or right > len(rows[0]) or bottom > len(rows):
        raise Unknown('回投越出原图')
    if bounds:
        a, b, w, h = bounds
        detail['crop'] = bounds
        if 'collapsed' in detail:
            # 原轴范围已交付且未移动。只允许在本次可见区域内分割原格。
            if any(not (a <= i < a+w and b <= j < b+h)
                   for mark in detail['contacts'] for i, j in mark['contact']):
                raise Unknown('新增端点接触越出可用表区')
        elif x < a or y < b or right > a+w or bottom > b+h:
            raise Unknown('外轴超出可用表区')
    return [x, y, right-x, bottom-y]


def step(rows, bounds, result, kind, source, name):
    before = result[source]
    evidence = result['evidence']
    if name == 'J' and not before['adopted']:
        kind = 'none'
    key = name.lower()+'Pixel'
    decision = result[key] = dict(kind=kind, attempted=kind != 'none', accepted=False, rect=None)
    detail = {}
    try:
        if kind == 'none':
            raise Unknown('无交付区域或不具备本步资格')
        inspect(rows, bounds, name, before, evidence[source], detail)
        rect = extent(rows, detail, bounds)
    except Unknown as exc:
        decision['reason'] = str(exc)
        result[name] = before
        inherited = dict(adopted=False, reason=str(exc), review=detail)
        evidence[name] = legacy.prior.inherited(evidence[source], inherited)
    else:
        reason = {'J': '可逆插列', 'H': '孤立横臂与短界闭合', 'V': '非平行轴回投与短界闭合'}[name]
        decision.update(accepted=True, reason=reason, rect=rect)
        detail.update(adopted=True, reason=reason)
        evidence[name] = detail
        result[name] = old.export(dict(valid=True, cells=detail['cells']), detail, reason)


def predict(pixels, auto, extra):
    result = legacy.predict(pixels, auto, extra)
    kind, bounds = coverage(pixels, auto, extra, result)
    for source, name in zip('YJH', 'JHV'):
        step(pixels, bounds, result, kind, source, name)
    return result


if __name__ == '__main__':
    mode, png, path, *args = sys.argv[1:]
    record = old.read(Path(path))
    data = Path(png).read_bytes()
    pixels = old.image(data)
    old.require((record['width'], record['height']) == (len(pixels[0]), len(pixels)), '尺寸不符')
    if mode == 'filter':
        dest, = args
        result = filter_image(pixels, record)
    elif mode == 'predict':
        c, dest = args
        old.require(record['arm'] == 'A' and sha256(data).hexdigest() == record['sha256']
                    and record['rgb'] == old.rgb(pixels), '原图不符')
        result = predict(pixels, record, None if c == '-' else old.read(Path(c)))
    else:
        raise ValueError('仅支持 filter 与 predict')
    old.save(Path(dest), result)
