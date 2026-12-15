"""离线控制，输出目录与正式预测分开。"""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from assign import tokens_for, transfer
from decode import constrained
from geometry import recover
from run import KEY, assemble, grid, local, verify


def rejected(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError('应拒绝')


def structure():
    cells = [[0,0,2,1],[0,1,1,2],[1,1,1,1],[1,2,1,1]]
    tokens = tokens_for(cells,2)
    assert grid(tokens)['cells']==cells
    vocab = [' colspan="2"', ' colspan="3"', ' rowspan="2"']
    t = tokens.index(vocab[0])
    tokens[t] = vocab[1]
    assert not grid(tokens)['valid']
    prob = [0.0]*(50*len(tokens))
    prob[t*50:t*50+2] = [0.25,0.75]
    prob[tokens.index(vocab[2])*50+2] = 1
    result,log = constrained(tokens,vocab,list(range(len(tokens))),prob)
    assert result['cells']==cells and log['edits']==((t,2),)
    prob[t*50] = 0
    assert not constrained(tokens,vocab,list(range(len(tokens))),prob)[0]['valid']
    assert not grid(['<tr>','<td','</tr>'])['valid']
    assert not grid(tokens_for([[0,0,1,1],[0,1,2,1],[1,0,1,2]],2))['valid']


def geometry():
    # 两行三列，第一行前两格合并。全图不放文字，验证不删真空行。
    data = [bytearray([255]*280) for _ in range(180)]
    for y,row in enumerate(data):
        for x in range(len(row)):
            if (18<=x<=261 and min(abs(y-t) for t in [20,90,160])<=1 or
                19<=y<=161 and (min(abs(x-t) for t in [20,180,260])<=1 or
                                y>=90 and abs(x-100)<=1)):
                row[x] = 0
    boxes = [[x-6,y-6,x+6,y+6] for x,y in [(90,45),(210,45),(50,115),(130,115),(210,115)]]
    rect = [10,10,260,160]
    invalid = dict(valid=False,cells=[])
    result,geo = recover(list(map(bytes,data)),rect,boxes,invalid)
    assert geo['adopted'] and result['cells']==[[0,0,1,2],[0,2,1,1],
                                                 [1,0,1,1],[1,1,1,1],[1,2,1,1]]
    assert geo['originalToGrid']==list(range(5))
    for y in range(112,141):
        data[y][99:102] = b'\xff'*3
    fallback,report = recover(list(map(bytes,data)),rect,boxes,invalid)
    assert fallback==invalid and not report['adopted']
    assert report['broken']['direction']=='vertical'
    # 转置成水平断片，验证即使已有合法原判也不擅自重建。
    transposed = [bytes(col) for col in zip(*data)]
    rotated = [[y,x,v,u] for x,y,u,v in boxes]
    prior = grid(tokens_for([[0,0,2,1],[0,1,1,1],[1,1,1,1],[2,0,1,1],[2,1,1,1]],3))
    fallback,report = recover(transposed,[10,10,160,260],rotated,prior)
    assert prior['valid'] and fallback==prior and not report['adopted']
    assert report['broken']['direction']=='horizontal'
    for y in range(112,141):
        data[y][99:102] = bytes(3)
        data[y][179:182] = b'\xff'*3
    for pixels in [list(map(bytes,data)),[b'\xff'*280]*180]:
        fallback,report = recover(pixels,rect,boxes,invalid)
        assert fallback==invalid and not report['adopted']
    return geo,result


def attribution(root,dest):
    geo,g = geometry()
    lines = [dict(id=i,text=t,box=[x,y,x+10,y+8]) for i,t,x,y in
             [('r','同',70,35),('l','同',30,35),('b','<&>',30,60),('x','同',220,35)]]
    source = {'0':[0,1,2,3]}
    kept,moved,log = transfer(lines,source,geo)
    assert kept==source and moved=={'0':[0,1,2],'1':[3]} and log[-1]['M']==1
    rejected(lambda: transfer(lines,{'0':[0],'1':[0]},geo))
    rejected(lambda: local(lines+[lines[0]],[10,10,260,160]))
    assert transfer(lines,source,dict(adopted=False))[:2]==(source,source)
    tokens = tokens_for(g['cells'],2)
    output = assemble(root,dest,tokens,local(lines,[10,10,260,160]),moved)
    assert output['written']==[['l','r','b'],['x'],[],[],[]]
    assert output['values']==['同 同\n<&>','同','','','']
    assert '同 同<br>&lt;&amp;&gt;' in output['html']


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('不可禁用断言')
    root,dest = map(lambda s:Path(s).resolve(),sys.argv[1:])
    if dest.is_relative_to(Path(__file__).resolve().parents[2]):
        raise SystemExit('只写仓外')
    verify(root,KEY)
    structure()
    attribution(root,dest)
    print('跨度及无解、闭合及断线、空行和无框、回映、错派、同文乱序、分隔转义与重复引用均通过')
