using System.Diagnostics;
using System.Text;
using System.Text.Json;
using Microsoft.AspNetCore.SignalR;
using Microsoft.Extensions.Options;
using TranslatorApi.Models;

namespace TranslatorApi.Services;

/// <summary>
/// Chạy engine Python như tiến trình con, nói chuyện qua stdin/stdout (JSON từng dòng),
/// đẩy sự kiện của engine tới các client SignalR và tự khởi động lại khi engine chết.
/// </summary>
public sealed class EngineHost : BackgroundService
{
    private readonly EngineOptions _opt;
    private readonly ILogger<EngineHost> _log;
    private readonly IHubContext<TranslationHub> _hub;
    private readonly GlossaryStore _glossary;
    private readonly BriefingStore _briefing;
    private readonly SettingsStore _settings;
    private readonly HistoryStore _history;
    private readonly SemaphoreSlim _writeLock = new(1, 1);
    private readonly IHostEnvironment _env;
    private Process? _proc;
    private JsonElement? _lastMetrics;
    private readonly Queue<string> _errTail = new();   // vài dòng stderr cuối của engine, để báo nguyên nhân khi engine chết
    private string _lastError = "";

    public EngineState State { get; private set; } = new("starting", "Đang khởi động engine...", false);
    public JsonElement? LastMetrics => _lastMetrics;

    public EngineHost(IOptions<EngineOptions> opt, ILogger<EngineHost> log, IHubContext<TranslationHub> hub,
        GlossaryStore glossary, BriefingStore briefing, SettingsStore settings, HistoryStore history, IHostEnvironment env)
    {
        _opt = opt.Value; _log = log; _hub = hub; _glossary = glossary; _briefing = briefing; _settings = settings; _history = history; _env = env;
        _glossary.Changed += () => _ = SafeAsync(PushGlossaryAsync);
        _settings.Changed += () => _ = SafeAsync(PushConfigAsync);
        _briefing.Changed += () => _ = SafeAsync(PushBriefingAsync);
    }

    // ---------------- lệnh gửi xuống engine ----------------
    public Task StartSessionAsync(StartRequest r) =>
        SendAsync(new { cmd = "start", source = r.Source, path = r.Path, realtime = r.Realtime });

    public Task StopSessionAsync() => SendAsync(new { cmd = "stop" });

    private Task PushGlossaryAsync() =>
        SendAsync(new { cmd = "glossary", entries = _glossary.Effective().Select(e => new { from = e.From, to = e.To }) });

    /// <summary>Từ khoá tiếng Anh của phiên cho Whisper làm gợi ý chính tả (xem pipeline_a/engine/context.py).</summary>
    private Task PushBriefingAsync() => SendAsync(new { cmd = "briefing", terms = _briefing.WhisperKeywords() });

    private Task PushConfigAsync()
    {
        var s = _settings.Get();
        return SendAsync(new { cmd = "config", k = s.K, step = s.Step, holdLast = s.HoldLast, agree = s.Agree, whisper = s.Whisper ?? "small.en", earlyWhisper = s.WhisperEarly });
    }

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
            try { await RunOnceAsync(ct); }
            catch (OperationCanceledException) { break; }
            catch (Exception e)
            {
                _log.LogError(e, "Engine lỗi");
                _lastError = $"Không chạy được engine ({_opt.Python}): {e.Message}";
                await SetStateAsync(new("error", _lastError, false));
            }
            if (ct.IsCancellationRequested) break;

            if (DateTime.UtcNow - started > TimeSpan.FromMinutes(1)) failures = 0;
            if (++failures > _opt.MaxRestarts)
            {
                await SetStateAsync(new("error", $"Engine dừng liên tục, đã ngừng thử lại.\n{_lastError}", false));
                break;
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
            FileName = _opt.Python,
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
        string tail;
        lock (_errTail) tail = string.Join("\n", _errTail.TakeLast(3));
        _lastError = $"Engine thoát (mã {p.ExitCode}).\n{Trim(tail, 500)}";
    }

    private async Task HandleLineAsync(string line)
    {
        using var doc = JsonDocument.Parse(line);
        var root = doc.RootElement.Clone();
        var type = root.TryGetProperty("type", out var t) ? t.GetString() : null;
        switch (type)
        {
            case "ready":
                await PushGlossaryAsync();
                await PushBriefingAsync();
                await PushConfigAsync();
                break;
            case "status":
                var st = root.GetProperty("state").GetString() ?? "idle";
                var msg = root.TryGetProperty("message", out var m) ? m.GetString() ?? "" : "";
                await SetStateAsync(new(st, msg, st != "error" || State.Ready));
                break;
            case "metrics":
                _lastMetrics = root;
                await _hub.Clients.All.SendAsync("event", root);
                break;
            case "src" or "draft" or "level":
                await _hub.Clients.All.SendAsync("event", root);
                break;
            case "final":
                await _hub.Clients.All.SendAsync("event", root);
                // Bản chốt tạm (provisional) sẽ được bản Whisper thay ngay sau đó: chỉ lưu bản cuối.
                var provisional = root.TryGetProperty("provisional", out var pv) && pv.ValueKind == JsonValueKind.True;
                if (_settings.Get().SaveHistory && !provisional)
                {
                    var vi = root.GetProperty("text").GetString() ?? "";
                    var en = root.TryGetProperty("src", out var s) ? s.GetString() ?? "" : "";
                    var utt = root.TryGetProperty("utt", out var u) ? u.GetInt32() : 0;
                    if (vi.Length > 0) _history.Add(utt, en, vi);
                }
                break;
        }
    }

    private async Task SetStateAsync(EngineState s)
    {
        State = s;
        await _hub.Clients.All.SendAsync("state", s);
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
