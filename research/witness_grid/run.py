"""先独立核实筛除区，再复核投影字迹、竖笔和新格坐标。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from band_grid import run as prior
from geometry import Unknown
from grid_evidence.run import inherited
from recheck.run import coverage, extent
from margin_grid.axes import refine
from witness_grid.glyphs import recover
from witness_grid.lines import early, witness

old = prior.old


def filter_image(pixels, view):
    result = prior.filter_image(pixels, view)
    result['witness'] = witness(pixels, result['symbol'], result['distributed'])
    return result


def step(rows, bounds, result, source, name):
    evidence = result['evidence']
    kind = 'region' if bounds else 'none'
    decision = result[name+'Pixel'] = dict(kind=kind, attempted=kind != 'none',
                                            accepted=False, rect=None)
    detail = {}
    try:
        if kind == 'none':
            raise Unknown('无可用裁片')
        if name == 'nested':
            recover(rows, bounds, result, detail)
            reason = '正交分支、内笔与合并格一致'
        elif name == 'early':
            early(rows, bounds, result, detail)
            reason = '早期数字竖迹与真实短界分离'
        else:
            if not result['nestedPixel']['accepted']:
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
    step(pixels, rect, result, 'refined', 'nested')
    step(pixels, rect, result, 'nested', 'early')
    step(pixels, rect, result, 'early', 'focused')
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
