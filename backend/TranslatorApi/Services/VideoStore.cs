using Microsoft.Data.Sqlite;
using TranslatorApi.Models;

namespace TranslatorApi.Services;

/// <summary>Video đã tải lên và các câu (cue) đã nhận dạng và dịch.</summary>
public sealed class VideoStore
{
    private readonly Db _db;

    public VideoStore(Db db)
    {
        _db = db;
        // Backend khởi động lại thì job đang dở không còn ai chạy nữa.
        using var c = _db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "UPDATE videos SET status='error', message='Bị ngắt do ứng dụng khởi động lại. Bấm Dịch lại.' WHERE status IN ('queued','processing')";
        cmd.ExecuteNonQuery();
    }

    private const string Select = """
        SELECT v.id, v.name, v.status, v.progress, v.duration, v.message, v.whisper, v.mt, v.created_at,
               (SELECT COUNT(*) FROM cues c WHERE c.video_id = v.id) FROM videos v
        """;

    private static VideoRecord Read(SqliteDataReader r) => new(
        r.GetInt64(0), r.GetString(1), r.GetString(2), r.GetDouble(3), r.IsDBNull(4) ? null : r.GetDouble(4),
        r.GetString(5), r.GetString(6), r.GetString(7),
        DateTime.Parse(r.GetString(8), null, System.Globalization.DateTimeStyles.RoundtripKind), r.GetInt32(9));

    public VideoRecord Create(string name, string path)
    {
        using var c = _db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "INSERT INTO videos(name,path,status,created_at) VALUES($n,$p,'uploaded',$a); SELECT last_insert_rowid();";
        cmd.Parameters.AddWithValue("$n", name);
        cmd.Parameters.AddWithValue("$p", path);
        cmd.Parameters.AddWithValue("$a", DateTime.UtcNow.ToString("O"));
        return Get((long)cmd.ExecuteScalar()!)!;
    }

    public VideoRecord? Get(long id)
    {
        using var c = _db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = Select + " WHERE v.id=$id";
        cmd.Parameters.AddWithValue("$id", id);
        using var r = cmd.ExecuteReader();
        return r.Read() ? Read(r) : null;
    }

    public string? GetPath(long id)
    {
        using var c = _db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT path FROM videos WHERE id=$id";
        cmd.Parameters.AddWithValue("$id", id);
        return cmd.ExecuteScalar() as string;
    }

    public List<VideoRecord> List()
    {
        using var c = _db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = Select + " ORDER BY v.id DESC";
        using var r = cmd.ExecuteReader();
        var list = new List<VideoRecord>();
        while (r.Read()) list.Add(Read(r));
        return list;
    }

    public void SetStatus(long id, string status, string message = "", double? progress = null, double? duration = null,
        string? whisper = null, string? mt = null)
    {
        using var c = _db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = """
            UPDATE videos SET status=$s, message=$m,
                progress=COALESCE($p, progress), duration=COALESCE($d, duration),
                whisper=COALESCE($w, whisper), mt=COALESCE($t, mt) WHERE id=$id
            """;
        cmd.Parameters.AddWithValue("$s", status);
        cmd.Parameters.AddWithValue("$m", message);
        cmd.Parameters.AddWithValue("$p", (object?)progress ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$d", (object?)duration ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$w", (object?)whisper ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$t", (object?)mt ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$id", id);
        cmd.ExecuteNonQuery();
    }

    public void Delete(long id)
    {
        using var c = _db.Open();
        using var tx = c.BeginTransaction();
        foreach (var sql in new[] { "DELETE FROM cues WHERE video_id=$id", "DELETE FROM videos WHERE id=$id" })
        {
            using var cmd = c.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = sql;
            cmd.Parameters.AddWithValue("$id", id);
            cmd.ExecuteNonQuery();
        }
        tx.Commit();
    }

    // ---- cue ----
    public void ClearCues(long id)
    {
        using var c = _db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "DELETE FROM cues WHERE video_id=$id";
        cmd.Parameters.AddWithValue("$id", id);
        cmd.ExecuteNonQuery();
    }

    public void UpsertCue(long videoId, int idx, double start, double end, string en)
    {
        using var c = _db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = """
            INSERT INTO cues(video_id,idx,start_time,end_time,en) VALUES($v,$i,$s,$e,$t)
            ON CONFLICT(video_id,idx) DO UPDATE SET start_time=$s, end_time=$e, en=$t
            """;
        cmd.Parameters.AddWithValue("$v", videoId);
        cmd.Parameters.AddWithValue("$i", idx);
        cmd.Parameters.AddWithValue("$s", start);
        cmd.Parameters.AddWithValue("$e", end);
        cmd.Parameters.AddWithValue("$t", en);
        cmd.ExecuteNonQuery();
    }

    public void SetVi(long videoId, int idx, string vi)
    {
        using var c = _db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "UPDATE cues SET vi=$vi WHERE video_id=$v AND idx=$i";
        cmd.Parameters.AddWithValue("$vi", vi);
        cmd.Parameters.AddWithValue("$v", videoId);
        cmd.Parameters.AddWithValue("$i", idx);
        cmd.ExecuteNonQuery();
    }

    public List<CueRecord> Cues(long videoId, int? onlyIdx = null)
    {
        using var c = _db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT idx,start_time,end_time,en,vi FROM cues WHERE video_id=$v"
            + (onlyIdx is null ? "" : " AND idx=$i") + " ORDER BY idx";
        cmd.Parameters.AddWithValue("$v", videoId);
        if (onlyIdx is not null) cmd.Parameters.AddWithValue("$i", onlyIdx);
        using var r = cmd.ExecuteReader();
        var list = new List<CueRecord>();
        while (r.Read())
            list.Add(new(r.GetInt32(0), r.GetDouble(1), r.GetDouble(2), r.GetString(3), r.IsDBNull(4) ? null : r.GetString(4)));
        return list;
    }
}
