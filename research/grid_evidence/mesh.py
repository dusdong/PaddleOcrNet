"""逐行验证短轨迹。只有唯一可闭合的提议才导出网格。"""
from math import ceil, floor

from bands import signal, spaced, transpose, runs
from geometry import Unknown
from segments import closed, parallel, proposals


def segment(rows, vs, hs, x, r):
    y, z = hs[r][1], hs[r+1][1]
    lo, hi = ceil(y+4), floor(z-4)
    hits = [signal(row, x) for row in rows[lo:hi]]
    shared = [sum(signal(row, a) for _, a in vs) >= 2 for row in rows[lo:hi]]
    missed = [i for i, (on, present) in enumerate(zip(shared, hits)) if on and not present]
    left, right = floor(x)-2, floor(x)+3
    joints = [any(min(row[left:right]) <= 231 for row in rows[floor(j)-2:floor(j)+3])
              for j in (y, z)]
    return dict(row=r, endpoints=[[x, y], [x, z]], joints=joints, runs=runs(hits),
                gaps=runs(not hit for hit in hits), sharedLength=sum(shared),
                missingOnShared=missed)


def check(rows, vs, hs, track, prior, log):
    """原格证据与纯像素证据共用闭合检查，后者没有旧格可比。"""
    x = track['x']
    index = next(i for i, (_, a) in enumerate(vs) if a > x)
    targets = [b['row'] for b in track['bands']]
    log.update(index=index, x=x, segments=[segment(rows, vs, hs, x, r) for r in targets])
    if prior is not None:
        log['contradiction'] = [
            dict(row=r, original=cell, x=x) for r in targets for cell in prior
            if cell[0] <= r < cell[0]+cell[2] and cell[1] <= index-1 < cell[1]+cell[3]]
    axes = vs[:index]+[(0., x)]+vs[index:]
    walls = closed(rows, axes, hs, log)
    log['closed'] = True
    if [r for r, present in enumerate(walls[index]) if present] != targets:
        raise Unknown('短界行与闭合分隔不一致')
    joints = {r for r, c, ink in log['joints'] if c == index and ink}
    for s in log['segments']:
        r = s['row']
        if not {r, r+1} <= joints:
            raise Unknown('缺少双端交点')
        # 断线必须与邻轴同步。中间的字形即便连得很长也不能跨过独有空口。
        if len(s['missingOnShared']) > .15*s['sharedLength']:
            raise Unknown('邻轴延续处存在独有缺口')
    if prior is not None:
        collapsed = {(r, c-int(c >= index), h, w-int(c < index < c+w))
                     for r, c, h, w in log['cells']}
        log['outsideUnchanged'] = collapsed == set(map(tuple, prior))
        if not log['outsideUnchanged'] or len(log['contradiction']) != len(targets):
            raise Unknown('撤去新轴不能复得旧格或冲突不明确')


def select(rows, vs, hs, log, prior=None):
    log.update(baseVertical=vs, baseHorizontal=hs)
    proposals(rows, vs, hs, log)
    tracks = log['tracks']
    if prior is not None:
        if len(tracks) < 2 or any(len(t['bands']) != 1 for t in tracks):
            raise Unknown('不属于单段多候选')
        if len({t['bands'][0]['row'] for t in tracks}) != 1:
            raise Unknown('竞争轨迹不同行')
    if not tracks or len(tracks) > 6:
        raise Unknown('无短界或竞争轨迹过多')
    trials = log['trials'] = []
    for track in tracks:
        trial = dict(closed=False, supported=False)
        trials.append(trial)
        try:
            check(rows, vs, hs, track, prior, trial)
        except Unknown as exc:
            trial['reason'] = str(exc)
        else:
            trial.update(supported=True, reason='双端、间断与闭合一致')
    proven = [i for i, trial in enumerate(trials) if trial['supported']]
    if len(proven) != 1:
        raise Unknown('没有唯一闭合解')
    log['selected'] = i = proven[0]
    winner = trials[i]
    # 唯一闭合解提升到导出层，避免同份逐边记录重复序列化。
    for key in ('vertical', 'horizontal', 'cells', 'v', 'h', 'strokes', 'joints', 'contradiction',
                'outsideUnchanged'):
        if key in winner:
            log[key] = winner.pop(key)
    log['adopted'] = True


def interrupted(scans, primary, other, witnesses=None):
    """统计两条以上轴同步消失又重现的内部区间，排除普通矩形窗格。"""
    breaks = []
    for a, b in zip(other, other[1:]):
        lo, hi = ceil(a[1]+4), floor(b[1]-4)
        visible = [{p for _, p in primary if signal(row, p)} for row in scans[lo:hi]]
        i = 0
        while i < len(visible):
            if len(visible[i]) >= 2:
                i += 1
                continue
            start = i
            while i < len(visible) and len(visible[i]) < 2:
                i += 1
            if i-start >= 4 and start and i < len(visible):
                # 总量下降只定位候选段。两侧共同出现的轴须在整段内消失。
                missing = visible[start-1] & visible[i]
                for seen in visible[start:i]:
                    missing.difference_update(seen)
                if len(missing) >= 2:
                    breaks.append([lo+start, lo+i])
                    if witnesses is not None:
                        witnesses.append(sorted(missing))
    return breaks


def restore(rows, log, bounds=None):
    vs, hs = parallel(rows)
    log.update(baseVertical=vs, baseHorizontal=hs)
    if not (spaced(vs, len(rows), 4) and spaced(hs, len(rows[0]), 4)):
        raise Unknown('双向线格不足')
    if bounds is not None:
        x, y, w, h = bounds
        if not (x <= vs[0][1] < vs[-1][1] <= x+w and y <= hs[0][1] < hs[-1][1] <= y+h):
            raise Unknown('像素网格超出本次可用表区')
    log.update(verticalGapAxes=[], horizontalGapAxes=[])
    log['verticalGaps'] = interrupted(rows, vs, hs, log['verticalGapAxes'])
    log['horizontalGaps'] = interrupted(transpose(rows), hs, vs, log['horizontalGapAxes'])
    if not log['verticalGaps'] or not log['horizontalGaps']:
        raise Unknown('无双向共同断口')
    select(rows, vs, hs, log)
    x, y = floor(vs[0][1]), floor(hs[0][1])
    return [x, y, ceil(vs[-1][1])-x, ceil(hs[-1][1])-y]
