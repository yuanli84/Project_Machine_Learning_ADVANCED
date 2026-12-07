using System.Text.Json;
using Microsoft.AspNetCore.SignalR;
using Microsoft.AspNetCore.StaticFiles;
using TranslatorApi.Models;
using TranslatorApi.Services;

var builder = WebApplication.CreateBuilder(args);

// Hai engine Python chạy song song: Pipeline A (dịch giọng nói trực tiếp) và Pipeline C (dịch video tải lên).
builder.Services.Configure<EngineOptions>(builder.Configuration.GetSection("Engine"));
builder.Services.Configure<VideoEngineOptions>(builder.Configuration.GetSection("VideoEngine"));
builder.Services.AddSingleton<Db>();
builder.Services.AddSingleton<GlossaryStore>();
builder.Services.AddSingleton<SettingsStore>();
builder.Services.AddSingleton<HistoryStore>();
builder.Services.AddSingleton<VideoStore>();
builder.Services.AddSingleton<EngineHost>();
builder.Services.AddSingleton<VideoEngineHost>();
builder.Services.AddSingleton<VideoPipeline>();
builder.Services.AddHostedService(sp => sp.GetRequiredService<EngineHost>());
builder.Services.AddHostedService(sp => sp.GetRequiredService<VideoEngineHost>());
builder.Services.AddSignalR();
// Backend chỉ lắng nghe 127.0.0.1; cho phép origin của Vite dev, Electron (file://, null) gọi vào.
builder.Services.AddCors(o => o.AddDefaultPolicy(p =>
    p.SetIsOriginAllowed(_ => true).AllowAnyHeader().AllowAnyMethod().AllowCredentials()));

// Video có thể rất lớn: không giới hạn kích thước tải lên (backend chỉ nghe 127.0.0.1).
builder.WebHost.ConfigureKestrel(o => o.Limits.MaxRequestBodySize = null);

var app = builder.Build();
app.Services.GetRequiredService<VideoPipeline>();    // đăng ký nhận sự kiện của engine ngay khi khởi động
app.UseCors();

app.MapHub<TranslationHub>("/hub");

app.MapGet("/api/health", (EngineHost h) => Results.Ok(h.State));            // engine Pipeline A
app.MapGet("/api/video/health", (VideoEngineHost h) => Results.Ok(h.State));  // engine Pipeline C

// ---- Pipeline A: phiên dịch trực tiếp ----
app.MapPost("/api/session/start", async (StartRequest r, EngineHost h) =>
{
    if (!h.State.Ready) return Results.Json(new { error = "Engine chưa sẵn sàng" }, statusCode: 409);
    if (r.Source is not ("loopback" or "wav")) return Results.BadRequest(new { error = "source phải là loopback hoặc wav" });
    if (r.Source == "wav" && (string.IsNullOrWhiteSpace(r.Path) || !File.Exists(r.Path)))
        return Results.BadRequest(new { error = "Không thấy file wav" });
    await h.StartSessionAsync(r);
    return Results.Accepted();
});
app.MapPost("/api/session/stop", async (EngineHost h) =>
{
    if (!h.State.Ready) return Results.Json(new { error = "Engine chưa sẵn sàng" }, statusCode: 409);
    await h.StopSessionAsync();
    return Results.Accepted();
});

// ---- Pipeline A: cài đặt ----
app.MapGet("/api/settings", (SettingsStore s) => s.Get());
app.MapPut("/api/settings", async (AppSettings s, SettingsStore store, IHubContext<TranslationHub> hub) =>
{
    if (store.Set(s) is { } err) return Results.BadRequest(new { error = err });
    await hub.Clients.All.SendAsync("settings", s);   // overlay là cửa sổ khác, cần được báo ngay
    return Results.Ok(s);
});

// ---- Pipeline A: lịch sử (chỉ có dữ liệu khi người dùng bật SaveHistory) ----
app.MapGet("/api/history", (HistoryStore h, int? limit) => h.List(limit ?? 100));
app.MapDelete("/api/history", (HistoryStore h) => Results.Ok(new { deleted = h.Clear() }));

// ---- Glossary (UC-04): dùng chung cho cả hai pipeline, áp dụng cho các lần dịch sau ----
app.MapGet("/api/glossary", (GlossaryStore g) => g.List());
app.MapPost("/api/glossary", (GlossaryInput i, GlossaryStore g) =>
{
    var (e, err) = g.Add(i);
    return err is null ? Results.Created($"/api/glossary/{e!.Id}", e) : Results.BadRequest(new { error = err });
});
app.MapPut("/api/glossary/{id:long}", (long id, GlossaryInput i, GlossaryStore g) =>
{
    var (found, err) = g.Update(id, i);
    return err is not null ? Results.BadRequest(new { error = err }) : found ? Results.NoContent() : Results.NotFound();
});
app.MapDelete("/api/glossary/{id:long}", (long id, GlossaryStore g) => g.Delete(id) ? Results.NoContent() : Results.NotFound());
app.MapPost("/api/glossary/import", (List<GlossaryInput> items, GlossaryStore g) =>
{
    var (added, skipped) = g.Import(items);
    return Results.Ok(new { added, skipped });
});

// ---- Pipeline C: dịch video tải lên ----
string[] allowedExt = [".mp4", ".m4v", ".mkv", ".webm", ".mov", ".avi", ".mp3", ".wav", ".m4a", ".flac", ".ogg"];
var contentTypes = new FileExtensionContentTypeProvider();

app.MapGet("/api/capabilities", (VideoEngineHost h) => h.Capabilities is { } c ? Results.Ok(c) : Results.Ok(new { }));

app.MapGet("/api/videos", (VideoStore v) => v.List());

app.MapPut("/api/videos", async (HttpRequest req, string name, VideoStore store, IConfiguration cfg,
    IWebHostEnvironment env, IHubContext<TranslationHub> hub, CancellationToken ct) =>
{
    var clean = Path.GetFileName(name ?? "").Trim();
    if (clean.Length > 200) clean = clean[..200];
    var ext = Path.GetExtension(clean).ToLowerInvariant();
    if (!allowedExt.Contains(ext))
        return Results.BadRequest(new { error = $"Định dạng '{ext}' chưa được hỗ trợ. Dùng: mp4, mkv, webm, mov, avi, mp3, wav, m4a." });
    var dir = Path.GetFullPath(Path.Combine(env.ContentRootPath, cfg["Storage:VideosDir"] ?? "data/videos"));
    Directory.CreateDirectory(dir);
    var path = Path.Combine(dir, Guid.NewGuid().ToString("N") + ext);
    try
    {
        await using (var fs = File.Create(path)) await req.Body.CopyToAsync(fs, ct);
    }
    catch
    {
        try { File.Delete(path); } catch { /* bỏ qua */ }     // người dùng huỷ giữa chừng
        throw;
    }
    if (new FileInfo(path).Length == 0)
    {
        File.Delete(path);
        return Results.BadRequest(new { error = "File rỗng" });
    }
    var v = store.Create(clean, path);
    await hub.Clients.All.SendAsync("video", v);
    return Results.Created($"/api/videos/{v.Id}", v);
});

app.MapGet("/api/videos/{id:long}", (long id, VideoStore s) =>
    s.Get(id) is { } v ? Results.Ok(new VideoDetail(v, s.Cues(id))) : Results.NotFound());

app.MapGet("/api/videos/{id:long}/file", (long id, VideoStore s) =>
{
    var p = s.GetPath(id);
    if (p is null || !File.Exists(p)) return Results.NotFound();
    contentTypes.TryGetContentType(p, out var ct);
    return Results.File(p, ct ?? "application/octet-stream", enableRangeProcessing: true);   // cần để tua video
});

app.MapPost("/api/videos/{id:long}/process", async (long id, ProcessRequest? r, VideoEngineHost host, VideoStore s, VideoPipeline vp) =>
{
    if (!host.State.Ready) return Results.Json(new { error = "Engine chưa sẵn sàng" }, statusCode: 409);
    if (s.Get(id) is null) return Results.NotFound();
    string[] Names(string prop) => host.Capabilities is { } c && c.TryGetProperty(prop, out var a) && a.ValueKind == JsonValueKind.Array
        ? a.EnumerateArray().Select(x => x.GetString() ?? "").ToArray() : [];
    var whisper = string.IsNullOrWhiteSpace(r?.Whisper)
        ? (host.Capabilities is { } cc && cc.TryGetProperty("defaultWhisper", out var dw) ? dw.GetString() : null) ?? "small.en"
        : r!.Whisper!;
    var mt = string.IsNullOrWhiteSpace(r?.Mt) ? "marian" : r!.Mt!;
    var okWhisper = Names("whisper"); var okMt = Names("mt");
    if (okWhisper.Length > 0 && !okWhisper.Contains(whisper)) return Results.BadRequest(new { error = $"Model Whisper '{whisper}' không có" });
    if (okMt.Length > 0 && !okMt.Contains(mt)) return Results.BadRequest(new { error = $"Model dịch '{mt}' chưa có. Chạy tools/convert_mt.py --kind {mt}" });
    var (ok, err) = await vp.EnqueueAsync(id, whisper, mt);
    return ok ? Results.Accepted() : Results.Json(new { error = err }, statusCode: 409);
});

app.MapPost("/api/videos/{id:long}/cancel", async (long id, VideoPipeline vp) =>
    await vp.CancelAsync(id) ? Results.Accepted() : Results.Json(new { error = "Video không đang xử lý" }, statusCode: 409));

app.MapDelete("/api/videos/{id:long}", async (long id, VideoStore s, VideoPipeline vp) =>
{
    if (s.Get(id) is null) return Results.NotFound();
    await vp.DeleteAsync(id);
    return Results.NoContent();
});

app.MapGet("/api/videos/{id:long}/export", (long id, string? lang, VideoStore s) =>
{
    if (s.Get(id) is not { } v) return Results.NotFound();
    var l = lang is "en" or "vi" ? lang : "both";
    var baseName = string.Concat(Path.GetFileNameWithoutExtension(v.Name).Select(c => Path.GetInvalidFileNameChars().Contains(c) ? '_' : c));
    var bytes = new System.Text.UTF8Encoding(false).GetBytes(Srt.Build(s.Cues(id), l));
    return Results.File(bytes, "application/x-subrip", $"{baseName}.{l}.srt");
});

app.Run();
