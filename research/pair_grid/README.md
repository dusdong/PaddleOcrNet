# 双段短界与投影单列字迹复核

沿用 [witness_grid](../witness_grid/README.md) 的筛查、表区、调用和交付条件。原筛查和整组预测分别封存。入口只读原件，不访问真值，不运行模型。无补检时 C 传 `-`。输出须为新路径。

```sh
rtk proxy python3 -I -B research/pair_grid/tests.py -v
rtk proxy python3 -I -B research/pair_grid/run.py filter PNG VIEW OUT
rtk proxy python3 -I -B research/pair_grid/run.py predict PNG A C OUT
```

| 步骤 | 采纳条件 |
|---|---|
| paired | 原平行网格已采纳，早期出现多条轨迹。由原图重新核实唯一双段短界、四个端点和其余实边。逐条复核同一批支撑行上的竞争笔画，消列后必须复得原格 |
| aligned | 原网格有效但未采纳。唯一稀疏轴与双段线带中心仅差半像素，序号、支撑行和其余初测轴一致。独立重取整图实线，按实测中心交付 |
| isolated | 仅一条投影单列字迹。复取原图主笔、内笔和上下邻笔，核对同格归属、原试算和消列复原。外框四边连续，转角须共享实墨或端截面黑点正交相邻 |
| adjusted | 只对 isolated 新增投影格重估线心，须保持格位且原图双向留样偏差都下降 |

每步保留同名结果、Pixel 判定和 evidence。拒改原样继承。半像素只用于核对初测线索，精确框仍按原图零偏差评分。当前研究限合成表，不代表实拍质量。
