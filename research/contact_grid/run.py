"""独立筛查自动区，逐项重验底横、投影角、断线与原图坐标。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from ink_grid import run as prior
from geometry import Unknown
from grid_evidence.run import inherited
from recheck.run import coverage, extent
from contact_grid.contacts import CAP_FAILURES, bottom, corner, dashed
from contact_grid.measure import pane, locate

old = prior.old


def filter_image(pixels, view):
    result = prior.filter_image(pixels, view)
    result['pane'] = pane(pixels, result['symbol'])
    return result


def step(rows, bounds, result, source, name, supplement):
    before, evidence = result[source], result['evidence']
    decision = result[name.lower()+'Pixel'] = dict(kind='region' if bounds else 'none',
                                                  attempted=bool(bounds), accepted=False, rect=None)
    detail = {}
    try:
        if not bounds:
            raise Unknown('没有可复核区域')
        if name == 'Z':
            if result['wPixel']['reason'] not in CAP_FAILURES:
                raise Unknown('无待复核的孤立竖迹')
            bottom(rows, bounds, result, detail)
            reason = '底横和侧笔与唯一双端短界分离'
        elif name == 'N':
            if before['adopted'] or result['ePixel']['reason'] != '横竖外边没有共用原图墨点':
                raise Unknown('无待复核的外角')
            corner(rows, bounds, result, detail)
            reason = '四边连续且角端有实墨共点或正交邻接'
        elif name == 'B':
            if before['adopted'] or not supplement:
                raise Unknown('无待复核的补检')
            dashed(rows, result, detail)
            reason = '唯一闭合且原图短界与横轴均符合共断周期'
        else:
            locate(rows, evidence[source], detail)
            reason = '投影轴按留样线心重估'
        limited = name == 'B' or name == 'Z' and before['adopted']
        rect = extent(rows, detail, bounds if limited else None)
    except Unknown as exc:
        decision['reason'] = str(exc)
        result[name] = before
        attempt = dict(adopted=False, reason=str(exc), review=detail)
        evidence[name] = inherited(evidence[source], attempt)
    else:
        decision.update(accepted=True, reason=reason, rect=rect)
        detail.update(adopted=True, reason=reason)
        evidence[name] = detail
        result[name] = old.export(dict(valid=True, cells=detail['cells']), detail, reason)


def extend(pixels, auto, extra, result):
    kind, bounds = coverage(pixels, auto, extra, result)
    for source, name in ('WZ', 'ZN', 'NB', 'BQ'):
        step(pixels, bounds if kind == 'region' else None, result, source, name, extra is not None)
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
