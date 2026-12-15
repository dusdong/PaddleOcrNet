"""冻结原始分配，再单独判断是否具备逐行改派的证据。"""
from geometry import center, locate


def tokens_for(cells, height):
    tags = []
    for row in range(height):
        tags.append('<tr>')
        for r,_,h,w in cells:
            if r!=row:
                continue
            if h==w==1:
                tags.append('<td></td>')
            else:
                tags.append('<td')
                if h>1:
                    tags.append(f' rowspan="{h}"')
                if w>1:
                    tags.append(f' colspan="{w}"')
                tags.extend(['>','</td>'])
        tags.append('</tr>')
    return tags


def confident(geo, box):
    x,y = center(box)
    dx,dy = (box[2]-box[0])*0.3,(box[3]-box[1])*0.3
    if min(dx,dy)<=0:
        return None
    found = {locate(geo,(u,v),1) for u,v in
             [(x,y),(x-dx,y-dy),(x+dx,y-dy),(x-dx,y+dy),(x+dx,y+dy)]}
    return found.pop() if len(found)==1 else None


def transfer(lines, matched, geo):
    owner = {}
    for cell,indices in matched.items():
        for index in indices:
            if index in owner:
                raise ValueError('重复引用')
            owner[index] = int(cell)
    retained,changed,log = {},{},[]
    for i,line in enumerate(lines):
        old = owner.get(i)
        g = new = old
        reason = '保持'
        if old is None:
            reason = '原行未分配'
        elif geo['adopted']:
            g = geo['originalToGrid'][old]
            new = confident(geo,line['box'])
            if new is None:
                new = g
                reason = '行跨界或无支持，沿用'
            else:
                reason = '行内部唯一归属'
        if g is not None:
            retained.setdefault(str(g),[]).append(i)
        if new is not None:
            changed.setdefault(str(new),[]).append(i)
        log.append(dict(id=line['id'],source=old,G=g,M=new,reason=reason))
    return retained,changed,log
