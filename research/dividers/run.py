"""先在单独进程筛查，再由调用方封存筛查并独立预测。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from trust import run as legacy
from recover_axis import verify, Unknown
from organization import organized

old = legacy.old


def filter_image(pixels, view):
    result = legacy.filter_image(pixels, view)
    result['screen'] = organized(pixels, view)
    return result


def predict(pixels, auto, extra):
    result = legacy.predict(pixels, auto, extra)
    evidence = result['evidence']
    for arm, parent in [('S', 'R'), ('P', 'S')]:
        prior, geo = result[parent], evidence[parent]
        trial = dict(adopted=False)
        try:
            grid = verify(pixels, extra or auto, prior, geo, arm == 'P', trial)
        except Unknown as exc:
            why = f'{exc}，沿用 {parent}'
            result[arm] = dict(prior, reason=why)
            evidence[arm] = dict(adopted=prior['adopted'], reason=why, review=trial)
            if prior['adopted']:
                evidence[arm].update(vertical=geo['vertical'], horizontal=geo['horizontal'],
                                     cells=prior['cells'])
        else:
            why = '透视回投与闭合确认' if arm == 'P' else '单段延续与闭合确认'
            result[arm] = old.export(grid, trial, why)
            evidence[arm] = trial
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
