using System.Text.Json;
using TranslatorApi.Models;

namespace TranslatorApi.Services;

/// <summary>
/// "Chuẩn bị phiên": như phiên dịch cabin đọc trước bản phác thảo cuộc họp. Người dùng đưa vào tên riêng, từ viết tắt và
/// thuật ngữ của buổi họp; chúng được gộp vào glossary (ưu tiên cao nhất) và đưa cho Whisper làm từ khoá gợi ý.
/// Lưu trong SQLite để chuẩn bị trước, họp sau; bấm Xoá khi sang buổi khác.
/// </summary>
public sealed class BriefingStore(Db db)
{
    private const string Key = "briefing";
    private const int MaxNotes = 4000;
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);
    private readonly object _lock = new();
    private Briefing? _cache;

    public event Action? Changed;

    public Briefing Get()
    {
        lock (_lock)
        {
            if (_cache is not null) return _cache;
            var v = db.GetKv(Key);
            try { _cache = v is null ? Empty() : JsonSerializer.Deserialize<Briefing>(v, Json) ?? Empty(); }
            catch (JsonException) { _cache = Empty(); }
            return _cache;
        }
    }

    private static Briefing Empty() => new([], "");

    /// <summary>Thay toàn bộ briefing (dùng khi sửa danh sách). Mục trống hoặc quá dài bị bỏ, trùng thì giữ mục sau.</summary>
    public Briefing Set(Briefing b)
    {
        var terms = new Dictionary<string, BriefingTerm>();
        foreach (var t in b.Terms ?? [])
            if (Clean(t.From, t.To) is { } c) terms[GlossaryStore.Key(c.From)] = c;
        var notes = (b.Notes ?? "").Trim();
        if (notes.Length > MaxNotes) notes = notes[^MaxNotes..];
        return Save(new Briefing([.. terms.Values], notes));
    }

    public Briefing Clear() => Save(Empty());

    /// <summary>
    /// Một dòng gõ vào ô chat. "A = B" (cũng nhận "→", "->", "=>") là thuật ngữ: A tiếng Anh thì áp trên câu nguồn,
    /// A tiếng Việt thì thay trên bản dịch. Dòng khác là ghi chú.
    /// </summary>
    public NoteResult AddNote(string text)
    {
        var added = new List<BriefingTerm>();
        var notes = new List<string>();
        foreach (var raw in (text ?? "").Split('\n'))
        {
            var line = raw.Trim();
            if (line == "") continue;
            if (SplitRule(line) is { } t) added.Add(t); else notes.Add(line);
        }
        var cur = Get();
        var merged = cur.Terms.ToDictionary(t => GlossaryStore.Key(t.From));
        foreach (var t in added) merged[GlossaryStore.Key(t.From)] = t;
        var allNotes = string.Join('\n', new[] { cur.Notes }.Concat(notes).Where(x => x != ""));
        var b = Set(new Briefing([.. merged.Values], allNotes));
        return new NoteResult(b, added, notes.Count > 0);
    }

    internal static BriefingTerm? SplitRule(string line)
    {
        // Lấy dấu phân cách xuất hiện sớm nhất ("=>" đứng trước "=" khi cùng vị trí).
        var best = (Index: -1, Len: 0);
        foreach (var sep in new[] { "=>", "->", "→", "=" })
        {
            var i = line.IndexOf(sep, StringComparison.Ordinal);
            if (i > 0 && (best.Index < 0 || i < best.Index)) best = (i, sep.Length);
        }
        return best.Index < 0 ? null : Clean(line[..best.Index], line[(best.Index + best.Len)..]);
    }

    private static BriefingTerm? Clean(string from, string to)
    {
        from = GlossaryStore.Norm(from ?? ""); to = GlossaryStore.Norm(to ?? "");
        return from == "" || to == "" || from.Length > 200 || to.Length > 200 ? null : new BriefingTerm(from, to);
    }

    private Briefing Save(Briefing b)
    {
        lock (_lock)
        {
            db.SetKv(Key, JsonSerializer.Serialize(b, Json));
            _cache = b;
        }
        Changed?.Invoke();
        return b;
    }

    /// <summary>Các từ tiếng Anh của phiên, đưa cho Whisper làm gợi ý chính tả (Whisper nghe tiếng Anh nên bỏ vế tiếng Việt).</summary>
    public List<string> WhisperKeywords() =>
        [.. Get().Terms.Select(t => t.From).Where(IsEnglish).Distinct(StringComparer.OrdinalIgnoreCase)];

    internal static bool IsEnglish(string s) =>
        s.Any(char.IsLetter) && !s.Any(ch => ch is >= 'À' and <= 'ỿ');
}
