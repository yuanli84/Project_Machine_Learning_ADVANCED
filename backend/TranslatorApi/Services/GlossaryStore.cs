using Microsoft.Data.Sqlite;
using TranslatorApi.Models;

namespace TranslatorApi.Services;

public sealed class GlossaryStore(Db db)
{
    public event Action? Changed;

    /// <summary>Cắt khoảng trắng thừa và đưa về dạng Unicode NFC (tiếng Việt có thể gõ dạng dựng sẵn hoặc tổ hợp).</summary>
    public static string Norm(string s) =>
        string.Join(' ', s.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries)).Normalize(System.Text.NormalizationForm.FormC);

    /// <summary>Khoá so trùng. SQLite NOCASE chỉ xử lý ASCII nên "ĐÈN" và "đèn" phải được so ở đây.</summary>
    public static string Key(string s) => Norm(s).ToLowerInvariant();

    public List<GlossaryEntry> List()
    {
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT id, from_text, to_text, enabled FROM glossary ORDER BY id DESC";
        using var r = cmd.ExecuteReader();
        var list = new List<GlossaryEntry>();
        while (r.Read()) list.Add(new(r.GetInt64(0), r.GetString(1), r.GetString(2), r.GetInt64(3) != 0));
        return list;
    }

    /// <summary>Kiểm tra dữ liệu theo UC-04: không để trống, không trùng.
    /// Hai vế giống nhau (vd. "Spotify" → "Spotify") là hợp lệ: engine hiểu là "giữ nguyên, không dịch từ này".</summary>
    public static string? Validate(GlossaryInput i)
    {
        if (string.IsNullOrWhiteSpace(i.From) || string.IsNullOrWhiteSpace(i.To)) return "Không được để trống";
        if (i.From.Length > 200 || i.To.Length > 200) return "Tối đa 200 ký tự";
        return null;
    }

    public (GlossaryEntry? Entry, string? Error) Add(GlossaryInput i)
    {
        if (Validate(i) is { } err) return (null, err);
        try
        {
            using var c = db.Open();
            using var cmd = c.CreateCommand();
            cmd.CommandText = "INSERT INTO glossary(from_text,from_key,to_text,enabled) VALUES($f,$k,$t,$e); SELECT last_insert_rowid();";
            cmd.Parameters.AddWithValue("$f", Norm(i.From));
            cmd.Parameters.AddWithValue("$k", Key(i.From));
            cmd.Parameters.AddWithValue("$t", Norm(i.To));
            cmd.Parameters.AddWithValue("$e", i.Enabled ? 1 : 0);
            var id = (long)cmd.ExecuteScalar()!;
            Changed?.Invoke();
            return (new GlossaryEntry(id, Norm(i.From), Norm(i.To), i.Enabled), null);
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
            cmd.CommandText = "UPDATE glossary SET from_text=$f,from_key=$k,to_text=$t,enabled=$e WHERE id=$id";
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
    public (int Added, int Skipped) Import(IEnumerable<GlossaryInput> items)
    {
        int added = 0, skipped = 0;
        using var c = db.Open();
        using var tx = c.BeginTransaction();
        foreach (var i in items)
        {
            if (Validate(i) is not null) { skipped++; continue; }
            using var cmd = c.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = "INSERT OR IGNORE INTO glossary(from_text,from_key,to_text,enabled) VALUES($f,$k,$t,$e)";
            cmd.Parameters.AddWithValue("$f", Norm(i.From));
            cmd.Parameters.AddWithValue("$k", Key(i.From));
            cmd.Parameters.AddWithValue("$t", Norm(i.To));
            cmd.Parameters.AddWithValue("$e", i.Enabled ? 1 : 0);
            if (cmd.ExecuteNonQuery() > 0) added++; else skipped++;
        }
        tx.Commit();
        if (added > 0) Changed?.Invoke();
        return (added, skipped);
    }
}
