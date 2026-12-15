"""从封存 J 或同入口复算的 J 继续，预测只接收原图、表区和结构观察。"""
from math import ceil, floor
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pair_grid.run import old, coverage, extent
from periodic_grid.strips import blank, restore
from geometry import Unknown, evaluate, cross
from ink import capped, erase
from audit_grid import contacts, inspect
from contact_grid.contacts import corner
from margin_grid.marks import near
from merged_grid.ownership import same_axes
from periodic_grid.letters import parts, trace
from outline import verify


def digits(rows, trial):
    """只允许与同格邻字对齐的偏心短帽，重新检查被排除轴上所有非交点墨迹。"""
    vs, hs = trial['vertical'], trial['horizontal']
    radius = trial['radius']
    trial['digits'] = []
    for x in trial['excluded']:
        left = max(v for _, v in vs if v < x)
        right = min(v for _, v in vs if v > x)
        marks = []
        for r, ((_, a), (_, b)) in enumerate(zip(hs, hs[1:])):
            low, high = int(a), int(b)
            if blank(rows, int(x), low, high, radius):
                proof = capped(rows, x, low+4, high-4, left, right)
                marks.append(dict(row=r, **proof))
        if not marks:
            raise Unknown('额外竖轴上没有可核验的字迹')
        trial['digits'].append(dict(x=x, marks=marks))


def flat(rows, bounds, result, pair, trial):
    before = result['adjusted']
    if (before['valid'] == pair or before['adopted']
            or result['hPixel']['reason'] != '没有唯一短轴候选'):
        raise Unknown('不是待核实的平行竞争迹')
    review = result['evidence']['H']['review']
    tracks, sparse = review['tracks'], review['sparse']
    if len(tracks) < 2 or len(sparse) != int(pair):
        raise Unknown('竞争迹或原稀疏轴不符')
    # 不从旧格推断新格，独立提取两个方向的实边，闭合后才比较原观察。
    restore(rows, bounds, before, False, trial)
    vs, hs = list(trial['vertical']), trial['horizontal']
    index, targets = trial['index'], trial['targets']
    x = vs[index][1]
    if (len(targets) != 1+int(pair) or hs != list(map(tuple, review['baseHorizontal']))
            or len(trial['contacts']) != 2*len(targets)):
        raise Unknown('原行或实接端点不符')
    if pair:
        initial, = sparse
        if (initial['index'] != index or initial['rows'] != targets or initial['line'][0]
                or abs(initial['line'][1]-x) > .5 or targets[1]-targets[0] <= 1):
            raise Unknown('不能核实独立双段')
        vs[index] = tuple(initial['line'])
    else:
        if result['zPixel']['reason'] != '没有局部多迹竞争':
            raise Unknown('不是消歧后的单段')
        last = result['evidence']['Z']['review']['trial']['tracks']
        if (len(last) != 1 or last[0]['x'] != x
                or [b['row'] for b in last[0]['bands']] != targets):
            raise Unknown('消歧后未保留同一段实线')
        vs.pop(index)
        digits(rows, trial)
    if sorted(vs+[(0, u) for u in trial['excluded']]) != list(map(tuple, review['baseVertical'])):
        raise Unknown('其余竖轴未能复原')
    winners = [t for t in tracks if t['x'] == x]
    if len(winners) != 1 or [b['row'] for b in winners[0]['bands']] != targets:
        raise Unknown('竞争前的支撑行不一致')
    others = trial['competitors'] = []
    for t in tracks:
        if t['x'] == x:
            continue
        for band in t['bands']:
            r = band['row']
            if r not in targets:
                raise Unknown('异行竞争')
            low, high = [int(y) for _, y in hs[r:r+2]]
            ink = blank(rows, int(t['x']), low, high, trial['radius'])
            if not ink:
                raise Unknown('未复得竞争笔画')
            others.append(dict(row=r, x=t['x'], ink=ink))


def side_mark(mark, areas, axis):
    """只接纳同高且跨横轴的分叉侧笔，分离关系不能单独作为依据。"""
    blocks = mark['parts']
    anchors = [p['box'] for p in blocks if p['main']]
    loose = [(p, a) for p, a in zip(blocks, areas, strict=True)
             if not p['main'] and not p.get('neighbors')]
    if len(loose) != 1 or len(anchors) < 2 or not any(p.get('neighbors') for p in blocks):
        raise Unknown('缺少独立主笔、内笔或唯一侧笔')
    item, area = loose[0]
    l, t, r, b = item['box']
    forks = sum((x-1, y) not in area for x, y in area)-(b-t+1)
    offsets = [y+.5-evaluate(axis, x+.5) for x, y in area]
    mark.update(side=item['box'], rowForks=forks)
    if (item['forks'] or forks < 2 or min(max(offsets), -min(offsets)) < 2
            or not any(y <= t and b <= v and b-t >= (v-y)/2
                       and 0 < max(l-u, x-r) <= (u-x)/2 for x, y, u, v in anchors)):
        raise Unknown('不能确认同高分离侧笔和双向分支')


def check_cell(mark, area, trial):
    j, i = mark['axis'], mark['index']
    owners = [(r, c, h, w) for r, c, h, w in trial['cells'] if r < j < r+h and c < i < c+w]
    if len(owners) != 1:
        raise Unknown('字迹不在唯一跨行跨列合并格内')
    r, c, h, w = owners[0]
    vs, hs = trial['vertical'], trial['horizontal']
    for x, y in area:
        u, v = x+.5, y+.5
        if not (evaluate(vs[c], v)+1 < u < evaluate(vs[c+w], v)-1
                and evaluate(hs[r], u)+1 < v < evaluate(hs[r+h], u)-1):
            raise Unknown('分量越过同一合并格')


def outline(rows, bounds, trial):
    try:
        verify(rows, trial, bounds, trial)
    except Unknown as exc:
        if str(exc) != '横竖外边没有共用原图墨点':
            raise
        corner(rows, bounds, {'evidence': {'V': {'review': trial}}}, trial)


def projected(rows, bounds, result, trial):
    if (result['sequencePixel']['reason'] != '短笔无法与相邻主笔配对'
            or result['projectedPixel']['reason'] != '横迹过长或靠近端点'
            or result['T']['cells'] != result['adjusted']['cells']):
        raise Unknown('没有未决的投影侧笔或前序格位已变')
    ev = result['evidence']
    marks = ev['projected']['review']['ink']
    if len(marks) != 1:
        raise Unknown('有其他未决墨迹')
    original = ev['V']['review']
    mark = trial['mark'] = dict(marks[0])
    try:
        near(rows, original, mark)
    except Unknown as exc:
        if str(exc) != '短笔无法与相邻主笔配对':
            raise
    else:
        raise Unknown('未复得分离侧笔')
    j, i = mark['axis'], mark['index']
    axis, center = original['horizontal'][j], original['vertical'][i]
    blocks, area = parts(rows, axis, mark)
    side_mark(mark, blocks, axis)
    # 被原主笔同时穿过的两轴只能在同一个合并格内消失。
    crossing = []
    for p, component in zip(mark['parts'], blocks, strict=True):
        dx = [x+.5-evaluate(center, y+.5) for x, y in component]
        if min(dx) <= 1 and max(dx) >= -1:
            if not p['main'] or min(-min(dx), max(dx)) < 3:
                raise Unknown('非主笔触及拟插轴')
            crossing.append(p['box'])
    # 扩窗只能补回内侧墨迹。旧窗中每个采样位置必须保持。
    k = mark['interval']
    lo, hi = (cross(axis, original['vertical'][col])[1] for col in (k, k+1))
    retained = [x for x in mark['hits'] if ceil(lo+4) <= x < floor(hi-4)]
    if len(crossing) != 1 or retained != mark['near'] or len(mark['hits']) <= len(retained):
        raise Unknown('缺少唯一跨轴主笔或扩窗旁证')
    mark.update(crossing=crossing, removed=len(area))
    clean = erase(rows, area)
    # 与旧入口相同的四处上限。后续独立横迹仍按旧规则核验。
    more = trial['more'] = []
    removed = [(mark, area)]
    while True:
        detail = trial['review'] = {}
        try:
            inspect(clean, bounds, 'V', result['T'], ev['T'], detail)
        except Unknown as exc:
            if (str(exc) != '无法排除真实短线' or not detail.get('h', {}).get('glyphs')
                    or len(removed) >= 4):
                raise
            same_axes(original, detail, ('vertical', 'horizontal'))
            clean = trace(clean, detail, i, more)
            current = more[-1]
            if any(current['axis'] == previous['axis'] for previous, _ in removed):
                raise Unknown('同轴仍有未决墨迹')
            _, pixels = parts(rows, original['horizontal'][current['axis']], current)
            removed.append((current, pixels))
        else:
            trial.update(trial.pop('review'))
            break
    same_axes(original, trial, ('vertical', 'horizontal'))
    for item, pixels in removed:
        check_cell(item, pixels, trial)
    contacts(rows, trial, i, trial['targets'])
    outline(rows, bounds, trial)


STEPS = ('double', 'single', 'side')


def step(rows, bounds, result, before, name):
    trial = {}
    trace = dict(name=name, accepted=False, trial=trial)
    try:
        if not bounds or before is not result['adjusted']:
            raise Unknown('无可用裁片或已有恢复')
        if name == 'side':
            projected(rows, bounds, result, trial)
        elif name in STEPS:
            flat(rows, bounds, result, name == 'double', trial)
        else:
            raise ValueError(name)
        trace['rect'] = extent(rows, trial, None)
    except Unknown as exc:
        trace['reason'] = str(exc)
        return before, trace
    reason = '实边、竞争墨迹与完整网格核验通过'
    trace.update(accepted=True, reason=reason)
    trial['adopted'] = True
    return old.export(dict(valid=True, cells=trial['cells']), trial, reason), trace


def replay(rows, auto, extra, result, mode):
    kind, bounds = coverage(rows, auto, extra, result)
    delivered = result['adjusted']
    steps = []
    for name in STEPS if mode == 'combined' else (mode,):
        delivered, trace = step(rows, bounds if kind == 'region' else None, result, delivered, name)
        steps.append(trace)
    return dict(delivered=delivered, steps=steps)
