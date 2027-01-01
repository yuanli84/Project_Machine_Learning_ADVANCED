using System.Collections.Concurrent;
using System.Text.Json;
using Microsoft.AspNetCore.SignalR;

namespace TranslatorApi.Services;

/// <summary>
/// Pipeline B: dịch chữ trong một ảnh (tải lên, dán, chụp camera) và đọc màn hình liên tục.
/// Ảnh được ghi tạm ra đĩa cho engine đọc, đợi sự kiện b_image cùng id rồi xoá file.
/// Kết quả đọc màn hình (b_screen) được phát cho mọi client qua SignalR "screen" (bảng điều khiển và overlay).
/// </summary>
public sealed class ImageService
{
    private readonly ImageEngineHost _host;
    private readonly IHubContext<TranslationHub> _hub;
    private readonly ILogger<ImageService> _log;
    private readonly string _dir;
    private readonly ConcurrentDictionary<string, TaskCompletionSource<JsonElement>> _pending = new();
    private readonly SettingsStore _settings;
    private readonly HistoryStore _history;
    // Câu đã lưu gần đây: một dòng phụ đề thường nằm trên màn hình qua nhiều lần đọc, chỉ lưu một lần.
    private readonly Queue<string> _recent = new();
    private readonly HashSet<string> _recentSet = new();
    private const int RecentMax = 50;

    /// <summary>utt của câu lịch sử đến từ đọc màn hình (pipeline B); câu của pipeline A có utt không âm.</summary>
    public const int ScreenUtt = -1;

    /// <summary>Kết quả đọc màn hình gần nhất, gửi cho client vừa kết nối (overlay mở sau khi đã bắt đầu).</summary>
    public JsonElement? LastScreen { get; private set; }

    public ImageService(ImageEngineHost host, IHubContext<TranslationHub> hub, ILogger<ImageService> log,
        IConfiguration cfg, IWebHostEnvironment env, SettingsStore settings, HistoryStore history)
    {
        _host = host; _hub = hub; _log = log; _settings = settings; _history = history;
        _dir = Path.GetFullPath(Path.Combine(env.ContentRootPath, cfg["Storage:ImagesDir"] ?? "data/images"));
        host.ImageEvent = HandleAsync;
        host.Exited += () =>
        {
            foreach (var (id, tcs) in _pending)
                if (_pending.TryRemove(id, out _)) tcs.TrySetException(new InvalidOperationException("Engine ảnh vừa dừng, thử lại sau"));
            LastScreen = null;
            return _hub.Clients.All.SendAsync("screen", EmptyScreen());
        };
    }

    private static JsonElement EmptyScreen() =>
        JsonSerializer.SerializeToElement(new { type = "b_screen", seq = -1, w = 0, h = 0, blocks = Array.Empty<object>() });

    /// <summary>Dịch chữ trong ảnh. region: "full" | "subtitle".</summary>
    public async Task<JsonElement> TranslateAsync(Stream body, string ext, string region, CancellationToken ct)
    {
        Directory.CreateDirectory(_dir);
        var id = Guid.NewGuid().ToString("N");
        var path = Path.Combine(_dir, id + ext);
        var tcs = new TaskCompletionSource<JsonElement>(TaskCreationOptions.RunContinuationsAsynchronously);
        _pending[id] = tcs;
        try
        {
            await using (var fs = File.Create(path)) await body.CopyToAsync(fs, ct);
            if (new FileInfo(path).Length == 0) throw new ArgumentException("Ảnh rỗng");
            await _host.SendCommandAsync(new { cmd = "image", id, path, region });
            return await tcs.Task.WaitAsync(TimeSpan.FromSeconds(60), ct);
        }
        finally
        {
            _pending.TryRemove(id, out _);
            try { File.Delete(path); } catch { /* engine có thể còn giữ file, bỏ qua */ }
        }
    }

    public Task StartScreenAsync(int monitor, object region, double fps) =>
        _host.SendCommandAsync(new { cmd = "screen_start", monitor, region, fps });

    public Task StopScreenAsync() => _host.SendCommandAsync(new { cmd = "screen_stop" });

    private async Task HandleAsync(JsonElement e)
    {
        var type = e.GetProperty("type").GetString();
        switch (type)
        {
            case "b_image":
            case "b_image_error":
                var id = e.TryGetProperty("id", out var i) ? i.GetString() ?? "" : "";
                if (_pending.TryRemove(id, out var tcs))
                {
                    if (type == "b_image") tcs.TrySetResult(e);
                    else tcs.TrySetException(new InvalidOperationException(e.GetProperty("message").GetString()));
                }
                break;
            case "b_screen":
                LastScreen = e;
                await _hub.Clients.All.SendAsync("screen", e);
                SaveScreenHistory(e);
                break;
            case "b_stats":
                await _hub.Clients.All.SendAsync("screenStats", e);
                break;
        }
    }

    /// <summary>Lưu lịch sử cho câu đọc từ màn hình, giống bản chốt của pipeline A: chỉ khi người dùng bật lưu lịch sử.</summary>
    private void SaveScreenHistory(JsonElement e)
    {
        if (!_settings.Get().SaveHistory) return;
        if (!e.TryGetProperty("blocks", out var blocks) || blocks.ValueKind != JsonValueKind.Array) return;
        try
        {
            foreach (var b in blocks.EnumerateArray())
            {
                var en = b.TryGetProperty("en", out var x) ? x.GetString() ?? "" : "";
                var vi = b.TryGetProperty("vi", out var y) ? y.GetString() ?? "" : "";
                var key = Normalize(en);
                if (key.Length == 0 || vi.Trim().Length == 0 || !_recentSet.Add(key)) continue;
                _recent.Enqueue(key);
                if (_recent.Count > RecentMax) _recentSet.Remove(_recent.Dequeue());
                _history.Add(ScreenUtt, en.Trim(), vi.Trim());
            }
        }
        catch (Exception ex) { _log.LogWarning(ex, "Không lưu được lịch sử đọc màn hình"); }
    }

    /// <summary>Bỏ khác biệt hoa thường, dấu câu, khoảng trắng do nhận dạng chữ khi so hai câu.</summary>
    private static string Normalize(string s) =>
        string.Join(' ', new string(s.ToLowerInvariant().Select(c => char.IsLetterOrDigit(c) ? c : ' ').ToArray())
            .Split(' ', StringSplitOptions.RemoveEmptyEntries));
}
