"""人工几何控制。只在内存中运行，不调用识别器。"""
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from run import gate, predict
from baseline import cross, export
from geometry import recover
from bands import rescue, subpixel, transpose


def sample(level, dashed=False, ink=True):
    data = [bytearray([255]*360) for _ in range(300)]
    xs, ys = [30,130,230,330], [30,110,190,270]
    boxes = []
    for y,row in enumerate(data):
        if 30<=y<270 and (not dashed or y%30<20):
            for x in xs:
                row[x-2:x+2] = bytes([level]*4)
        if any(t-2<=y<t+2 for t in ys):
            for x in range(30,330):
                if not dashed or x%30<20:
                    row[x] = level
    for y in ys[:-1]:
        for x in xs[:-1]:
            if ink:
                for z in range(y+20,y+25):
                    data[z][x+20:x+27] = bytes(7)
            boxes.append([x+20,y+10,x+60,y+40])
    return list(map(bytes,data)),[10,10,340,280],boxes


def gating():
    pix,_,_ = sample(180)
    image = dict(type=7,rawLabel='image',bounds=dict(minX=-.2,minY=3.1,maxX=352.7,maxY=312))
    a = dict(status='no-table',layout=dict(regions=[image]))
    assert gate(pix,a)['rect']==[0,3,353,297]
    for regions in ([],[image,image],[image,dict(type=5)]):
        assert not gate(pix,dict(a,layout=dict(regions=regions)))['eligible']
    assert not gate(pix,dict(a,status='ok'))['eligible']
    for other in [sample(180,ink=False)[0],[bytes([255]*360)]*300]:
        decision = gate(other,a)
        assert decision['eligible'] and not decision['accepted'] and decision['rect'] is None
    v = predict(pix,a,None)
    assert v['gate']['accepted']
    for arm in 'GRS':
        assert not v[arm]['valid'] and not v[arm]['adopted']
        assert v[arm]['cells']==v[arm]['boxes']==[]
    try:
        predict(pix,dict(a,status='ok'),{})
    except ValueError:
        return
    raise AssertionError('已检表不能再补检')


def recovered(pixels,rect,boxes):
    unknown = dict(valid=False,cells=[])
    old,geo = recover(pixels,rect,boxes,unknown)
    grid,candidate = rescue(pixels,rect,boxes,old,geo)
    if geo['adopted']:
        assert grid==old and candidate==geo
    return grid,candidate


def grids():
    for level,dashed in [(0,False),(185,False),(30,True)]:
        pix,rect,boxes = sample(level,dashed)
        g,geo = recovered(pix,rect,boxes)
        assert geo['adopted'],geo.get('reason')
        assert g['cells']==[[r,c,1,1] for r in range(3) for c in range(3)]
        assert geo['originalToGrid']==list(range(9))
        old = export(g,geo,'R')
        assert old['boxes'][0]['box']==[['30','30'],['130','30'],['130','110'],['30','110']]
        refined,_ = subpixel(pix,geo)
        assert export(g,refined,'S')['boxes']==old['boxes']
        fallback,reason = subpixel([b'\xff'*360]*300,geo)
        assert fallback==geo and '沿用' in reason
    # 仅改变一侧覆盖量，中心随灰度向深侧偏移，行列和跨度不能变。
    pix,rect,boxes = sample(0)
    g,geo = recovered(pix,rect,boxes)
    changed = [row[:31]+b'\x80'+row[32:] if row[31]==0 else row for row in pix]
    adjusted,_ = subpixel(changed,geo)
    result = export(g,adjusted,'S')
    assert 29<Fraction(result['boxes'][0]['box'][0][0])<30
    assert result['cells']==g['cells']
    v,h = (.1,10.),(.2,30.)
    x,y = map(Fraction,cross(v,h))
    assert x==Fraction(.1)*y+10 and y==Fraction(.2)*x+30


def short_gap():
    # 与原控制同一横纵短分隔。加测弱断片，不能把五格误并为四格。
    boxes = [[x-6,y-6,x+6,y+6] for x,y in [(90,45),(210,45),(50,115),(130,115),(210,115)]]
    for level in (0,184):
        pix = [bytearray([255]*280) for _ in range(180)]
        for y,row in enumerate(pix):
            for x in range(len(row)):
                if (18<=x<=261 and min(abs(y-t) for t in (20,90,160))<=1 or
                    19<=y<=161 and (min(abs(x-t) for t in (20,180,260))<=1 or
                                 y>=90 and abs(x-100)<=1)):
                    row[x] = level
        intact,geo = recovered(list(map(bytes,pix)),[10,10,260,160],boxes)
        assert geo['adopted'] and len(intact['cells'])==5
        # 字形横笔穿越假想竖轴，但没有端点连接，不应拆开合并格。
        glyph = list(map(bytes,pix))
        for y in range(46,50):
            glyph[y] = glyph[y][:90]+bytes(21)+glyph[y][111:]
        with_ink,grid = recovered(glyph,[10,10,260,160],boxes)
        assert grid['adopted'] and with_ink['cells']==intact['cells']
        for y in range(112,141):
            pix[y][99:102] = b'\xff'*3
        rotated = [[y,x,v,u] for x,y,u,v in boxes]
        for data,rect,local in [(list(map(bytes,pix)),[10,10,260,160],boxes),
                                (transpose(pix),[10,10,160,260],rotated)]:
            result,geo = recovered(data,rect,local)
            assert not geo['adopted'] and not result['valid'],geo
            prior = dict(valid=True,cells=[[0,0,2,1],[0,1,1,1],[1,1,1,1],
                                          [2,0,1,1],[2,1,1,1]])
            if local is rotated:
                old,evidence = recover(data,rect,local,prior)
                kept,state = rescue(data,rect,local,old,evidence)
                assert kept==prior and not state['adopted']


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('测试不能禁用断言')
    gating()
    grids()
    short_gap()
    print('唯一入口、空白负例、互斥、缺测、原轴、弱线、共同断口、双向短断线、同网格亚像素与回退通过')
