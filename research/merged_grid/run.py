"""只重验旧路径未能闭合的单迹和跨列横迹。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from contact_grid import run as prior
from geometry import Unknown
from grid_evidence.run import inherited
from recheck.run import coverage, extent
from contact_grid.measure import locate
from merged_grid.ownership import resolve

old = prior.old
filter_image = prior.filter_image


def step(rows, bounds, result, source, name):
    before, evidence = result[source], result['evidence']
    decision = result[name.lower()+'Pixel'] = dict(kind='region' if bounds else 'none',
                                                  attempted=bool(bounds), accepted=False, rect=None)
    detail = {}
    try:
        if not bounds:
            raise Unknown('没有可复核区域')
        if name == 'I':
            if not result['mPixel']['accepted']:
                raise Unknown('没有新恢复的投影格')
            locate(rows, evidence['M'], detail)
            reason = '新恢复格按原线心留样规则重估'
        else:
            resolve(rows, bounds, result, name, detail)
            reason = '消歧后唯一实接短界闭合' if name == 'L' else '跨轴字迹在同一合并格内'
        rect = extent(rows, detail, bounds if name == 'L' and before['adopted'] else None)
    except Unknown as exc:
        decision['reason'] = str(exc)
        result[name] = before
        evidence[name] = inherited(evidence[source], dict(adopted=False, reason=str(exc), review=detail))
    else:
        decision.update(accepted=True, reason=reason, rect=rect)
        detail.update(adopted=True, reason=reason)
        evidence[name] = detail
        result[name] = old.export(dict(valid=True, cells=detail['cells']), detail, reason)


def extend(pixels, auto, extra, result):
    kind, bounds = coverage(pixels, auto, extra, result)
    for source, name in ('QL', 'LM', 'MI'):
        step(pixels, bounds if kind == 'region' else None, result, source, name)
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
