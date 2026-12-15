"""从原图复取跨过横轴、外接矩形部分重叠的两个独立墨块。"""
from audit_grid import contacts, inspect
from geometry import Unknown, evaluate
from ink import erase
from ink_grid.run import inside
from merged_grid.ownership import joined, same_axes
from outline import verify
from periodic_grid.letters import parts, trace


def pair(rows, axis, mark):
    components, points = parts(rows, axis, mark)
    if len(components) != 2 or mark.get('wide'):
        raise Unknown('需要同一列的两个孤立分量')
    profiles = []
    for area in components:
        xs, ys = zip(*area)
        w, h = max(xs)-min(xs)+1, max(ys)-min(ys)+1
        shifts = [y+.5-evaluate(axis, x+.5) for x, y in area]
        forks = sum((x, y-1) not in area for x, y in area)-w
        if (not 6 <= min(w, h) <= max(w, h) <= 32 or min(-min(shifts), max(shifts)) < 2
                or forks < 1 or len(area)*8 < w*h):
            raise Unknown('缺少跨轴分支或墨量')
        profiles.append((forks, min(xs), min(ys), max(xs), max(ys)))
    (weak, l, t, r, b), (strong, x, y, u, v) = sorted(profiles)
    if (weak != 1 or strong < 3 or not l < x < u < r
            or not (t+3 <= y and 0 <= v-b <= 2 or b >= v+3 and 0 <= t-y <= 2)):
        raise Unknown('分支或交叠关系不成立')
    # 内外墨块沿横向嵌套，纵向交叠至少覆盖内块的四分之三。
    if (min(b, v)-max(t, y)+1)*4 < (v-y+1)*3:
        raise Unknown('交叠高度不足')
    if not any((i+dx, j+dy) in components[1] for i, j in components[0]
               for dx in range(-3, 4) for dy in range(-3, 4)):
        raise Unknown('墨块间距过远')
    mark.update(overlap=[weak, strong], removed=len(points))
    return points


def recover(rows, bounds, result, log):
    if (result['projectedPixel']['reason'] != '未见唯一带内笔的单分支'
            or result['sequencePixel']['accepted']
            or result['bundle']['cells'] != result['T']['cells']):
        raise Unknown('无未决交叠墨迹')
    ev = result['evidence']
    original = ev['V']['review']
    index = ev['projected']['review']['ink'][0]['index']
    marks = log['ink'] = []
    trial, clean = original, rows
    while True:
        if len(marks) >= 4:
            raise Unknown('横迹超过上限')
        try:
            clean = trace(clean, trial, index, marks)
        except Unknown as exc:
            if str(exc) != '未见唯一带内笔的单分支':
                raise
            mark = marks[-1]
            if mark['hits'] != trial['h']['glyphs'][-1]['hits']:
                raise Unknown('横迹采样不一致')
            clean = erase(clean, pair(clean, trial['horizontal'][mark['axis']], mark))
        trial = log['trial'] = {}
        try:
            inspect(clean, bounds, 'V', result['T'], ev['T'], trial)
        except Unknown as exc:
            if str(exc) != '无法排除真实短线' or not trial.get('h', {}).get('glyphs'):
                raise
        else:
            break
    if not any(m.get('overlap') for m in marks):
        raise Unknown('没有交叠字迹')
    same_axes(original, trial, ('vertical', 'horizontal'))
    inside(marks, trial['cells'])
    for mark in marks:
        joined(mark, trial['cells'])
    contacts(rows, trial, index, trial['targets'])
    verify(rows, trial, bounds, trial)
    log.update(log.pop('trial'))
