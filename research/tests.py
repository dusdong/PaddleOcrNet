"""离线向量直接调用 SDK，预期值手写，不复制模型后处理算法。"""
import base64
import struct
from lab import compare, validate, verify, reserve, identity


def reject(call):
    try:
        call()
    except (ValueError, FileExistsError, FileNotFoundError):
        return
    raise AssertionError('错误输入被接受')


def test(root, key, out):
    out.mkdir()

    def run(stage, data, name=None):
        return compare(root,stage,data,out/(name or stage))

    size = dict(width=7,height=3)
    image = dict(**size,rgb=base64.b64encode(bytes([255,0,127])*21).decode())
    prep = run('pre',image)
    assert prep['events']==[{'kind':'resize','value':[488,209]}]
    raw = base64.b64decode(prep['result']['tensor']['f32le'])
    plane = 488**2
    assert len(raw)==plane*12
    for i,value in enumerate([2.24891,-2.03571,0.40906]):
        assert abs(struct.unpack_from('<f',raw,i*plane*4)[0]-value)<0.001
        assert not any(raw[(i*plane+209*488)*4:(i+1)*plane*4])

    # 第零步 eos 跳过，后续 eos 终止，尾部故意多放一个 td。
    winners=[49,0,5,7,10,8,9,48,6,49,48]
    prob=[0.0]*(50*len(winners))
    for t,k in enumerate(winners):
        prob[t*50+k]=0.9
    loc=[0.0]*(8*len(winners))
    loc[24:32]=[-1,-1,0.5,0,0.5,1,0,1]
    loc[56:64]=[0.5,0,2,0,2,1,0.5,1]
    heads=dict(**size,loc=loc,prob=prob)
    decoded=run('decode',heads)
    tokens=['<tr>','<td',' colspan="2"','>','</td>','<td></td>','</tr>']
    boxes=[[0,0,3.5,3],[3.5,0,7,3]]
    assert decoded['result']['tokens']==tokens and decoded['result']['boxes']==boxes
    events=decoded['events']
    assert [(x['value']['t'],x['value']['best']) for x in events if x['kind']=='step']==list(enumerate(winners[:-1]))
    assert [x['value']['t'] for x in events if x['kind']=='box']==[3,7]
    assert [x['value']['minX'] for x in events if x['kind']=='scaled']==[-7,3.5]

    # 用相同前缀逐步调用三个真实解码器，原件不带内部观测点。
    for n, (nt,nb) in enumerate([(0,0),(0,0),(1,0),(2,1),(3,1),(4,1),
                                 (5,1),(6,2),(7,2),(7,2)],1):
        d=run('decode',dict(**size,loc=loc[:8*n],prob=prob[:50*n]),f'prefix-{n}')
        assert d['result']['tokens']==tokens[:nt] and d['result']['boxes']==boxes[:nb]

    def line(id,text,x,y):
        return dict(id=id,text=text,box=[x,y,x+1,y+1])

    rows=[line('c','同',0,2),line('b','<&>😀',2,0),line('a','同',0,0),
          line('d','同',5,0),line('e','',1,1),line('f',' ',5,2)]
    match=run('match',dict(lines=rows,boxes=boxes))
    refs={'0':[0,1,2],'1':[3,5]}
    assert match['result']==dict(matched=refs,unassigned=[4])
    assert [e['value']['index'] for e in match['events']]==[0,1,2,3,5]
    html=run('html',dict(lines=rows,tokens=tokens,matched=refs))
    joined=run('replay',image|heads|dict(lines=rows))
    for d in (prep,decoded,match,html):
        assert all(joined['result'][k]==v for k,v in d['result'].items())
    emitted=html['result']['html']
    assert emitted=='<html><body><table><tr><td colspan="2">同 &lt;&amp;&gt;😀<br>同</td><td>同<br> </td></tr></table></body></html>'
    writes=[e for e in html['events'] if e['kind']=='write']
    assert [e['id'] for e in writes]==list('abcdf') and all(e['reason'] is None for e in writes)
    for e in html['events']:
        if 'start' in e:
            part=emitted.encode('utf-16-le')[2*e['start']:2*e['end']].decode('utf-16-le')
            assert part==e.get('escaped',e.get('separator'))
    assert [e['separator'] for e in html['events'] if 'separator' in e]==[' ','<br>','<br>']
    assert run('match',dict(lines=rows,boxes=[]),'no-box')['result']['unassigned']==list(range(6))
    tie=run('match',dict(lines=[line('x','同',20,20)],boxes=[boxes[0]]*2),'tie')
    assert tie['result']['matched']=={'0':[0]}
    zero=run('match',dict(lines=[line('x','同',20,20)],boxes=boxes),'zero')
    assert zero['result']['matched']=={'1':[0]}
    orphan=run('html',dict(lines=rows,tokens=['<td></td>'],matched={'1':[2]}),'orphan')
    assert orphan['result']['matched']=={'1':[2]}
    assert not any(x['kind']=='write' for x in orphan['events'])
    conflict=run('html',dict(lines=[line(i,'同',0,0) for i in ('a','b',None,'x','x')],
        tokens=['<td></td>']*7,matched={str(i):[n] for i,n in enumerate([1,0,2,3,4,0])}),'conflict')
    evidence=[(x['index'],x['reason']) for x in conflict['events'] if x['kind']=='write']
    assert evidence==[(1,None),(0,'reuse'),(2,'missing'),(3,'conflict'),(4,'conflict'),(0,'reuse')]
    assert conflict['result']['html'].endswith('<td></td></table></body></html>')

    reject(lambda: validate('pre',image|{'rgb':''}))
    reject(lambda: validate('decode',heads|{'prob':prob[:-1]}))
    reject(lambda: validate('decode',heads|{'loc':[float('nan')]*len(loc)}))
    reject(lambda: validate('html',dict(lines=rows,tokens=tokens,matched={'0':[6]})))
    reject(lambda: verify(root,'0'*64))
    reject(lambda: identity(root/'build.lock',root/'build.lock'))
    reject(lambda: reserve(out,'bad',key))
    reject(lambda: reserve(out,'N1111',key))
    reserve(out,'N0000',key)
    reject(lambda: reserve(out,'N0000',key))
    reject(lambda: reserve(out,'N1111',key))
    from build import digest
    (out/'N0000.json').write_text('{}')
    (out/'N0000.ok').write_text(digest(out/'N0000.json'))
    reserve(out,'N1111',key)
    reject(lambda: reserve(out,'N1111',key))
    print('三方阶段、串接、追踪和拒绝检查通过，未创建模型会话。')
