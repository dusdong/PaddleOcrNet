"""局部消歧、纯像素恢复与独立自动筛查。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from dividers import run as prior
from discrimination.run import retain
from mesh import select, restore, Unknown
from symbols import inspect_region

old = prior.old


def filter_image(pixels, view):
    result = prior.filter_image(pixels, view)
    result['symbol'] = inspect_region(pixels, view)
    return result


def opportunity(auto, gate, kept, adopted):
    count = sum(r['type'] == 5 for r in auto['layout']['regions'])
    if adopted or count > 1:
        return 'none'
    if auto['status'] == 'ok' and count == 1:
        return 'region'
    if auto['status'] == 'no-table' and count == 0:
        if not gate['accepted']:
            return 'absent'
        if kept:
            return 'region'
    return 'none'


def inherited(evidence, attempt):
    if evidence['adopted']:
        attempt.update(vertical=evidence['vertical'], horizontal=evidence['horizontal'],
                       cells=evidence['cells'], adopted=True)
    return attempt


def predict(pixels, auto, extra):
    result = prior.predict(pixels, auto, extra)
    evidence = result['evidence']
    p, geo = result['P'], evidence['P']
    trial = dict(adopted=False)
    try:
        if not p['adopted']:
            raise Unknown('没有可核原格')
        select(pixels, geo['vertical'], geo['horizontal'], trial, p['cells'])
    except Unknown as exc:
        trial['reason'] = str(exc)
        evidence['D'] = inherited(geo, trial)
        result['D'] = dict(p, reason=f'{exc}，沿用 P')
    else:
        evidence['D'] = trial
        result['D'] = old.export(dict(valid=True, cells=trial['cells']), trial, '同行候选唯一闭合')
    gate = result['gate']
    kept = extra is not None and retain(pixels, gate)['accepted']
    kind = opportunity(auto, gate, kept, result['D']['adopted'])
    pixel = result['pixel'] = dict(kind=kind, attempted=kind != 'none', accepted=False, rect=None)
    trial = dict(adopted=False)
    try:
        if kind == 'none':
            raise Unknown('已有轴或不符合纯像素资格')
        bounds = (extra or auto)['rect'] if kind == 'region' else None
        rect = restore(pixels, trial, bounds)
    except Unknown as exc:
        pixel['reason'] = trial['reason'] = str(exc)
        result['G'] = result['D']
        evidence['G'] = inherited(evidence['D'], trial)
    else:
        pixel.update(accepted=True, rect=rect, reason='双向断线与短界独立闭合')
        evidence['G'] = trial
        result['G'] = old.export(dict(valid=True, cells=trial['cells']), trial, pixel['reason'])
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
