"""对候选边作原图复核，任何一步缺证均不替换上游结果。"""
from math import ceil, floor
from bands import signal, spaced, transpose
from recover_axis import projected_line, projected_mesh
from geometry import axes, Unknown, cross, evaluate
from mesh import check
from segments import proposals, parallel
from separation import isolate, bridge
from strokes.run import junction
from reversible import undo
from arms import separate


def contacts(rows, log, index, targets):
    """真实端点须在原图中接通。恢复副本和拟合交点本身都不能证明接触。"""
    line = log['vertical'][index]
    columns = transpose(rows)
    log['contacts'] = []
    for r in targets:
        for side, direction in ((r, 1), (r+1, -1)):
            x, y = cross(line, log['horizontal'][side])
            if not (12 <= x <= len(columns)-12 and 8 <= y <= len(rows)-8):
                raise Unknown('端点裁断')
            mark = junction(rows, columns, x, y, direction)
            log['contacts'].append(mark)
            start = ceil(y+4) if direction > 0 else floor(y-4)-1
            if not mark['contact'] or not all(signal(rows[i], evaluate(line, i+.5))
                                              for i in range(start, start+4*direction, direction)):
                raise Unknown('原图不支持短界端点接触')


def merged(marks, cells):
    for mark in marks:
        if not any(r <= mark['row'] < r+h and c < mark['axis'] < c+w for r, c, h, w in cells):
            raise Unknown('清除处仍有分隔')


def flat(rows, vs, hs, name, log):
    proposals(rows, vs, hs, log)
    if len(log['tracks']) != 1:
        raise Unknown('没有唯一短轴候选')
    track, = log['tracks']
    x = track['x']
    index = next(i for i, (_, b) in enumerate(vs) if b > x)
    targets = [b['row'] for b in track['bands']]
    added = vs[:index]+[(0., x)]+vs[index:]
    log.update(branches=[], gaps=[])
    clean = isolate(rows, added, hs, log['branches'])
    if name == 'H':
        log['arms'] = []
        clean = separate(clean, added, hs, log['arms'])
        if not any(a['row'] in targets and a['axis'] != index for a in log['arms']):
            raise Unknown('未发现同行异位孤立横臂')
        clean = bridge(rows, clean, vs, hs, x, targets, log['gaps'])
    check(clean, vs, hs, track, None, log)
    merged(log.get('arms', []), log['cells'])
    merged(log['branches'], log['cells'])
    return index, targets


def short_base(rows, vs, hs, log):
    """投影已检出一条短轴时，抽出后仍须由原图候选独立恢复。"""
    sparse = []
    for j, line in enumerate(vs[1:-1], 1):
        bands = []
        cuts = [cross(line, h)[1] for h in hs]
        for r, (a, b) in enumerate(zip(cuts, cuts[1:])):
            lo, hi = ceil(a+4), floor(b-4)
            if lo < 0 or hi > len(rows) or hi-lo < 10:
                raise Unknown('轴间窗裁断')
            hits = [signal(rows[i], evaluate(line, i+.5)) for i in range(lo, hi)]
            if sum(hits) >= .4*len(hits) and all(hits[:4]+hits[-4:]):
                bands.append(r)
        if 1 <= len(bands) <= 2:
            sparse.append(dict(index=j, line=line, rows=bands))
    log['sparse'] = sparse
    if len(sparse) > 1:
        raise Unknown('多个稀疏轴，无法唯一重核')
    if sparse:
        j = sparse[0]['index']
        return vs[:j]+vs[j+1:]
    return vs


def inspect(rows, bounds, name, before, evidence, log):
    fixed = before['adopted']
    if fixed:
        vs, hs = evidence['vertical'], evidence['horizontal']
    elif name == 'V':
        _, _, w, h = bounds
        vs, hs = axes(rows, h)[0], axes(transpose(rows), w)[0]
    else:
        vs, hs = parallel(rows)
    log.update(baseVertical=vs, baseHorizontal=hs)
    if not (spaced(vs, len(rows), 4) and spaced(hs, len(rows[0]), 4)):
        raise Unknown('基础轴不充分')
    if not fixed:
        vs = short_base(rows, vs, hs, log)
    if name == 'V':
        index, targets = projected(rows, vs, hs, log)
    else:
        index, targets = flat(rows, vs, hs, name, log)
    if log.get('sparse'):
        original, = log['sparse']
        if (original['index'] != index or targets != original['rows'] or
                any(abs(evaluate(original['line'], y)-evaluate(log['vertical'][index], y)) > 2
                    for y in (0, len(rows)))):
            raise Unknown('抽出短轴后未能复现其位置与支撑行')
    contacts(rows, log, index, targets)
    if fixed:
        undo(log['cells'], index, before['cells'], targets, log)


def projected(rows, vs, hs, log):
    """以两组长轴估计投影，只在原短线跨越相邻横轴时尝试闭合。"""
    line = projected_line(rows, vs, hs, log)
    index = next(i for i, (_, b) in enumerate(vs) if b > line[1])
    added = vs[:index]+[line]+vs[index:]
    marks = log['arms'] = []
    clean = separate(rows, added, hs, marks)
    walls = projected_mesh(clean, added, hs, log)
    merged(marks, log['cells'])
    targets = [i for i, wall in enumerate(walls[index]) if wall]
    log['targets'] = targets
    if not targets:
        raise Unknown('投影后短界无真实支撑')
    for r in targets:
        top, bottom = [cross(line, h)[1] for h in hs[r:r+2]]
        if not any(t['ends'][0][0] <= top+5 and t['ends'][1][0] >= bottom-5
                   for t in log['fragments']):
            raise Unknown('缺少跨行窗原图轨迹')
    return index, targets
