"""SLANet 分阶段离线实验入口。"""
import base64
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import HERE, KINDS, build, digest, dotnet, require


def verify(out, key):
    require(digest(out/'build.lock') == key, '构建锁')
    for kind in KINDS:
        names = {line.split('  ')[1] for line in (out/'build.lock').read_text().splitlines()}
        require(all(str(p.relative_to(out)) in names and not p.is_symlink()
                    for p in (out/kind).iterdir()), '未锁定的运行文件')
    for root, name in [(out, 'build.lock'), (HERE, 'research.lock'), (dotnet().parent, 'sdk.lock')]:
        for line in (out/name).read_text().splitlines():
            h, file = line.split('  ')
            require(digest(root/file) == h, file)



def validate(stage, data):
    def numbers(values):
        return isinstance(values, list) and all(type(x) in (float, int) and math.isfinite(x)
                                                and abs(x) <= 1e20 for x in values)

    def box(b):
        return numbers(b) and len(b)==4 and b[2]>=b[0] and b[3]>=b[1]

    keys = {'pre':'width height rgb', 'decode':'width height loc prob', 'match':'lines boxes',
            'html':'lines tokens matched', 'replay':'width height rgb loc prob lines'}
    require(stage in keys and set(data)==set(keys[stage].split()), '阶段或字段')
    if 'width' in data:
        w,h = data['width'],data['height']
        require(all(type(n) is int and 1<=n<=16384 for n in (w,h)), '尺寸')
        if 'rgb' in data:
            require(len(base64.b64decode(data['rgb'],validate=True))==3*w*h, '像素长度')
    if 'loc' in data:
        loc,prob = data['loc'],data['prob']
        require(numbers(loc) and numbers(prob) and 0<len(loc)<=8*4096 and
                len(loc)%8==0 and len(prob)==50*(len(loc)//8), '双头维度或取值')
    if 'lines' in data:
        rows = data['lines']
        require(isinstance(rows,list), '文字行')
        for item in rows:
            require(set(item)=={'id','text','box'} and isinstance(item['text'],str) and
                    (item['id'] is None or isinstance(item['id'],str)) and box(item['box']), '行身份或坐标')
    if stage=='match':
        require(isinstance(data['boxes'],list) and all(map(box,data['boxes'])), '预测框')
    if stage=='html':
        require(isinstance(data['tokens'],list) and all(isinstance(t,str) for t in data['tokens']), '标记')
        require(isinstance(data['matched'],dict), '分配')
        for k,v in data['matched'].items():
            require(re.fullmatch(r'0|[1-9][0-9]*',k) and int(k)<2**31 and isinstance(v,list)
                    and all(type(i) is int and 0<=i<len(rows) for i in v), '引用索引')


def compare(root, stage, data, dest):
    validate(stage,data)
    dest.mkdir()
    src = json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
    (dest/'input.json').write_bytes(src)
    runs = {}
    for kind in KINDS:
        folder = root/kind
        cmd = [str(dotnet()), 'exec', str(folder/'Lab.dll'), stage]
        p = subprocess.run(cmd,input=src,capture_output=True,timeout=30)
        (dest/(kind+'.json')).write_bytes(p.stdout)
        (dest/(kind+'.err')).write_bytes(p.stderr)
        (dest/(kind+'.cmd')).write_text(json.dumps([cmd,p.returncode]))
        p.check_returncode()
        doc = json.loads(p.stdout)
        for k,name in [('sdk','PaddleOcrNet.dll'),('ort','Microsoft.ML.OnnxRuntime.dll'),
                       ('image','EasyImageSharp.dll')]:
            layer = doc['identity'][k]
            require(Path(layer['path'])==folder/name and layer['sha256']==digest(folder/name), '程序集身份')
        require(doc['identity']['trace']==(kind=='trace'),'观测身份')
        runs[kind]=doc
    for kind in KINDS[1:]:
        require(runs[kind]['result']==runs['official']['result'], f'{dest.name} {kind} 原始结果差异')
    return runs['trace']


def reserve(receipts, slot, key):
    require(slot in ('N0000','N1111'), '无此额度')
    first = receipts/'N0000.json'
    if slot=='N1111':
        require((receipts/'N0000.ticket').read_text()==key and
                (receipts/'N0000.ok').read_text().strip()==digest(first), '首槽未核')
    else:
        require(not (receipts/'N1111.ticket').exists(), '不得重开')
    with (receipts/(slot+'.ticket')).open('x') as ticket:
        ticket.write(key)


def identity(image, model):
    require(digest(image)=='9f1461c2ee37f1176e2ecc57c2ad148c0ca915031c4de2e744c7d3ae0c960381', 'PNG 身份')
    require(digest(model)=='d57a942af6a2f57d6a4a0372573c696a2379bf5857c45e2ac69993f3b334514b', '模型身份')


def dispatch(args):
    mode, output, key, *tail = args
    root = Path(output).resolve()
    verify(root,key)
    if mode=='real':
        slot, image, model, receipts, flag = tail
        require(flag=='--opt-in' and slot in ('N0000','N1111'), '未授权')
        receipts=Path(receipts).resolve()
        require(not receipts.is_relative_to(HERE.parent) and receipts.is_dir(), '票据目录')
        identity(Path(image),Path(model))
        reserve(receipts,slot,key)
        os.environ.update(SLANET_TICKET=slot, SLANET_DLL=digest(root/'trace/PaddleOcrNet.dll'))
        exe=str(dotnet())
        os.execv(exe,[exe,'exec',str(root/'trace/Lab.dll'),mode,slot,image,model,flag])
    elif mode=='check':
        require(not tail,'参数')
        print(key)
    else:
        dest=Path(tail[-1]).resolve()
        require(not dest.is_relative_to(HERE.parent),'结果必须在仓外')
        if mode=='test':
            from tests import test
            require(len(tail)==1 and __debug__, '测试参数')
            test(root,key,dest)
        else:
            source,_=tail
            compare(root,mode,json.loads(Path(source).read_bytes(), object_pairs_hook=unique),dest)


def unique(items):
    result = dict(items)
    require(len(result)==len(items), '重复字段')
    return result


def main(args):
    if args[0] == 'build':
        _, cache, output = args
        build(Path(cache).resolve(), Path(output).resolve())
    else:
        dispatch(args)


if __name__ == '__main__':
    os.umask(0o077)
    os.environ.update(GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='', DOTNET_EnableDiagnostics='0',
                      DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='true')
    sys.modules['lab'] = sys.modules[__name__]
    main(sys.argv[1:])
