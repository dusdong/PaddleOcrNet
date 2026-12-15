"""仅重核已有交付范围内的外边和竞争短迹。"""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from recheck import run as prior
from geometry import Unknown
from outline import verify
from competition import insert
from plots import chart

old = prior.old


def filter_image(pixels, view):
    result = prior.filter_image(pixels, view)
    result['chart'] = chart(pixels, result['gate'], result['filter'])
    result['stressChart'] = chart(pixels, result['stress'], result['stressFilter'])
    return result


def step(rows, bounds, result, kind, source, name):
    before = result[source]
    evidence = result['evidence']
    if name == 'E':
        if kind != 'region' or before['adopted'] or result['vPixel']['reason'] != '外轴超出可用表区':
            kind = 'none'
    elif not before['adopted']:
        kind = 'none'
    decision = result[name.lower()+'Pixel'] = dict(kind=kind, attempted=kind != 'none',
                                                accepted=False, rect=None)
    detail = {}
    try:
        if kind == 'none':
            raise Unknown('不具备本步资格')
        if name == 'E':
            verify(rows, evidence[source]['review'], bounds, detail)
            reason = '唯一投影闭合，原图外边连续且四角相接'
        else:
            insert(rows, evidence[source], detail)
            reason = '竞争笔画孤立，唯一短界可逆插列'
        rect = prior.extent(rows, detail, bounds if name == 'T' else None)
    except Unknown as exc:
        decision['reason'] = str(exc)
        result[name] = before
        attempt = dict(adopted=False, reason=str(exc), review=detail)
        evidence[name] = prior.legacy.prior.inherited(evidence[source], attempt)
    else:
        decision.update(accepted=True, reason=reason, rect=rect)
        detail.update(adopted=True, reason=reason)
        evidence[name] = detail
        result[name] = old.export(dict(valid=True, cells=detail['cells']), detail, reason)


def predict(pixels, auto, extra):
    result = prior.predict(pixels, auto, extra)
    kind, bounds = prior.coverage(pixels, auto, extra, result)
    step(pixels, bounds, result, kind, 'V', 'E')
    step(pixels, bounds, result, kind, 'E', 'T')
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
