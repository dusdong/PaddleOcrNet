"""按实线、周期断线、单分支投影及线心顺序逐步复核。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from merged_grid import run as prior
from geometry import Unknown
from grid_evidence.run import inherited
from recheck.run import coverage, extent
from contact_grid.measure import locate
from periodic_grid.letters import project
from periodic_grid.strips import restore

old = prior.old
filter_image = prior.filter_image


def step(rows, bounds, result, source, name, kind):
    evidence = result['evidence']
    before = result[source]
    decision = result[name+'Pixel'] = dict(kind=kind, attempted=kind != 'none',
                                            accepted=False, rect=None)
    detail = {}
    try:
        if kind == 'none':
            raise Unknown('没有本步可用区域')
        if name == 'fitted':
            if not result['projectedPixel']['accepted']:
                raise Unknown('无新恢复的投影格')
            locate(rows, evidence[source], detail)
            reason = '恢复格线心通过留样'
        elif name == 'projected':
            if result['solidPixel']['accepted'] or result['dashedPixel']['accepted']:
                raise Unknown('平面网格已闭合')
            project(rows, bounds, result, detail)
            reason = '单分支有内笔和双侧邻笔，跨行跨列闭合'
        else:
            if name == 'dashed' and result['solidPixel']['accepted']:
                raise Unknown('实线网格已闭合')
            if name == 'solid' and result['lPixel']['reason'] not in (
                    '未发现同行异位孤立横臂', '端点相连或墨迹范围过大'):
                raise Unknown('无消歧后未决实线')
            restore(rows, bounds, evidence[source], name == 'dashed', detail)
            reason = '等宽原线逐边闭合' if name == 'solid' else '双向共断与原线逐边一致'
        rect = extent(rows, detail, None)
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
    region = 'region' if kind == 'region' else 'none'
    missing = (auto['status'] == 'no-table' and not result['gate']['accepted']
               and not any(r['type'] == 5 for r in auto['layout']['regions'])
               and not any(result[k]['accepted'] for k in ('pixel', 'xPixel', 'yPixel')))
    step(pixels, bounds, result, 'I', 'solid', region)
    step(pixels, bounds, result, 'solid', 'dashed', 'absent' if missing else region)
    step(pixels, bounds, result, 'dashed', 'projected', region)
    step(pixels, bounds, result, 'projected', 'fitted', region)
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
