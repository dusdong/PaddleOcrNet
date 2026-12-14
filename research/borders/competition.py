"""仅排除原图上与两端均分离、带横臂的竞争笔画。"""
from math import ceil, floor
from arms import shape
from bands import transpose
from strokes.run import junction
from audit_grid import contacts, merged
from geometry import Unknown
from mesh import check
from reversible import undo
from segments import proposals
from separation import isolate


def insert(rows, base, log):
    vs, hs = base['vertical'], base['horizontal']
    proposals(rows, vs, hs, log)
    tracks = log['tracks']
    if not 2 <= len(tracks) <= 6:
        raise Unknown('不属于局部多短迹竞争')
    supported = []
    columns = transpose(rows)
    for track in tracks:
        x = track['x']
        j = next(i for i, v in enumerate(vs) if v[1] > x)
        axis = (0., x)
        axes = vs[:j]+[axis]+vs[j:]
        for band in track['bands']:
            r = band['row']
            low, high = ceil(hs[r][1]+4), floor(hs[r+1][1]-4)
            found = shape(rows, axis, low, high, vs[j-1], vs[j])
            band['isolated'] = found[1] if found else None
            band['endsOnInk'] = []
            for side, d in ((r, 1), (r+1, -1)):
                y = hs[side][1]
                if not 12 <= x <= len(columns)-12 or not 8 <= y <= len(rows)-8:
                    raise Unknown('端点裁断')
                band['endsOnInk'].append(junction(rows, columns, x, y, d)['contact'])
        if not all(b['isolated'] for b in track['bands']):
            supported.append((track, j, axes))
    if len(supported) != 1:
        raise Unknown('未能排除全部竞争短迹')
    track, j, axes = supported[0]
    targets = [b['row'] for b in track['bands']]
    if len(targets) > 2 or any(not all(b['endsOnInk']) for b in track['bands']):
        raise Unknown('目标短界行数或接触证据不足')
    for rival in tracks:
        if rival is not track and any(b['row'] not in targets or any(b['endsOnInk'])
                                      for b in rival['bands']):
            raise Unknown('异行或触边笔画不能排除')
    log.update(baseVertical=vs, baseHorizontal=hs, branches=[], targets=targets)
    clean = isolate(rows, axes, hs, log['branches'])
    check(clean, vs, hs, track, None, log)
    merged(log['branches'], log['cells'])
    contacts(rows, log, j, targets)
    undo(log['cells'], j, base['cells'], targets, log)
