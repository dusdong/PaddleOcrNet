"""独立检查版面内的字串是否组织成行列，不判断文字值或对称图元。"""
from math import ceil, floor
from screening import components


def organized(pixels, view):
    regions = [r for r in view['layout']['regions'] if r['type'] == 5]
    if view['status'] != 'ok' or len(regions) != 1:
        return dict(accepted=False, reason='没有唯一可用自动区', evidence={})
    bounds = regions[0]['bounds']
    x, y = (max(0, floor(bounds['min'+c])) for c in 'XY')
    u, v = (min(n, ceil(bounds['max'+c])) for c, n in zip('XY', (len(pixels[0]), len(pixels))))
    rect = [x, y, u-x, v-y]
    marks = sorted((a, b, w, h) for a, b, w, h, _ in components([row[x:u] for row in pixels[y:v]])
                   if .12*h <= w <= 2*h)
    # 横向组合彼此靠近、纵向有重叠的部件为一个词块。
    words = []
    for a, b, w, h in marks:
        for word in reversed(words):
            left, top, right, bottom, count = word
            if (a-right <= max(h, bottom-top)/2 and
                    min(bottom, b+h)-max(b, top) >= .5*min(h, bottom-top)):
                # 内嵌笔画不算并排内容。记录有多少独立部件使词块继续向右延伸。
                side = a+w > right and a >= right-min(w, right-left)/2
                word[:] = left, min(top, b), max(right, a+w), max(bottom, b+h), count+side
                break
        else:
            words.append([a, b, a+w, b+h, 1])
    # 重复单字填满网格时没有多部件词块，仍可形成双向对齐。
    # 同时记独立单字与横排字串，避免少量标题垄断证据。
    grouped = sum(word[-1] >= 2 for word in words)
    minimum = 2 if grouped >= len(words)/4 else 1
    anchors = []
    for left, top, right, bottom, count in words:
        if count < minimum:
            continue
        h = bottom-top
        # 没有成串文字时，仅把中心落在同一窄带的散点视为对应。
        tolerance = h if minimum == 2 else max(2, h/5)
        row = column = False
        for a, b, u, v, n in words:
            if n < minimum:
                continue
            if abs(b+v-top-bottom) <= tolerance and (a-right >= h or left-u >= h):
                row = True
            if abs(a+u-left-right) <= tolerance and (b-bottom >= h or top-v >= h):
                column = True
        if row and column:
            anchors.append([left, top, right, bottom])
    evidence = dict(rect=rect, parts=len(marks), blocks=len(words),
                    joined=grouped, minimum=minimum, anchors=anchors)
    # 只有单部件分布可用时，要求至少一半位置都有跨行列对应。
    needed = 2 if minimum == 2 else max(2, len(words)/2)
    if len(marks) >= 8 and len(anchors) < needed:
        return dict(accepted=False, reason='分散内容缺少同时对齐的行列词块', evidence=evidence)
    return dict(accepted=True, reason='存在行列组织或内容稀疏难判', evidence=evidence)
