using System.Text.Json;
using Microsoft.Data.Sqlite;
using TranslatorApi.Models;

namespace TranslatorApi.Services;

/// <summary>
/// Glossary theo chủ đề: "chung" luôn bật; mỗi chủ đề (bóng đá, F1, y tế...) chỉ bật khi người dùng chọn hoặc khi bộ chọn chủ đề
/// đọc câu ngữ cảnh trong khung chat. Engine chỉ nhận các mục của "chung" + chủ đề đang bật (<see cref="ActiveEntries"/>).
/// Danh mục chủ đề và glossary mặc định nằm ở thư mục Glossary:Dir (topics.json, chung.tsv, &lt;chủ đề&gt;.tsv).
/// </summary>
public sealed class GlossaryStore
{
    public const string General = "chung";
    private const string ActiveKey = "active_topics";
    private readonly Db db;
    private readonly string? _dir;
    public TopicCatalog Catalog { get; }

    public event Action? Changed;

    public GlossaryStore(Db db, IConfiguration cfg, IHostEnvironment env)
    {
        this.db = db;
        var d = cfg["Glossary:Dir"];
        _dir = string.IsNullOrEmpty(d) ? null : Path.GetFullPath(Path.Combine(env.ContentRootPath, d));
        Catalog = TopicCatalog.Load(_dir);
    }

    /// <summary>Cắt khoảng trắng thừa và đưa về dạng Unicode NFC (tiếng Việt có thể gõ dạng dựng sẵn hoặc tổ hợp).</summary>
    public static string Norm(string s) =>
        string.Join(' ', s.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries)).Normalize(System.Text.NormalizationForm.FormC);

    /// <summary>Khoá so trùng. SQLite NOCASE chỉ xử lý ASCII nên "ĐÈN" và "đèn" phải được so ở đây.</summary>
    public static string Key(string s) => Norm(s).ToLowerInvariant();

    private string TopicOf(GlossaryInput i) =>
        string.IsNullOrWhiteSpace(i.Topic) ? General : i.Topic.Trim();

    public List<GlossaryEntry> List(string? topic = null)
    {
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT id, from_text, to_text, enabled, topic FROM glossary" +
                          (topic is null ? "" : " WHERE topic=$t") + " ORDER BY id DESC";
        if (topic is not null) cmd.Parameters.AddWithValue("$t", topic);
        using var r = cmd.ExecuteReader();
        var list = new List<GlossaryEntry>();
        while (r.Read()) list.Add(new(r.GetInt64(0), r.GetString(1), r.GetString(2), r.GetInt64(3) != 0, r.GetString(4)));
        return list;
    }

    public Dictionary<string, int> CountByTopic()
    {
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT topic, COUNT(*) FROM glossary WHERE enabled=1 GROUP BY topic";
        using var r = cmd.ExecuteReader();
        var d = new Dictionary<string, int>();
        while (r.Read()) d[r.GetString(0)] = r.GetInt32(1);
        return d;
    }

    // ---------------- chủ đề đang bật ----------------
    public List<string> ActiveTopics()
    {
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT value FROM settings WHERE key=$k";
        cmd.Parameters.AddWithValue("$k", ActiveKey);
        var v = cmd.ExecuteScalar() as string;
        if (string.IsNullOrEmpty(v)) return [];
        try { return (JsonSerializer.Deserialize<List<string>>(v) ?? []).Where(Catalog.Has).ToList(); }
        catch (JsonException) { return []; }
    }

    public List<string> SetActiveTopics(IEnumerable<string> topics)
    {
        var ids = topics.Where(Catalog.Has).Distinct().ToList();
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "INSERT INTO settings(key,value) VALUES($k,$v) ON CONFLICT(key) DO UPDATE SET value=$v";
        cmd.Parameters.AddWithValue("$k", ActiveKey);
        cmd.Parameters.AddWithValue("$v", JsonSerializer.Serialize(ids));
        cmd.ExecuteNonQuery();
        Changed?.Invoke();
        return ids;
    }

    /// <summary>Các mục gửi xuống engine: "chung" + chủ đề đang bật. Cùng một thuật ngữ có ở nhiều nơi thì mục của chủ đề thắng
    /// mục chung (từ nhiều nghĩa: "set" là "chuyền hai" khi xem bóng chuyền), giữa các chủ đề thì chủ đề bật trước thắng.</summary>
    public List<GlossaryEntry> ActiveEntries()
    {
        var active = ActiveTopics();
        var rank = new Dictionary<string, int> { [General] = int.MaxValue };
        for (var k = 0; k < active.Count; k++) rank[active[k]] = k;
        return List().Where(e => e.Enabled && rank.ContainsKey(e.Topic))
            .GroupBy(e => Key(e.From))
            .Select(g => g.OrderBy(e => rank[e.Topic]).First())
            .ToList();
    }

    /// <summary>Kiểm tra dữ liệu theo UC-04: không để trống, không trùng.
    /// Hai vế giống nhau (vd. "Spotify" → "Spotify") là hợp lệ: engine hiểu là "giữ nguyên, không dịch từ này".</summary>
    public string? Validate(GlossaryInput i)
    {
        if (string.IsNullOrWhiteSpace(i.From) || string.IsNullOrWhiteSpace(i.To)) return "Không được để trống";
        if (i.From.Length > 200 || i.To.Length > 200) return "Tối đa 200 ký tự";
        if (TopicOf(i) != General && !Catalog.Has(TopicOf(i))) return "Chủ đề không tồn tại";
        return null;
    }

    public (GlossaryEntry? Entry, string? Error) Add(GlossaryInput i)
    {
        if (Validate(i) is { } err) return (null, err);
        try
        {
            using var c = db.Open();
            using var cmd = c.CreateCommand();
            cmd.CommandText = "INSERT INTO glossary(from_text,from_key,to_text,enabled,topic) VALUES($f,$k,$t,$e,$tp); SELECT last_insert_rowid();";
            cmd.Parameters.AddWithValue("$f", Norm(i.From));
            cmd.Parameters.AddWithValue("$k", Key(i.From));
            cmd.Parameters.AddWithValue("$t", Norm(i.To));
            cmd.Parameters.AddWithValue("$e", i.Enabled ? 1 : 0);
            cmd.Parameters.AddWithValue("$tp", TopicOf(i));
            var id = (long)cmd.ExecuteScalar()!;
            Changed?.Invoke();
            return (new GlossaryEntry(id, Norm(i.From), Norm(i.To), i.Enabled, TopicOf(i)), null);
        }
        catch (SqliteException e) when (e.SqliteErrorCode == 19) // UNIQUE
        {
            return (null, "Thuật ngữ đã có trong chủ đề này");
        }
    }

    public (bool Found, string? Error) Update(long id, GlossaryInput i)
    {
        if (Validate(i) is { } err) return (false, err);
        try
        {
            using var c = db.Open();
            using var cmd = c.CreateCommand();
            cmd.CommandText = "UPDATE glossary SET from_text=$f,from_key=$k,to_text=$t,enabled=$e,topic=$tp WHERE id=$id";
            cmd.Parameters.AddWithValue("$f", Norm(i.From));
            cmd.Parameters.AddWithValue("$k", Key(i.From));
            cmd.Parameters.AddWithValue("$t", Norm(i.To));
            cmd.Parameters.AddWithValue("$e", i.Enabled ? 1 : 0);
            cmd.Parameters.AddWithValue("$tp", TopicOf(i));
            cmd.Parameters.AddWithValue("$id", id);
            var n = cmd.ExecuteNonQuery();
            if (n > 0) Changed?.Invoke();
            return (n > 0, null);
        }
        catch (SqliteException e) when (e.SqliteErrorCode == 19)
        {
            return (false, "Thuật ngữ đã có trong chủ đề này");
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
    public (int Added, int Skipped) Import(IEnumerable<GlossaryInput> items, bool notify = true)
    {
        int added = 0, skipped = 0;
        using var c = db.Open();
        using var tx = c.BeginTransaction();
        foreach (var i in items)
        {
            if (Validate(i) is not null) { skipped++; continue; }
            using var cmd = c.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = "INSERT OR IGNORE INTO glossary(from_text,from_key,to_text,enabled,topic) VALUES($f,$k,$t,$e,$tp)";
            cmd.Parameters.AddWithValue("$f", Norm(i.From));
            cmd.Parameters.AddWithValue("$k", Key(i.From));
            cmd.Parameters.AddWithValue("$t", Norm(i.To));
            cmd.Parameters.AddWithValue("$e", i.Enabled ? 1 : 0);
            cmd.Parameters.AddWithValue("$tp", TopicOf(i));
            if (cmd.ExecuteNonQuery() > 0) added++; else skipped++;
        }
        tx.Commit();
        if (added > 0 && notify) Changed?.Invoke();
        return (added, skipped);
    }

    /// <summary>Nạp glossary mặc định từ Glossary:Dir: "chung" khi bảng còn trống, và mỗi chủ đề chưa có mục nào trong bảng.
    /// Không đụng tới chủ đề đã có mục (người dùng có thể đã sửa).</summary>
    public string Seed()
    {
        if (_dir is null || !Directory.Exists(_dir)) return "không có thư mục glossary mặc định";
        var have = CountByTopic();
        var log = new List<string>();
        foreach (var topic in new[] { General }.Concat(Catalog.Topics.Select(t => t.Id)))
        {
            var f = Path.Combine(_dir, topic + ".tsv");
            if (!File.Exists(f) || (have.TryGetValue(topic, out var n) && n > 0)) continue;
            var items = File.ReadAllLines(f)
                .Where(l => l.Trim().Length > 0 && !l.TrimStart().StartsWith('#'))
                .Select(l => l.Split('\t'))
                .Where(p => p.Length >= 2)
                .Select(p => new GlossaryInput(p[0].Trim(), p[1].Trim(), true, topic));
            var (a, _) = Import(items, notify: false);
            log.Add($"{topic}: {a}");
        }
        if (log.Count > 0) Changed?.Invoke();
        return log.Count == 0 ? "đã đủ" : string.Join(", ", log);
    }
}

public sealed record TopicInfo(string Id, string Name, string Parent, string ParentName);

/// <summary>Danh mục chủ đề đọc từ topics.json (chỉ tên và nhóm; từ khoá và mô tả do engine dùng để chọn chủ đề).</summary>
public sealed class TopicCatalog
{
    public List<TopicInfo> Topics { get; } = [];
    private readonly HashSet<string> _ids = [];
    public bool Has(string id) => _ids.Contains(id);

    public static TopicCatalog Load(string? dir)
    {
        var cat = new TopicCatalog();
        var f = dir is null ? null : Path.Combine(dir, "topics.json");
        if (f is null || !File.Exists(f)) return cat;
        using var doc = JsonDocument.Parse(File.ReadAllText(f));
        var parents = doc.RootElement.GetProperty("parents").EnumerateArray()
            .ToDictionary(p => p.GetProperty("id").GetString()!, p => p.GetProperty("name").GetString()!);
        foreach (var t in doc.RootElement.GetProperty("topics").EnumerateArray())
        {
            var id = t.GetProperty("id").GetString()!;
            var parent = t.GetProperty("parent").GetString()!;
            cat.Topics.Add(new(id, t.GetProperty("name").GetString()!, parent, parents.GetValueOrDefault(parent, parent)));
            cat._ids.Add(id);
        }
        return cat;
    }
}
