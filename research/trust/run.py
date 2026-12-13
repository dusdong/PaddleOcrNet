"""仅在不同进程中执行版面筛查与结构研究。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from discrimination.run import old, screen, compare
from screening import automatic
from segments import recover, abstain, Unknown


def filter_image(pixels, view):
    old.require(set(view) == {'width', 'height', 'layout', 'status'}
                and set(view['layout']) == {'regions'}, '只能传入版面视图')
    for r in view['layout']['regions']:
        old.require(set(r) == {'type', 'rawLabel', 'bounds'}
                    and set(r['bounds']) == {'minX', 'minY', 'maxX', 'maxY'}, '多余的版面字段')
    return dict(screen(pixels, view), auto=automatic(pixels, view))


def predict(pixels, auto, extra):
    base = compare(pixels, auto, extra)
    raw = extra or auto
    k, geo = base['K'], base['evidence']['K']
    trial = dict(adopted=False, rect=raw.get('rect'))
    try:
        if raw['status'] != 'ok':
            raise Unknown('无可用结构')
        grid = recover(pixels, raw, k, geo, trial)
    except Unknown as exc:
        reason = f'{exc}，沿用 K'
        r = dict(k, reason=reason)
        trial = dict(geo, investigation=trial, reason=reason)
    else:
        r = old.export(grid, trial, '短列界与完整网格复核')
    return dict(gate=base['gate'], K=k, R=r, evidence=dict(K=geo, R=trial, rect=raw.get('rect')),
                abstain=abstain(pixels, r))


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
