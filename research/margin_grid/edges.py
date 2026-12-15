"""复核分散字串及原图外边，保留原裁片和筛查证据。"""
from contact_grid.measure import pane
from geometry import Unknown
from periodic_grid.strips import restore


def distributed(rows, symbol):
    ev = symbol['evidence']
    decision = dict(attempted=False, accepted=False, reason='没有筛除的唯一区')
    if symbol['accepted'] or not ev:
        return decision
    _, _, w, h = ev['rect']
    pairs = ev['pairs']
    columns = {x*5//w for (x, _), _ in pairs}
    levels = {y*6//h for (_, y), _ in pairs}
    decision.update(attempted=True, columns=sorted(columns), levels=sorted(levels))
    if (len(pairs) < 8 or ev['pairedProfiles'] < 10 or ev['pairedInk']*6 < ev['ink']
            or len(columns) < 3 or len(levels) < 4):
        decision['reason'] = '配对字串的多样性、墨量或分布不足'
        return decision
    # 原符号筛查没有放行时，窗格检查也未执行。仅为本次独立复核提供入口。
    check = pane(rows, dict(symbol, accepted=True))
    decision.update(pane=check, accepted=check['accepted'],
                    reason='分散字串通过窗格检查' if check['accepted'] else check['reason'])
    return decision


def margin(rows, bounds, base, log):
    if base['adopted']:
        raise Unknown('已采纳网格不从裁片外补边')
    restore(rows, None, base, True, log)
    x, y, w, h = bounds
    v, u = log['vertical'], log['horizontal']
    gaps = [x-v[0][1], y-u[0][1], v[-1][1]-x-w, u[-1][1]-y-h]
    log.update(originalCrop=bounds, gaps=gaps)
    if sum(d > 0 for d in gaps) != 1 or max(gaps) > 2*log['radius']:
        raise Unknown('外框短缺不止一侧或超过一个线宽')
