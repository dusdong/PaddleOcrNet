"""在冻结原件上做逐阶段离线对照。"""
import base64
import hashlib
import json
import os
import re
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from lab import compare, digest, unique, verify, require
from grid import grid

KEY = 'ee854732bd5ac231d96b1440b39811f4d11a02d152f3667e8395b2ae93a66497'


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def save(path, data):
    with path.open('x') as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, separators=(',',':'))


def head(raw, name, stride):
    layer = raw[name]
    data = base64.b64decode(layer['f32le'],validate=True)
    require(hashlib.sha256(data).hexdigest()==layer['sha256'] and
            layer['shape']==[1,len(data)//(stride*4),stride] and len(data)%(stride*4)==0, name)
    return list(struct.unpack('<%df'%(len(data)//4),data))


def local(lines, rect):
    ids = [l['id'] for l in lines]
    require(all(isinstance(s,str) and s.strip() for s in ids) and len(set(ids))==len(ids),'行身份冲突')
    return [dict(line,box=[x-d for x,d in zip(line['box'],rect[:2]*2,strict=True)]) for line in lines]


def assemble(root, dest, tokens, lines, matched):
    raw = compare(root,'html',dict(tokens=tokens,lines=lines,matched=matched),dest)
    n = sum(e['kind']=='cell' for e in raw['events'])
    assigned = [[lines[i]['id'] for i in matched.get(str(j),[])] for j in range(n)]
    written, values = [[] for _ in range(n)], ['']*n
    for event in raw['events']:
        kind = event['kind']
        if kind == 'write':
            require(event['reason'] is None,'未确认写入来源')
            written[event['cell']].append(event['id'])
            values[event['cell']] += event['text']
        if kind in ('space','break'):
            values[event['cell']] += ' ' if kind=='space' else '\n'
    unused = set(l['id'] for l in lines)-{i for row in written for i in row}
    return dict(matched=assigned,written=written,values=values,html=raw['result']['html'],unused=sorted(unused))


def baseline(png, source, linefile, root, key, dest):
    require(key==KEY,'非审定版本')
    verify(root,key)
    require(not dest.is_relative_to(HERE.parent.parent),'结果须在仓外')
    dest.mkdir()
    raw,lines = read(source),read(linefile)
    require(raw['sdk']=='a2ff40c8-885b-4420-bcb0-71dae75f4867' and raw['inputName']=='x'
            and not raw.get('diagnosticOnly',False), '原 SDK 或张量合同')
    require(raw['input']['shape']==[1,3,488,488] and re.fullmatch('[a-f0-9]{64}',raw['input']['sha256']),
            '输入张量标识')
    for i,k in enumerate(('loc','prob')):
        require(raw[k]['name']==f'save_infer_model/scale_{i}.tmp_0','双头顺序')
    require(raw['status']=='ok' and digest(png)==raw['sha256'],'身份或状态')
    save(dest/'bind.json',dict(png=digest(png),raw=digest(source),lines=digest(linefile),build=key))
    x,y,w,h = raw['rect']
    require(x>=0 and y>=0 and w>0 and h>0 and x+w<=raw['width'] and y+h<=raw['height'],'裁片')
    prob = head(raw,'prob',50)
    data = dict(width=w,height=h,loc=head(raw,'loc',8),prob=prob)
    decode = compare(root,'decode',data,dest/'decode')
    for k in ('tokens','boxes','vocab','td'):
        require(raw[k]==decode['result'][k],k+' 与原件不符')
    steps = [e['value'] for e in decode['events'] if e['kind']=='step']
    mapping = [s['t'] for s in steps if s['best'] not in (0,49)]
    require([raw['vocab'][steps[t]['best']] for t in mapping]==raw['tokens'],'标记步')
    origins = [e['value']['t'] for e in decode['events'] if e['kind']=='box']
    require(origins==[t for t in mapping if raw['vocab'][steps[t]['best']] in raw['td']],'框步')
    a = grid(raw['tokens'])
    save(dest/'A.json',dict(grid=a,steps=mapping,boxSteps=origins,rect=raw['rect']))
    text = {}
    if lines:
        inputs = local(lines,raw['rect'])
        matched = compare(root,'match',dict(lines=inputs,boxes=raw['boxes']),dest/'match')['result']['matched']
        arm = assemble(root,dest/'original',raw['tokens'],inputs,matched)
        save(dest/'original.json',arm)
        if a['valid']:
            require(len(arm['values'])==len(a['cells']),'闭合数')
            text['A'] = arm
    return raw,lines,a,text,mapping,prob


def run(png, source, linefile, root, key, dest):
    from decode import constrained
    from geometry import image, recover
    from assign import tokens_for, transfer

    raw,lines,a,text,steps,prob = baseline(png,source,linefile,root,key,dest)
    pixels = image(png.read_bytes())
    x,y,w,h = raw['rect']
    require((len(pixels),len(pixels[0]))==(raw['height'],raw['width']),'图像尺寸')
    for data,field in [(pixels,'rgb'),([row[x:x+w] for row in pixels[y:y+h]],'cropRgb')]:
        rgb = b''.join(data)
        block = bytearray(len(rgb)*3)
        block[::3] = block[1::3] = block[2::3] = rgb
        require(hashlib.sha256(block).hexdigest()==raw[field],field)
    d,log = constrained(raw['tokens'],raw['vocab'],steps,prob)
    save(dest/'D.json',log)
    g,geo = recover(pixels,raw['rect'],raw['boxes'],d)
    save(dest/'geometry.json',geo)
    if lines and g['valid']:
        inputs = local(lines,raw['rect'])
        matched = read(dest/'match/trace.json')['result']['matched']
        carried,moved,evidence = transfer(lines,matched,geo)
        save(dest/'movement.json',evidence)
        tags = tokens_for(g['cells'],len(g['widths'])) if geo['adopted'] else log.get('tokens',raw['tokens'])
        require(grid(tags)['cells']==g['cells'],'恢复标签顺序')
        for arm,refs in [('G',carried),('M',moved)]:
            text[arm] = assemble(root,dest/arm,tags,inputs,refs)
    save(dest/'result.json',dict(A=a,D=d,G=g,text=text))


if __name__=='__main__':
    os.umask(0o077)
    img,src,lines,build,key,out = sys.argv[1:]
    run(*(Path(p).resolve() for p in (img,src,lines,build)),key,Path(out).resolve())
