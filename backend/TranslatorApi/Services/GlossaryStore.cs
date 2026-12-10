using Microsoft.Data.Sqlite;
using TranslatorApi.Models;

namespace TranslatorApi.Services;

public sealed class GlossaryStore
{
    private const string ActiveKey = "topics.active";
    private const string SeedVersion = "3";
    private readonly Db db;
    private readonly BriefingStore _briefing;
    private HashSet<string>? _active;

    public event Action? Changed;

    public GlossaryStore(Db db, BriefingStore briefing, IHostEnvironment env)
    {
        this.db = db;
        _briefing = briefing;
        // Briefing đổi thì bảng thuật ngữ hiệu lực đổi theo: các engine cần được gửi lại.
        briefing.Changed += () => Changed?.Invoke();
        SeedTopics(Path.Combine(AppContext.BaseDirectory, "Topics"), Path.Combine(env.ContentRootPath, "Topics"));
    }

    /// <summary>Cắt khoảng trắng thừa và đưa về dạng Unicode NFC (tiếng Việt có thể gõ dạng dựng sẵn hoặc tổ hợp).</summary>
    public static string Norm(string s) =>
        string.Join(' ', s.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries)).Normalize(System.Text.NormalizationForm.FormC);

    /// <summary>Khoá so trùng. SQLite NOCASE chỉ xử lý ASCII nên "ĐÈN" và "đèn" phải được so ở đây.</summary>
    public static string Key(string s) => Norm(s).ToLowerInvariant();

    public List<GlossaryEntry> List()
    {
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT id, from_text, to_text, enabled, topic FROM glossary ORDER BY id DESC";
        using var r = cmd.ExecuteReader();
        var list = new List<GlossaryEntry>();
        while (r.Read()) list.Add(new(r.GetInt64(0), r.GetString(1), r.GetString(2), r.GetInt64(3) != 0, r.GetString(4)));
        return list;
    }

    // ------------------------------------------------------------------ bảng thuật ngữ hiệu lực
    /// <summary>
    /// Bảng thuật ngữ thật sự gửi xuống engine: glossary chung + các chủ đề đang bật + thuật ngữ của phiên (briefing).
    /// Cùng một từ ở nhiều tầng thì tầng cụ thể hơn thắng: briefing &gt; chủ đề &gt; chung.
    /// </summary>
    public List<(string From, string To)> Effective()
    {
        var active = ActiveTopics();
        var best = new Dictionary<string, (int Rank, string From, string To)>();
        void Put(int rank, string from, string to)
        {
            var k = Key(from);
            if (!best.TryGetValue(k, out var old) || rank > old.Rank) best[k] = (rank, from, to);
        }
        foreach (var e in List().Where(e => e.Enabled && (e.Topic == "" || active.Contains(e.Topic))))
            Put(e.Topic == "" ? 1 : 2, e.From, e.To);
        foreach (var t in _briefing.Get().Terms) Put(3, t.From, t.To);
        return best.Values.Select(v => (v.From, v.To)).ToList();
    }

    /// <summary>Bản dịch hiện có của một thuật ngữ trong bảng hiệu lực (null nếu chưa có), để gợi ý "đã có" khi bóc thuật ngữ.</summary>
    public Func<string, string?> Lookup()
    {
        var map = Effective().ToDictionary(e => Key(e.From), e => e.To);
        return term => map.GetValueOrDefault(Key(term));
    }

    // ------------------------------------------------------------------ chủ đề
    public HashSet<string> ActiveTopics()
    {
        if (_active is not null) return _active;
        HashSet<string> set;
        try { set = (System.Text.Json.JsonSerializer.Deserialize<string[]>(db.GetKv(ActiveKey) ?? "[]") ?? []).Where(Topics.Exists).ToHashSet(); }
        catch (System.Text.Json.JsonException) { set = []; }
        return _active = set;
    }

    public List<TopicInfo> TopicList()
    {
        var active = ActiveTopics();
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT topic, COUNT(*) FROM glossary WHERE topic <> '' GROUP BY topic";
        var counts = new Dictionary<string, int>();
        using (var r = cmd.ExecuteReader()) while (r.Read()) counts[r.GetString(0)] = (int)r.GetInt64(1);
        return Topics.All.Select(t => new TopicInfo(t.Id, t.Name, t.Description, counts.GetValueOrDefault(t.Id), active.Contains(t.Id))).ToList();
    }

    /// <summary>Đặt danh sách chủ đề đang bật. Id không có trong danh mục thì bị bỏ.</summary>
    public HashSet<string> SetActiveTopics(IEnumerable<string> ids)
    {
        var set = ids.Where(Topics.Exists).ToHashSet();
        db.SetKv(ActiveKey, System.Text.Json.JsonSerializer.Serialize(set.OrderBy(x => x)));
        _active = set;
        Changed?.Invoke();
        return set;
    }

    /// <summary>
    /// Nạp gói chủ đề từ file CSV vào glossary, mỗi gói một lần (ghi nhớ phiên bản đã nạp). Không nạp lại mỗi lần chạy
    /// vì người dùng có thể đã sửa hoặc xoá mục của gói; nạp lại chỉ khi tăng SeedVersion.
    /// </summary>
    private void SeedTopics(params string[] dirs)
    {
        var dir = dirs.FirstOrDefault(Directory.Exists);
        if (dir is null) return;
        foreach (var t in Topics.All)
        {
            var file = Path.Combine(dir, t.Id + ".csv");
            var mark = "topics.seed." + t.Id;
            if (db.GetKv(mark) == SeedVersion || !File.Exists(file)) continue;
            var items = File.ReadAllLines(file, System.Text.Encoding.UTF8)
                .Select(l => l.Trim()).Where(l => l != "" && !l.StartsWith('#'))
                .Select(l => l.IndexOf(',') is var i and > 0 ? new GlossaryInput(l[..i], l[(i + 1)..], true, t.Id) : null)
                .OfType<GlossaryInput>();
            ImportCore(items, notify: false);
            db.SetKv(mark, SeedVersion);
        }
    }

    /// <summary>Kiểm tra dữ liệu theo UC-04: không để trống, không trùng.
    /// Hai vế giống nhau (vd. "Spotify" → "Spotify") là hợp lệ: engine hiểu là "giữ nguyên, không dịch từ này".</summary>
    public static string? Validate(GlossaryInput i)
    {
        if (string.IsNullOrWhiteSpace(i.From) || string.IsNullOrWhiteSpace(i.To)) return "Không được để trống";
        if (i.From.Length > 200 || i.To.Length > 200) return "Tối đa 200 ký tự";
        if (Topics.Clean(i.Topic) is null) return "Chủ đề không có trong danh mục";
        return null;
    }

    public (GlossaryEntry? Entry, string? Error) Add(GlossaryInput i)
    {
        if (Validate(i) is { } err) return (null, err);
        var topic = Topics.Clean(i.Topic)!;
        try
        {
            using var c = db.Open();
            using var cmd = c.CreateCommand();
            cmd.CommandText = "INSERT INTO glossary(from_text,from_key,to_text,enabled,topic) VALUES($f,$k,$t,$e,$p); SELECT last_insert_rowid();";
            cmd.Parameters.AddWithValue("$f", Norm(i.From));
            cmd.Parameters.AddWithValue("$k", Key(i.From));
            cmd.Parameters.AddWithValue("$t", Norm(i.To));
            cmd.Parameters.AddWithValue("$e", i.Enabled ? 1 : 0);
            cmd.Parameters.AddWithValue("$p", topic);
            var id = (long)cmd.ExecuteScalar()!;
            Changed?.Invoke();
            return (new GlossaryEntry(id, Norm(i.From), Norm(i.To), i.Enabled, topic), null);
        }
        catch (SqliteException e) when (e.SqliteErrorCode == 19) // UNIQUE
        {
            return (null, "Thuật ngữ đã tồn tại");
        }
    }

    public (bool Found, string? Error) Update(long id, GlossaryInput i)
    {
        if (Validate(i) is { } err) return (false, err);
        try
        {
            using var c = db.Open();
            using var cmd = c.CreateCommand();
            cmd.CommandText = "UPDATE glossary SET from_text=$f,from_key=$k,to_text=$t,enabled=$e,topic=$p WHERE id=$id";
            cmd.Parameters.AddWithValue("$p", Topics.Clean(i.Topic)!);
            cmd.Parameters.AddWithValue("$f", Norm(i.From));
            cmd.Parameters.AddWithValue("$k", Key(i.From));
            cmd.Parameters.AddWithValue("$t", Norm(i.To));
            cmd.Parameters.AddWithValue("$e", i.Enabled ? 1 : 0);
            cmd.Parameters.AddWithValue("$id", id);
            var n = cmd.ExecuteNonQuery();
            if (n > 0) Changed?.Invoke();
            return (n > 0, null);
        }
        catch (SqliteException e) when (e.SqliteErrorCode == 19)
        {
            return (false, "Thuật ngữ đã tồn tại");
        }
    }

    public bool Delete(long id)
    {
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "DELETE FROM glossary WHERE id=$id";
        cmd.Parameters.AddWithValue("$id", id);
        var n = cmd.ExecuteNonQuery();
        if (n > 0) Changed?.Invoke();
        return n > 0;
    }

    /// <summary>Nhập nhiều mục; mục lỗi hoặc trùng bị bỏ qua và được đếm lại.</summary>
    public (int Added, int Skipped) Import(IEnumerable<GlossaryInput> items) => ImportCore(items, notify: true);

    private (int Added, int Skipped) ImportCore(IEnumerable<GlossaryInput> items, bool notify)
    {
        int added = 0, skipped = 0;
        using var c = db.Open();
        using var tx = c.BeginTransaction();
        foreach (var i in items)
        {
            if (Validate(i) is not null) { skipped++; continue; }
            using var cmd = c.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = "INSERT OR IGNORE INTO glossary(from_text,from_key,to_text,enabled,topic) VALUES($f,$k,$t,$e,$p)";
            cmd.Parameters.AddWithValue("$f", Norm(i.From));
            cmd.Parameters.AddWithValue("$k", Key(i.From));
            cmd.Parameters.AddWithValue("$t", Norm(i.To));
            cmd.Parameters.AddWithValue("$e", i.Enabled ? 1 : 0);
            cmd.Parameters.AddWithValue("$p", Topics.Clean(i.Topic)!);
            if (cmd.ExecuteNonQuery() > 0) added++; else skipped++;
        }
        tx.Commit();
        if (notify && added > 0) Changed?.Invoke();
        return (added, skipped);
    }
}
