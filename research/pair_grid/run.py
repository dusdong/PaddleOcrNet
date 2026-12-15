"""保持原筛查和已交付格，分步复核双段短界、单列字迹和格角。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from witness_grid import run as prior
from geometry import Unknown
from grid_evidence.run import inherited
from recheck.run import coverage, extent
from margin_grid.axes import refine
from pair_grid.proof import isolated, parallel_pair

old = prior.old
filter_image = prior.filter_image


def step(rows, bounds, result, source, name):
    evidence = result['evidence']
    kind = 'region' if bounds else 'none'
    decision = result[name+'Pixel'] = dict(kind=kind, attempted=kind != 'none',
                                            accepted=False, rect=None)
    detail = {}
    try:
        if kind == 'none':
            raise Unknown('无可用裁片')
        if name in ('paired', 'aligned'):
            parallel_pair(rows, bounds, result, name == 'aligned', detail)
            reason = '稀疏轴半像素差与线带中心一致' if name == 'aligned' else '双段实线与竞争笔画分离'
        elif name == 'isolated':
            isolated(rows, bounds, result, detail)
            reason = '投影单列字迹、实接和合并格归属一致'
        else:
            if not result['isolatedPixel']['accepted']:
                raise Unknown('没有新投影网格')
            refine(rows, evidence[source], detail)
            reason = '新增投影格双向留样偏差下降'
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
    step(pixels, rect, result, 'focused', 'paired')
    step(pixels, rect, result, 'paired', 'aligned')
    step(pixels, rect, result, 'aligned', 'isolated')
    step(pixels, rect, result, 'isolated', 'adjusted')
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
