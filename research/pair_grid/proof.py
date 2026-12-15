"""只从本次原图复核双段短界和单列投影字迹。"""
from audit_grid import contacts, inspect
from contact_grid.contacts import corner
from geometry import Unknown
from ink_grid.run import inside
from merged_grid.ownership import joined, same_axes
from outline import verify
from periodic_grid.letters import trace
from periodic_grid.strips import blank, restore


def parallel_pair(rows, bounds, result, align, log):
    base = result['focused']
    if (not base['valid'] or base['adopted'] == align
            or result['hPixel']['reason'] != '没有唯一短轴候选'):
        raise Unknown('无待核实的多迹竞争')
    review = result['evidence']['H']['review']
    tracks = review.get('tracks', [])
    sparse = review.get('sparse', [])
    if len(tracks) < 2 or len(sparse) != int(align):
        raise Unknown('稀疏轴或竞争迹不符')
    # 独立复原整张实线表。已采纳时 restore 还会逐轴核对、消列并比较所有原格。
    restore(rows, bounds, result['evidence']['focused'], False, log)
    targets, index = log['targets'], log['index']
    x = log['vertical'][index][1]
    if len(targets) != 2 or list(map(tuple, review['baseHorizontal'])) != log['horizontal']:
        raise Unknown('不是原行上的双段短界')
    if align:
        initial, = sparse
        offset = initial['line'][1] - x
        if (initial['index'] != index or initial['rows'] != targets
                or initial['line'][0] or abs(offset) != .5):
            raise Unknown('稀疏轴不满足同序同行半像素差')
        log['offset'] = offset
        vs = list(log['vertical'])
        vs[index] = tuple(initial['line'])
        if sorted(vs + [(0., u) for u in log['excluded']]) != list(map(tuple, review['baseVertical'])):
            raise Unknown('其余初测轴不能逐条复原')
    winners = [t for t in tracks if t['x'] == x]
    if len(winners) != 1 or [b['row'] for b in winners[0]['bands']] != targets:
        raise Unknown('实线支撑与原双段候选不一致')
    others = log['competitors'] = []
    for track in tracks:
        u = track['x']
        if u == x:
            continue
        for band in track['bands']:
            r = band['row']
            if r not in targets:
                raise Unknown('另有异行候选')
            low, high = [int(y) for _, y in log['horizontal'][r:r+2]]
            n = blank(rows, int(u), low, high, log['radius'])
            if not n:
                raise Unknown('未复取到竞争笔画')
            others.append(dict(x=u, row=r, ink=n))
    if not others:
        raise Unknown('没有可解释的竞争笔画')


def single_mark(rows, original, mark):
    if mark.get('wide') or mark.get('single'):
        raise Unknown('不是普通单列字迹')
    marks = []
    clean = trace(rows, original, mark['index'], marks)
    if marks != [mark]:
        raise Unknown('重取原图墨迹不一致')
    return clean


def isolated(rows, bounds, result, log):
    if (result['projectedPixel']['reason'] != '不是单分支恢复'
            or result['sequencePixel']['reason'] != '没有独立的单列和双列连续字迹'
            or result['aligned']['cells'] != result['T']['cells']
            or result['aligned']['adopted'] != result['T']['adopted']):
        raise Unknown('无未决的单列投影字迹')
    ev = result['evidence']
    original = ev['V']['review']
    review = ev['projected']['review']
    if len(review['ink']) != 1:
        raise Unknown('未决字迹不唯一')
    mark, = review['ink']
    clean = single_mark(rows, original, mark)
    trial = log['trial'] = {}
    inspect(clean, bounds, 'V', result['T'], ev['T'], trial)
    same_axes(original, trial, ('vertical', 'horizontal'))
    if sorted(trial['cells']) != sorted(review['trial']['cells']):
        raise Unknown('重取后格位与原试算不同')
    inside([mark], trial['cells'])
    joined(mark, trial['cells'])
    contacts(rows, trial, mark['index'], trial['targets'])
    try:
        verify(rows, trial, bounds, trial)
    except Unknown as exc:
        if str(exc) != '横竖外边没有共用原图墨点':
            raise
        # 仅复核四边已连续、端截面为正交相邻黑点的情形。使用重验后的轴。
        corner(rows, bounds, {'evidence': {'V': {'review': trial}}}, trial)
    log['ink'] = [mark]
    log.update(log.pop('trial'))
