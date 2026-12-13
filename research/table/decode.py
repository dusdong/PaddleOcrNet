"""固定标签骨架，只在真实跨度步上做带占位约束的解码。"""
from math import log

from grid import grid, parse, place


def constrained(tokens, vocabulary, steps, prob):
    choices = {}
    try:
        rows = parse(tokens)
    except ValueError:
        return grid(tokens), dict(reason='无支持的标签骨架')
    for row in rows:
        for _, attrs in row:
            for axis, (i, original) in attrs.items():
                t = steps[i]
                candidates = []
                for size in range(2,21):
                    label = f' {axis}span="{size}"'
                    if label in vocabulary:
                        p = prob[50*t+vocabulary.index(label)]
                        if p>0:
                            candidates.append((size,p))
                choices[i] = dict(axis=axis,step=t,original=original,scores=candidates)

    # 状态为行宽、下一空位的搜索起点、各列被占到的行尾。相同状态只留最优路径。
    def trim(paths):
        return dict(sorted(paths.items(),key=lambda item:item[1])[:512])

    def add(paths, key, value):
        if key not in paths or value<paths[key]:
            paths[key] = value

    paths = {(0,0,()):(0.0,0,())}
    sizes = []
    for r, row in enumerate(rows):
        for _, attrs in row:
            options = []
            for axis in ('row','col'):
                if axis not in attrs:
                    options.append([(1,1.0)])
                else:
                    options.append(choices[attrs[axis][0]]['scores'])
            nxt = {}
            for (width, col, busy), (loss, edits, history) in paths.items():
                for h,ph in options[0]:
                    for w,pw in options[1]:
                        try:
                            cell, used = place(r,col,h,w,dict(busy),len(rows))
                        except ValueError:
                            continue
                        end = cell[1]+w
                        if width and end>width:
                            continue
                        changed = tuple((i,v) for axis,v in [('row',h),('col',w)]
                                        if axis in attrs for i,orig in [attrs[axis]] if v!=orig)
                        add(nxt,(width,end,tuple(sorted(used.items()))),
                            (loss-log(ph)-log(pw),edits+len(changed),history+changed))
            paths = trim(nxt)
        nxt = {}
        for (width,_,busy), score in paths.items():
            count = width or len(busy)
            if count and [c for c,_ in busy]==list(range(count)):
                add(nxt,(count,0,tuple((c,e) for c,e in busy if e>r+1)),score)
        paths = trim(nxt)
        sizes.append(len(paths))
    evidence = dict(scores=choices,states=sizes)
    if not paths:
        return grid(tokens), evidence | dict(reason='无完整路径，保留原判')
    loss,_,edits = min(paths.values())
    result = list(tokens)
    for i,v in edits:
        result[i] = f' {choices[i]["axis"]}span="{v}"'
    return grid(result), evidence | dict(tokens=result,edits=edits,loss=loss)
