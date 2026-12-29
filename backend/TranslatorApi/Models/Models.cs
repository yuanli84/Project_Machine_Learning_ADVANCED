using System.Text.Json;

namespace TranslatorApi.Models;

/// <summary>Engine của Pipeline A (dịch giọng nói trực tiếp), cấu hình ở mục "Engine" trong appsettings.json.</summary>
public sealed class EngineOptions
{
    public string Python { get; set; } = "python";
    public string Script { get; set; } = "../../pipeline_a/engine_server.py";
    public string[] ExtraArgs { get; set; } = [];
    public int MaxRestarts { get; set; } = 5;
}

/// <summary>Engine của Pipeline C (dịch video tải lên), cấu hình ở mục "VideoEngine" trong appsettings.json.</summary>
public sealed class VideoEngineOptions
{
    public string Python { get; set; } = "python";
    public string Script { get; set; } = "../pipeline_c/engine_server.py";
    public string[] ExtraArgs { get; set; } = [];
    public int MaxRestarts { get; set; } = 5;
}

/// <summary>Engine của Pipeline B (dịch chữ trong ảnh, màn hình, camera), cấu hình ở mục "ImageEngine".</summary>
public sealed class ImageEngineOptions
{
    public string Python { get; set; } = "python";
    public string Script { get; set; } = "../../pipeline_b/engine_server.py";
    public string[] ExtraArgs { get; set; } = [];
    public int MaxRestarts { get; set; } = 5;
}

/// <summary>Trạng thái engine: starting | idle | running | error | stopped (engine video: starting | idle | error).</summary>
public sealed record EngineState(string State, string Message, bool Ready);

public sealed record GlossaryEntry(long Id, string From, string To, bool Enabled, string Topic = "chung");
public sealed record GlossaryInput(string From, string To, bool Enabled = true, string? Topic = null);
public sealed record ContextRequest(string Text);
public sealed record ActiveTopicsRequest(List<string> Topics);

public sealed record AppSettings
{
    // Policy dịch / đợi và Stabilizer (gửi xuống engine)
    public int K { get; init; } = 4;
    public int Step { get; init; } = 2;
    public int HoldLast { get; init; } = 1;
    public int Agree { get; init; } = 2;
    // Whisper chốt câu (lượt hai): off | tiny.en | base.en | small.en
    public string Whisper { get; init; } = "small.en";
    // Beam của Whisper khi chốt câu (1 = nhanh nhất; 3 = mặc định, thí nghiệm A6) và model Zipformer cho bản tạm:
    // "ted" = Zipformer lớn finetune theo giọng (C4), "small" = Zipformer 20M (nhẹ CPU, cho máy yếu).
    public int WhisperBeam { get; init; } = 3;
    public string Asr { get; init; } = "ted";
    // Hiển thị overlay
    public int FontSize { get; init; } = 28;
    public double Opacity { get; init; } = 0.85;
    public bool ShowSource { get; init; } = false;
    // NFR-06: mặc định không lưu gì khi người dùng chưa đồng ý
    public bool SaveHistory { get; init; } = false;

    public string? Validate()
    {
        if (K is < 1 or > 12) return "k phải từ 1 đến 12";
        if (Step is < 1 or > 8) return "step phải từ 1 đến 8";
        if (HoldLast is < 0 or > 3) return "holdLast phải từ 0 đến 3";
        if (Agree is < 1 or > 4) return "agree phải từ 1 đến 4";
        if (Whisper is not ("off" or "tiny.en" or "base.en" or "small.en")) return "whisper phải là off, tiny.en, base.en hoặc small.en";
        if (WhisperBeam is not (1 or 3 or 4)) return "whisperBeam phải là 1, 3 hoặc 4";
        if (Asr is not ("ted" or "small")) return "asr phải là ted hoặc small";
        if (FontSize is < 12 or > 96) return "fontSize phải từ 12 đến 96";
        if (Opacity is < 0.2 or > 1.0) return "opacity phải từ 0.2 đến 1.0";
        return null;
    }
}

public sealed record HistoryItem(long Id, int Utt, string Source, string Vietnamese, DateTime At);
public sealed record StartRequest(string Source, string? Path = null, bool Realtime = true);

// ---- Pipeline C: video và phụ đề ----
/// <summary>Trạng thái: uploaded | queued | processing | done | error | cancelled.</summary>
public sealed record VideoRecord(long Id, string Name, string Status, double Progress, double? Duration,
    string Message, string Whisper, string Mt, DateTime CreatedAt, int Cues);
public sealed record CueRecord(int Idx, double Start, double End, string En, string? Vi);
public sealed record VideoDetail(VideoRecord Video, List<CueRecord> Cues);
public sealed record CueChanged(long VideoId, CueRecord Cue);
public sealed record ProcessRequest(string? Whisper = null, string? Mt = null);

// ---- Pipeline B: đọc màn hình ----
/// <summary>region: "subtitle" | "full" | [x0,y0,x1,y1] (tỉ lệ 0..1).</summary>
public sealed record ScreenStartRequest(int Monitor = 1, JsonElement? Region = null, double Fps = 2);
