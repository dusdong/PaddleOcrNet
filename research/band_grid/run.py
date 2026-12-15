"""继承原筛查和裁片，逐步验证分隔、投影归属和线心。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from margin_grid import run as prior
from geometry import Unknown
from grid_evidence.run import inherited
from recheck.run import coverage, extent
from margin_grid.axes import refine
from band_grid.bands_check import recenter, separate
from band_grid.overlap import recover

old = prior.old
filter_image = prior.filter_image


def step(rows, bounds, result, source, name):
    evidence = result['evidence']
    absent = name == 'centered' and not bounds and evidence[source]['adopted']
    kind = 'region' if bounds else 'absent' if absent else 'none'
    decision = result[name+'Pixel'] = dict(kind=kind, attempted=kind != 'none',
                                            accepted=False, rect=None)
    detail = {}
    try:
        if kind == 'none':
            raise Unknown('无可用裁片')
        if name == 'ruled':
            separate(rows, bounds, result, detail)
            reason = '竖迹与实线可分，短界和支撑行不变'
        elif name == 'overlap':
            if result['ruledPixel']['accepted']:
                raise Unknown('已核实平行实线')
            recover(rows, bounds, result, detail)
            reason = '交叠墨块、原轴和合并格归属一致'
        elif name == 'centered':
            recenter(rows, bounds, evidence[source], detail)
            reason = '断线原图复核仅改变单一外边半像素'
        else:
            if not result['overlapPixel']['accepted']:
                raise Unknown('没有新恢复的投影网格')
            refine(rows, evidence[source], detail)
            reason = '新网格重估降低双向留样误差'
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
    step(pixels, rect, result, 'bundle', 'ruled')
    step(pixels, rect, result, 'ruled', 'overlap')
    step(pixels, rect, result, 'overlap', 'centered')
    step(pixels, rect, result, 'centered', 'refined')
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
