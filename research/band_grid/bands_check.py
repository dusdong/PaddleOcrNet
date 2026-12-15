"""在原灰度图上确认分隔竖迹与偶数宽断线的外沿。"""
from geometry import Unknown
from periodic_grid.strips import restore


def separate(rows, bounds, result, log):
    if result['lPixel']['reason'] != '无横迹待复核' or result['bundle']['valid']:
        raise Unknown('没有仅竖迹退回的无效网格')
    rejected = result['evidence']['L']['review']
    trial = rejected['trial']
    glyphs = trial['v']['glyphs']
    if not glyphs or rejected['ink'] or trial['h']['glyphs']:
        raise Unknown('未决笔迹不止一个方向')
    restore(rows, bounds, result['evidence']['bundle'], False, log)
    xs = [b for _, b in log['vertical']]
    candidates = [b for _, b in trial['vertical']]
    excluded = log['excluded']
    if (not excluded or sorted(xs+excluded) != candidates
            or list(map(tuple, trial['horizontal'])) != log['horizontal']
            or xs[log['index']] != rejected['survivor'] or log['targets'] != rejected['targets']):
        raise Unknown('实线重验改变了真实短界、长轴或支撑行')
    for glyph in glyphs:
        if candidates[glyph['initial']['axis']] not in excluded:
            raise Unknown('未决竖迹与排除轴不符')
    log['conflicts'] = [g['initial'] for g in glyphs]


def recenter(rows, bounds, base, log):
    if not base['adopted']:
        raise Unknown('无既有格轴')
    outside = []
    for key in ('vertical', 'horizontal'):
        axes = base[key]
        for i, (a, b) in enumerate(axes):
            if a:
                raise Unknown('非平行网格')
            if b % 1:
                if i not in (0, len(axes)-1) or b % 1 != .5:
                    raise Unknown('存在内部偏移或不明偏移')
                outside.append((key, i))
    if len(outside) != 1:
        raise Unknown('没有唯一偏移的外边')
    # 重取全部线带并按非交点截面重建，不能用旧坐标直接四舍五入。
    restore(rows, bounds, dict(adopted=False), True, log)
    if sorted(map(tuple, log['cells'])) != sorted(map(tuple, base['cells'])):
        raise Unknown('重建的格位不同')
    log['cells'] = base['cells']
    for key in ('vertical', 'horizontal'):
        if len(base[key]) != len(log[key]):
            raise Unknown('重建的轴数不同')
        for i, ((_, old), (_, new)) in enumerate(zip(base[key], log[key])):
            if abs(new-old) != (.5 if (key, i) in outside else 0):
                raise Unknown('重建改变其余轴或外沿移动超过半像素')
    key, i = outside[0]
    log.update(side=key, position=i, before=base[key][i][1], after=log[key][i][1])
