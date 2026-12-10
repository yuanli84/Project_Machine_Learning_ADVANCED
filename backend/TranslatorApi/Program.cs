using System.Text.Json;
using Microsoft.AspNetCore.SignalR;
using Microsoft.AspNetCore.StaticFiles;
using TranslatorApi.Models;
using TranslatorApi.Services;

var builder = WebApplication.CreateBuilder(args);

// Ba engine Python chạy song song: Pipeline A (dịch giọng nói trực tiếp), B (dịch chữ trong ảnh/màn hình/camera)
// và C (dịch video tải lên).
builder.Services.Configure<EngineOptions>(builder.Configuration.GetSection("Engine"));
builder.Services.Configure<VideoEngineOptions>(builder.Configuration.GetSection("VideoEngine"));
builder.Services.Configure<ImageEngineOptions>(builder.Configuration.GetSection("ImageEngine"));
builder.Services.AddSingleton<Db>();
builder.Services.AddSingleton<BriefingStore>();
builder.Services.AddSingleton<GlossaryStore>();
builder.Services.AddSingleton<SettingsStore>();
builder.Services.AddSingleton<HistoryStore>();
builder.Services.AddSingleton<VideoStore>();
builder.Services.AddSingleton<EngineHost>();
builder.Services.AddSingleton<VideoEngineHost>();
builder.Services.AddSingleton<VideoPipeline>();
builder.Services.AddSingleton<ImageEngineHost>();
builder.Services.AddSingleton<ImageService>();
builder.Services.AddHostedService(sp => sp.GetRequiredService<EngineHost>());
builder.Services.AddHostedService(sp => sp.GetRequiredService<VideoEngineHost>());
builder.Services.AddHostedService(sp => sp.GetRequiredService<ImageEngineHost>());
builder.Services.AddSignalR();
// Backend chỉ lắng nghe 127.0.0.1; cho phép origin của Vite dev, Electron (file://, null) gọi vào.
builder.Services.AddCors(o => o.AddDefaultPolicy(p =>
    p.SetIsOriginAllowed(_ => true).AllowAnyHeader().AllowAnyMethod().AllowCredentials()));

// Video có thể rất lớn: không giới hạn kích thước tải lên (backend chỉ nghe 127.0.0.1).
builder.WebHost.ConfigureKestrel(o => o.Limits.MaxRequestBodySize = null);

var app = builder.Build();
app.Services.GetRequiredService<VideoPipeline>();    // đăng ký nhận sự kiện của engine ngay khi khởi động
app.Services.GetRequiredService<ImageService>();
app.UseCors();

app.MapHub<TranslationHub>("/hub");

app.MapGet("/api/health", (EngineHost h) => Results.Ok(h.State));            // engine Pipeline A
app.MapGet("/api/video/health", (VideoEngineHost h) => Results.Ok(h.State));  // engine Pipeline C
app.MapGet("/api/image/health", (ImageEngineHost h) => Results.Ok(h.State));  // engine Pipeline B

// ---- Pipeline B: dịch chữ trong ảnh, đọc màn hình ----
string[] imageExt = [".png", ".jpg", ".jpeg", ".webp", ".bmp"];
app.MapGet("/api/image/capabilities", (ImageEngineHost h) => h.Capabilities is { } c ? Results.Ok(c) : Results.Ok(new { }));

// Thân yêu cầu = nội dung ảnh. Trả về {w, h, blocks:[{box:[x0,y0,x1,y1], en, vi, score, lines}], ms}.
app.MapPost("/api/image/translate", async (HttpRequest req, string? name, string? region, ImageEngineHost h, ImageService s,
    CancellationToken ct) =>
{
    if (!h.State.Ready) return Results.Json(new { error = "Engine ảnh chưa sẵn sàng" }, statusCode: 409);
    var ext = Path.GetExtension(name ?? "").ToLowerInvariant();
    if (ext == "") ext = req.ContentType switch { "image/jpeg" => ".jpg", "image/webp" => ".webp", "image/bmp" => ".bmp", _ => ".png" };
    if (!imageExt.Contains(ext)) return Results.BadRequest(new { error = $"Định dạng '{ext}' chưa được hỗ trợ. Dùng: png, jpg, webp, bmp." });
    if (req.ContentLength is > 30_000_000) return Results.BadRequest(new { error = "Ảnh quá lớn (tối đa 30 MB)" });
    try
    {
        var r = await s.TranslateAsync(req.Body, ext, region is "subtitle" ? "subtitle" : "full", ct);
        return Results.Ok(r);
    }
    catch (TimeoutException) { return Results.Json(new { error = "Engine xử lý quá lâu" }, statusCode: 504); }
    catch (Exception e) when (e is InvalidOperationException or ArgumentException)
    {
        return Results.Json(new { error = e.Message }, statusCode: 422);
    }
});

app.MapPost("/api/screen/start", async (ScreenStartRequest r, ImageEngineHost h, ImageService s) =>
{
    if (!h.State.Ready) return Results.Json(new { error = "Engine ảnh chưa sẵn sàng" }, statusCode: 409);
    if (r.Fps is < 0.2 or > 10) return Results.BadRequest(new { error = "fps phải từ 0.2 đến 10" });
    object region = r.Region is { ValueKind: JsonValueKind.Array } a && a.GetArrayLength() == 4
        ? a.EnumerateArray().Select(x => x.GetDouble()).ToArray()
        : (r.Region is { ValueKind: JsonValueKind.String } str && str.GetString() == "full" ? "full" : "subtitle");
    await s.StartScreenAsync(r.Monitor, region, r.Fps);
    return Results.Accepted();
});
app.MapPost("/api/screen/stop", async (ImageEngineHost h, ImageService s) =>
{
    if (!h.State.Ready) return Results.Json(new { error = "Engine ảnh chưa sẵn sàng" }, statusCode: 409);
    await s.StopScreenAsync();
    return Results.Accepted();
});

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

// ---- Chủ đề: gói thuật ngữ có sẵn, bật theo buổi họp. Glossary chung luôn áp dụng ----
app.MapGet("/api/topics", (GlossaryStore g) => g.TopicList());
app.MapPut("/api/topics/active", (TopicSelection s, GlossaryStore g) =>
{
    g.SetActiveTopics(s.Ids ?? []);
    return Results.Ok(g.TopicList());
});

// ---- Chuẩn bị phiên (briefing): thuật ngữ riêng của buổi họp, ưu tiên cao nhất ----
app.MapGet("/api/briefing", (BriefingStore b) => b.Get());
app.MapPut("/api/briefing", (Briefing x, BriefingStore b) => Results.Ok(b.Set(x)));
app.MapDelete("/api/briefing", (BriefingStore b) => Results.Ok(b.Clear()));
// Dòng gõ trong ô chat: "A = B" thêm thuật ngữ, còn lại là ghi chú.
app.MapPost("/api/briefing/note", (TextRequest r, BriefingStore b) =>
    string.IsNullOrWhiteSpace(r.Text) ? Results.BadRequest(new { error = "Chưa nhập gì" }) : Results.Ok(b.AddNote(r.Text)));
// Bóc ứng viên thuật ngữ từ văn bản (agenda, slide). Chưa lưu gì: người dùng xem, sửa rồi mới thêm.
app.MapPost("/api/briefing/extract", (TextRequest r, GlossaryStore g) =>
    string.IsNullOrWhiteSpace(r.Text) ? Results.BadRequest(new { error = "Chưa có văn bản" }) : Results.Ok(TermExtractor.Extract(r.Text, g.Lookup())));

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
    var mt = string.IsNullOrWhiteSpace(r?.Mt) ? "marian" : r!.Mt!;      // chỉ có Marian gốc (pretrained)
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
