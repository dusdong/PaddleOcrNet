using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.Json;
using EasyImageSharp;
using EasyImageSharp.PixelFormats;
using EasyImageSharp.Processing;
using Microsoft.ML.OnnxRuntime;
using Microsoft.ML.OnnxRuntime.Tensors;
using PaddleOcrNet.Models;
using Doc = System.Collections.Generic.Dictionary<string, object>;
using RGB = EasyImageSharp.Image<EasyImageSharp.PixelFormats.Rgb24>;

/// <summary>每进程隔离一个 SDK 和一个请求，除显式实测外不建会话。</summary>
internal static class Lab
{
    static readonly Assembly Sdk = typeof(OcrLine).Assembly;
    static Type TypeOf(string name) => Sdk.GetType("PaddleOcrNet." + name, true);
    static readonly Type Table = TypeOf("Structure.Table.SlanetTableRecognizer");
    const BindingFlags All = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance;
    static MethodInfo Method(Type type, string name) => type.GetMethods(All).Single(m => m.Name == name);
    static object Call(string method, params object[] args) => Method(Table, method).Invoke(null, args);
    static FieldInfo Field(string name) => Table.GetField("_" + name, All) ?? throw new MissingFieldException(name);
    static string Hash(ReadOnlySpan<byte> data) => Convert.ToHexStringLower(SHA256.HashData(data));
    static void Check(bool ok, string message)
    {
        if (!ok) throw new InvalidDataException(message);
    }

    static readonly Doc Result = new();
    static readonly List<object> Events = new();
    static readonly List<OcrLine> Lines = new();
    static readonly Dictionary<OcrLine,int> Index = new(ReferenceEqualityComparer.Instance);
    static readonly List<(string Kind, object Value)> Writes = new();

    static object Identity(Assembly assembly)
    {
        var path = assembly.Location;
        Check(Path.GetDirectoryName(path) == Path.TrimEndingDirectorySeparator(AppContext.BaseDirectory), "加载路径");
        return new { path, sha256 = Hash(File.ReadAllBytes(path)), assembly.FullName, assembly.ManifestModule.ModuleVersionId };
    }

    static object Head(Tensor<float> t, string name)
    {
        var data = t.ToArray();
        Check(data.All(float.IsFinite), "非有限数");
        var bytes = MemoryMarshal.AsBytes(data.AsSpan());
        return new { name, shape = t.Dimensions.ToArray(), sha256 = Hash(bytes), f32le = Convert.ToBase64String(bytes) };
    }

    static string Raster(RGB image)
    {
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        image.ProcessPixelRows(rows => {
            for (int y = 0; y < image.Height; y++) hash.AppendData(MemoryMarshal.AsBytes(rows.GetRowSpan(y)));
        });
        return Convert.ToHexStringLower(hash.GetHashAndReset());
    }

    static DenseTensor<float> Preprocess(RGB crop, out float ratio)
    {
        object[] args = { crop, 488, 0, 0, 0f };
        var x = (DenseTensor<float>)Call("Preprocess", args);
        ratio = (float)args[4];
        Result["cropRgb"] = Raster(crop);
        Result["ratio"] = ratio;
        Result["scale"] = 488f / ratio;
        var r = ratio;
        Result["resize"] = new[] { (int)args[2], (int)args[3] }.Select(n => Math.Clamp((int)(r*n), 1, 488)).ToArray();
        Result["input"] = new { shape = x.Dimensions.ToArray(), sha256 = Hash(MemoryMarshal.AsBytes(x.Buffer.Span)) };
        return x;
    }

    // 注入双头时只初始化 Decode 读取的字段。词表由实际 SDK 构造。
    static object Decoder()
    {
        var target = RuntimeHelpers.GetUninitializedObject(Table);
        var vocab = (IReadOnlyList<string>)Call("BuildVocab", (object)Array.Empty<string>());
        Check(vocab.Count == 50, "词表");
        Field("inputSize").SetValue(target, 488);
        Field("structureVocab").SetValue(target, vocab);
        Field("begIdx").SetValue(target, 0);
        Field("endIdx").SetValue(target, vocab.Count-1);
        Table.GetField("_contentNormalizedBoxes", All)?.SetValue(target, false);
        return target;
    }

    static (List<string>, List<float[]>) Decode(object decoder, Tensor<float> loc,
        Tensor<float> prob, int w, int h, float ratio)
    {
        var t = loc.Dimensions[1];
        Check(t > 0 && loc.Dimensions.SequenceEqual(new[]{1,t,8}) &&
              prob.Dimensions.SequenceEqual(new[]{1,t,50}), "双头维度");
        var pair = ((List<string>,List<float[]>))Method(Table,"Decode").Invoke(decoder,
            new object[]{loc, prob, w, h, ratio});
        Result["tokens"] = pair.Item1;
        Result["boxes"] = pair.Item2;
        Result["vocab"] = Field("structureVocab").GetValue(decoder);
        Result["td"] = Table.GetField("TdTokens", All).GetValue(null);
        return pair;
    }

    static void Observe(string kind, object value)
    {
        if (kind == "match")
        {
            var (cell,line) = ((int,OcrLine))value;
            value = new { cell, index = Index[line] };
        }
        if (kind is "space" or "break" or "write" or "cell") Writes.Add((kind,value));
        else Events.Add(new { kind, value });
    }

    // 插桩在实际 Append 前后给出 UTF-16 偏移，绝不在最终文本里搜索片段。
    static void ReadWrites(string html, string[] ids)
    {
        int previous = 0;
        foreach (var (kind,value) in Writes)
        {
            if (kind == "cell")
            {
                previous = (int)value.GetType().GetProperty("offset").GetValue(value);
                Events.Add(new { kind, value });
                continue;
            }
            if (kind == "write")
            {
                var (cell,line,end) = ((int,OcrLine,int))value;
                int index = Index[line];
                var id = ids[index];
                string reason = string.IsNullOrWhiteSpace(id) ? "missing" :
                    ids.Count(x => x == id) > 1 ? "conflict" :
                    Writes.Count(x => x.Kind == "write" &&
                        ReferenceEquals((((int,OcrLine,int))x.Value).Item2,line)) > 1 ? "reuse" : null;
                Events.Add(new { kind, cell, index, id, reason, line.Text, line.BoundingBox,
                    start = previous, end, escaped = html[previous..end] });
                previous = end;
            }
            else
            {
                var (cell,end) = ((int,int))value;
                Events.Add(new { kind, cell, start = previous, end, separator = html[previous..end] });
                previous = end;
            }
        }
    }

    static void Artificial(string stage, JsonElement data)
    {
        T Get<T>(string key) => data.GetProperty(key).Deserialize<T>();
        List<string> tokens = new();
        List<float[]> boxes = new();
        if (stage is "pre" or "decode" or "replay")
        {
            int w = Get<int>("width"), h = Get<int>("height");
            float ratio = 488f / Math.Max(w,h);
            if (stage != "decode")
            {
                using var crop = Image.LoadPixelData<Rgb24>(Get<byte[]>("rgb"),w,h);
                Result["tensor"] = Head(Preprocess(crop,out ratio),"x");
                if (stage == "pre") return;
            }
            var loc = Get<float[]>("loc");
            var prob = Get<float[]>("prob");
            int steps = loc.Length / 8;
            (tokens,boxes) = Decode(Decoder(),new DenseTensor<float>(loc,new[]{1,steps,8}),
                new DenseTensor<float>(prob,new[]{1,steps,50}),w,h,ratio);
            if (stage == "decode") return;
        }
        var ids = new List<string>();
        foreach (var item in data.GetProperty("lines").EnumerateArray())
        {
            var b = item.GetProperty("box").Deserialize<double[]>();
            var line = new OcrLine { Text = item.GetProperty("text").GetString(),
                BoundingBox = new OcrBoundingBox(b[0],b[1],b[2],b[3]) };
            ids.Add(item.GetProperty("id").GetString());
            Index.Add(line,Lines.Count);
            Lines.Add(line);
        }
        Dictionary<int,List<OcrLine>> matched;
        if (stage == "html")
        {
            tokens = Get<List<string>>("tokens");
            matched = Get<Dictionary<int,int[]>>("matched").ToDictionary(k => k.Key,
                k => k.Value.Select(i => Lines[i]).ToList());
        }
        else
        {
            if (stage == "match") boxes = Get<List<float[]>>("boxes");
            matched = (Dictionary<int,List<OcrLine>>)Call("MatchOcrToCells",boxes,Lines);
        }
        var refs = matched.ToDictionary(k => k.Key,k => k.Value.Select(line => Index[line]).ToArray());
        Result["matched"] = refs;
        Result["unassigned"] = Enumerable.Range(0,Lines.Count).Except(refs.Values.SelectMany(x=>x)).ToArray();
        if (stage == "match") return;
        string html = (string)Call("BuildHtml",tokens,matched);
        Result["html"] = html;
        ReadWrites(html,ids.ToArray());
    }

    [DllImport("libSystem.dylib")]
    static extern uint _dyld_image_count();

    [DllImport("libSystem.dylib")]
    static extern IntPtr _dyld_get_image_name(uint index);

    // 在会话创建前核验 macOS 动态加载器实际映射的原生文件。
    static object NativeIdentity()
    {
        string path = Enumerable.Range(0, checked((int)_dyld_image_count()))
            .Select(i => Marshal.PtrToStringUTF8(_dyld_get_image_name((uint)i)))
            .Single(p => Path.GetFileName(p)=="libonnxruntime.dylib");
        string sha256 = Hash(File.ReadAllBytes(path));
        Check(path==Path.Combine(AppContext.BaseDirectory,"libonnxruntime.dylib") &&
              sha256=="e96565bc1139fd136327c449b11d210da79acbe2aed53d959224815b4e448fac","原生 ORT");
        return new {path,sha256};
    }

    static SessionOptions Cpu()
    {
        var settings = TypeOf("Internal.PaddleEngineOptions");
        var options = Activator.CreateInstance(settings);
        settings.GetProperty("IntraOpNumThreads").SetValue(options,2);
        settings.GetProperty("InterOpNumThreads").SetValue(options,1);
        var create = Method(TypeOf("Internal.ExecutionProviderResolver"),"BuildSessionOptions");
        var cpu = Enum.Parse(create.GetParameters()[0].ParameterType,"Cpu");
        var result = (SessionOptions)create.Invoke(null,new object[]{cpu,options,null,false});
        Check(result.IntraOpNumThreads==2 && result.InterOpNumThreads==1,"CPU 线程");
        Result["native"]=NativeIdentity();
        return result;
    }

    static void Real(string[] args)
    {
        Check(args.Length == 5 && args[4] == "--opt-in" && args[1] is "N0000" or "N1111" &&
              Environment.GetEnvironmentVariable("SLANET_TICKET") == args[1], "未放行");
        Check(Hash(File.ReadAllBytes(Sdk.Location)) == Environment.GetEnvironmentVariable("SLANET_DLL") &&
              Hash(File.ReadAllBytes(typeof(InferenceSession).Assembly.Location)) ==
              "4388df71d6a77371ce0ec94d70cc6038f5b53f048ea29a5c3da10f17ad393ff2" &&
              Hash(File.ReadAllBytes(typeof(RGB).Assembly.Location)) ==
              "f480717b8c4ab6bc9807d40b18704551e10b81ba598cb6d80b3d25f12aa02f34", "实际加载的程序集");
        bool first = args[1] == "N0000";
        byte[] bytes = File.ReadAllBytes(args[2]);
        Check(Hash(bytes) == "9f1461c2ee37f1176e2ecc57c2ad148c0ca915031c4de2e744c7d3ae0c960381", "PNG");
        using var image = Image.Load<Rgb24>(bytes);
        Rectangle rect = first ? new(65,61,698,469) : new(67,62,696,468);
        using var crop = image.Clone(c => c.Crop(rect));
        var x = Preprocess(crop,out float ratio);
        Check(Hash(MemoryMarshal.AsBytes(x.Buffer.Span)) == (first ?
            "d461f50de3c846bd82c53313abbe2696d37a407b4b8650412bccc9a68fecb100" :
            "e359deac4f5d65424e4d44567ec2a88558dffeb1c6799d7e4474a7370410fabd"), "输入张量");
        Check((string)Result["cropRgb"] == (first ?
            "a38072ed1c086a474e292a6ce9a6e8e30a89dd22c31b6037b7d0eae57e2599cc" :
            "f4ad8dd7b7949feebac527ca3742f4e6c2429c90315f53218cd391723dd782b6"), "裁片身份");
        Result["page"]="p62-03"; Result["arm"]=args[1]; Result["sha256"]=Hash(bytes);
        Result["width"]=image.Width; Result["height"]=image.Height; Result["rgb"]=Raster(image);
        Result["rect"]=new[]{rect.X,rect.Y,rect.Width,rect.Height};
        Result["status"]="ok"; Result["sdk"]=Sdk.ManifestModule.ModuleVersionId;
        Result["naturalResize"]=Result["resize"]; Result["naturalInput"]=Result["input"];
        Result["diagnosticOnly"]=false;

        string native = Path.Combine(AppContext.BaseDirectory,"libonnxruntime.dylib");
        string nativeHash = Hash(File.ReadAllBytes(native));
        Check(nativeHash == "e96565bc1139fd136327c449b11d210da79acbe2aed53d959224815b4e448fac","ORT");
        string modelHash = Hash(File.ReadAllBytes(args[3]));
        Check(modelHash == "d57a942af6a2f57d6a4a0372573c696a2379bf5857c45e2ac69993f3b334514b","模型");
        Result["modelSha256"]=modelHash;
        using var options = Cpu();
        Console.Error.WriteLine("sla-session");
        using var session = new InferenceSession(args[3],options);
        var obj = Activator.CreateInstance(Table,session,Array.Empty<string>(),488);
        string Name(string field) => (string)Field(field).GetValue(obj);
        string input = Name("inputName");
        Result["inputName"]=input;
        var names = new[]{Name("locOutputName"),Name("probOutputName")};
        var feeds = new[]{NamedOnnxValue.CreateFromTensor(input,x)};
        Console.Error.WriteLine("sla-run");
        using var outputs = session.Run(feeds,names);
        var list = outputs.ToList();
        Check(list.Select(a=>a.Name).SequenceEqual(names),"双头顺序");
        var loc = list[0].AsTensor<float>();
        var prob = list[1].AsTensor<float>();
        Result["loc"]=Head(loc,names[0]);
        Result["prob"]=Head(prob,names[1]);
        Decode(obj,loc,prob,rect.Width,rect.Height,ratio);
        Console.Error.WriteLine("sla-completed");
    }

    static void Main(string[] args)
    {
        Check(Environment.Version.ToString()=="10.0.16" && BitConverter.IsLittleEndian &&
              Sdk.GetName().Version.ToString()=="2.0.4.0","运行身份");
        var hook = Table.GetField("Observe",All);
        hook?.SetValue(null,(Action<string,object>)Observe);
        var identity = new {sdk=Identity(Sdk), image=Identity(typeof(RGB).Assembly),
            ort=Identity(typeof(InferenceSession).Assembly), runtime=Environment.Version.ToString(),
            constructor=Table.GetConstructors().Single().ToString(), trace=hook!=null};
        var json = new JsonSerializerOptions {PropertyNamingPolicy=JsonNamingPolicy.CamelCase};
        if (args.Length==1 && args[0]=="cpu-check")
        {
            using var options=Cpu();
            Result["identity"]=identity;
            Console.WriteLine(JsonSerializer.Serialize(Result,json));
        }
        else if (args[0]=="real")
        {
            Check(hook!=null,"仅限观测候选");
            Real(args);
            Result["identity"]=identity;
            Result["events"]=Events;
            Console.WriteLine(JsonSerializer.Serialize(Result,json));
        }
        else
        {
            Check(args.Length==1 && args[0] is "pre" or "decode" or "match" or "html" or "replay","阶段");
            using var data = JsonDocument.Parse(Console.OpenStandardInput());
            Artificial(args[0],data.RootElement);
            Console.WriteLine(JsonSerializer.Serialize(new {identity,result=Result,events=Events},json));
        }
    }
}
