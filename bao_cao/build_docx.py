"""bao_cao/BAO_CAO_NOP.md -> bao_cao/BAO_CAO_NOP.docx (để tải lên Google Docs hoặc mở bằng Word).

  python bao_cao/build_docx.py

Đọc đúng file Markdown của bản nộp: bìa (khối <div class="cover-nop">), tóm tắt, tiêu đề ##/###, đoạn văn, bảng, danh sách, khối code, hình.
Chữ đen, font Times New Roman; hình giữ màu.
"""
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).resolve().parent
SRC = HERE / "BAO_CAO_NOP.md"
OUT = HERE / "BAO_CAO_NOP.docx"
FONT, MONO = "Times New Roman", "Consolas"
BLACK = RGBColor(0, 0, 0)
TEXT_W = Cm(16.0)        # A4 21 cm - lề trái 3 cm - lề phải 2 cm


def set_font(run, name=FONT, size=None, bold=None, italic=None):
    run.font.name = name
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), name)
    run.font.color.rgb = BLACK
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def add_inline(par, text, size=None, base_bold=False, base_italic=False):
    """Markdown trong dòng: **đậm**, *nghiêng*, `mã`."""
    for tok in re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)", text):
        if not tok:
            continue
        if tok.startswith("**"):
            set_font(par.add_run(tok[2:-2]), size=size, bold=True, italic=base_italic)
        elif tok.startswith("`"):
            set_font(par.add_run(tok[1:-1]), name=MONO, size=(size or 12) - 1.5)
        elif tok.startswith("*"):
            set_font(par.add_run(tok[1:-1]), size=size, bold=base_bold, italic=True)
        else:
            set_font(par.add_run(tok), size=size, bold=base_bold, italic=base_italic)


def para(doc, text="", align=None, size=None, space_after=4, bold=False, italic=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(0)
    if align is not None:
        p.alignment = align
    if text:
        add_inline(p, text, size=size, base_bold=bold, base_italic=italic)
    return p


def borders(table):
    tbl = table._tbl
    pr = tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), "6")
        e.set(qn("w:color"), "000000")
        b.append(e)
    pr.append(b)


def table(doc, rows, widths_cm, header=True, size=10.5, min_h=None):
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    borders(t)
    for i, row in enumerate(rows):
        for j, cell_text in enumerate(row):
            c = t.cell(i, j)
            c.width = Cm(widths_cm[j])
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            add_inline(p, cell_text, size=size, base_bold=(header and i == 0))
        if min_h:
            t.rows[i].height = Cm(min_h)
    return t


def col_widths(rows):
    """Chia bề rộng theo độ dài nội dung, mỗi cột tối thiểu 1,8 cm."""
    ncol = len(rows[0])
    lens = [min(max(max(len(r[j]) for r in rows), 6), 90) for j in range(ncol)]
    # cột không được hẹp hơn từ dài nhất của nó (tránh ngắt giữa từ như "Pipelin|e")
    floor = [max(1.6, 0.24 * max(len(w) for r in rows for w in re.sub(r"[*`]", "", r[j]).split() or [""]) + 0.5) for j in range(ncol)]
    total = sum(lens)
    w = [max(floor[j], 16.0 * lens[j] / total) for j in range(ncol)]
    extra = sum(w) - 16.0
    if extra > 0:                       # lấy bớt từ các cột rộng hơn mức sàn của chúng
        slack = [w[j] - floor[j] for j in range(ncol)]
        tot = sum(slack) or 1
        w = [w[j] - extra * slack[j] / tot for j in range(ncol)]
    return w


def cover(doc):
    for _ in range(3):
        para(doc)
    para(doc, "Báo cáo đề tài nhóm 11:", WD_ALIGN_PARAGRAPH.CENTER, 14, 2)
    para(doc, "Xây dựng ứng dụng dịch ngôn ngữ thời gian thực", WD_ALIGN_PARAGRAPH.CENTER, 16, 2, bold=True)
    para(doc, "Dịch Anh → Việt cho giọng nói, hình ảnh và video, chạy trên máy cá nhân", WD_ALIGN_PARAGRAPH.CENTER, 13, 18)
    p = para(doc, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=18)
    p.add_run().add_picture(str(HERE / "hinh_nop" / "logo_dhxd.png"), width=Cm(4.2))
    table(doc, [["Thành viên nhóm", "MSSV"]] + [["", ""]] * 4, [8.5, 5.0], header=False, size=13, min_h=0.75)
    para(doc, space_after=14)
    table(doc, [["Thành viên nhóm", "Hoạt động trong nhóm"]] + [["", ""]] * 4, [6.75, 6.75], header=False, size=13, min_h=0.75)
    para(doc, space_after=14)
    p = para(doc, "Giáo viên hướng dẫn: ", size=13)
    p.paragraph_format.left_indent = Cm(1.25)
    p.add_run().add_break(WD_BREAK.PAGE)


def main() -> None:
    md = SRC.read_text(encoding="utf-8")
    md = re.sub(r'<div class="cover-nop">.*?</div>\s*</div>|<div class="cover-nop">.*?<div class="gv">.*?</div>\s*</div>', "", md, flags=re.S)
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin, sec.right_margin, sec.top_margin, sec.bottom_margin = Cm(3), Cm(2), Cm(2), Cm(2)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = FONT, Pt(12)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    for name, size in (("Heading 1", 14), ("Heading 2", 13)):
        h = doc.styles[name]
        h.font.name, h.font.size, h.font.bold, h.font.color.rgb = FONT, Pt(size), True, BLACK
        h.font.italic = name == "Heading 2"
        h.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        h.element.rPr.rFonts.set(qn("w:asciiTheme"), "")
        h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(12), Pt(4)
        h.paragraph_format.keep_with_next = True

    cover(doc)

    lines = md.splitlines()
    i = 0
    buf: list[str] = []

    def flush():
        if buf:
            p = para(doc, " ".join(s.strip() for s in buf), space_after=6)
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            buf.clear()

    while i < len(lines):
        ln = lines[i]
        if ln.startswith("# "):                                  # tiêu đề tài liệu: đã có trên bìa
            i += 1
            continue
        if ln.startswith('<div class="abstract">'):
            block = [ln]
            while "</div>" not in lines[i]:
                i += 1
                block.append(lines[i])
            text = re.sub(r"<[^>]+>", "", " ".join(x.strip() for x in block)).replace("Tóm tắt.", "", 1).strip()
            p = para(doc, space_after=8)
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            set_font(p.add_run("Tóm tắt. "), bold=True)
            add_inline(p, text, base_italic=True)
            i += 1
            continue
        if ln.startswith("## ") or ln.startswith("### "):
            flush()
            lvl = 1 if ln.startswith("## ") else 2
            h = doc.add_heading(level=lvl)
            add_inline(h, ln.lstrip("#").strip(), size=14 if lvl == 1 else 13, base_bold=True, base_italic=(lvl == 2))
            i += 1
            continue
        if ln.startswith("```"):
            flush()
            i += 1
            while not lines[i].startswith("```"):
                p = para(doc, space_after=0)
                p.paragraph_format.keep_with_next = True      # không tách sơ đồ sang hai trang
                set_font(p.add_run(lines[i]), name=MONO, size=7.5)
                i += 1
            para(doc, space_after=4)
            i += 1
            continue
        if ln.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            table(doc, rows, col_widths(rows))
            para(doc, space_after=4)
            continue
        m = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", ln)
        if m:
            flush()
            p = para(doc, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
            p.add_run().add_picture(str(HERE / m.group(2)), width=Cm(14.5))
            para(doc, m.group(1), WD_ALIGN_PARAGRAPH.CENTER, 11, 8, italic=True)
            i += 1
            continue
        m = re.match(r"(\d+)\.\s+(.*)", ln)
        mb = re.match(r"-\s+(.*)", ln)
        if m or mb:
            flush()
            text = (m.group(2) if m else mb.group(1))
            i += 1
            while i < len(lines) and lines[i].startswith("   ") and lines[i].strip():
                text += " " + lines[i].strip()
                i += 1
            p = para(doc, space_after=2)
            p.paragraph_format.left_indent = Cm(0.9)
            p.paragraph_format.first_line_indent = Cm(-0.6)
            add_inline(p, (f"{m.group(1)}. " if m else "• ") + text)
            continue
        if not ln.strip():
            flush()
        else:
            buf.append(ln)
        i += 1
    flush()
    doc.save(OUT)
    print("DOCX:", OUT, OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
