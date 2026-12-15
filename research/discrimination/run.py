"""过滤与固定结构回放分进程使用。"""
import sys
from pathlib import Path
from hashlib import sha256

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from independent.run import old, predict, stress
from content import retain
from gridcheck import rebuild, Unknown


def screen(pixels, auto):
    decision = old.gate(pixels, auto)
    full = stress(pixels)
    return dict(gate=decision, stress=full, filter=retain(pixels, decision),
                stressFilter=retain(pixels, full))


def compare(pixels, auto, extra):
    base = predict(pixels, auto, extra)
    raw = extra or auto
    j = base['J']
    original = base['evidence']['J']
    review = dict(adopted=False)
    evidence = dict(J=original, rect=raw.get('rect'))
    try:
        if raw['status'] != 'ok':
            raise Unknown('无结构回执')
        prior = original if j['adopted'] else base['evidence']['R']
        grid = rebuild(pixels, raw, prior, j['adopted'], review)
    except Unknown as exc:
        reason = str(exc)+'，沿用 J'
        k = dict(j, reason=reason)
        evidence['K'] = dict(original, review=review, reason=reason)
    else:
        k = old.export(grid, review, '内部漏列重建' if j['adopted'] else '跨交点笔画重审')
        evidence['K'] = review
    return dict(gate=base['gate'], J=j, K=k, evidence=evidence)


if __name__ == '__main__':
    mode, png, path, *args = sys.argv[1:]
    auto = old.read(Path(path))
    data = Path(png).read_bytes()
    old.require(auto['arm'] == 'A' and sha256(data).hexdigest() == auto['sha256'], '输入不符')
    pixels = old.image(data)
    old.require((auto['width'], auto['height']) == (len(pixels[0]), len(pixels))
                and auto['rgb'] == old.rgb(pixels), '原图不符')
    if mode == 'filter':
        dest, = args
        result = screen(pixels, auto)
    elif mode == 'predict':
        c, dest = args
        result = compare(pixels, auto, None if c == '-' else old.read(Path(c)))
    else:
        raise ValueError('仅支持 filter 与 predict')
    old.save(Path(dest), result)
