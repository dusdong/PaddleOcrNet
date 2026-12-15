"""独立重取原图的实线网格，核对筛除区和早期竖笔。"""
from contact_grid.measure import pane
from geometry import Unknown
from periodic_grid.strips import restore


def witness(rows, symbol, distributed):
    """只看匿名图及原筛查，不能从预测或标注挑选网格。"""
    ev = symbol['evidence']
    if symbol['accepted'] or distributed['accepted'] or not ev:
        return dict(attempted=False, accepted=False, reason='没有待复核的筛除区')
    decision = dict(attempted=True, accepted=False)
    # 字串可以集中于少数列，仍须跨多行且有不同的字形。
    if len(ev['pairs']) < 8 or ev['pairedProfiles'] < 8 or len(distributed['levels']) < 4:
        return dict(decision, reason='分散行的配对或字形不足')
    panel = decision['pane'] = pane(rows, dict(symbol, accepted=True))
    if not panel['accepted']:
        return dict(decision, reason=panel['reason'])
    trial = decision['grid'] = {}
    try:
        restore(rows, ev['rect'], dict(adopted=False), False, trial)
    except Unknown as exc:
        return dict(decision, reason=str(exc))
    return dict(decision, accepted=True, reason='原图逐边确认实线网格，待核内部格位')


def agrees(decision, result):
    if not decision['accepted'] or not result['refined']['adopted']:
        return False
    grid = decision['grid']
    base = result['evidence']['refined']
    return all(list(map(tuple, grid[k])) == list(map(tuple, base[k]))
               for k in ('vertical', 'horizontal')) and (
        sorted(map(tuple, grid['cells'])) == sorted(map(tuple, result['refined']['cells'])))


def early(rows, bounds, result, log):
    """原结构虽可解码但没有采纳轴，须先找回同一条短轴和同一批支撑行。"""
    before = result['refined']
    if (not before['valid'] or before['adopted']
            or result['hPixel']['reason'] != '端点相连或墨迹范围过大'):
        raise Unknown('无早期竖迹退回的有效原结构')
    trial = result['evidence']['H']['review']
    glyphs = trial.get('v', {}).get('glyphs')
    if (not glyphs or trial.get('h', {}).get('glyphs') or len(trial.get('tracks', [])) != 1
            or not trial.get('segments') or not all(all(s['joints']) for s in trial['segments'])):
        raise Unknown('真实短轴或未决方向不唯一')
    restore(rows, bounds, dict(adopted=False), False, log)
    old = [b for _, b in trial['vertical']]
    xs = [b for _, b in log['vertical']]
    if (not log['excluded'] or sorted(xs+log['excluded']) != old
            or list(map(tuple, trial['horizontal'])) != log['horizontal']
            or xs[log['index']] != trial['x']
            or log['targets'] != [s['row'] for s in trial['segments']]
            or any(old[g['initial']['axis']] not in log['excluded'] for g in glyphs)):
        raise Unknown('竖笔与独立实线证据冲突')
    log['conflicts'] = [g['initial'] for g in glyphs]
