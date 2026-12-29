using System.Text.Json;
using Microsoft.AspNetCore.SignalR;
using Microsoft.AspNetCore.StaticFiles;
using TranslatorApi.Models;
using TranslatorApi.Services;

var builder = WebApplication.CreateBuilder(args);
// Cấu hình riêng của từng máy (vd. đường dẫn Python), không đưa lên git; ghi đè appsettings.json.
builder.Configuration.AddJsonFile("appsettings.Local.json", optional: true, reloadOnChange: false);

// Log đầy đủ ra file (data/logs), để chẩn đoán lỗi trên máy người dùng: thiếu driver âm thanh, thiếu RAM, engine sập...
var logDir = Path.GetFullPath(Path.Combine(builder.Environment.ContentRootPath, builder.Configuration["Storage:LogsDir"] ?? "data/logs"));
var fileLog = new FileLoggerProvider(logDir);
builder.Logging.AddProvider(fileLog);
builder.Services.AddHostedService<ParentWatch>();

// Ba engine Python chạy song song: Pipeline A (dịch giọng nói trực tiếp), B (dịch chữ trong ảnh/màn hình/camera)
// và C (dịch video tải lên).
builder.Services.Configure<EngineOptions>(builder.Configuration.GetSection("Engine"));
builder.Services.Configure<VideoEngineOptions>(builder.Configuration.GetSection("VideoEngine"));
builder.Services.Configure<ImageEngineOptions>(builder.Configuration.GetSection("ImageEngine"));
builder.Services.AddSingleton<Db>();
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

// Glossary mặc định (Glossary:Dir): "chung" khi bảng còn trống, và mỗi chủ đề chưa có mục nào. Không đụng tới mục đã có.
app.Logger.LogInformation("Glossary mặc định: {Log}", app.Services.GetRequiredService<GlossaryStore>().Seed());
app.Services.GetRequiredService<VideoPipeline>();    // đăng ký nhận sự kiện của engine ngay khi khởi động
app.Services.GetRequiredService<ImageService>();
app.UseCors();

app.MapHub<TranslationHub>("/hub");

// Electron kiểm tra đúng backend của app đang chạy ở port này (không nhầm với chương trình khác chiếm port).
app.MapGet("/api/ping", () => Results.Ok(new { app = "translator-api", log = fileLog.CurrentFile }));
app.MapGet("/api/health", (EngineHost h) => Results.Ok(h.State));            // engine Pipeline A
app.MapGet("/api/video/health", (VideoEngineHost h) => Results.Ok(h.State));  // engine Pipeline C
app.MapGet("/api/image/health", (ImageEngineHost h) => Results.Ok(h.State));  // engine Pipeline B

// Nút "Khởi động lại engine" trên thanh trạng thái: a = giọng nói, b = ảnh/màn hình, c = video.
app.MapPost("/api/engines/{name}/restart", (string name, EngineHost a, ImageEngineHost b, VideoEngineHost c) =>
{
    switch (name) { case "a": a.Restart(); break; case "b": b.Restart(); break; case "c": c.Restart(); break; default: return Results.NotFound(); }
    return Results.Ok(new { restarting = name });
});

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
app.MapGet("/api/glossary", (GlossaryStore g, string? topic) => g.List(topic));

// ---- Glossary theo chủ đề + khung chat ngữ cảnh ----
object TopicsView(GlossaryStore g)
{
    var counts = g.CountByTopic();
    var active = g.ActiveTopics();
    return new
    {
        general = counts.GetValueOrDefault(GlossaryStore.General),
        active,
        topics = g.Catalog.Topics.Select(t => new { t.Id, t.Name, t.Parent, t.ParentName,
                                                     count = counts.GetValueOrDefault(t.Id), active = active.Contains(t.Id) }),
    };
}
app.MapGet("/api/topics", (GlossaryStore g) => Results.Ok(TopicsView(g)));
app.MapPut("/api/topics/active", (ActiveTopicsRequest r, GlossaryStore g) =>
{
    g.SetActiveTopics(r.Topics ?? []);
    return Results.Ok(TopicsView(g));
});
// Người dùng gõ ngữ cảnh ("đang xem F1 chặng Monaco"): engine A chọn chủ đề (từ khoá, rồi model embedding), backend bật đúng
// các glossary đó. Không nhận ra chủ đề nào thì giữ nguyên các chủ đề đang bật.
app.MapPost("/api/context", async (ContextRequest r, EngineHost h, GlossaryStore g) =>
{
    if (string.IsNullOrWhiteSpace(r.Text)) return Results.BadRequest(new { error = "Hãy nhập ngữ cảnh" });
    if (!h.State.Ready) return Results.Json(new { error = "Engine chưa sẵn sàng" }, statusCode: 409);
    var res = await h.ClassifyAsync(r.Text.Trim());
    if (res is null) return Results.Json(new { error = "Không đọc được ngữ cảnh (engine không trả lời)" }, statusCode: 504);
    var picked = res.Value.TryGetProperty("topics", out var tp) && tp.ValueKind == JsonValueKind.Array
        ? tp.EnumerateArray().Select(x => x.GetString() ?? "").Where(g.Catalog.Has).ToList() : [];
    if (picked.Count > 0) g.SetActiveTopics(picked);
    return Results.Ok(new { picked, result = res, view = TopicsView(g) });
});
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
    var mt = string.IsNullOrWhiteSpace(r?.Mt) ? "marian" : r!.Mt!;      // chỉ còn Marian (đã finetune), báo cáo mục 9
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
