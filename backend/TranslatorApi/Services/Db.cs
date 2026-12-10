using Microsoft.Data.Sqlite;

namespace TranslatorApi.Services;

/// <summary>SQLite: glossary (D1), cài đặt và lịch sử (Pipeline A), video và phụ đề (Pipeline C).</summary>
public sealed class Db
{
    private readonly string _cs;

    public Db(IConfiguration cfg)
    {
        var cs = cfg.GetConnectionString("Default") ?? "Data Source=data/app.db";
        var b = new SqliteConnectionStringBuilder(cs);
        var dir = Path.GetDirectoryName(Path.GetFullPath(b.DataSource));
        if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
        _cs = cs;
        using var c = Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = """
            CREATE TABLE IF NOT EXISTS glossary(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                from_text TEXT NOT NULL,
                from_key TEXT NOT NULL,
                to_text TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                topic TEXT NOT NULL DEFAULT '',
                UNIQUE(from_key, topic));
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS history(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                utt INTEGER NOT NULL, source TEXT NOT NULL, vietnamese TEXT NOT NULL,
                at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS videos(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, path TEXT NOT NULL,
                status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0, duration REAL,
                message TEXT NOT NULL DEFAULT '', whisper TEXT NOT NULL DEFAULT '', mt TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS cues(
                video_id INTEGER NOT NULL, idx INTEGER NOT NULL,
                start_time REAL NOT NULL, end_time REAL NOT NULL, en TEXT NOT NULL, vi TEXT,
                PRIMARY KEY(video_id, idx));
            """;
        cmd.ExecuteNonQuery();
        MigrateGlossaryTopic(c);
    }

    /// <summary>
    /// Bản cũ của bảng glossary chưa có cột topic và ràng buộc UNIQUE chỉ trên from_key. Chủ đề cho phép cùng một từ
    /// có bản dịch khác nhau ở mỗi chủ đề ("cell" trong sinh học và trong viễn thông), nên ràng buộc phải là (from_key, topic).
    /// SQLite không đổi được ràng buộc tại chỗ: dựng bảng mới, chép dữ liệu cũ vào chủ đề chung (topic = ''), rồi thay bảng.
    /// </summary>
    private static void MigrateGlossaryTopic(SqliteConnection c)
    {
        using (var chk = c.CreateCommand())
        {
            chk.CommandText = "SELECT COUNT(*) FROM pragma_table_info('glossary') WHERE name='topic'";
            if ((long)chk.ExecuteScalar()! > 0) return;
        }
        using var tx = c.BeginTransaction();
        using var cmd = c.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = """
            CREATE TABLE glossary_new(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                from_text TEXT NOT NULL,
                from_key TEXT NOT NULL,
                to_text TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                topic TEXT NOT NULL DEFAULT '',
                UNIQUE(from_key, topic));
            INSERT INTO glossary_new(id, from_text, from_key, to_text, enabled, topic)
                SELECT id, from_text, from_key, to_text, enabled, '' FROM glossary;
            DROP TABLE glossary;
            ALTER TABLE glossary_new RENAME TO glossary;
            """;
        cmd.ExecuteNonQuery();
        tx.Commit();
    }

    /// <summary>Bảng settings dùng làm kho khoá-giá trị đơn giản (chủ đề đang bật, briefing, phiên bản gói chủ đề đã nạp).</summary>
    public string? GetKv(string key)
    {
        using var c = Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT value FROM settings WHERE key=$k";
        cmd.Parameters.AddWithValue("$k", key);
        return cmd.ExecuteScalar() as string;
    }

    public void SetKv(string key, string value)
    {
        using var c = Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "INSERT INTO settings(key,value) VALUES($k,$v) ON CONFLICT(key) DO UPDATE SET value=$v";
        cmd.Parameters.AddWithValue("$k", key);
        cmd.Parameters.AddWithValue("$v", value);
        cmd.ExecuteNonQuery();
    }

    public SqliteConnection Open()
    {
        var c = new SqliteConnection(_cs);
        c.Open();
        return c;
    }
}
