"""Vòng 5: bỏ mục có hại còn lại; bù thuật ngữ MỚI cho chủ đề còn dưới 30 mục đạt. Mọi thuật ngữ từng bị R5 đánh dấu có hại
(trong glossary/_check_cache.json) đều bị chặn, không thêm lại. Glossary chung: bỏ "Mekong" (người dịch viết lúc "Mê-kông", lúc
"Cửu Long", lúc giữ "Mekong": ép cách nào cũng giảm chrF), giữ "Mekong Delta"."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
rep = json.loads((HERE / "_check_report.json").read_text(encoding="utf-8"))
cache = json.loads((HERE / "_check_cache.json").read_text(encoding="utf-8"))
HARMFUL = {k.split("|")[1].casefold() for k, v in cache["entries"].items() if not v["r5"]}
KEEP = {"cardiac arrest"}

ADD = {
"bong_chuyen": "setter dump|chuyền hai bỏ nhỏ\nfree ball|bóng dễ\npipe attack|tấn công trung lộ hàng sau\nslide attack|đập bóng chạy chếch\nblock out|đập bóng chạm tay chắn ra ngoài\noverpass|bóng chuyền qua lưới\nrotation error|lỗi xoay vòng\nback row|hàng sau\nfront row|hàng trên\nlibero replacement|thay libero",
"tennis": "serve and volley|giao bóng lên lưới\nreturn of serve|cú trả giao bóng\nbreak back|bẻ lại game giao bóng\nhold serve|giữ game giao bóng\nbagel|thắng 6-0",
"cau_long": "net play|đánh trên lưới\ndefensive lift|nâng cầu phòng thủ\nhalf smash|đập cầu nửa lực\nrear court|cuối sân\nsingles court|sân đánh đơn\ndoubles court|sân đánh đôi",
"vo_thuat": "five-round fight|trận đấu năm hiệp\nmain event|trận đấu chính\nflying knee|đòn gối bay\nhook kick|đòn đá móc\nguillotine choke|đòn siết cổ guillotine\ntriangle choke|đòn siết tam giác\nground game|khả năng đánh dưới sàn",
"golf": "golf course|sân golf\ngolf club|gậy golf\nback nine|chín lỗ sau\nfront nine|chín lỗ đầu\nmajor championship|giải major\nsand wedge|gậy wedge cát\nfairway wood|gậy gỗ fairway\nshort game|kỹ thuật đánh gần green\nmade the cut|vượt qua vòng loại\nmissed the cut|bị loại sau hai vòng",
"fps": "trade kill|hạ gục đổi người\nentry kill|hạ gục mở màn\nlineups|cách ném vật phẩm\nretake the site|chiếm lại điểm\nplant the spike|cài spike\ndefuse the bomb|gỡ bom\nsave round|vòng giữ súng",
"stream_slang": "chat is this real|chat ơi thật không\nemote spam|spam biểu tượng cảm xúc\ngifted subs|lượt đăng ký được tặng\nsubathon|subathon",
"ra_mat": "available for pre-order|mở đặt trước\nships next week|giao hàng từ tuần sau\nnew lineup|dòng sản phẩm mới\nprice point|mức giá\nkeynote presentation|bài thuyết trình chính\nlive demo|trình diễn trực tiếp\ntech specs|thông số kỹ thuật\nlaunch date|ngày ra mắt",
"bao_cao_kq": "earnings per share|lợi nhuận trên mỗi cổ phiếu\nfull-year guidance|dự báo cả năm\nrevenue growth|tăng trưởng doanh thu",
"quan_tri": "team lead|trưởng nhóm\nproject manager|quản lý dự án\nstatus update|cập nhật tiến độ\nstand-up meeting|họp nhanh đầu ngày\nquarterly goals|mục tiêu quý\nkey results|kết quả then chốt\nperformance improvement plan|kế hoạch cải thiện hiệu suất\ncross-functional team|nhóm liên chức năng\nhiring freeze|tạm dừng tuyển dụng\norg chart|sơ đồ tổ chức",
"phim_anh": "opening weekend|tuần đầu công chiếu\nfilm festival|liên hoan phim\nCannes Film Festival|Liên hoan phim Cannes\nmovie trailer|trailer phim\nend credits|danh đề cuối phim",
"am_nhac": "music festival|lễ hội âm nhạc\nconcert tour|chuyến lưu diễn\nbackup dancers|vũ công phụ họa\nfan chant|cổ vũ đồng thanh\nlight stick|lightstick\nsold-out show|đêm diễn cháy vé\nalbum release|phát hành album\nchart-topping|đứng đầu bảng xếp hạng",
"phong_van_slang": "talk show host|người dẫn talk show\nsit-down interview|buổi phỏng vấn trực tiếp\nawards season|mùa giải thưởng\nbest actress|nữ diễn viên chính xuất sắc nhất\nbest actor|nam diễn viên chính xuất sắc nhất\nbest picture|phim hay nhất",
"benh_thuoc": "blood pressure medication|thuốc huyết áp\nside effects of the drug|tác dụng phụ của thuốc\nanxiety disorder|rối loạn lo âu\nhad a stroke|bị đột quỵ",
"hoc_online": "study session|buổi học\nlearning outcomes|kết quả học tập\nonline learning|học trực tuyến\ncourse materials|tài liệu khóa học\nexam preparation|ôn thi",
"nau_an": "baking soda|muối nở\nbaking powder|bột nở\nall-purpose flour|bột mì đa dụng\nbrown sugar|đường nâu\nheavy cream|kem tươi\nstand mixer|máy trộn bột",
"du_lich": "boarding gate|cửa lên máy bay\nwindow seat|ghế cạnh cửa sổ\naisle seat|ghế cạnh lối đi\nhotel lobby|sảnh khách sạn\ntravel tips|mẹo du lịch",
"gym": "barbell squat|squat với tạ đòn\nRomanian deadlift|deadlift kiểu Romania\nlat pulldown|kéo xô\nleg press|đạp chân\ncable fly|ép ngực bằng cáp\nshoulder press|đẩy vai\nbicep curl|cuốn tạ tay trước\ntricep extension|duỗi tay sau\ntreadmill|máy chạy bộ\npre-workout|pre-workout",
}


def main() -> None:
    removed, added, blocked = 0, 0, 0
    for tid, v in rep.items():
        if tid.startswith("_"):
            continue
        p = HERE / f"{tid}.tsv"
        bad = {f for f, _, _, _ in v["r5_bad"]} - KEEP
        out = [l for l in p.read_text(encoding="utf-8").splitlines() if l.split("\t")[0].strip() not in bad]
        removed += len(p.read_text(encoding="utf-8").splitlines()) - len(out)
        have = {l.split("\t")[0].strip().casefold() for l in out if l.strip()}
        for row in ADD.get(tid, "").splitlines():
            a, b = (x.strip() for x in row.split("|", 1))
            if a.casefold() in HARMFUL:
                blocked += 1
            elif a.casefold() not in have:
                out.append(f"{a}\t{b}"); have.add(a.casefold()); added += 1
        p.write_text("\n".join(out) + "\n", encoding="utf-8")
    c = HERE / "chung.tsv"
    lines = [l for l in c.read_text(encoding="utf-8").splitlines() if not l.startswith("Mekong\t")]
    c.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"bỏ {removed} mục có hại, thêm {added} mục mới, chặn {blocked} mục từng có hại")


if __name__ == "__main__":
    main()
