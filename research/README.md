# SLANet 2.0.4 离线研究

用三份隔离程序集回答两个问题。给定同一裁片和双头，SDK 会解出什么结构和局部预测框？给定相同文字行，哪些对象被分给哪个格，又以什么顺序实际写入 HTML？本目录不参与正式库构建，不恢复或依赖仓库测试目录。

## 无模型运行

在维护仓根使用 Python 3.11+ 和本地 .NET SDK 10.0.404。需要 net10.0 的 Core、AspNetCore 引用包和运行时 10.0.16，当前依赖锁限定 macOS arm64。CACHE 指向只读 NuGet 全局包目录，依赖见 [dependencies.sha256](dependencies.sha256)。不还原包、不下载模型。OUT 设为仓外全新绝对路径，以下命令只写私有目录。

```sh
umask 077
mkdir "$OUT" && mkdir "$OUT/home" "$OUT/tmp"
export HOME="$OUT/home" DOTNET_CLI_HOME="$OUT/home" TMPDIR="$OUT/tmp"
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_EnableDiagnostics=0
export GIT_NO_LAZY_FETCH=1 GIT_ALLOW_PROTOCOL=
python3 -I -B research/lab.py build "$CACHE" "$OUT/build"
K=$(shasum -a 256 "$OUT/build/build.lock" | awk '{print $1}')
python3 -I -B research/lab.py check "$OUT/build" "$K"
python3 -I -B research/lab.py test "$OUT/build" "$K" "$OUT/tests"
```

构建从维护仓本地对象 `eab3e3035a82281d63ca089a531d86056d1a1a25` 提取 `src/PaddleOcrNet`，逐件校验 Git 对象。缺件即停。官方发行包和内部 net10.0 DLL 分别核摘要，与缓存 DLL 比对。构建实际命令在 commands.json，独立目录复建后比较 build.lock。锁包含源码、引用和工具摘要、插桩差异 observed.diff 与执行文件。绝对命令记录随输出位置变化，单独留存。核验时 K 须来自可信记录，不能从待核文件本身重算代替。

每次人工调用各开三个进程，official 取包内 DLL，clean 取未改历史源码，trace 仅在历史源码中加旁路记录。后两者用 Global.cs 补项目隐式引用和程序集属性。不是发布构建。三方均经反射调用实际方法，先核加载路径、摘要和原始结果，再查记录。官方 DLL 的构造函数多一个 contentNormalizedBoxes 参数，SLANet_plus 取 false，坐标按补齐画布缩放。历史源码只提供三参构造并用相同比例缩放两轴。人工 Decode 仅初始化解码所需字段，不建会话。通过只说明所测输入可比，不能推定全库等价。

## 单独调用与串接

test 在各子目录保留 input.json、三方原始输出、命令、退出码和错误。可直接选一份输入，修改后送入相同的入口。结果目录须为新路径。首次差异立即返回非零，保留已执行的输出。

```sh
python3 -I -B research/lab.py replay "$OUT/build" "$K" "$OUT/tests/replay/input.json" "$OUT/replayed"
```

以 UTF-8 JSON 对象注入下列字段，字段名严格区分大小写。模式可替换 replay。

| 模式 | 输入 | 输出与单位 |
|---|---|---|
| pre | width、height 是正整数。rgb 是行主序 RGB24 原字节的 Base64 | 原尺寸见输入。resize 为有效宽高，tensor 为右下补零的 1×3×488×488 CHW，f32le 为小端 float32 字节的 Base64 |
| decode | width、height 和按步展开的 loc、prob 数组，分别为 8T、50T 个有限数，1 ≤ T ≤ 4096 | 真实 BuildVocab 的词表、实际序列和裁片局部 xyxy。trace 每步记胜者、标记与框序、缩放和夹界，前缀测试核三方生效步 |
| match | boxes 为局部 xyxy 列表，lines 为有序文字行数组 | matched 按预测框序号列出行下标，unassigned 列出未分配行。空串跳过，纯空白仍可能分配 |
| html | tokens 为原标签数组，lines 同上，matched 为十进制格序号字符串到行下标数组的对象 | 原始 HTML 与 trace 写入事件。空格、换行各自记录 |
| replay | pre 和 decode 的输入合并，再给 lines | 串接预处理、注入双头、匹配和拼装。双头由调用者提供，不从图像推理 |

每行包含 id、text 和 box。id 为来源字符串或 null，text 为原文。box 为裁片左上原点、向右向下的 [左,上,右,下]，与 boxes 同帧，不回映整页。格、行和步序从零开始。匹配使用真实对象引用，不能把预测框当整格框，也不能由分配推出归属正确。

trace 的 match 记录实际分配，cell 对应闭合 td 的次序，write 对应 Append 后实写范围。start 含、end 不含，按 UTF-16 计数。space 和 break 是合成分隔符。按原对象下标关联同文异行。来源缺失、冲突、重复写入分别标 missing、conflict、reuse，未确认时仍保留实写。已分配但没有对应闭合格的行不会产生 write。无匹配不制造来源。

## 单独授权的结构前向

默认命令绝不启动前向。只有复审过 K、原图、模型、基线和总预算后，才可在外层看护下运行以下单槽命令。仅支持既有 p62-03 合成 PNG、SLANet_plus、ORT 1.27.0 CPU 2/1。N0000 和 N1111 的 [x,y,宽,高] 分别是 [65,61,698,469]、[67,62,696,468]，右下开区间。

```sh
python3 -I -B research/lab.py real "$OUT/build" "$K" "$SLOT" "$PNG" "$MODEL" "$RECEIPTS" --opt-in
```

同一轮必须共用唯一私有 RECEIPTS 目录。外层先保留每槽 stdout 为该目录下的 `$SLOT.json`，另存完整 stderr 和进程退出记录。入口核身份并排他创建 ticket，随后原进程切换到 trace。仅在首槽成功且逐项核对原图、裁片、输入、双头名称形状和原始字节、解码标记与框后，外层才将首槽 JSON 文件的 SHA-256 单行写入 N0000.ok，允许第二槽。严禁直接调用内部 DLL、换目录重开、预热或重试。票据只防同目录重复运行，不替代授权、基线核对及跨目录预算。

外层须限制两槽串行合计 120 秒、进程组采样峰值 4 GiB，记录 sla-session、sla-run、sla-completed 及告警。任何超限或分歧立即停止，保留现场。两次只测结构，不推理文字、不调用 HTTP。原有结构错误也应复现，不能以吻合基线声称质量改善。
