"""只从本仓固定对象和本地缓存构建三个隔离目录。"""
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
REV = 'eab3e3035a82281d63ca089a531d86056d1a1a25'
TREE = '677939cdbbc3be5a4adf7d8589b8e23899bc6beb'
KINDS = ('official', 'clean', 'trace')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def dotnet():
    return Path(shutil.which('dotnet')).resolve()


def lock(root, paths):
    return ''.join(f'{digest(p)}  {p.relative_to(root)}\n' for p in sorted(paths))


def instrument(source):
    # 仅插入记录点，保持循环、匹配、排序、夹界和拼装原样。
    changes = [
        ('internal sealed class SlanetTableRecognizer : ITableRecognizer\n{',
         'internal static Action<string, object>? Observe;'),
        ('int resizeH = Math.Max(1, Math.Min(inputSize, (int)(ratio * origH)));',
         'Observe?.Invoke("resize", new[] { resizeW, resizeH });'),
        ('if (t > 0 && best == _endIdx)',
         'Observe?.Invoke("step", new { t, best, bestVal, tokenIndex = tokens.Count, boxIndex = boxes.Count });'),
        ('minX = Math.Clamp(minX, 0f, origW);',
         'Observe?.Invoke("scaled", new { t, minX, minY, maxX, maxY });'),
        ('boxes.Add(new[] { minX, minY, maxX, maxY });',
         'Observe?.Invoke("box", new { t, index = boxes.Count - 1, xyxy = boxes[^1] });'),
        ('cellLines.Add(line);', 'Observe?.Invoke("match", (bestCell, line));'),
        ('AppendCellText(sb, matched, tdIndex);',
         'Observe?.Invoke("cell", new { tdIndex, offset = sb.Length });'),
        ('sb.Append("<br>");', 'Observe?.Invoke("break", (cellIndex, sb.Length));'),
        ("sb.Append(' ');", 'Observe?.Invoke("space", (cellIndex, sb.Length));'),
        ('sb.Append(HtmlEscape(row[i].Text));',
         'Observe?.Invoke("write", (cellIndex, row[i], sb.Length));'),
    ]
    for anchor, code in changes:
        require(source.count(anchor) == 1, anchor)
        before = anchor.startswith(('if (', 'minX', 'AppendCellText'))
        indent = ' ' * (len(source[:source.index(anchor)].split('\n')[-1]) if not anchor.endswith('{') else 4)
        pair = (code, anchor) if before else (anchor, code)
        source = source.replace(anchor, ('\n' + indent).join(pair))
    return source


def extract(out):
    def git(*args):
        return subprocess.check_output(['git', '--no-lazy-fetch', '--no-optional-locks', *args],
                                       cwd=HERE.parent)
    require(git('rev-parse', REV + ':src/PaddleOcrNet').decode().strip() == TREE, '历史树')
    listing = git('ls-tree', '-r', REV, '--', 'src/PaddleOcrNet')
    (out/'tree.txt').write_bytes(listing)
    for line in listing.decode().splitlines():
        head, name = line.split('\t')
        blob = head.split()[2]
        data = git('cat-file', 'blob', blob)
        require(hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest() == blob, name)
        p = out/'source'/Path(name).relative_to('src/PaddleOcrNet')
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    target = out/'source/Structure/Table/SlanetTableRecognizer.cs'
    original = target.read_text()
    observed = instrument(original)
    (out/'observed.cs').write_text(observed)
    diff = difflib.unified_diff(original.splitlines(True), observed.splitlines(True),
                                'SlanetTableRecognizer.cs', 'observed.cs')
    (out/'observed.diff').write_text(''.join(diff))
    return target


def build(cache, out):
    require(not out.is_relative_to(HERE.parent), '输出必须在仓外')
    require(not any(',' in str(x) for x in (HERE, out)), 'pathmap 路径不能含逗号')
    out.mkdir()
    deps = {}
    pins = HERE/'dependencies.sha256'
    for line in pins.read_text().splitlines():
        h, name = line.split('  ')
        p = cache/name
        require(digest(p) == h, name)
        deps[p.name] = p
    with zipfile.ZipFile(deps.pop('paddleocrnet.2.0.4.nupkg')) as z:
        require(z.read('lib/net10.0/PaddleOcrNet.dll') == deps['PaddleOcrNet.dll'].read_bytes(), '包内 DLL')
    target = extract(out)
    sdk = dotnet().parent
    compiler = sdk/'sdk/10.0.404/Roslyn/bincore/csc.dll'
    core, asp = [sdk/'packs'/f'Microsoft.{name}.App.Ref/10.0.16/ref/net10.0'
                 for name in ('NETCore', 'AspNetCore')]
    refs = sorted(core.glob('*.dll')) + sorted(asp.glob('Microsoft.Extensions.*.dll'))
    require(core.exists() and asp.exists(), '引用包')
    generators = [core.parents[1]/'analyzers/dotnet/cs'/n for n in
                  ('System.Text.Json.SourceGeneration.dll', 'System.Text.RegularExpressions.Generator.dll')]
    runtime = [p for pack in ('Microsoft.NETCore.App','Microsoft.AspNetCore.App')
               for p in (sdk/'shared'/pack/'10.0.16').iterdir() if p.suffix in ('.dll','.dylib')]
    (out/'sdk.lock').write_text(lock(sdk, [dotnet(), compiler, *refs, *generators, *runtime]))
    recipe = []
    for kind in KINDS:
        dest = out/kind
        dest.mkdir()
        for name, path in deps.items():
            if kind == 'official' or name != 'PaddleOcrNet.dll':
                shutil.copyfile(path, dest/name)
        def compile_cs(output, sources, mode, libraries):
            cmd = [str(dotnet()), 'exec', str(compiler), '-noconfig', '-nostdlib+', '-nologo',
                   f'-pathmap:{out}=/build,{HERE}=/lab', '-optimize+', '-deterministic+', '-langversion:14', '-target:'+mode,
                   '-out:'+output, *['-r:'+str(x) for x in [*refs, *libraries]], *sources]
            recipe.append(cmd)
            (out/'commands.json').write_text(json.dumps(recipe, ensure_ascii=False, indent=2))
            subprocess.run(cmd, cwd=dest, check=True)
        libs = sorted(p.name for p in dest.glob('*.dll') if p.name != 'PaddleOcrNet.dll')
        if kind != 'official':
            units = ['../observed.cs' if kind == 'trace' and p == target else '../'+str(p.relative_to(out))
                     for p in sorted((out/'source').rglob('*.cs'))]
            compile_cs('PaddleOcrNet.dll', ['-nullable:enable', *['-analyzer:'+str(a) for a in generators], *units, str(HERE/'Global.cs')], 'library', libs)
        compile_cs('Lab.dll', [str(HERE/'Lab.cs')], 'exe', libs+['PaddleOcrNet.dll'])
        runtime = {'tfm':'net10.0', 'rollForward':'Disable',
                   'framework':{'name':'Microsoft.AspNetCore.App', 'version':'10.0.16'}}
        (dest/'Lab.runtimeconfig.json').write_text(json.dumps({'runtimeOptions':runtime}))
    (out/'research.lock').write_text(lock(HERE, [HERE/n for n in
        ('Global.cs','Lab.cs','build.py','lab.py','tests.py','dependencies.sha256')]))
    (out/'build.lock').write_text(lock(out, [p for p in out.rglob('*') if p.is_file() and p.name!='commands.json']))
    print(digest(out/'build.lock'))
