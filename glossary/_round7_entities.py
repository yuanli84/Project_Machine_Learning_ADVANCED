"""Vòng 7: bổ sung tri thức thực thể (tên cầu thủ, đội, giải đấu, sản phẩm, nhân vật...) vào từ khoá mỗi chủ đề, để bộ chọn chủ đề
nhận ra câu ngữ cảnh chỉ nhắc tên ("xem Knicks gặp Heat"). Định hướng bằng lỗi trên tập dev 2; số cuối đo trên tập test 2 viết mới."""
import json
from pathlib import Path

E = {
"bong_da": "haaland, mbappe, salah, kane, bellingham, vinicius, de bruyne, guardiola, klopp, ancelotti, mourinho, tottenham, newcastle, bayern, psg, juventus, inter milan, ac milan, dortmund, atletico, quang hải, công phượng, hoàng đức, park hang-seo, kim sang-sik, aff, bàn thắng, sân cỏ",
"bong_ro": "miami heat, nba, jokic, wembanyama, giannis, doncic, lebron james, kevin durant, jayson tatum, steph curry, knicks, bulls, nuggets, mavericks, bucks, spurs, triple double, dunk contest, all-star game",
"bong_chuyen": "trần thị thanh thúy, bích tuyền, zhu ting, egonu, wilfredo leon, sesc, conegliano, chuyền hai, chủ công, đối chuyền",
"tennis": "gauff, sabalenka, swiatek, medvedev, zverev, rybakina, murray, nick kyrgios, australian open, indian wells, atp finals",
"cau_long": "an se-young, lee zii jia, kunlavut, chen yufei, shi yuqi, momota, lee chong wei, lin dan, tai tzu-ying, tiến minh",
"vo_thuat": "jon jones, khabib, conor mcgregor, israel adesanya, alex pereira, islam makhachev, canelo, tyson fury, usyk, mike tyson, đấm bốc, võ đài, đai vô địch",
"golf": "scottie scheffler, rory mcilroy, tiger woods, jon rahm, augusta, liv golf, gôn thủ, cú putt, lỗ golf",
"f1": "max verstappen, lando norris, oscar piastri, charles leclerc, carlos sainz, george russell, fernando alonso, suzuka, monza, interlagos, singapore grand prix, red bull, toto wolff",
"motogp": "pecco, jorge martin, marc marquez, fabio quartararo, valentino rossi, mugello, misano, assen, sepang, phillip island, mô tô tốc độ",
"moba": "gen.g, blg, jdg, hle, geng, faker, chovy, showmaker, msi, lck, lpl, vcs, dota 2, đi rừng, đường giữa, tốc chiến",
"fps": "paper rex, sentinels, fnatic, natus vincere, navi, faze, vitality, s1mple, zywoo, tenz, cs2 major, valorant champions, iem",
"stream_slang": "ishowspeed, kai cenat, xqc, pokimane, mrbeast, độ mixi, pewpew, refund gaming, livestream, buổi live",
"game_pho_thong": "monster hunter, baldur's gate, hollow knight, cyberpunk, the witcher, call of duty, final fantasy, resident evil, god of war, palworld, black myth wukong, nintendo switch, ps5, steam deck",
"ai_internet": "claude, gemini, gpt, gpt-4, gpt-5, sam altman, anthropic, deepmind, llama, mistral, midjourney, stable diffusion",
"dien_thoai_pc": "google pixel, xiaomi, oppo, vivo, oneplus, galaxy s, iphone pro, ipad, rtx, radeon, intel core, ryzen, apple m4",
"o_to_dien": "hyundai ioniq, kia ev6, rivian, lucid, porsche taycan, mercedes eqs, model 3, model y, cybertruck, vf 3, vf 5, vf 9, xe máy điện, ô tô điện",
"ra_mat": "nintendo direct, samsung unpacked, apple event, meta connect, tesla unveils, ra mắt sản phẩm, giới thiệu mẫu mới, sự kiện công bố",
"chung_khoan": "warren buffett, berkshire, mã cổ phiếu, fpt, hpg, vnm, vcb, vic, sàn hose, hnx, upcom, robinhood, wall street bets, gamestop",
"crypto": "dogecoin, solana, xrp, cardano, shiba, usdt, tether, elon musk tweet, sàn coin, đào bitcoin",
"vi_mo": "ecb, bank of japan, boj, ngân hàng nhà nước, imf, world bank, lãi suất điều hành, giá vàng, giá dầu, tăng trưởng kinh tế",
"bao_cao_kq": "q1, q2, q3, q4, quarterly, báo cáo quý, kết quả quý, lợi nhuận quý",
"startup": "gọi vốn, quỹ đầu tư, nhà sáng lập, founder, shark tank, sequoia, a16z, kỳ lân, unicorn",
"marketing": "chuyển đổi, landing page, trang bán hàng, quảng cáo facebook, google ads, tiktok ads, email marketing, seo, thương hiệu",
"quan_tri": "sếp, trưởng phòng, kế hoạch năm, okr, kpi, họp giao ban, nhân viên, đồng nghiệp",
"phim_anh": "dune, oppenheimer, barbie, avengers, spider-man, batman, star wars, game of thrones, stranger things, christopher nolan, spielberg, disney, pixar, a24, phim chiếu rạp",
"am_nhac": "sơn tùng, đen vâu, mỹ tâm, hòa minzy, blackpink, bts, newjeans, taylor swift, drake, kendrick lamar, billie eilish, the weeknd, coachella, spotify, mv mới",
"phong_van_slang": "jimmy kimmel, jimmy fallon, stephen colbert, ellen, hot ones, met gala, monologue, oscars, golden globes, phỏng vấn sao",
"to_chuc": "nato, eu, ủy ban châu âu, european commission, quốc hội, bộ chính trị, liên hợp quốc, asean, g7, g20",
"ngoai_giao": "bộ trưởng ngoại giao, thượng đỉnh, hội đàm, tổng thống mỹ, thủ tướng, chủ tịch nước, presidential debate, tranh luận tổng thống, ngoại trưởng",
"benh_thuoc": "sốt xuất huyết, cúm, covid, ung thư, huyết áp cao, high blood pressure, đau đầu, tiêm chủng, khám bệnh, sức khỏe",
"khoa_hoc": "sao hỏa, mặt trăng, james webb, hubble, crispr, gene editing, nasa, spacex, starship, vật lý, hóa học, tiến hóa, khủng long",
"toan": "định lý, chứng minh, fermat, pythagoras, đạo hàm, tích phân, xác suất, toán cao cấp, giải tích, số học",
"lap_trinh": "rust, golang, typescript, java, c#, kotlin, bug, deploy, docker, kubernetes, leetcode, fastapi, django, node.js",
"hoc_online": "gpa, học bổng, ielts, toefl, đại học, ôn thi, pomodoro, study with me, học tiếng anh, du học",
"nau_an": "jamie oliver, gordon ramsay, bánh flan, phở, bún bò, bánh mì, nồi chiên không dầu, air fryer, món ngon, nấu cơm, làm bánh",
"du_lich": "phượt, xuyên việt, tàu hỏa, hà giang, đà lạt, sapa, phú quốc, hội an, backpack, hostel, vé máy bay",
"lam_dep": "dưỡng da, da dầu, da mụn, kem dưỡng, sunscreen, chống nắng, makeup, grwm, get ready with me, nước hoa, son môi",
"gym": "push pull legs, chris bumstead, cbum, tập tạ, tạ tay, gym tại nhà, giảm cân, tăng cơ, cardio, calisthenics",
}


# từ khoá đã có trước vòng 7 (khôi phục: giữ trong keywords để làm nguyên mẫu embedding như cũ)
KEEP = {'bong_ro': ['nba'], 'bong_chuyen': ['chuyền hai'], 'tennis': ['australian open'], 'vo_thuat': ['đai vô địch'], 'golf': ['tiger woods'], 'f1': ['spa', 'abu dhabi'], 'moba': ['faker', 'msi', 'lck', 'lpl', 'dota 2', 'đường giữa', 'tốc chiến'], 'stream_slang': ['livestream'], 'ai_internet': ['claude', 'anthropic'], 'dien_thoai_pc': ['rtx'], 'vi_mo': ['imf', 'world bank'], 'startup': ['gọi vốn', 'quỹ đầu tư', 'shark tank'], 'marketing': ['chuyển đổi', 'seo', 'thương hiệu'], 'quan_tri': ['okr', 'kpi'], 'am_nhac': ['taylor swift'], 'phong_van_slang': ['oscars'], 'to_chuc': ['nato', 'eu', 'quốc hội', 'liên hợp quốc', 'asean'], 'ngoai_giao': ['thủ tướng', 'ngoại trưởng'], 'benh_thuoc': ['ung thư'], 'khoa_hoc': ['nasa', 'spacex', 'vật lý'], 'toan': ['đạo hàm', 'tích phân', 'xác suất', 'giải tích'], 'lap_trinh': ['rust', 'java'], 'hoc_online': ['ielts', 'toefl', 'đại học', 'học tiếng anh'], 'nau_an': ['gordon ramsay'], 'du_lich': ['vé máy bay'], 'lam_dep': ['sunscreen', 'makeup'], 'gym': ['giảm cân', 'cardio']}


def main() -> None:
    p = Path(__file__).resolve().parent / "topics.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    n = 0
    for t in d["topics"]:
        # tên riêng chỉ dùng để khớp từ khoá, KHÔNG làm nguyên mẫu embedding (tên riêng làm nhiễu độ tương đồng)
        ents = [x.strip() for x in E.get(t["id"], "").split(",") if x.strip()]
        lo = {x.casefold() for x in ents}
        t["keywords"] = [k for k in t["keywords"] if k.casefold() not in lo or k in KEEP.get(t["id"], [])]
        keep = KEEP.get(t["id"], [])
        for k in keep:
            if k.casefold() not in {x.casefold() for x in t["keywords"]}: t["keywords"].append(k)
        t["entities"] = [x for x in ents if x not in keep]; n += len(t["entities"])
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print("tên riêng:", n)


if __name__ == "__main__":
    main()
