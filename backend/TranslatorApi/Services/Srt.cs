using System.Text;
using TranslatorApi.Models;

namespace TranslatorApi.Services;

public static class Srt
{
    public static string Time(double seconds)
    {
        var t = TimeSpan.FromSeconds(Math.Max(0, seconds));
        return $"{(int)t.TotalHours:00}:{t.Minutes:00}:{t.Seconds:00},{t.Milliseconds:000}";
    }

    /// <param name="lang">en = tiếng Anh, vi = tiếng Việt, both = Anh ở trên, Việt ở dưới.</param>
    public static string Build(IEnumerable<CueRecord> cues, string lang)
    {
        var sb = new StringBuilder();
        int n = 0;
        foreach (var c in cues.OrderBy(c => c.Start))
        {
            string text = lang switch
            {
                "en" => c.En,
                "vi" => c.Vi ?? "",
                _ => string.IsNullOrWhiteSpace(c.Vi) ? c.En : c.En + "\n" + c.Vi,
            };
            if (string.IsNullOrWhiteSpace(text)) continue;
            sb.Append(++n).Append('\n')
              .Append(Time(c.Start)).Append(" --> ").Append(Time(Math.Max(c.End, c.Start + 0.5))).Append('\n')
              .Append(text.Trim()).Append("\n\n");
        }
        return sb.ToString();
    }
}
