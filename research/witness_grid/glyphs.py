"""在原投影短轴旁复取正交分支、内笔和连续的近端字形。"""
from math import ceil, floor
from audit_grid import contacts, inspect
from geometry import Unknown, cross, evaluate
from ink import erase, island
from ink_grid.run import inside
from margin_grid.marks import near
from merged_grid.ownership import joined, same_axes
from outline import verify
from periodic_grid.letters import contains, parts, trace


def branches(area):
    """同一行中夹有背景的多个墨段，补充逐列的分支度量。"""
    return sum((x-1, y) not in area for x, y in area)-len({y for _, y in area})


def enclosed(rows, axis, mark):
    areas, points = parts(rows, axis, mark)
    if len(areas) != 2 or mark.get('wide'):
        raise Unknown('未得到一对单列墨块')
    (outer, arc), (inner, fill) = sorted(zip(mark['parts'], areas), key=lambda q: q[0]['box'][0])
    if not contains(outer['box'], inner['box']):
        raise Unknown('外笔未包围内笔')
    l, t, r, b = outer['box']
    x, y, u, v = inner['box']
    offsets = [j+.5-evaluate(axis, i+.5) for i, j in arc]
    count = branches(arc)
    if (min(-min(offsets), max(offsets)) < 4 or count < 3 or outer['forks'] > 1
            or not 10 <= min(r-l, b-t) <= max(r-l, b-t) < 32):
        raise Unknown('缺少跨轴的正交分支')
    if (inner['forks'] < 1 or u-x < 5 or v-y < 2 or len(fill)*2 < (u-x+1)*(v-y+1)
            or not any(sum(rows[j][i] <= 231 for i in range(x, u+1))*4 >= 3*(u-x+1)
                       for j in range(max(t, y-6), y))
            or not any(sum(rows[j][i] <= 231 for i in range(x, u+1))*4 >= 3*(u-x+1)
                       for j in range(v+1, min(b+1, v+7)))):
        raise Unknown('内笔缺少自身分支、墨量或邻笔')
    mark.update(enclosed=inner['box'], across=count, removed=len(points))
    return erase(rows, points)


def adjacent(rows, trial, mark):
    """原扩窗已确认多列主笔。只重核其中未能配对的单个侧笔。"""
    i, j, k = mark['index'], mark['axis'], mark['interval']
    vs, axis = trial['vertical'], trial['horizontal'][j]
    lo = ceil(cross(axis, vs[k])[1]+4)
    hi = floor(cross(axis, vs[k+1])[1]-4)
    if mark['near'] != [x for x in mark['hits'] if lo <= x < hi]:
        raise Unknown('扩窗改变原横迹')
    areas, points = parts(rows, axis, mark)
    loose = [(p, a) for p, a in zip(mark['parts'], areas)
             if not p['main'] and not p.get('neighbors')]
    main = [p['box'] for p in mark['parts'] if p['main']]
    if len(loose) != 1 or len(main) < 2 or not any(p.get('neighbors') for p in mark['parts']):
        raise Unknown('主笔、邻笔或侧笔不完整')
    item, area = loose[0]
    l, t, r, b = item['box']
    offsets = [y+.5-evaluate(axis, x+.5) for x, y in area]
    if (min(-min(offsets), max(offsets)) < 2 or r-l < 4 or b-t < 8 or not branches(area)
            or not any(y < t and b < v and (l < x <= r-3 < r < u or x < l < l+3 <= u < r)
                       for x, y, u, v in main)):
        raise Unknown('正交侧笔没有与主笔交错')
    seeds = {(x, y) for x, y in points if abs(x+.5-evaluate(vs[i], y+.5)) <= 1}
    if not seeds:
        raise Unknown('缺少跨列分量')
    center = island(rows, min(seeds), (0, 0, len(rows[0]), len(rows)))
    if not seeds <= center <= points:
        raise Unknown('跨列分量不唯一')
    for vec in ([x+.5-evaluate(vs[i], y+.5) for x, y in center],
                [y+.5-evaluate(axis, x+.5) for x, y in center]):
        if min(-min(vec), max(vec)) < 3:
            raise Unknown('中心笔未穿过两轴')
    mark.update(sideBox=item['box'], across=branches(area), crossing=len(center), removed=len(points))
    return erase(rows, points)


def recover(rows, bounds, result, log):
    if (result['projectedPixel']['reason'] != '内笔缺少双侧邻笔'
            or result['refined']['cells'] != result['T']['cells']):
        raise Unknown('没有待核的内笔')
    ev = result['evidence']
    trial = original = ev['V']['review']
    index = ev['projected']['review']['ink'][0]['index']
    marks = log['ink'] = []
    clean = rows
    while True:
        if len(marks) >= 4:
            raise Unknown('超过横迹上限')
        try:
            clean = trace(clean, trial, index, marks)
        except Unknown as exc:
            mark = marks[-1]
            if str(exc) == '内笔缺少双侧邻笔':
                clean = enclosed(clean, trial['horizontal'][mark['axis']], mark)
            elif str(exc) == '横迹过长或靠近端点':
                try:
                    clean = near(clean, trial, mark)
                except Unknown as error:
                    if str(error) != '短笔无法与相邻主笔配对':
                        raise
                    clean = adjacent(clean, trial, mark)
            else:
                raise
        trial = log['trial'] = {}
        try:
            inspect(clean, bounds, 'V', result['T'], ev['T'], trial)
        except Unknown as exc:
            if str(exc) != '无法排除真实短线' or not trial.get('h', {}).get('glyphs'):
                raise
        else:
            break
    if not any(m.get('enclosed') for m in marks):
        raise Unknown('没有确认新的内笔')
    same_axes(original, trial, ('vertical', 'horizontal'))
    inside(marks, trial['cells'])
    for mark in marks:
        joined(mark, trial['cells'])
    contacts(rows, trial, index, trial['targets'])
    verify(rows, trial, bounds, trial)
    log.update(log.pop('trial'))
