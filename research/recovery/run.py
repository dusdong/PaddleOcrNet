"""单页离线调用。gate 不接触补检结果，predict 不执行模型。"""
from hashlib import sha256
from math import ceil, floor
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from baseline import export, original, require
from geometry import image
from bands import lattice, rescue, subpixel
from table.run import read, save


def gate(pixels, auto):
    regions = auto['layout']['regions']
    images = [r for r in regions if r['type']==7 and r['rawLabel']=='image']
    eligible = (auto['status']=='no-table' and len(images)==1
                and not any(r['type']==5 for r in regions))
    result = dict(eligible=eligible, accepted=False, rect=None, reason='无唯一图片补检机会')
    if not eligible:
        return result
    bounds = images[0]['bounds']
    x,y = [max(0,floor(bounds['min'+k])) for k in 'XY']
    right = min(len(pixels[0]),ceil(bounds['maxX']))
    bottom = min(len(pixels),ceil(bounds['maxY']))
    if min(right-x,bottom-y)<2:
        return result | dict(reason='图片区域不可用')
    local = [r[x:right] for r in pixels[y:bottom]]
    evidence = result['evidence'] = {}
    if lattice(local,evidence):
        result.update(accepted=True,rect=[x,y,right-x,bottom-y],reason='局部双向线格与分散墨迹')
    else:
        result.update(reason='局部线格或内容支持不足')
    return result


def predict(pixels, auto, extra):
    decision = gate(pixels,auto)
    raw = auto
    if extra is not None:
        require(decision['accepted'] and extra['rect']==decision['rect'] and extra['arm']=='C',
                '不允许补检或补检裁片错误')
        require(all(auto[k]==extra[k] for k in ('page','width','height','sha256','sdk','rgb')),
                '补检原图不一致')
        require(extra['status']=='ok','补检执行异常')
        raw = extra
    if raw['status']!='ok':
        why = '缺补检结构原件' if decision['accepted'] else '无可用表区'
        empty = dict(valid=False,cells=[],adopted=False,boxes=[],reason=why)
        return dict(gate=decision,G=empty,R=empty,S=empty)
    x,y,w,h = raw['rect']
    require(min(x,y)>=0 and min(w,h)>=2 and x+w<=raw['width'] and y+h<=raw['height'], '裁片越界')
    require(rgb([r[x:x+w] for r in pixels[y:y+h]])==raw['cropRgb'], '裁片内容不符')
    g,geo = original(pixels,raw)
    r,grid = rescue(pixels,raw['rect'],raw['boxes'],g,geo)
    adjusted,why = subpixel(pixels,grid)
    return dict(gate=decision,G=export(g,geo,geo.get('reason','采纳原轴')),
                R=export(r,grid,grid.get('reason','沿用 G' if geo['adopted'] else '恢复闭合网格')),
                S=export(r,adjusted,why), evidence=dict(G=geo,R=grid,S=adjusted))


def rgb(rows):
    plane = b''.join(rows)
    full = bytearray(len(plane)*3)
    full[::3] = full[1::3] = full[2::3] = plane
    return sha256(full).hexdigest()


if __name__=='__main__':
    mode,png,path,*args = sys.argv[1:]
    auto = read(Path(path))
    data = Path(png).read_bytes()
    require(auto['arm']=='A' and sha256(data).hexdigest()==auto['sha256'], '输入不符')
    pixels = image(data)
    require((auto['width'],auto['height'])==(len(pixels[0]),len(pixels))
            and auto['rgb']==rgb(pixels), '原图不符')
    if mode=='gate':
        dest, = args
        result = gate(pixels,auto)
    elif mode=='predict':
        c,dest = args
        result = predict(pixels,auto,None if c=='-' else read(Path(c)))
    else:
        raise ValueError('仅支持 gate 与 predict')
    save(Path(dest),result)
