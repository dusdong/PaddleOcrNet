"""只复核已交付区域的横向多笔字形与平面竞争竖迹。"""
from hashlib import sha256
from math import ceil, floor
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from borders import run as prior
from arms import shape, separate
from audit_grid import contacts, inspect, merged, short_base
from bands import spaced, transpose
from geometry import Unknown
from mesh import check
from reversible import undo
from segments import parallel, proposals
from separation import isolate
from strokes.run import junction
from ink import capped, erase, horizontal

old = prior.old
filter_image = prior.filter_image


def remove(rows, trial, marks):
    h = trial.get('h', {}).get('glyphs')
    if not h:
        raise Unknown('无横迹待复核')
    last = h[-1]['initial']
    j, k = last['axis'], last['interval']
    vs, hs = trial['vertical'], trial['horizontal']
    if len(marks) >= 4 or any(m['axis'] == j and m['interval'] == k for m in marks):
        raise Unknown('横迹复核不能唯一收敛')
    mark = dict(axis=j, interval=k)
    marks.append(mark)
    area = horizontal(rows, hs[j], vs[k], vs[k+1], mark)
    if mark['hits'] != h[-1]['hits']:
        raise Unknown('原图和试算命中不一致')
    return erase(rows, area)


def inside(marks, cells):
    for mark in marks:
        j, k = mark['axis'], mark['interval']
        if not any(r < j < r+h and c <= k < c+w and w > 1 for r, c, h, w in cells):
            raise Unknown('横迹未落在跨行跨列合并内部')


def retry(rows, bounds, result, log):
    """从旧步骤实际拒绝的位置重验，不能跨过已经成功的闭合。"""
    before = result['T']
    base = result['evidence']['T']
    for path in ('T', 'V', 'H', 'J'):
        if result[path.lower()+'Pixel']['accepted']:
            raise Unknown('前步已闭合')
        trial = result['evidence'][path].get('review', {})
        if (result[path.lower()+'Pixel']['reason'] == '无法排除真实短线'
                and trial.get('h', {}).get('glyphs')):
            break
    else:
        raise Unknown('没有横向短线回退')
    original = trial
    marks = log['ink'] = []
    clean = rows
    while True:
        clean = remove(clean, trial, marks)
        detail = log['trial'] = {}
        log['path'] = path
        try:
            if path == 'T':
                prior.insert(clean, base, detail)
            else:
                inspect(clean, bounds, path, before, base, detail)
        except Unknown as exc:
            if str(exc) != '无法排除真实短线' or not detail.get('h', {}).get('glyphs'):
                raise
            trial = detail
            continue
        break
    for key in ('horizontal', 'vertical'):
        if list(map(tuple, detail[key])) != list(map(tuple, original[key])):
            raise Unknown('重验改变原候选轴')
    inside(marks, detail['cells'])
    # 只从原图取得接触，不允许用擦除后的副本补证。
    index = detail.get('index')
    if index is None:
        # 投影路径可能先抽出一条稀疏轴。按复核前后的原轴序列确定插入点。
        sparse = detail.get('sparse')
        if sparse:
            index = sparse[0]['index']
        else:
            initial = set(map(tuple, detail['baseVertical']))
            indices = [j for j, v in enumerate(detail['vertical']) if tuple(v) not in initial]
            if len(indices) != 1:
                raise Unknown('没有唯一新增投影轴')
            index, = indices
    targets = detail.get('targets') or [s['row'] for s in detail['segments']]
    contacts(rows, detail, index, targets)
    del log['trial']
    log.update(detail)


def select(rows, vs, hs, log):
    """一至两段真实短界均须实接，所有竞争竖迹必须逐条解释。"""
    proposals(rows, vs, hs, log)
    tracks = log['tracks']
    if not 2 <= len(tracks) <= 6:
        raise Unknown('没有局部多迹竞争')
    columns = transpose(rows)
    winners = []
    for track in tracks:
        x = track['x']
        j = next(i for i, v in enumerate(vs) if v[1] > x)
        for band in track['bands']:
            r = band['row']
            ends = band['contacts'] = []
            for side, d in ((r, 1), (r+1, -1)):
                y = hs[side][1]
                if not 12 <= x <= len(columns)-12 or not 8 <= y <= len(rows)-8:
                    raise Unknown('端点截断')
                ends.append(junction(rows, columns, x, y, d)['contact'])
            if all(ends):
                continue
            if any(ends):
                raise Unknown('单端相接不能排除')
            lo, hi = ceil(hs[r][1]+4), floor(hs[r+1][1]-4)
            found = shape(rows, (0., x), lo, hi, vs[j-1], vs[j])
            if found:
                band['arms'] = found[1]
            else:
                band['cap'] = capped(rows, x, lo, hi, vs[j-1][1], vs[j][1])
        if any(all(b['contacts']) for b in track['bands']):
            if len(track['bands']) > 2 or not all(all(b['contacts']) for b in track['bands']):
                raise Unknown('短界与孤立墨迹同轴或支撑过多')
            winners.append((track, j))
    if len(winners) != 1:
        raise Unknown('缺少唯一双端实接短界')
    track, index = winners[0]
    targets = [b['row'] for b in track['bands']]
    if any(b['row'] not in targets for t in tracks for b in t['bands']):
        raise Unknown('竞争轨迹不同行')
    return track, index, targets


def compete(rows, base, log):
    fixed = base['adopted']
    vs, hs = (base['vertical'], base['horizontal']) if fixed else parallel(rows)
    log.update(baseVertical=vs, baseHorizontal=hs)
    if not (spaced(vs, len(rows), 4) and spaced(hs, len(rows[0]), 4)):
        raise Unknown('平面轴不足')
    if not fixed:
        vs = short_base(rows, vs, hs, log)
    track, j, targets = select(rows, vs, hs, log)
    if log.get('sparse'):
        original, = log['sparse']
        if (original['index'], original['line'][1], original['rows']) != (j, track['x'], targets):
            raise Unknown('不能复得已见的稀疏轴')
    axes = vs[:j]+[(0., track['x'])]+vs[j:]
    log.update(branches=[], arms=[], ink=[], targets=targets)
    clean = isolate(rows, axes, hs, log['branches'])
    clean = separate(clean, axes, hs, log['arms'])
    while True:
        try:
            check(clean, vs, hs, track, None, log)
        except Unknown as exc:
            if str(exc) != '无法排除真实短线' or not log.get('h', {}).get('glyphs'):
                raise
            clean = remove(clean, log, log['ink'])
        else:
            break
    inside(log['ink'], log['cells'])
    merged(log['branches']+log['arms'], log['cells'])
    contacts(rows, log, j, targets)
    if fixed:
        undo(log['cells'], j, base['cells'], targets, log)


def step(rows, bounds, result, source, name):
    before, evidence = result[source], result['evidence']
    decision = result[name.lower()+'Pixel'] = dict(kind='region' if bounds else 'none',
                                                  attempted=bool(bounds), accepted=False, rect=None)
    detail = {}
    try:
        if not bounds:
            raise Unknown('没有可复核区域')
        if name == 'F':
            retry(rows, bounds, result, detail)
            reason = '多笔横迹落在跨行跨列合并格内部'
        else:
            if result['fPixel']['accepted']:
                raise Unknown('横迹复核已恢复网格')
            compete(rows, evidence[source], detail)
            reason = '同行孤立竖笔与唯一双端短界分离'
        if not before['adopted'] or 'projection' in detail:
            trial = dict(detail, projection=detail.get('projection'), maxError=detail.get('maxError'))
            prior.verify(rows, trial, bounds, detail)
        rect = prior.prior.extent(rows, detail, bounds if before['adopted'] else None)
    except Unknown as exc:
        decision['reason'] = str(exc)
        result[name] = before
        attempt = dict(adopted=False, reason=str(exc), review=detail)
        evidence[name] = prior.prior.legacy.prior.inherited(evidence[source], attempt)
    else:
        decision.update(accepted=True, reason=reason, rect=rect)
        detail.update(adopted=True, reason=reason)
        evidence[name] = detail
        result[name] = old.export(dict(valid=True, cells=detail['cells']), detail, reason)


def extend(pixels, auto, extra, result):
    kind, bounds = prior.prior.coverage(pixels, auto, extra, result)
    for source, name in ('TF', 'FW'):
        step(pixels, bounds if kind == 'region' else None, result, source, name)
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
