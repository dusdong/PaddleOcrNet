"""固定 R 的单页离线对照。仅使用公开原图和结构回执。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from recovery import run as old
from geometry import Unknown
from closure import verify
from estimate import perspective


def stress(pixels):
    bounds = dict(minX=0, minY=0, maxX=len(pixels[0]), maxY=len(pixels))
    image = dict(type=7, rawLabel='image', bounds=bounds)
    return old.gate(pixels, dict(status='no-table', layout=dict(regions=[image])))


def predict(pixels, auto, extra):
    base = old.predict(pixels, auto, extra)
    geo = base.get('evidence', {}).get('R', dict(adopted=False))
    evidence = dict(R=geo)
    result = dict(gate=base['gate'], stress=stress(pixels), R=base['R'], evidence=evidence)
    raw = extra or auto
    evidence['rect'] = raw.get('rect')
    for arm, previous in [('H', 'R'), ('J', 'H')]:
        if result[previous]['adopted'] or raw['status'] != 'ok':
            result[arm], evidence[arm] = result[previous], evidence[previous]
            continue
        trial = evidence[arm] = dict(adopted=False)
        try:
            verify(pixels, raw, geo, arm == 'J', trial)
        except Unknown as exc:
            trial['reason'] = str(exc)
            result[arm] = dict(result[previous], reason=f'{exc}，沿用 {previous}')
        else:
            why = '稀疏落点与独立闭合' if arm == 'H' else '跨轴笔画与独立闭合'
            result[arm] = old.export(dict(valid=True, cells=trial['cells']), trial, why)
    if result['J']['adopted']:
        for arm, method in [('S', old.subpixel), ('T', perspective)]:
            adjusted, why = method(pixels, evidence['J'])
            evidence[arm] = adjusted
            result[arm] = old.export(result['J'], adjusted, why.replace('沿用 R', '沿用 J'))
    else:
        for arm in 'ST':
            result[arm] = dict(result['J'], reason='无已采纳网格，沿用 J')
    return result


if __name__ == '__main__':
    mode, png, path, c, dest = sys.argv[1:]
    data = Path(png).read_bytes()
    auto = old.read(Path(path))
    old.require(mode == 'predict' and auto['arm'] == 'A' and sha256(data).hexdigest() == auto['sha256'],
                '模式或输入不符')
    pixels = old.image(data)
    old.require((auto['width'], auto['height']) == (len(pixels[0]), len(pixels))
                and auto['rgb'] == old.rgb(pixels), '原图不符')
    old.save(Path(dest), predict(pixels, auto, None if c == '-' else old.read(Path(c))))
