"""Markdown -> HTML có CSS in ấn -> Edge headless in ra PDF.

  python bao_cao/make_figures.py                       # vẽ lại hình nếu số liệu đổi
  python bao_cao/build_pdf.py                          # BAO_CAO_TONG_HOP.md -> bao_cao/BAO_CAO_TONG_HOP.pdf (bìa, mục lục)
  python bao_cao/build_pdf.py bao_cao/BAO_CAO_NOP.md --gon            # bản nộp: không bìa riêng, không mục lục, hình nhỏ
  python bao_cao/build_pdf.py bao_cao/GIAI_THICH_BAO_CAO.md           # bản giải thích: bìa + mục lục
"""
import datetime
import re
import subprocess
import sys
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "BAO_CAO_TONG_HOP.md"
HTML = ROOT / "bao_cao" / "BAO_CAO_TONG_HOP.html"
PDF = ROOT / "bao_cao" / "BAO_CAO_TONG_HOP.pdf"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

CSS = """
@page { size: A4; margin: 16mm 14mm 16mm 14mm;
  @bottom-right { content: counter(page) " / " counter(pages); font: 8pt 'Segoe UI'; color: #888; }
  @bottom-left { content: "Báo cáo tổng hợp: dịch Anh → Việt chạy local"; font: 8pt 'Segoe UI'; color: #888; } }
@page :first { @bottom-left { content: none; } @bottom-right { content: none; } }
html { font: 10pt/1.5 'Segoe UI', Arial, sans-serif; color: #191919; }
body { margin: 0; }
h1 { font-size: 20pt; line-height: 1.25; margin: 0 0 6pt; }
h2 { font-size: 14.5pt; margin: 18pt 0 6pt; padding-bottom: 3pt; border-bottom: 1.5px solid #257de0; break-after: avoid; }
h2.newpage { break-before: page; }
h3 { font-size: 12pt; margin: 14pt 0 5pt; color: #1757ac; break-after: avoid; }
h4 { font-size: 10.5pt; margin: 10pt 0 4pt; break-after: avoid; }
p, li { orphans: 3; widows: 3; }
ul, ol { padding-left: 18pt; margin: 4pt 0; }
code { font: 8.6pt Consolas, monospace; background: #f3f4f6; padding: 0 2px; border-radius: 2px; word-break: break-word; }
pre { background: #f6f7f9; border: 1px solid #e3e5e8; padding: 6pt 8pt; font-size: 8pt; line-height: 1.3; overflow: hidden;
      break-inside: avoid; }
pre code { background: none; padding: 0; font-size: 8pt; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0 8pt; font-size: 8.4pt; line-height: 1.35; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th { background: #eef4fc; text-align: left; font-weight: 600; }
th, td { border: 1px solid #d5dbe3; padding: 3pt 5pt; vertical-align: top; }
tbody tr:nth-child(even) td { background: #fafbfc; }
figure { margin: 8pt 0 12pt; text-align: center; break-inside: avoid; }
figure img { max-width: 100%; max-height: 165mm; }
figure.shot img { border: 1px solid #ccc; max-height: 150mm; }
figcaption { font-size: 8.6pt; color: #555; margin-top: 3pt; text-align: left; font-style: italic; }
hr { border: 0; border-top: 1px solid #ddd; margin: 12pt 0; }
.cover { height: 250mm; display: flex; flex-direction: column; justify-content: center; break-after: page; }
.cover .sub { font-size: 12pt; color: #555; margin-top: 10pt; }
.cover .meta { margin-top: 30pt; font-size: 10pt; color: #333; line-height: 1.8; }
.cover .bar { width: 60mm; height: 4px; background: #257de0; margin: 14pt 0; }
.toc { break-after: page; }
.toc h2 { border: 0; }
.toc ol { list-style: none; padding-left: 0; }
.toc li { margin: 2pt 0; }
.toc li.l3 { padding-left: 14pt; font-size: 9.2pt; color: #333; }
.toc a { color: inherit; text-decoration: none; }
a { color: #1757ac; }
"""


CSS_GON = """
/* bản nộp: chữ đen trắng, font Times New Roman như bìa mẫu; hình giữ màu */
html { font: 11pt/1.42 'Times New Roman', Times, serif; color: #000; }
h1 { font-size: 16pt; text-align: center; margin: 0 0 10pt; }
h2 { font-size: 13.5pt; margin: 14pt 0 5pt; border-bottom: 0; padding: 0; color: #000; }
h3 { font-size: 12pt; margin: 10pt 0 4pt; color: #000; font-style: italic; }
p { text-align: justify; margin: 4pt 0; }
table { font-size: 10.5pt; margin: 5pt 0 7pt; }
th { background: none; font-weight: bold; }
th, td { border: 1px solid #000; padding: 2pt 5pt; }
tbody tr:nth-child(even) td { background: none; }
code { background: none; font: 10pt 'Courier New', monospace; padding: 0; }
pre { background: none; border: 1px solid #000; font-size: 8.6pt; }
pre code { font-size: 8.6pt; }
a { color: #000; text-decoration: none; }
figure { margin: 6pt 0 9pt; }
figure img { max-height: 92mm; max-width: 88%; }
figcaption { font-size: 10pt; color: #000; text-align: center; font-style: italic; }
.abstract { margin: 6pt 0 10pt; }
.cover-nop { break-after: page; text-align: center; font-size: 13.5pt; line-height: 1.5; }
.cover-nop .t1 { margin-top: 24mm; }
.cover-nop .t2 { font-weight: bold; font-size: 15pt; margin-top: 4pt; }
.cover-nop img.logo { width: 40mm; margin: 14mm 0 12mm; }
.cover-nop table { width: 80%; margin: 0 10% 12mm 10%; font-size: 12.5pt; table-layout: fixed; box-sizing: border-box; }
.cover-nop td, .cover-nop th { text-align: left; padding: 3pt 6pt; height: 16pt; font-weight: normal; }
.cover-nop table { border-collapse: collapse; } .cover-nop td, .cover-nop th { border: 1px solid #000 !important; }
.cover-nop .gv { text-align: left; width: 80%; margin: 0 10%; }
"""


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    gon = "--gon" in sys.argv
    src_path = Path(args[0]).resolve() if args else SRC
    pdf = src_path.with_suffix(".pdf") if args else PDF
    if args and src_path.parent == ROOT:
        pdf = ROOT / "bao_cao" / (src_path.stem + ".pdf")
    html_path = pdf.with_suffix(".html")
    src = src_path.read_text(encoding="utf-8")
    title = src.splitlines()[0].lstrip("# ").strip()
    # Python-Markdown cần một dòng trống trước danh sách (GitHub thì không): chèn vào khi dòng trước là đoạn văn thường
    out, prev = [], ""
    for ln in src.splitlines()[1:]:
        is_item = re.match(r"\s*([-*]|\d+\.)\s", ln) is not None
        prev_item = re.match(r"\s*([-*]|\d+\.)\s", prev) is not None or prev.startswith("  ")
        if is_item and not ln.startswith(" ") and prev.strip() and not prev_item and not prev.startswith("|"):
            out.append("")
        out.append(ln)
        prev = ln
    body_md = "\n".join(out)
    html = markdown.markdown(body_md, extensions=["tables", "fenced_code", "toc", "sane_lists"],
                             extension_configs={"toc": {"toc_depth": "2-3"}})
    # ảnh đứng riêng một đoạn -> figure có chú thích (lấy từ alt)
    def fig(m):
        alt, src_ = m.group(1), m.group(2)
        cls = ' class="shot"' if re.search(r"/1[67]_", src_) else ""
        img = (src_path.parent / src_) if (src_path.parent / src_).exists() else (ROOT / src_)
        return f'<figure{cls}><img src="{img.resolve().as_uri()}" alt=""><figcaption>{alt}</figcaption></figure>'
    html = re.sub(r'<p><img alt="([^"]*)" src="([^"]+)" ?/?></p>', fig, html)
    html = re.sub(r'src="(hinh_nop/[^"]+)"', lambda m: f'src="{(src_path.parent / m.group(1)).resolve().as_uri()}"', html)
    if gon:      # bản nộp: tiêu đề ngay đầu trang 1, không bìa riêng, không mục lục, không ngắt trang theo mục
        doc = (f'<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>{title}</title><style>{CSS}{CSS_GON}'
               f'@page {{ @bottom-left {{ content: none; }} @bottom-right {{ content: counter(page); font: 10pt "Times New Roman"; color: #000; }} }}'
               f'@page :first {{ @bottom-right {{ content: none; }} }}'
               f'</style></head><body>{html}</body></html>')
        return _print(doc, html_path, pdf)
    # báo cáo tổng hợp: mục lớn bắt đầu trang mới (trừ mục đầu); bản giải thích chạy liền để đỡ trang trắng
    if src_path.stem == "BAO_CAO_TONG_HOP":
        html = re.sub(r"<h2 ", '<h2 class="newpage" ', html)
        html = html.replace('<h2 class="newpage" ', "<h2 ", 1)
    # mục lục
    heads = re.findall(r'<h([23])[^>]*? id="([^"]+)"[^>]*>(.*?)</h\1>', html)
    toc = "".join(f'<li class="l{lv}"><a href="#{i}">{re.sub("<[^>]+>", "", t)}</a></li>' for lv, i, t in heads)
    n_fig = len(re.findall(r"<figure", html))
    cover = (f'<div class="cover"><div style="font-size:11pt;color:#257de0;font-weight:600">ĐỒ ÁN HỌC MÁY NÂNG CAO</div>'
             f'<div class="bar"></div><h1>{title}</h1>'
             f'<div class="sub">{SUB.get(src_path.stem, "")}</div>'
             f'<div class="meta">Bản xuất ngày {datetime.date.today().strftime("%d/%m/%Y")}<br>{n_fig} hình<br>'
             f'Nguồn: {src_path.name}</div></div>')
    footer = FOOT.get(src_path.stem, title)
    doc = (f'<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>{title}</title><style>{CSS}'
           f'@page {{ @bottom-left {{ content: "{footer}"; }} }} @page :first {{ @bottom-left {{ content: none; }} }}</style></head><body>'
           f'{cover}<div class="toc"><h2>Mục lục</h2><ol>{toc}</ol></div>{html}</body></html>')
    _print(doc, html_path, pdf)


SUB = {"BAO_CAO_TONG_HOP": "Ba pipeline (A: giọng nói trực tiếp, B: hình ảnh, C: video), các đợt thử nghiệm, bộ dữ liệu TED theo giọng "
                           "và quy trình kiểm chứng của người",
       "BAO_CAO_DAY_DU": "Dữ liệu và cách chia tập, tối ưu ba pipeline, vấn đề và cách khắc phục, kết quả, hướng cải thiện và ý nghĩa của đề tài",
       "GIAI_THICH_BAO_CAO": "Giải thích từng mục của báo cáo nộp: khái niệm, lý do, cách đọc số liệu, và các câu hỏi thầy có thể hỏi"}


FOOT = {"BAO_CAO_TONG_HOP": "Báo cáo tổng hợp: dịch Anh → Việt chạy local",
        "GIAI_THICH_BAO_CAO": "Giải thích báo cáo nộp (tài liệu ôn tập, không nộp)",
        "BAO_CAO_DAY_DU": "Báo cáo đầy đủ đề tài nhóm 11"}


def _print(doc: str, html_path: Path, pdf: Path) -> None:
    html_path.write_text(doc, encoding="utf-8")
    prof = Path.home() / "AppData" / "Local" / "Temp" / "edge_pdf_profile"
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", html_path.as_uri()], check=True, timeout=180,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("PDF:", pdf, pdf.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
