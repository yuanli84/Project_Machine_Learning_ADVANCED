"""Tự điền nhãn giọng Việt theo TÊN người nói trong tiêu đề (quy tắc do người làm đề tài đặt), cho các dòng giọng Việt còn trống.

  python -I training/ted_accent/label_vn_names.py

- Tên có dấu tiếng Việt, hoặc gồm họ Việt + toàn âm tiết tên Việt  → điền "v" (đúng giọng Việt), ghi chú "tự gán theo tên".
- Tên lai Anh–Việt (Jenny Nguyen, Kenny Pham), hoặc không thấy tên / không có họ Việt → để trống cho người nghe kiểm.
- Tên Việt nhưng sự kiện TEDx không ở Việt Nam → vẫn điền "v" nhưng ghi chú cảnh báo (có thể là người Việt lớn lên ở nước ngoài).
Không đụng dòng đã có nhãn. Sao lưu file gốc thành review_accents_v2.backup.xlsx trước khi ghi.
"""
import re
import shutil
import sys
import unicodedata
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
XLSX = HERE / "review_accents_v2.xlsx"

SURNAMES = set("""nguyen tran le pham hoang huynh phan vu vo dang bui do ho ngo duong ly truong dinh dao doan lam luong mai ta trinh
cao ha thai quach luu chu kieu tong vuong lai nghiem phung la tieu khuc giap kha mac ung giang khong ton phi pho kim thach tang
tat ninh ong""".split())
SYLLABLES = SURNAMES | set("""thi van ngoc minh thanh thu thuy anh linh huong hoa hai hung quang tuan duc trang phuong lan khanh vy nhu
tien tri huy khoa long nam bao chau dung giang hang hieu hien hong kim loan my nga nhung oanh phuc quynh tam thao thinh thuan toan trung
tu uyen viet vinh xuan yen an binh cuong dat hau hoai huyen kiet loc luan nhan nhat phat phong quan son tai thang thong tin tung diem
dieu hanh hue khue nhi nguyet sang thoa tuyet vi duy gia hao khang khoi khoa nghia nhien phu quoc si thien thuong tram trieu tuong ut
y dong hien hy khai kiem lieu lien man nhung phuoc tham thuy trieu tuyen vuong hoang ngan nhu quyen son thuan tho uyen chi dao dieu
hoan khuong ky ninh phuc tai thoai tuong nghi cong huu hiep khuyen thach phuoc chieu nu bach chien dai dien doanh hinh hop huan
khiem lap luyen phap sinh suong tan thom thuc tinh truc tuc vien hiep dang trong ly tuyen lich luy nhan oanh phi thuat xuan""".split())
VN_LETTERS = set("ăâđêôơưĂÂĐÊÔƠƯ")
VN_EVENT = re.compile(r"(?i)hanu|uef|bach ?khoa|buv|ptnk|le ?quy ?don|greenwich|nguyen ?hue|vin ?univ|uah|luong ?the ?vinh|ba ?dinh|da ?kao|ishcmc|aishcmc|aisvn|ssis|tandi|unis|neu|ueh|hanoi|saigon|hcmc|ho ?chi ?minh|da ?nang|\bhue\b|can ?tho|hai ?phong|nha ?trang|vinuni|fpt|rmit|neu\b|ftu|"
                      r"ueh|hust|bvis|vinschool|wellspring|le ?loi|tan ?dinh|hoan ?kiem|thu ?duc|phu ?nhuan|ben ?thanh|bui ?vien|viet")


def plain(s: str) -> str:
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def speaker(title: str) -> tuple[str, str]:
    """(tên người nói, tên sự kiện) từ tiêu đề kiểu "Tựa | Tên | TEDxSựKiện" hoặc "Tên at TEDxSựKiện"."""
    parts = [p.strip() for p in title.split("|")]
    event = next((p for p in parts if p.upper().startswith("TED")), "")
    m = re.search(r"(?:^|[:\-–]\s*)([^:|\-–]+?)\s+at\s+(TEDx\S+)", title)
    if m:
        return m.group(1).strip(), m.group(2)
    names = [p for p in parts[1:] if p and not p.upper().startswith("TED")]
    return (names[0] if names else ""), event


def has_marks(name: str) -> bool:
    d = unicodedata.normalize("NFD", name)
    return any(c in VN_LETTERS for c in name) or any(c in "\u0303\u0309\u0323\u0302\u0306\u031b" for c in d)


def classify(title: str) -> tuple[str, str]:
    """('v' hoặc '', ghi chú)."""
    name, event = speaker(title or "")
    if not name:
        return "", "cần kiểm: không thấy tên người nói trong tiêu đề"
    toks = re.findall(r"[a-z]+", plain(name))
    if has_marks(name):                      # tên có dấu tiếng Việt (Kim Tuyến, Bino Vũ): chắc chắn là tên Việt
        foreign = [t for t in toks if t not in SYLLABLES]
        if not foreign:
            return "v", "tự gán theo tên (có dấu tiếng Việt)"
    has_vn_marks = any(c in VN_LETTERS for c in name) or any(unicodedata.combining(c) for c in unicodedata.normalize("NFD", name)
                                                              if c not in "\u0301\u0300")
    if len(toks) >= 2 and all(t in SYLLABLES for t in toks):   # toàn âm tiết tên Việt (Minh Giang), kể cả khi họ đứng sau
        return "v", "tự gán theo tên" + ("" if not event or VN_EVENT.search(event) else f"; LƯU Ý sự kiện {event} không ở Việt Nam, nên nghe lại")
    if not toks or not any(t in SURNAMES for t in toks):
        return "", f"cần kiểm: '{name}' không có họ Việt"
    foreign = [t for t in toks if t not in SYLLABLES]
    if foreign and not has_vn_marks:
        return "", f"cần kiểm: tên lai '{name}'"
    note = "tự gán theo tên"
    if event and not VN_EVENT.search(event):
        note += f"; LƯU Ý sự kiện {event} không ở Việt Nam, nên nghe lại"
    return "v", note


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    shutil.copy2(XLSX, HERE / "review_accents_v2.backup.xlsx")
    wb = openpyxl.load_workbook(XLSX)
    ws = wb.worksheets[0]
    head = [c.value for c in ws[1]]
    col = {h: i + 1 for i, h in enumerate(head)}
    auto, check, abroad = 0, [], []
    for r in range(2, ws.max_row + 1):
        if ws.cell(r, col["giong_doan"]).value != "vietnam" or ws.cell(r, col["giong_that"]).value:
            continue
        title = ws.cell(r, col["tieu_de"]).value or ""
        lab, note = classify(title)
        old_note = ws.cell(r, col["ghi_chu"]).value
        ws.cell(r, col["ghi_chu"]).value = f"{old_note}; {note}" if old_note else note
        if lab:
            ws.cell(r, col["giong_that"]).value = lab
            auto += 1
            if "LƯU Ý" in note:
                abroad.append(title)
        else:
            check.append((ws.cell(r, col["nguon_nhan"]).value, title, note))
    wb.save(XLSX)
    print(f"tự điền 'v': {auto} dòng (trong đó {len(abroad)} dòng sự kiện ở nước ngoài, có ghi chú cảnh báo); để bạn kiểm: {len(check)} dòng")
    for src, t, n in check:
        print(f"  [{src}] {t[:85]}  ← {n}")
    if abroad:
        print("--- tên Việt, sự kiện ở nước ngoài:")
        for t in abroad:
            print("  ", t[:100])


if __name__ == "__main__":
    main()
