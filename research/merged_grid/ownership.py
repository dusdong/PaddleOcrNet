"""消歧后单迹和投影合并格的原图归属检查。"""
from math import ceil, floor
from contact_grid.contacts import foot
from geometry import Unknown, evaluate
from ink import erase, horizontal, island
from ink_grid.run import inside, remove
from audit_grid import contacts, inspect
from outline import verify


def same_axes(a, b, keys):
    for key in keys:
        if list(map(tuple, a[key])) != list(map(tuple, b[key])):
            raise Unknown('重验改变候选轴')


def single(rows, result, log):
    """重新从原图提取已排除的底横分量，确认剩余短界确实来自原竞争。"""
    if result['zPixel']['reason'] != '没有局部多迹竞争':
        raise Unknown('无消歧后单迹')
    ev = result['evidence']
    z = ev['Z']['review']
    trial = z['trial']
    tracks = trial['tracks']
    if not z['feet'] or len(tracks) != 1:
        raise Unknown('剩余提议不唯一')
    track, = tracks
    x = track['x']
    targets = [b['row'] for b in track['bands']]
    if not 1 <= len(targets) <= 2:
        raise Unknown('剩余提议不是短界')
    original = ev['W']['review']
    same_axes(original, trial, ('baseVertical', 'baseHorizontal'))
    raw = {(t['x'], b['row']) for t in original['tracks'] for b in t['bands']}
    expected = {(x, r) for r in targets}
    vs, hs = original['baseVertical'], original['baseHorizontal']
    clean = rows
    for m in z['feet']:
        u, r = m['x'], m['row']
        left = max(b for _, b in vs if b < u)
        right = min(b for _, b in vs if b > u)
        area, proof = foot(rows, u, ceil(hs[r][1]+4), floor(hs[r+1][1]-4), left, right)
        if (m['bounds'] != proof['bounds'] or r not in targets
                or proof['bounds'][0]-3 <= x <= proof['bounds'][2]+3):
            raise Unknown('底横与剩余短界不能独立复核')
        expected.add((u, r))
        clean = erase(clean, area)
    if raw != expected:
        raise Unknown('原始竞争迹未全部解释')
    log.update(feet=z['feet'], survivor=x, targets=targets)
    return clean, trial


def across(rows, vs, hs, j, k, index, log):
    """宽窗只包住拟插轴两侧的两列。须有同一孤立分量跨过横纵两轴。"""
    if not 0 < index < len(vs)-1 or k not in (index-1, index):
        raise Unknown('触边位置不邻接短轴')
    area = horizontal(rows, hs[j], vs[index-1], vs[index+1], log)
    center = vs[index]
    seeds = {(x, y) for x, y in area if abs(x+.5-evaluate(center, y+.5)) <= 1}
    if not seeds:
        raise Unknown('没有跨轴墨块')
    crossing = island(rows, min(seeds), (0, 0, len(rows[0]), len(rows)))
    if not seeds <= crossing <= area:
        raise Unknown('无完整的跨轴分量')
    dx = [x+.5-evaluate(center, y+.5) for x, y in crossing]
    dy = [y+.5-evaluate(hs[j], x+.5) for x, y in crossing]
    if min(-min(dx), max(dx), -min(dy), max(dy)) < 3:
        raise Unknown('墨块未横跨内部两轴')
    log.update(axis=j, interval=k, index=index, crossing=len(crossing), removed=len(area))
    return erase(rows, area)


def wide(rows, result, log):
    ev = result['evidence']
    if (result['fPixel']['reason'] != '墨迹接触窗口边缘'
            or result['vPixel']['reason'] != '无法排除真实短线'):
        raise Unknown('无投影横迹触边')
    v = ev['V']['review']
    initial = v['h']['glyphs'][-1]['initial']
    j, k = initial['axis'], initial['interval']
    vs, hs = v['vertical'], v['horizontal']
    sparse = v.get('sparse')
    if sparse:
        index = sparse[0]['index']
    else:
        base = set(map(tuple, v['baseVertical']))
        indices = [i for i, line in enumerate(vs) if tuple(line) not in base]
        if len(indices) != 1:
            raise Unknown('待核短轴不唯一')
        index, = indices
    mark = log['wide'] = {}
    return across(rows, vs, hs, j, k, index, mark), v


def joined(mark, cells):
    j, i = mark['axis'], mark['index']
    if not any(r < j < r+h and c < i < c+w for r, c, h, w in cells):
        raise Unknown('墨迹未落在同一跨行跨列格内')


def resolve(rows, bounds, result, name, log):
    """在清理副本上闭合，只用原图证明短界接触与外框。"""
    base = result['evidence']['T']
    if result['T'] != result['B']:
        raise Unknown('前步已恢复或替换网格')
    if name == 'L':
        clean, original = single(rows, result, log)
        path = 'H'
    else:
        if result['lPixel']['accepted']:
            raise Unknown('单迹复核已闭合')
        clean, original = wide(rows, result, log)
        path = 'V'
    marks = log['ink'] = []
    while True:
        detail = log['trial'] = {}
        try:
            inspect(clean, bounds, path, result['T'], base, detail)
        except Unknown as exc:
            if str(exc) != '无法排除真实短线':
                raise
            clean = remove(clean, detail, marks)
        else:
            break
    inside(marks, detail['cells'])
    if name == 'L':
        same_axes(original, detail, ('baseVertical', 'baseHorizontal'))
        index = detail['index']
        targets = [s['row'] for s in detail['segments']]
        if (detail['x'] != log['survivor'] or log['targets'] != targets or detail['gaps']
                or any(s['gaps'] for s in detail['segments'])):
            raise Unknown('剩余短界变更或有独立断口')
    else:
        same_axes(original, detail, ('vertical', 'horizontal'))
        joined(log['wide'], detail['cells'])
        index, targets = log['wide']['index'], detail['targets']
    contacts(rows, detail, index, targets)
    # inspect 对已采纳的网格做消列复原。对新建或投影网格另核四条原图外边。
    if not base['adopted'] or name == 'M':
        verify(rows, dict(detail, projection=detail.get('projection'),
                          maxError=detail.get('maxError')), bounds, detail)
    log.update(log.pop('trial'))
