"""以原图像素中心拟合两组直线。只在边界闭合、组成矩形时采用。"""
from math import ceil, floor
import re
import struct
import zlib


class Unknown(ValueError):
    """几何证据不足，不用推断替代。"""


def image(data):
    """仅接收非交错、无滤波的八位灰度研究 PNG。"""
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('PNG 签名')
    pos, blocks = 8, []
    while pos<len(data):
        n,kind = struct.unpack_from('>I4s',data,pos)
        payload = data[pos+8:pos+8+n]
        if zlib.crc32(kind+payload) != struct.unpack_from('>I',data,pos+8+n)[0]:
            raise ValueError('PNG 校验')
        pos += n+12
        if kind==b'IHDR':
            w,h = struct.unpack_from('>II',payload)
            if payload[8:]!=bytes([8,0,0,0,0]) or not 0<w*h<=16000000:
                raise ValueError('研究 PNG 格式')
        if kind==b'IDAT':
            blocks.append(payload)
        if kind==b'IEND':
            break
    raw = zlib.decompress(b''.join(blocks))
    if len(raw)!=(w+1)*h or any(raw[::w+1]):
        raise ValueError('仅支持无滤波行')
    return [raw[i+1:i+w+1] for i in range(0,len(raw),w+1)]


def fit(points):
    n = len(points)
    x = sum(p[0] for p in points)/n
    y = sum(p[1] for p in points)/n
    slope = sum((i-x)*(v-y) for i,v in points)/sum((i-x)**2 for i,v in points)
    return slope,y-slope*x


def axes(scans, length):
    """窄墨迹跟踪允许跨过交叉线，短轨迹只辅助延长已确认的分隔。"""
    runs = re.compile(rb'[\x00-\x80]+')
    active, done = [], []
    for i,scan in enumerate(scans):
        hits = [(m.start()+m.end())/2 for m in runs.finditer(scan) if 2<=len(m[0])<=8]
        keep = []
        for track in active:
            last,prev = track[-1]
            if i+0.5-last>9:
                done.append(track)
                continue
            if hits:
                k = min(range(len(hits)),key=lambda j:abs(hits[j]-prev))
                if abs(hits[k]-prev)<=1+(i+0.5-last)*0.25:
                    track.append((i+0.5,hits.pop(k)))
            keep.append(track)
        active = keep+[[(i+0.5,v)] for v in hits]
    tracks = []
    fragments = [line for line in done+active if len(line)>=8]
    for line in fragments:
        if len(line)<max(24,length*0.08):
            continue
        m,b = fit(line)
        inliers = [(x,y) for x,y in line if abs(m*x+b-y)<=1.75]
        if abs(m)<=0.25 and len(inliers)>=0.95*len(line):
            m,b = fit(inliers)
            tracks.append((m*len(scans)/2+b,inliers))
    clusters = []
    for center,line in sorted(tracks):
        if clusters and center-clusters[-1][0]<6:
            clusters[-1][1].extend(line)
        else:
            clusters.append((center,line))
    return [fit(points) for _,points in clusters if len(points)>=length*0.25], fragments


def cross(vertical,horizontal):
    a,b = vertical
    k,c = horizontal
    y = (k*b+c)/(1-k*a)
    return a*y+b,y


def evaluate(line,x):
    return line[0]*x+line[1]


def check_fragments(primary, other, fragments, geo, direction):
    """短轨迹可能未进入整轴。相对两边伸入的共线断片只作否决依据。"""
    starts, ends = {}, {}
    for line in fragments:
        for group,(x,y) in ((starts,line[0]),(ends,line[-1])):
            axes_at_x = [evaluate(a,x) for a in primary]
            if not axes_at_x[0]<y<axes_at_x[-1] or min(abs(y-v) for v in axes_at_x)<6:
                continue
            for i,edge in enumerate(other):
                if abs(evaluate(edge,y)-x)<=4:
                    group.setdefault(i,[]).append(line)
    for i,heads in starts.items():
        for head in heads:
            for tail in ends.get(i+1,[]):
                if tail[0][0]-head[-1][0]<=9:
                    continue
                both = head+tail
                slope,b = fit(both)
                if abs(slope)<=0.25 and all(abs(slope*x+b-y)<=1.75 for x,y in both):
                    geo['broken'] = dict(direction=direction,band=i,
                                         ends=[head[0],head[-1],tail[0],tail[-1]])
                    raise Unknown('相对边存在共线断片')


def sample(scans,axis,lo,hi):
    seen = dark = 0
    start,end = max(0,ceil(lo)),min(len(scans),floor(hi))
    if end-start<8:
        raise Unknown('采样范围不足')
    for i in range(start,end):
        v = floor(evaluate(axis,i+0.5))
        if not 1<=v<len(scans[i])-1:
            raise Unknown('表边越界')
        level = min(scans[i][v-1:v+2])
        seen += level<=205
        dark += level<=128
    return seen/(end-start),dark/(end-start)


def boundaries(scans,primary,other,record):
    edges = []
    for j,line in enumerate(primary):
        cuts = [cross(line,s)[1] for s in other]
        edge = []
        for lo,hi in zip(cuts,cuts[1:]):
            seen,dark = sample(scans,line,lo+4,hi-4)
            info = dict(index=[len(edge),j],support=seen,dark=dark)
            record.append(info)
            # 两端都没有连接，中央局部墨迹不单独构成分隔。
            if 0.07<seen<=0.40 and hi-lo>=48:
                quarter = (hi-lo-8)/4
                info['ends'] = [sample(scans,line,a,a+quarter)[0]
                                for a in (lo+4,hi-4-quarter)]
            if dark>=0.93:
                wall = True
            elif seen<=0.07 or info.get('ends')==[0,0]:
                wall = False
            elif seen>=0.93 and dark<=0.07:
                # 浅线若穿出网格，不能当作单元格边界。
                outer = [sample(scans,line,a,b)[0] for a,b in
                         ((cuts[0]-24,cuts[0]-4),(cuts[-1]+4,cuts[-1]+24))]
                info['outer'] = outer
                if max(outer)>=0.90:
                    wall = False
                elif max(outer)<=0.1:
                    wall = True
                else:
                    raise Unknown('浅线外延不明')
            else:
                raise Unknown('线段中断或混色')
            if j in (0,len(primary)-1) and not wall:
                raise Unknown('表边不闭合')
            info['wall'] = wall
            edge.append(wall)
        edges.append(edge)
    return edges


def components(v,h):
    """以缺边连通基本槽，排除 L 形或带内部残墙的伪合并。"""
    rows,cols = len(h)-1,len(v)-1
    todo = {(r,c) for r in range(rows) for c in range(cols)}
    cells = []
    while todo:
        r,c = min(todo)
        group,stack = set(),[(r,c)]
        while stack:
            y,x = stack.pop()
            if (y,x) not in todo:
                continue
            todo.remove((y,x))
            group.add((y,x))
            for wall,point in [(v[x][y],(y,x-1)),(v[x+1][y],(y,x+1)),
                               (h[y][x],(y-1,x)),(h[y+1][x],(y+1,x))]:
                if not wall:
                    stack.append(point)
        bottom = max(y for y,_ in group)+1
        right = max(x for _,x in group)+1
        if (len(group)!=(bottom-r)*(right-c) or
                any((x>c and v[x][y]) or (y>r and h[y][x]) for y,x in group)):
            raise Unknown('连通域不是无内墙的矩形')
        cells.append([r,c,bottom-r,right-c])
    return cells


def locate(geo, point, margin=0):
    x,y = point
    vs,hs = geo['vertical'],geo['horizontal']
    found = [i for i,(r,c,h,w) in enumerate(geo['cells'])
             if evaluate(vs[c],y)+margin<x<evaluate(vs[c+w],y)-margin
             and evaluate(hs[r],x)+margin<y<evaluate(hs[r+h],x)-margin]
    return found[0] if len(found)==1 else None


def center(box):
    x,y,u,v = box
    return (x+u)/2,(y+v)/2


def recover(pixels,rect,boxes,d):
    x,y,w,h = rect
    geo = dict(verticalEvidence=[],horizontalEvidence=[],adopted=False)
    try:
        transposed = [bytes(col) for col in zip(*pixels)]
        vs,vertical = axes(pixels,h)
        hs,horizontal = axes(transposed,w)
        geo.update(vertical=vs,horizontal=hs)
        for family,size in ((vs,len(pixels)),(hs,len(pixels[0]))):
            if not 3<=len(family)<=64 or any(evaluate(b,u)-evaluate(a,u)<18
                    for a,b in zip(family,family[1:]) for u in (0,size)):
                raise Unknown('轴线不足、过密或相交')
        check_fragments(vs,hs,vertical,geo,'vertical')
        check_fragments(hs,vs,horizontal,geo,'horizontal')
        v = boundaries(pixels,vs,hs,geo['verticalEvidence'])
        u = boundaries(transposed,hs,vs,geo['horizontalEvidence'])
        cells = components(v,u)
        geo['cells'] = cells
        centers = [center(box) for box in boxes]
        mapping = [locate(geo,(a+x,b+y)) for a,b in centers]
        geo['originalToGrid'] = mapping
        covered = set(mapping)-{None}
        if mapping.count(None)>0.1*len(mapping) or len(covered)<len(cells)*0.65 or len(covered)<len(boxes)*0.55:
            raise Unknown('局部框与闭合区域不相符')
        geo['adopted'] = True
        return dict(valid=True,cells=cells,widths=[len(vs)-1]*(len(hs)-1)),geo
    except Unknown as exc:
        geo['reason'] = str(exc)
        return d,geo
