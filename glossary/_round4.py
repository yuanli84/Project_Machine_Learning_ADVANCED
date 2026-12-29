"""Vòng 4: sửa theo kết quả vòng 3 (glossary/_check_report.json).
- Bỏ mục có hại (R5) của các chủ đề, trừ các mục y tế đổi sang cách gọi quen thuộc (người dịch phụ đề dùng) và một ngoại lệ y khoa.
- Bù cụm từ cụ thể (ít gặp trong câu thường) cho chủ đề còn dưới 30 mục đạt.
- Glossary chung: "Mekong" -> "Mê Kông" (người dịch viết vậy; giữ nguyên tiếng Anh làm chrF giảm 2,69).
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
rep = json.loads((HERE / "_check_report.json").read_text(encoding="utf-8"))

# y tế: đổi sang cách gọi quen thuộc thay vì bỏ (đúng nghĩa, dễ hiểu với người xem phổ thông)
MED_REPHRASE = {
    "diabetes": "bệnh tiểu đường", "type 2 diabetes": "tiểu đường loại 2", "heart attack": "cơn đau tim",
    "intensive care unit": "phòng chăm sóc đặc biệt", "ICU": "phòng chăm sóc đặc biệt", "dementia": "chứng mất trí nhớ",
    "booster shot": "mũi tiêm tăng cường",
}
# ngoại lệ y khoa: bản dịch người làm viết "cơn đau tim" cho "cardiac arrest" là SAI nghĩa (ngừng tim khác nhồi máu cơ tim) -> giữ
MED_KEEP = {"cardiac arrest"}

ADD = {
"bong_ro": "free throw line|vạch ném phạt\nshot clock violation|lỗi hết thời gian tấn công\nfull-court press|pressing toàn sân\nzone defense|phòng ngự khu vực\nman-to-man defense|phòng ngự kèm người\nthree-point percentage|tỷ lệ ném ba điểm",
"bong_chuyen": "jump serve|phát bóng nhảy\nfloat serve|phát bóng bay\noutside hitter|chủ công\nopposite hitter|đối chuyền\nmiddle blocker|phụ công\nback-row attack|tấn công hàng sau\nservice ace|cú phát bóng ăn điểm\nnet violation|lỗi chạm lưới\nfour-hit violation|lỗi bốn chạm\nquick attack|đập nhanh",
"tennis": "first serve|cú giao bóng một\nsecond serve|cú giao bóng hai\nservice break|bẻ game giao bóng\nbreak point|điểm break\nforehand winner|cú thuận tay ăn điểm\nbackhand slice|cú trái tay cắt bóng\ncrosscourt|đánh chéo sân\ndown the line|đánh dọc dây\nclay court|sân đất nện\ngrass court|sân cỏ\nhard court|sân cứng\nGrand Slam title|danh hiệu Grand Slam",
"cau_long": "jump smash|cú bật nhảy đập cầu\nnet kill|cú dứt điểm trên lưới\ncross-court drop|bỏ nhỏ chéo sân\nback-court clear|phông cầu cuối sân\nshort serve|giao cầu ngắn\nflick serve|giao cầu hất\nmixed doubles|đôi nam nữ\nmen's doubles|đôi nam\nwomen's doubles|đôi nữ\nwomen's singles|đơn nữ\nmen's singles|đơn nam\nBWF World Tour|BWF World Tour",
"vo_thuat": "rear-naked choke|đòn siết cổ từ phía sau\nspinning back fist|đòn đấm xoay người\nhead kick|đòn đá vào đầu\nbody shot|cú đấm vào thân\nleg kick|đòn đá chân\nsplit decision|chiến thắng không tuyệt đối\nunanimous decision|chiến thắng tuyệt đối\nweigh-in|buổi cân ký\ntitle fight|trận tranh đai\nheavyweight champion|nhà vô địch hạng nặng\nlightweight division|hạng nhẹ",
"golf": "tee shot|cú phát bóng\nchip shot|cú đánh chip\napproach shot|cú đánh tiếp cận\nputting green|khu vực gạt bóng\ndouble bogey|double bogey\nhole-in-one|hole-in-one\nhole in one|hole-in-one\nunder par|dưới par\nover par|trên par\nPGA Tour|PGA Tour\nRyder Cup|Ryder Cup\nThe Masters|The Masters",
"fps": "eco round|vòng eco\npistol round|vòng súng lục\nforce buy|force buy\nbomb site|điểm đặt bom\nentry fragger|người mở giao tranh\nin-game leader|đội trưởng chỉ huy trong trận\ncrosshair placement|đặt tâm\nspray pattern|đường đạn khi xả\nmap veto|cấm chọn bản đồ\none tap|one tap",
"stream_slang": "Twitch chat|khung chat Twitch\nTwitch streamer|streamer Twitch\nsub goal|mục tiêu đăng ký\nhype train|hype train\nchannel points|điểm kênh\nrage quit|tức quá thoát game\ntouch grass|ra ngoài hít thở đi\nno cap|không đùa đâu\nwe're so back|quay lại rồi\nit's so over|hết cứu rồi\ncracked at the game|chơi quá đỉnh\nthrowing the game|phá game\nclip that|cắt clip lại\nPogChamp|PogChamp\nsuper chat|super chat",
"ra_mat": "launch event|sự kiện ra mắt\nproduct launch|ra mắt sản phẩm\npre-order|đặt trước\nstarting price|giá khởi điểm\nrelease date|ngày phát hành\nspec sheet|bảng thông số\nhands-on review|bài trải nghiệm thực tế\nfirst impressions|ấn tượng ban đầu\nApple Event|sự kiện Apple\nGalaxy Unpacked|Galaxy Unpacked\nGoogle I/O|Google I/O\nWWDC|WWDC",
"bao_cao_kq": "earnings call|cuộc họp công bố kết quả kinh doanh\nquarterly results|kết quả kinh doanh quý\ngross margin|biên lợi nhuận gộp\noperating margin|biên lợi nhuận hoạt động\nfree cash flow|dòng tiền tự do\nshare buyback|mua lại cổ phiếu\nconsensus estimates|dự báo đồng thuận\nyear-over-year growth|tăng trưởng so với cùng kỳ",
"startup": "seed round|vòng hạt giống\nSeries A round|vòng Series A\nangel investor|nhà đầu tư thiên thần\npitch deck|bản thuyết trình gọi vốn\nterm sheet|bản điều khoản\nburn rate|tốc độ đốt tiền\nproduct-market fit|độ phù hợp sản phẩm với thị trường",
"quan_tri": "all-hands meeting|cuộc họp toàn công ty\none-on-one meeting|buổi trao đổi riêng\nperformance review|đánh giá hiệu suất\nquarterly review|đánh giá hằng quý\naction items|đầu việc cần làm\nboard of directors|hội đồng quản trị\nC-suite|ban lãnh đạo cấp cao\nlow-hanging fruit|việc dễ làm trước\ncircle back|quay lại bàn sau\ntake this offline|bàn riêng sau",
"phim_anh": "post-credits scene|cảnh sau danh đề\ncinematic universe|vũ trụ điện ảnh\nbox office|doanh thu phòng vé\nplot twist|cú twist\nseason finale|tập cuối mùa\nlead actress|nữ diễn viên chính\nlead actor|nam diễn viên chính\nsupporting actor|nam diễn viên phụ\nRotten Tomatoes|Rotten Tomatoes",
"am_nhac": "music video|MV\ndebut album|album đầu tay\nworld tour|chuyến lưu diễn thế giới\nrecord label|hãng thu âm\nBillboard Hot 100|Billboard Hot 100\ntop of the charts|vị trí đầu bảng xếp hạng\nlive performance|màn trình diễn trực tiếp\nlead single|đĩa đơn chủ đạo\nK-pop group|nhóm nhạc K-pop\nboy band|nhóm nhạc nam\ngirl group|nhóm nhạc nữ\nGrammy Award|giải Grammy",
"phong_van_slang": "red carpet|thảm đỏ\nacceptance speech|bài phát biểu nhận giải\nlate-night show|chương trình đêm khuya\nspill the tea|kể chuyện hậu trường\nthrow shade|đá xéo\ncancel culture|văn hóa tẩy chay\nA-lister|ngôi sao hạng A\nOscar nominee|người được đề cử Oscar\nGolden Globe|Quả cầu vàng",
"nau_an": "preheat the oven|làm nóng lò trước\npinch of salt|một nhúm muối\nmedium rare|chín tái\nwell done|chín kỹ\nsous chef|bếp phó\nchef's knife|dao bếp\nfrying pan|chảo rán\ncutting board|thớt\nolive oil|dầu ô liu\nsoy sauce|nước tương\nfish sauce|nước mắm",
"gym": "bench press|đẩy ngực\nprogressive overload|tăng tải dần\ncalorie deficit|thâm hụt calo\nprotein shake|sữa protein\nwhey protein|whey protein\npersonal trainer|huấn luyện viên cá nhân\npush-up|chống đẩy\npull-up|kéo xà\nrest day|ngày nghỉ\nleg day|ngày tập chân\nmuscle growth|tăng cơ",
"hoc_online": "online course|khóa học trực tuyến\nteaching assistant|trợ giảng\noffice hours|giờ tiếp sinh viên\nspaced repetition|lặp lại ngắt quãng\nfinal exam|thi cuối kỳ\nmidterm exam|thi giữa kỳ\ncritical thinking|tư duy phản biện\nKhan Academy|Khan Academy",
}


def tsv_rows(p: Path):
    return [l for l in p.read_text(encoding="utf-8").splitlines()]


def main() -> None:
    removed, rephrased, added = 0, 0, 0
    for tid, v in rep.items():
        if tid.startswith("_"):
            continue
        p = HERE / f"{tid}.tsv"
        bad = {f for f, _, _, _ in v["r5_bad"]}
        out = []
        for ln in tsv_rows(p):
            parts = ln.split("\t")
            f = parts[0].strip() if parts else ""
            if f in bad and tid == "benh_thuoc" and f in MED_REPHRASE:
                out.append(f"{f}\t{MED_REPHRASE[f]}"); rephrased += 1
            elif f in bad and not (tid == "benh_thuoc" and f in MED_KEEP):
                removed += 1
            else:
                out.append(ln)
        have = {l.split("\t")[0].strip().casefold() for l in out if l.strip()}
        for row in ADD.get(tid, "").splitlines():
            a, b = row.split("|", 1)
            if a.strip().casefold() not in have:
                out.append(f"{a.strip()}\t{b.strip()}"); have.add(a.strip().casefold()); added += 1
        p.write_text("\n".join(out) + "\n", encoding="utf-8")
    c = HERE / "chung.tsv"
    s = c.read_text(encoding="utf-8").replace("Mekong\tMekong\t", "Mekong\tMê Kông\t")
    c.write_text(s, encoding="utf-8")
    meta = json.loads((HERE / "topics.json").read_text(encoding="utf-8"))
    for t in meta["topics"]:
        if t["id"] == "benh_thuoc":
            t["keep_despite_r5"] = {"cardiac arrest": "bản dịch người làm viết 'cơn đau tim' là sai nghĩa y khoa; giữ 'ngừng tim'"}
    (HERE / "topics.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"bỏ {removed} mục có hại, đổi cách gọi {rephrased} mục y tế, thêm {added} cụm cụ thể")


if __name__ == "__main__":
    main()
