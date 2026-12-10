using TranslatorApi.Models;

namespace TranslatorApi.Services;

public sealed class HistoryStore(Db db)
{
    public void Add(int utt, string source, string vietnamese)
    {
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "INSERT INTO history(utt,source,vietnamese,at) VALUES($u,$s,$v,$a)";
        cmd.Parameters.AddWithValue("$u", utt);
        cmd.Parameters.AddWithValue("$s", source);
        cmd.Parameters.AddWithValue("$v", vietnamese);
        cmd.Parameters.AddWithValue("$a", DateTime.UtcNow.ToString("O"));
        cmd.ExecuteNonQuery();
    }

    public List<HistoryItem> List(int limit)
    {
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT id,utt,source,vietnamese,at FROM history ORDER BY id DESC LIMIT $l";
        cmd.Parameters.AddWithValue("$l", Math.Clamp(limit, 1, 500));
        using var r = cmd.ExecuteReader();
        var list = new List<HistoryItem>();
        while (r.Read())
            list.Add(new(r.GetInt64(0), r.GetInt32(1), r.GetString(2), r.GetString(3),
                DateTime.Parse(r.GetString(4), null, System.Globalization.DateTimeStyles.RoundtripKind)));
        return list;
    }

    public int Clear()
    {
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "DELETE FROM history";
        return cmd.ExecuteNonQuery();
    }
}
