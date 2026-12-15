"""在旧像素路径未采纳时，逐段检验分支与共同缺口。"""
from hashlib import sha256
from math import ceil, floor
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from grid_evidence import run as prior
from bands import signal, spaced, transpose
from mesh import Unknown, check, segment
from segments import parallel, proposals
from separation import isolate, bridge

old = prior.old
filter_image = prior.filter_image


def junction(rows, columns, x, y, direction):
    """原图短界内端与同一横带须有连续的直角墨路，记录交点及两端。"""
    start = ceil(y+4) if direction > 0 else floor(y-4)-1
    sides = [range(floor(x)-5, floor(x)-13, -1), range(ceil(x)+4, ceil(x)+12)]
    votes = [[i for i in side if signal(columns[i], y)] for side in sides]
    proof = dict(center=[x, y], horizontal=list(map(len, votes)), contact=None)
    for a in range(floor(x)-2, floor(x)+2):
        for b in range(floor(y)-2, floor(y)+2):
            if any(rows[j][a] > 231 for j in range(b, start+4*direction, direction)):
                continue
            for hits in votes:
                if len(hits) < 4:
                    continue
                # 至少一侧接到第四个实测支持点，保留只有单侧横臂的交点。
                end = hits[3]
                if max(rows[b][min(a, end):max(a, end)+1]) <= 231:
                    proof['contact'] = [[a, start+3*direction], [a, b], [end, b]]
                    return proof
    return proof


def refine(rows, vs, hs, log, repair, original=None):
    """先从长线和短轨迹提议，再逐个核对原图。保留同证竞争者。"""
    log.update(baseVertical=vs, baseHorizontal=hs, trials=[])
    proposals(rows, vs, hs, log)
    tracks = log['tracks']
    if not tracks and original is None:
        # 双段列界也可能进入长线投影。只枚举内部轴，仍须通过同一套短轨迹检查。
        for j, (_, x) in enumerate(vs[1:-1], 1):
            if sum(sum(signal(row, x) for row in rows[ceil(a+4):floor(b-4)])
                   >= .4*(floor(b-4)-ceil(a+4)) for (_, a), (_, b) in zip(hs, hs[1:])) <= 2:
                rest = vs[:j]+vs[j+1:]
                if len(rest) < 4:
                    continue
                detail = {}
                proposals(rows, rest, hs, detail)
                tracks.extend(dict(t, projected=j) for t in detail['tracks'] if t['x'] == x)
    if not 1 <= len(tracks) <= 6:
        raise Unknown('没有局部轨迹或候选过多')
    accepted = []
    columns = transpose(rows)
    for track in tracks:
        j = track.get('projected')
        axes = vs if j is None else vs[:j]+vs[j+1:]
        x = track['x']
        trial = dict(x=x, branches=[], gaps=[], supported=False)
        log['trials'].append(trial)
        targets = [b['row'] for b in track['bands']]
        trial['raw'] = [segment(rows, axes, hs, x, r) for r in targets]
        try:
            clean = isolate(rows, sorted(axes+[(0., x)]), hs, trial['branches'])
            if repair:
                clean = bridge(rows, clean, axes, hs, x, targets, trial['gaps'])
            check(clean, axes, hs, track, original, trial)
            # 新轴必须在原图两端可见，且每个清除点都落在实际合并区内。
            trial['junctions'] = []
            for r in targets:
                for (_, y), direction in zip(hs[r:r+2], (1, -1)):
                    proof = junction(rows, columns, x, y, direction)
                    trial['junctions'].append(proof)
                    if not proof['contact']:
                        raise Unknown('原图短界与横轴没有连续墨路')
                low, high = ceil(hs[r][1]+4), floor(hs[r+1][1]-4)
                if not all(signal(rows[i], x) for i in (*range(low, low+4), *range(high-4, high))):
                    raise Unknown('短界端部缺少连续支持')
            for mark in trial['branches']:
                if not any(r <= mark['row'] < r+h and c < mark['axis'] < c+w
                           for r, c, h, w in trial['cells']):
                    raise Unknown('分支位置与闭合结果冲突')
        except Unknown as exc:
            trial['reason'] = str(exc)
        else:
            trial.update(supported=True, reason='短界两端和闭合一致')
            accepted.append(trial)
    if len(accepted) != 1:
        raise Unknown('没有唯一闭合解')
    winner, = accepted
    if not winner['gaps' if repair else 'branches']:
        raise Unknown('无对应的局部改判依据')
    log.update(selected=log['trials'].index(winner), adopted=True)
    for key in ('vertical', 'horizontal', 'cells', 'branches', 'gaps', 'v', 'h', 'joints'):
        log[key] = winner.pop(key)


def restore(rows, trial, bounds, repair):
    vs, hs = parallel(rows)
    if not (spaced(vs, len(rows), 4) and spaced(hs, len(rows[0]), 4)):
        raise Unknown('双向轴不足')
    x, y = floor(vs[0][1]), floor(hs[0][1])
    right, bottom = ceil(vs[-1][1]), ceil(hs[-1][1])
    if bounds:
        a, b, w, h = bounds
        if x < a or y < b or right > a+w or bottom > b+h:
            trial.update(bounds=bounds, extent=[x, y, right, bottom])
            raise Unknown('网格超出表区')
    refine(rows, vs, hs, trial, repair)
    return [x, y, right-x, bottom-y]


def predict(pixels, auto, extra):
    result = prior.predict(pixels, auto, extra)
    gate, evidence = result['gate'], result['evidence']
    kept = extra is not None and prior.retain(pixels, gate)['accepted']
    for source, name in [('G', 'X'), ('X', 'Y')]:
        kind = prior.opportunity(auto, gate, kept, result[source]['adopted'])
        pixel = dict(kind=kind, attempted=kind != 'none', accepted=False, rect=None)
        result[name.lower()+'Pixel'] = pixel
        trial = dict(adopted=False)
        try:
            if kind == 'none':
                raise Unknown('已有轴或无恢复资格')
            bounds = (extra or auto)['rect'] if kind == 'region' else None
            rect = restore(pixels, trial, bounds, name == 'Y')
        except Unknown as exc:
            pixel['reason'] = trial['reason'] = str(exc)
            result[name] = result[source]
            evidence[name] = prior.inherited(evidence[source], trial)
        else:
            reason = '分支孤立且短界闭合' if name == 'X' else '相邻共同断口且短界闭合'
            pixel.update(accepted=True, rect=rect, reason=reason)
            evidence[name] = trial
            result[name] = old.export(dict(valid=True, cells=trial['cells']), trial, reason)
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
