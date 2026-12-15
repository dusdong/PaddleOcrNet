# 原 J 的局部恢复回放

新增入口 `replay_grid.run.replay(rows, auto, extra, result, mode)` 只接收原图灰度行、同次 A 和可选 C 的结构观察、原 [pair_grid](../pair_grid/README.md) 预测及模式。沿用旧筛查和交付范围。模式可取 `double`、`single`、`side` 或 `combined`，组合依次调用前三步，采纳后不得改写。拒改原样返回输入交付对象。每步记录 `accepted`、`reason` 和 `trial`，只有 `delivered` 参与评分。

- 双段路径从原图独立提取完整实边和交点，复核初测稀疏轴、原行、两段及四端。原结构必须无效。
- 单段路径要求此前消歧后恰有同一实段。逐行复核每条额外轴的孤立偏心短帽和同格对齐邻笔。
- 投影路径复取原窗和扩窗，要求分离侧笔有逐行分叉，跨轴主笔和独立内笔成立。只清理副本，复用原横迹复核的四处上限。确认同一合并格、原轴、真实端点及外框，原有采纳格须可消列复原。

在维护仓根目录运行人工反例和单页回放。PNG、A、C 与 J 各指向同次输入，未补检时 C 取 `-`。输出路径须为新文件。命令不读取真值，不调用模型。

```sh
rtk proxy python3 -I -B research/pair_grid/tests.py -v
rtk proxy python3 -I -B research/replay_grid/tests.py -v
rtk proxy python3 -I -B - "$PNG" "$A" "$C" "$J" "$MODE" "$OUT" <<'PY'
from hashlib import sha256
from pathlib import Path
import sys
sys.path.insert(0,str(Path('research').resolve()))
from replay_grid.run import old, replay
png,a,c,j,mode,dest=sys.argv[1:]
data=Path(png).read_bytes()
rows=old.image(data)
auto=old.read(Path(a))
extra=None if c=='-' else old.read(Path(c))
previous=old.read(Path(j))
assert auto['arm']=='A' and sha256(data).hexdigest()==auto['sha256']
assert old.rgb(rows)==auto['rgb'] and previous['gate']['accepted']==bool(extra)
if extra:
    assert extra['arm']=='C' and extra['sha256']==auto['sha256']
    assert extra['rect']==previous['gate']['rect']
for item in (auto,extra):
    if item and item['rect']:
        x,y,w,h=item['rect']
        assert old.rgb([row[x:x+w] for row in rows[y:y+h]])==item['cropRgb']
old.save(Path(dest),replay(rows,auto,extra,previous,mode))
PY
```

批量回放时，原图、A、可选的 C 和 J 必须来自同一次输入。已有封存的 J 时直接使用，否则从同次输入的旧预测逐阶段复算 J。所有组沿用原筛查，真值仅用于独立评分。本轮没有新盲验或产品接入。
