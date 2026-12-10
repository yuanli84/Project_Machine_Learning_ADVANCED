using System.Text.Json;
using Microsoft.AspNetCore.SignalR;
using TranslatorApi.Models;

namespace TranslatorApi.Services;

/// <summary>
/// Pipeline C: xếp hàng các video cần dịch (engine chạy một video tại một thời điểm), nhận sự kiện c_* của engine,
/// lưu từng câu vào SQLite và báo cho giao diện qua SignalR ("video" và "cue").
/// </summary>
public sealed class VideoPipeline
{
    private readonly VideoEngineHost _host;
    private readonly VideoStore _store;
    private readonly IHubContext<TranslationHub> _hub;
    private readonly ILogger<VideoPipeline> _log;
    private readonly object _gate = new();
    private readonly List<long> _queue = new();
    private long? _current;

    public VideoPipeline(VideoEngineHost host, VideoStore store, IHubContext<TranslationHub> hub, ILogger<VideoPipeline> log)
    {
        _host = host; _store = store; _hub = hub; _log = log;
        host.VideoEvent = HandleEngineEventAsync;
        host.Ready += TryStartNextAsync;       // engine khởi động lại xong thì làm tiếp các video đang chờ
        host.Exited += OnEngineExitedAsync;
    }

    private async Task BroadcastAsync(long id)
    {
        if (_store.Get(id) is { } v) await _hub.Clients.All.SendAsync("video", v);
    }

    public async Task<(bool Ok, string? Error)> EnqueueAsync(long id, string whisper, string mt)
    {
        var v = _store.Get(id);
        if (v is null) return (false, "Không thấy video");
        if (v.Status is "queued" or "processing") return (false, "Video đang được xử lý");
        _store.ClearCues(id);
        _store.SetStatus(id, "queued", "Đang chờ đến lượt...", 0, null, whisper, mt);
        lock (_gate) _queue.Add(id);
        await BroadcastAsync(id);
        await TryStartNextAsync();
        return (true, null);
    }

    public async Task TryStartNextAsync()
    {
        while (true)
        {
            long id;
            lock (_gate)
            {
                if (_current is not null || _queue.Count == 0) return;
                id = _queue[0];
                _queue.RemoveAt(0);
                _current = id;
            }
            var v = _store.Get(id);
            var path = _store.GetPath(id);
            if (v is null || path is null || !File.Exists(path))
            {
                if (v is not null) { _store.SetStatus(id, "error", "Không thấy file video trên đĩa"); await BroadcastAsync(id); }
                ReleaseCurrent(id);
                continue;
            }
            _store.SetStatus(id, "processing", "Đang nạp model Whisper...", 0);
            await BroadcastAsync(id);
            try
            {
                await _host.SendCommandAsync(new { cmd = "transcribe", job = id, path, whisper = v.Whisper, mt = v.Mt });
                return;
            }
            catch (Exception e)
            {
                _log.LogWarning("Không gửi được job {Id} cho engine: {Msg}", id, e.Message);
                _store.SetStatus(id, "error", "Engine chưa sẵn sàng. Bấm Dịch lại sau.");
                await BroadcastAsync(id);
                ReleaseCurrent(id);
            }
        }
    }

    private void ReleaseCurrent(long id)
    {
        lock (_gate) { if (_current == id) _current = null; }
    }

    public async Task<bool> CancelAsync(long id)
    {
        bool queued, current;
        lock (_gate) { queued = _queue.Remove(id); current = _current == id; }
        if (queued)
        {
            _store.SetStatus(id, "cancelled", "Đã huỷ");
            await BroadcastAsync(id);
            return true;
        }
        if (!current) return false;
        try { await _host.SendCommandAsync(new { cmd = "cancel", job = id }); }
        catch (Exception e) { _log.LogWarning("Không gửi được lệnh huỷ: {Msg}", e.Message); }
        return true;
    }

    public async Task DeleteAsync(long id)
    {
        await CancelAsync(id);
        var path = _store.GetPath(id);
        _store.Delete(id);
        try { if (path is not null && File.Exists(path)) File.Delete(path); }
        catch (IOException e) { _log.LogWarning("Không xoá được file: {Msg}", e.Message); }
        await _hub.Clients.All.SendAsync("videoDeleted", id);
    }

    private async Task OnEngineExitedAsync()
    {
        long? id;
        lock (_gate) { id = _current; _current = null; }
        if (id is { } v)
        {
            _store.SetStatus(v, "error", "Engine dừng đột ngột. Bấm Dịch lại.");
            await BroadcastAsync(v);
        }
    }

    public async Task HandleEngineEventAsync(JsonElement e)
    {
        var type = e.GetProperty("type").GetString();
        if (!e.TryGetProperty("job", out var j)) return;
        var id = j.GetInt64();
        var exists = _store.Get(id) is not null;      // video có thể đã bị xoá khi job đang chạy
        switch (type)
        {
            case "c_progress" when exists:
                var phase = e.GetProperty("phase").GetString();
                var done = e.GetProperty("done").GetDouble();
                var total = e.GetProperty("total").GetDouble();
                _store.SetStatus(id, "processing",
                    phase == "loading" ? "Đang nạp model Whisper (lần đầu có thể phải tải về)..." : "Đang nhận dạng và dịch...",
                    total > 0 ? Math.Clamp(done / total, 0, 1) : null, total > 0 ? total : null);
                await BroadcastAsync(id);
                break;
            case "c_cue" when exists:
                var idx = e.GetProperty("idx").GetInt32();
                _store.UpsertCue(id, idx, e.GetProperty("start").GetDouble(), e.GetProperty("end").GetDouble(),
                    e.GetProperty("en").GetString() ?? "");
                await BroadcastCueAsync(id, idx);
                break;
            case "c_vi" when exists:
                var vidx = e.GetProperty("idx").GetInt32();
                _store.SetVi(id, vidx, e.GetProperty("vi").GetString() ?? "");
                await BroadcastCueAsync(id, vidx);
                break;
            case "c_done":
                if (exists)
                {
                    _store.SetStatus(id, "done", "", 1, e.TryGetProperty("duration", out var d) && d.GetDouble() > 0 ? d.GetDouble() : null);
                    await BroadcastAsync(id);
                }
                await FinishAsync(id);
                break;
            case "c_error":
                if (exists)
                {
                    _store.SetStatus(id, "error", e.GetProperty("message").GetString() ?? "Lỗi không rõ");
                    await BroadcastAsync(id);
                }
                await FinishAsync(id);
                break;
            case "c_cancelled":
                if (exists)
                {
                    _store.SetStatus(id, "cancelled", "Đã huỷ");
                    await BroadcastAsync(id);
                }
                await FinishAsync(id);
                break;
        }
    }

    private async Task BroadcastCueAsync(long id, int idx)
    {
        if (_store.Cues(id, idx).FirstOrDefault() is { } cue)
            await _hub.Clients.All.SendAsync("cue", new CueChanged(id, cue));
    }

    private async Task FinishAsync(long id)
    {
        ReleaseCurrent(id);
        await TryStartNextAsync();
    }
}
