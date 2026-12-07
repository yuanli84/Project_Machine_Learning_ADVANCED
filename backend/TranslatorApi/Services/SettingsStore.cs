using System.Text.Json;
using TranslatorApi.Models;

namespace TranslatorApi.Services;

public sealed class SettingsStore(Db db)
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);
    private AppSettings? _cache;
    public event Action? Changed;

    public AppSettings Get()
    {
        if (_cache is not null) return _cache;
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "SELECT value FROM settings WHERE key='app'";
        var v = cmd.ExecuteScalar() as string;
        try { _cache = v is null ? new AppSettings() : JsonSerializer.Deserialize<AppSettings>(v, Json) ?? new AppSettings(); }
        catch (JsonException) { _cache = new AppSettings(); }
        return _cache;
    }

    public string? Set(AppSettings s)
    {
        if (s.Validate() is { } err) return err;
        using var c = db.Open();
        using var cmd = c.CreateCommand();
        cmd.CommandText = "INSERT INTO settings(key,value) VALUES('app',$v) ON CONFLICT(key) DO UPDATE SET value=$v";
        cmd.Parameters.AddWithValue("$v", JsonSerializer.Serialize(s, Json));
        cmd.ExecuteNonQuery();
        _cache = s;
        Changed?.Invoke();
        return null;
    }
}
