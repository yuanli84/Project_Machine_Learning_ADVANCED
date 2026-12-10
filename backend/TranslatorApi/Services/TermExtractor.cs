using System.Text.RegularExpressions;
using TranslatorApi.Models;

namespace TranslatorApi.Services;

/// <summary>
/// Đọc một văn bản tiếng Anh (agenda, slide, ghi chú cuộc họp) và tìm ứng viên thuật ngữ, như phiên dịch cabin gạch chân
/// những chỗ cần tra trước. Không dùng model, chỉ dùng dấu hiệu bề mặt, nên chạy tức thì và dễ kiểm tra:
///  - acronym: từ viết hoa toàn bộ (ARR, NATO, GPU);
///  - name: tên riêng, một hoặc nhiều chữ viết hoa liền nhau (Project Apollo, Kubernetes, PyTorch, iPhone);
///  - phrase: cụm 2–3 từ thường lặp lại từ 2 lần (supply chain, machine learning).
/// Tên riêng và từ viết tắt được gợi ý "giữ nguyên" vì Marian hay dịch bậy chúng ("Spotify" → "thống kê").
/// Cụm thường thì để trống bản dịch cho người dùng điền, vì đoán sai nguy hiểm hơn để trống.
/// </summary>
public static class TermExtractor
{
    public const int MaxChars = 200_000;
    public const int MaxResults = 40;

    // Tách câu ở . ! ? và xuống dòng, trừ sau chữ viết tắt thường gặp ("Mr. Minh", "e.g. this") để không cắt đôi cụm tên.
    private static readonly Regex Sentences = new(
        @"(?<!\b(?:Mr|Mrs|Ms|Dr|Prof|St|vs|etc)\.)(?<!\be\.g\.)(?<!\bi\.e\.)(?<=[.!?])\s+|\r?\n+", RegexOptions.Compiled);
    private static readonly Regex Word = new(@"[A-Za-z][A-Za-z0-9&+#'’\-]*", RegexOptions.Compiled);

    // Từ viết hoa chữ đầu nhưng không phải tên riêng khi đứng đầu câu hoặc đầu cụm.
    private static readonly HashSet<string> Lead = new(StringComparer.OrdinalIgnoreCase)
    {
        "the", "a", "an", "this", "that", "these", "those", "our", "my", "your", "their", "his", "her", "its", "we", "you",
        "they", "he", "she", "it", "i", "in", "on", "at", "for", "to", "of", "and", "but", "or", "so", "if", "when", "while",
        "after", "before", "then", "today", "also", "however", "please", "let", "here", "there", "what", "why", "how", "who",
        "which", "next", "first", "second", "third", "finally", "overall", "monday", "tuesday", "wednesday", "thursday",
        "friday", "saturday", "sunday", "january", "february", "march", "april", "may", "june", "july", "august",
        "september", "october", "november", "december", "yes", "no", "ok", "okay", "thanks", "thank", "hello", "hi",
    };

    // Từ chức năng thường gặp: cụm có chúng thì không phải thuật ngữ.
    private static readonly HashSet<string> Stop = new(StringComparer.OrdinalIgnoreCase)
    {
        "the", "a", "an", "and", "or", "but", "if", "of", "to", "in", "on", "at", "by", "for", "with", "from", "as", "is",
        "are", "was", "were", "be", "been", "being", "have", "has", "had", "do", "does", "did", "will", "would", "can",
        "could", "should", "may", "might", "must", "this", "that", "these", "those", "it", "its", "we", "you", "they", "he",
        "she", "i", "me", "us", "them", "our", "your", "their", "my", "his", "her", "not", "no", "so", "than", "then", "there",
        "here", "what", "which", "who", "whom", "when", "where", "why", "how", "all", "any", "each", "some", "more", "most",
        "other", "such", "only", "own", "same", "too", "very", "just", "also", "about", "into", "over", "after", "before",
        "up", "down", "out", "off", "again", "once", "now", "going", "get", "got", "make", "made", "like", "need", "want",
        "let", "one", "two", "three", "new", "good", "well", "yes", "okay", "really", "think", "know", "see", "say",
    };

    public static List<TermCandidate> Extract(string text, Func<string, string?> lookup)
    {
        text = (text ?? "").Length > MaxChars ? text![..MaxChars] : text ?? "";
        var found = new Dictionary<string, (string Term, string Kind, int Count)>(StringComparer.OrdinalIgnoreCase);
        var phraseCount = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);

        foreach (var sentence in Sentences.Split(text))
        {
            var ws = Word.Matches(sentence);
            if (ws.Count == 0) continue;
            CollectNames(ws, found);
            CollectPhrases(ws, phraseCount);
        }

        // Cụm con trùng số lần với cụm dài hơn thì bỏ ("machine learning" 3 lần nằm trong "machine learning model" 3 lần).
        var phrases = phraseCount.Where(p => p.Value >= 2).ToList();
        foreach (var (p, n) in phrases)
        {
            if (phrases.Any(q => q.Key.Length > p.Length && q.Value >= n && q.Key.Contains(p, StringComparison.OrdinalIgnoreCase)))
                continue;
            if (!found.ContainsKey(p)) found[p] = (p, "phrase", n);
        }

        var rank = new Dictionary<string, int> { ["acronym"] = 3, ["name"] = 3, ["phrase"] = 2 };
        return found.Values
            .Select(f =>
            {
                var known = lookup(f.Term);
                var suggestion = known ?? (f.Kind == "phrase" ? null : f.Term);
                return (Cand: new TermCandidate(f.Term, f.Count, f.Kind, suggestion, known is not null), Score: rank[f.Kind] * f.Count);
            })
            .OrderBy(x => x.Cand.Known).ThenByDescending(x => x.Score).ThenBy(x => x.Cand.Term, StringComparer.OrdinalIgnoreCase)
            .Take(MaxResults).Select(x => x.Cand).ToList();
    }

    private static bool IsAcronym(string w)
    {
        var letters = w.Count(char.IsLetter);
        return letters >= 2 && w.Length <= 10 && w.All(c => char.IsUpper(c) || char.IsDigit(c) || c is '&' or '+') && w.Any(char.IsUpper);
    }

    // PyTorch, GitHub, iPhone: có chữ hoa nằm sau một chữ thường.
    private static bool IsCamel(string w) => Regex.IsMatch(w, "[a-z][A-Z]");

    private static bool IsProper(string w) => char.IsUpper(w[0]) || IsCamel(w);

    private static string Trim(string w) => w.TrimEnd('\'', '’', '-').Replace("'s", "").Replace("’s", "");

    private static void CollectNames(MatchCollection ws, Dictionary<string, (string Term, string Kind, int Count)> found)
    {
        for (int i = 0; i < ws.Count;)
        {
            if (!IsProper(ws[i].Value)) { i++; continue; }
            int j = i;
            // mở rộng: các từ viết hoa liền nhau, cách nhau đúng một dấu cách
            while (j + 1 < ws.Count && IsProper(ws[j + 1].Value) && ws[j + 1].Index - (ws[j].Index + ws[j].Length) == 1
                   && j + 1 - i < 3) j++;
            var run = Enumerable.Range(i, j - i + 1).Select(k => Trim(ws[k].Value)).Where(x => x != "").ToList();
            bool atStart = i == 0;
            // Bỏ từ dẫn ("The", "Our", "Today"...) ở đầu cụm; còn lại một chữ thường viết hoa vì đứng đầu câu thì bỏ.
            bool stripped = false;
            while (run.Count > 0 && Lead.Contains(run[0]) && !IsAcronym(run[0])) { run.RemoveAt(0); stripped = true; }
            if (run.Count == 1 && atStart && !stripped && !IsAcronym(run[0]) && !IsCamel(run[0])) run.Clear();
            if (run.Count == 1 && run[0].Length < 2) run.Clear();
            if (run.Count > 0)
            {
                var term = string.Join(' ', run);
                var kind = run.Count == 1 && IsAcronym(run[0]) ? "acronym" : "name";
                found[term] = found.TryGetValue(term, out var old) ? (old.Term, old.Kind, old.Count + 1) : (term, kind, 1);
            }
            i = j + 1;
        }
    }

    private static void CollectPhrases(MatchCollection ws, Dictionary<string, int> count)
    {
        var w = ws.Select(m => m.Value).ToList();
        // Chữ đầu câu viết hoa chỉ vì đứng đầu câu ("Supply chain delays..."): hạ xuống để tính chung với "supply chain".
        if (w[0].Length > 1 && char.IsUpper(w[0][0]) && w[0].Skip(1).All(c => char.IsLower(c) || c == '-')) w[0] = char.ToLowerInvariant(w[0][0]) + w[0][1..];
        for (int n = 2; n <= 3; n++)
            for (int i = 0; i + n <= w.Count; i++)
            {
                var gram = w.GetRange(i, n);
                // chỉ cụm gồm toàn từ thường, đủ dài, không có từ chức năng, và các từ nằm sát nhau (không bị dấu câu ngắt)
                if (gram.Any(g => g.Length < 3 || Stop.Contains(g) || char.IsUpper(g[0]) || !g.All(c => char.IsLower(c) || c == '-'))) continue;
                if (Enumerable.Range(i, n - 1).Any(k => ws[k + 1].Index - (ws[k].Index + ws[k].Length) != 1)) continue;
                var key = string.Join(' ', gram);
                count[key] = count.GetValueOrDefault(key) + 1;
            }
    }
}
