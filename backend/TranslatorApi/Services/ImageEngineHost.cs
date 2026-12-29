using System.Diagnostics;
using System.Text;
using System.Text.Json;
using Microsoft.AspNetCore.SignalR;
using Microsoft.Extensions.Options;
using TranslatorApi.Models;

namespace TranslatorApi.Services;

/// <summary>
/// Chạy engine Python như tiến trình con, nói chuyện qua stdin/stdout (JSON từng dòng),
/// Engine của Pipeline B (dịch chữ trong ảnh, màn hình, camera): chuyển sự kiện b_* cho ImageService và tự khởi động lại khi engine chết.
/// </summary>
public sealed class ImageEngineHost : BackgroundService
{
    private readonly ImageEngineOptions _opt;
    private readonly ILogger<ImageEngineHost> _log;
    private readonly IHubContext<TranslationHub> _hub;
    private readonly GlossaryStore _glossary;
    private readonly SemaphoreSlim _writeLock = new(1, 1);
    private readonly IHostEnvironment _env;
    private Process? _proc;
    private readonly Queue<string> _errTail = new();   // vài dòng stderr cuối của engine, để báo nguyên nhân khi engine chết
    private string _lastError = "";
    private string? _fatal;                              // engine báo lỗi không tự hết khi thử lại (thiếu file model): dừng thử lại ngay
    private readonly SemaphoreSlim _restart = new(0, 1); // người dùng bấm "Khởi động lại engine" khi engine đã dừng hẳn
    private volatile bool _waiting, _manual;

    public EngineState State { get; private set; } = new("starting", "Đang khởi động engine...", false);
    /// <summary>Danh sách màn hình và vùng đọc engine hỗ trợ (engine báo trong sự kiện "ready").</summary>
    public JsonElement? Capabilities { get; private set; }
    /// <summary>ImageService đăng ký để nhận các sự kiện b_* của engine.</summary>
    public Func<JsonElement, Task>? ImageEvent { get; set; }
    public event Func<Task>? Ready;
    public event Func<Task>? Exited;

    public ImageEngineHost(IOptions<ImageEngineOptions> opt, ILogger<ImageEngineHost> log, IHubContext<TranslationHub> hub,
        GlossaryStore glossary, IHostEnvironment env)
    {
        _opt = opt.Value; _log = log; _hub = hub; _glossary = glossary; _env = env;
        _glossary.Changed += () => _ = SafeAsync(PushGlossaryAsync);
    }

    // ---------------- lệnh gửi xuống engine ----------------
    private Task PushGlossaryAsync() =>
        SendAsync(new { cmd = "glossary", entries = _glossary.ActiveEntries().Select(e => new { from = e.From, to = e.To }) });

    public Task SendCommandAsync(object msg) => SendAsync(msg);

    private async Task SendAsync(object msg)
    {
        var p = _proc;
        if (p is null || p.HasExited) throw new InvalidOperationException("Engine chưa chạy");
        await _writeLock.WaitAsync();
        try
        {
            await p.StandardInput.WriteLineAsync(JsonSerializer.Serialize(msg));
            await p.StandardInput.FlushAsync();
        }
        finally { _writeLock.Release(); }
    }

    private async Task SafeAsync(Func<Task> f)
    {
        try { await f(); }
        catch (Exception e) { _log.LogWarning("Không gửi được lệnh xuống engine: {Msg}", e.Message); }
    }

    // ---------------- vòng đời tiến trình ----------------
    protected override async Task ExecuteAsync(CancellationToken ct)
    {
        int failures = 0;
        while (!ct.IsCancellationRequested)
        {
            var started = DateTime.UtcNow;
            _fatal = null;
            try { await RunOnceAsync(ct); }
            catch (OperationCanceledException) { break; }
            catch (Exception e)
            {
                _log.LogError(e, "Engine ảnh lỗi");
                _lastError = $"Không chạy được engine ({_opt.Python}): {e.Message}";
                await SetStateAsync(new("error", _lastError, false));
            }
            if (ct.IsCancellationRequested) break;
            if (_manual) { _manual = false; failures = 0; _fatal = null; continue; }   // người dùng bấm khởi động lại khi đang chạy

            string? stopWhy = _fatal;
            if (stopWhy is null)
            {
                if (DateTime.UtcNow - started > TimeSpan.FromMinutes(1)) failures = 0;
                if (++failures > _opt.MaxRestarts) stopWhy = $"Engine dừng liên tục, đã ngừng thử lại.\n{_lastError}";
            }
            if (stopWhy is not null)
            {
                await SetStateAsync(new("error", stopWhy, false));
                _waiting = true;
                try { await _restart.WaitAsync(ct); } catch (OperationCanceledException) { break; }
                finally { _waiting = false; }
                failures = 0; _fatal = null; _manual = false;
                await SetStateAsync(new("starting", "Đang khởi động lại engine...", false));
                continue;
            }
            await SetStateAsync(new("starting", $"Engine dừng, thử lại lần {failures}/{_opt.MaxRestarts}.\n{_lastError}", false));
            try { await Task.Delay(TimeSpan.FromSeconds(2 * failures), ct); } catch (OperationCanceledException) { break; }
        }
    }

    private async Task RunOnceAsync(CancellationToken ct)
    {
        var script = Path.GetFullPath(Path.Combine(_env.ContentRootPath, _opt.Script));
        if (!File.Exists(script)) throw new FileNotFoundException($"Không thấy engine: {script}");

        var psi = new ProcessStartInfo
        {
            // Bản app đóng gói ghi đường dẫn Python tương đối (python/python.exe đi kèm): tính theo thư mục của backend.
            FileName = PythonPath.Resolve(_opt.Python, _env.ContentRootPath),
            WorkingDirectory = Path.GetDirectoryName(script)!,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardInputEncoding = new UTF8Encoding(false),
            StandardOutputEncoding = new UTF8Encoding(false),
            StandardErrorEncoding = new UTF8Encoding(false),
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        psi.ArgumentList.Add("-u");
        psi.ArgumentList.Add(script);
        foreach (var a in _opt.ExtraArgs) psi.ArgumentList.Add(a);
        psi.Environment["PYTHONIOENCODING"] = "utf-8";
        psi.Environment["PYTHONUTF8"] = "1";
        // PYTHONHOME/PYTHONPATH có sẵn trên máy người dùng có thể trỏ tới bản Python khác và làm hỏng bản đi kèm app.
        psi.Environment.Remove("PYTHONHOME");
        psi.Environment.Remove("PYTHONPATH");

        using var p = Process.Start(psi) ?? throw new InvalidOperationException("Không tạo được tiến trình");
        _proc = p;
        _log.LogInformation("Engine pid {Pid}: {Py} {Script}", p.Id, _opt.Python, script);
        await SetStateAsync(new("starting", "Đang nạp model...", false));

        lock (_errTail) _errTail.Clear();
        var err = Task.Run(async () =>
        {
            string? l;
            while ((l = await p.StandardError.ReadLineAsync(ct)) != null)
            {
                _log.LogInformation("[engine] {Line}", l);
                if (l.Trim().Length == 0 || l.Contains("Loading weights") || l.Contains("HF Hub")) continue;
                lock (_errTail) { _errTail.Enqueue(l.Trim()); while (_errTail.Count > 6) _errTail.Dequeue(); }
            }
        }, ct);

        string? line;
        while ((line = await p.StandardOutput.ReadLineAsync(ct)) != null)
        {
            if (line.Length == 0) continue;
            try { await HandleLineAsync(line); }
            catch (JsonException) { _log.LogWarning("Engine in dòng không phải JSON: {Line}", Trim(line)); }
        }
        await p.WaitForExitAsync(ct);
        try { await err.WaitAsync(TimeSpan.FromSeconds(2), ct); } catch (TimeoutException) { }
        _proc = null;
        _log.LogWarning("Engine thoát, mã {Code}", p.ExitCode);
        if (Exited is { } ex) await ex.Invoke();
        string tail;
        lock (_errTail) tail = string.Join("\n", _errTail.TakeLast(3));
        _lastError = $"Engine thoát (mã {p.ExitCode}).\n{Trim(tail, 500)}";
        if (p.ExitCode == 3 && _fatal is null) _fatal = $"Engine báo lỗi không tự khắc phục được.\n{Trim(tail, 500)}";
    }

    private async Task HandleLineAsync(string line)
    {
        using var doc = JsonDocument.Parse(line);
        var root = doc.RootElement.Clone();
        var type = root.TryGetProperty("type", out var t) ? t.GetString() : null;
        switch (type)
        {
            case "ready":
                if (root.TryGetProperty("capabilities", out var caps)) Capabilities = caps.Clone();
                await PushGlossaryAsync();
                if (Ready is { } r) await r.Invoke();
                break;
            case string ct when ct.StartsWith("b_"):
                if (ImageEvent is { } h) await h(root);
                break;
            case "fatal":
                _fatal = root.TryGetProperty("message", out var fm) ? fm.GetString() ?? "Engine lỗi" : "Engine lỗi";
                await SetStateAsync(new("error", _fatal, false));
                break;
            case "status":
                var st = root.GetProperty("state").GetString() ?? "idle";
                var msg = root.TryGetProperty("message", out var m) ? m.GetString() ?? "" : "";
                await SetStateAsync(new(st, msg, st != "error" || State.Ready));
                break;
        }
    }

    /// <summary>Khởi động lại engine theo yêu cầu người dùng: đang dừng hẳn thì chạy lại, đang chạy thì tắt cây tiến trình rồi chạy lại.</summary>
    public void Restart()
    {
        if (_waiting) { try { _restart.Release(); } catch (SemaphoreFullException) { } return; }
        _manual = true;
        try { if (_proc is { HasExited: false } p) p.Kill(entireProcessTree: true); } catch { /* đã thoát */ }
    }

    private async Task SetStateAsync(EngineState s)
    {
        State = s;
        await _hub.Clients.All.SendAsync("imageState", s);
    }

    public override async Task StopAsync(CancellationToken ct)
    {
        try { if (_proc is { HasExited: false }) await SendAsync(new { cmd = "shutdown" }); } catch { /* bỏ qua */ }
        await base.StopAsync(ct);
        try
        {
            var p = _proc;
            if (p is { HasExited: false })
            {
                if (!p.WaitForExit(3000)) p.Kill(entireProcessTree: true);
            }
        }
        catch { /* đã thoát */ }
    }

    private static string Trim(string s, int max = 120) => s.Length > max ? s[..max] + "…" : s;
}
