"""分开保留原筛查、原裁片、投影结构和坐标对照。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from periodic_grid import run as prior
from geometry import Unknown
from grid_evidence.run import inherited
from recheck.run import coverage, extent
from margin_grid.axes import refine
from margin_grid.edges import distributed, margin
from margin_grid.marks import recover

old = prior.old


def filter_image(pixels, view):
    result = prior.filter_image(pixels, view)
    result['distributed'] = distributed(pixels, result['symbol'])
    return result


def step(rows, bounds, result, source, name):
    evidence = result['evidence']
    decision = result[name+'Pixel'] = dict(kind='region' if bounds else 'none',
                                            attempted=bool(bounds), accepted=False, rect=None)
    detail = {}
    try:
        if not bounds:
            raise Unknown('无可用裁片')
        if name == 'margin':
            if result['dashedPixel']['reason'] != '外框越出本次表区':
                raise Unknown('没有待核的断线裁片缺口')
            margin(rows, bounds, evidence[source], detail)
            reason = '原图单侧短缺在一个线宽内，断线闭合'
        elif name == 'sequence':
            if result['marginPixel']['accepted']:
                raise Unknown('平面断线已闭合')
            recover(rows, bounds, result, detail)
            reason = '多列墨迹通过原轴与归属检查'
        else:
            refine(rows, evidence[source], detail)
            reason = '联合线束降低双向留样误差'
        rect = extent(rows, detail, None)
    except Unknown as exc:
        decision['reason'] = str(exc)
        result[name] = result[source]
        evidence[name] = inherited(evidence[source], dict(adopted=False, reason=str(exc), review=detail))
    else:
        decision.update(accepted=True, reason=reason, rect=rect)
        detail.update(adopted=True, reason=reason)
        evidence[name] = detail
        result[name] = old.export(dict(valid=True, cells=detail['cells']), detail, reason)


def extend(pixels, auto, extra, result):
    kind, bounds = coverage(pixels, auto, extra, result)
    rect = bounds if kind == 'region' else None
    step(pixels, rect, result, 'fitted', 'margin')
    step(pixels, rect, result, 'margin', 'sequence')
    step(pixels, rect, result, 'sequence', 'bundle')
    return result


def predict(pixels, auto, extra):
    return extend(pixels, auto, extra, prior.predict(pixels, auto, extra))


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
