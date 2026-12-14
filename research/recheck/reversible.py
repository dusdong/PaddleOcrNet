"""按实际边界消去插列，完整核对原网格。"""
from geometry import Unknown


def undo(cells, index, prior, walls, log):
    # 删除新竖界后，分列的左右格须等高、同起点，并回后才能扣除列宽。
    left = {(r, h): (c, w) for r, c, h, w in cells if c+w == index}
    right = {(r, h): w for r, c, h, w in cells if c == index}
    split = sorted(row for r, h in left for row in range(r, r+h))
    if left.keys() != right.keys() or not split or split != sorted(walls):
        raise Unknown('左右分格不能按已证短界并回')
    restored, conflicts = [], []
    for r, c, h, w in cells:
        if c == index:
            continue
        if c+w == index:
            w += right[r, h]
            conflicts.append(dict(rows=[r, r+h], original=[r, c, h, w-1], index=index))
        restored.append([r, c-int(c > index), h, w-int(c < index < c+w)])
    log.update(contradiction=conflicts, collapsed=sorted(restored))
    if sorted(prior) != sorted(restored):
        raise Unknown('消去新列后未复得旧跨度')
