using System.Diagnostics;
using System.Text;

namespace TranslatorApi.Services;

/// <summary>Chọn file python cho engine. "auto" (mặc định trong mã nguồn): biến TRANSLATOR_PYTHON, rồi .venv của repo, rồi "python" trong PATH.
/// Máy riêng muốn ghi cố định: đặt trong appsettings.Local.json (không đưa lên git).
/// Bản app đóng gói ghi đường dẫn tương đối (python/python.exe đi kèm), tính theo thư mục của backend.</summary>
public static class PythonPath
{
    public static string Resolve(string configured, string contentRoot)
    {
        var py = (configured ?? "").Trim();
        if (py.Length == 0 || py.Equals("auto", StringComparison.OrdinalIgnoreCase))
        {
            var env = Environment.GetEnvironmentVariable("TRANSLATOR_PYTHON");
            if (!string.IsNullOrWhiteSpace(env)) return env;
            // backend/TranslatorApi -> gốc repo
            var repo = Path.GetFullPath(Path.Combine(contentRoot, "..", ".."));
            foreach (var c in new[] { Path.Combine(repo, ".venv", "Scripts", "python.exe"), Path.Combine(repo, ".venv", "bin", "python") })
                if (File.Exists(c)) return c;
            return OperatingSystem.IsWindows() ? "python.exe" : "python3";
        }
        if (Path.IsPathRooted(py) || !py.Contains('/') && !py.Contains('\\')) return py;
        return Path.GetFullPath(Path.Combine(contentRoot, py));
    }
}

/// <summary>Ghi mọi log của backend (gồm stderr đầy đủ của ba engine Python) ra data/logs/backend-yyyyMMdd.log, giữ 7 file gần nhất.
/// Khi app lỗi trên máy khác, người dùng chỉ cần gửi file này.</summary>
public sealed class FileLoggerProvider : ILoggerProvider
{
    private readonly string _dir;
    private readonly object _lock = new();
    private StreamWriter? _w;
    private string _day = "";

    public FileLoggerProvider(string dir)
    {
        _dir = dir;
        Directory.CreateDirectory(dir);
        try
        {
            foreach (var f in Directory.GetFiles(dir, "backend-*.log").OrderByDescending(f => f).Skip(7)) File.Delete(f);
        }
        catch { /* không xoá được log cũ thì thôi */ }
    }

    public string CurrentFile => Path.Combine(_dir, $"backend-{DateTime.Now:yyyyMMdd}.log");

    public ILogger CreateLogger(string category) => new L(this, category);

    internal void Write(string line)
    {
        lock (_lock)
        {
            try
            {
                var day = DateTime.Now.ToString("yyyyMMdd");
                if (_w is null || day != _day)
                {
                    _w?.Dispose();
                    _day = day;
                    _w = new StreamWriter(new FileStream(CurrentFile, FileMode.Append, FileAccess.Write, FileShare.ReadWrite), new UTF8Encoding(false))
                    { AutoFlush = true };
                }
                _w.WriteLine(line);
            }
            catch (Exception e) { Console.Error.WriteLine("[filelog] " + e.Message); }
        }
    }

    public void Dispose() { lock (_lock) { _w?.Dispose(); _w = null; } }

    private sealed class L(FileLoggerProvider p, string category) : ILogger
    {
        public IDisposable? BeginScope<TState>(TState state) where TState : notnull => null;
        public bool IsEnabled(LogLevel level) => level >= LogLevel.Information;

        public void Log<TState>(LogLevel level, EventId id, TState state, Exception? ex, Func<TState, Exception?, string> fmt)
        {
            if (!IsEnabled(level)) return;
            if (category.StartsWith("Microsoft.AspNetCore") && level < LogLevel.Warning) return;
            var cat = category[(category.LastIndexOf('.') + 1)..];
            var sb = new StringBuilder();
            sb.Append(DateTime.Now.ToString("HH:mm:ss.fff")).Append(' ').Append(level.ToString()[..4].ToUpperInvariant())
              .Append(' ').Append(cat).Append(": ").Append(fmt(state, ex));
            if (ex is not null) sb.AppendLine().Append(ex);
            p.Write(sb.ToString());
        }
    }
}

/// <summary>Electron truyền pid của nó qua TRANSLATOR_PARENT_PID. Nếu app Electron bị tắt đột ngột (crash, End task) thì backend
/// tự thoát, kéo theo ba engine Python, để không chạy ngầm ăn RAM và giữ port ở lần mở sau.</summary>
public sealed class ParentWatch(IHostApplicationLifetime life, ILogger<ParentWatch> log) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken ct)
    {
        if (!int.TryParse(Environment.GetEnvironmentVariable("TRANSLATOR_PARENT_PID"), out var pid)) return;
        Process parent;
        try { parent = Process.GetProcessById(pid); }
        catch (ArgumentException) { log.LogWarning("Tiến trình cha {Pid} đã thoát, tắt backend", pid); life.StopApplication(); return; }
        try { await parent.WaitForExitAsync(ct); }
        catch (OperationCanceledException) { return; }
        log.LogWarning("App (pid {Pid}) đã thoát, tắt backend và các engine", pid);
        life.StopApplication();
    }
}
