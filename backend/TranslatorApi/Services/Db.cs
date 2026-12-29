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
                topic TEXT NOT NULL DEFAULT 'chung',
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
        MigrateGlossaryTopics(c);
    }

    /// <summary>Bảng glossary cũ (trước glossary theo chủ đề) không có cột topic và chỉ cho mỗi thuật ngữ một mục.
    /// Chuyển sang bảng mới: mọi mục cũ vào chủ đề "chung", giữ nguyên id, nội dung và trạng thái bật/tắt.</summary>
    private static void MigrateGlossaryTopics(SqliteConnection c)
    {
        using (var q = c.CreateCommand())
        {
            q.CommandText = "SELECT COUNT(*) FROM pragma_table_info('glossary') WHERE name='topic'";
            if ((long)q.ExecuteScalar()! > 0) return;
        }
        using var tx = c.BeginTransaction();
        using var cmd = c.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = """
            ALTER TABLE glossary RENAME TO glossary_old;
            CREATE TABLE glossary(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                from_text TEXT NOT NULL,
                from_key TEXT NOT NULL,
                to_text TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                topic TEXT NOT NULL DEFAULT 'chung',
                UNIQUE(from_key, topic));
            INSERT INTO glossary(id, from_text, from_key, to_text, enabled, topic)
                SELECT id, from_text, from_key, to_text, enabled, 'chung' FROM glossary_old;
            DROP TABLE glossary_old;
            """;
        cmd.ExecuteNonQuery();
        tx.Commit();
    }

    public SqliteConnection Open()
    {
        var c = new SqliteConnection(_cs);
        c.Open();
        return c;
    }
}
