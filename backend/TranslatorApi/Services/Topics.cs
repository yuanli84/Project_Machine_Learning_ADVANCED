using TranslatorApi.Models;

namespace TranslatorApi.Services;

/// <summary>
/// Danh mục chủ đề có sẵn. Mỗi chủ đề là một gói thuật ngữ (file Topics/{id}.csv) nạp vào glossary với cột topic = id.
/// Người dùng bật chủ đề của buổi họp; glossary chung (topic = "") luôn được áp dụng. Thêm chủ đề mới: thêm một dòng
/// vào danh sách và một file CSV cùng tên id.
/// </summary>
public static class Topics
{
    public sealed record Def(string Id, string Name, string Description);

    public static readonly Def[] All =
    [
        new("cntt-ai", "Công nghệ thông tin và AI", "Học máy, mô hình ngôn ngữ, phần mềm, hạ tầng, an ninh mạng"),
        new("y-te", "Y tế và sức khỏe", "Bệnh, thuốc, chẩn đoán, điều trị, y tế công cộng"),
        new("tai-chinh", "Tài chính và ngân hàng", "Lãi suất, chứng khoán, báo cáo tài chính, đầu tư"),
        new("kinh-doanh", "Kinh doanh và quản trị", "Chiến lược, vận hành, nhân sự, bán hàng, khởi nghiệp"),
        new("phap-ly", "Pháp lý và hợp đồng", "Hợp đồng, tòa án, sở hữu trí tuệ, tuân thủ"),
        new("giao-duc", "Giáo dục và học thuật", "Trường học, học vị, nghiên cứu, kiểm tra đánh giá"),
        new("khoa-hoc", "Khoa học và kỹ thuật", "Vật lý, sinh học, thống kê, vũ trụ, kỹ thuật"),
        new("moi-truong", "Môi trường và năng lượng", "Khí hậu, năng lượng tái tạo, sinh thái, phát triển bền vững"),
        new("the-thao", "Thể thao", "Bóng đá, bóng rổ, quần vợt, điền kinh, bơi, võ, đua xe, giải đấu"),
        new("esport", "Thể thao điện tử (esports)", "Game thi đấu, MOBA, FPS, giải đấu, đội tuyển, thuật ngữ cộng đồng"),
        new("du-lich", "Du lịch và khách sạn", "Chuyến bay, khách sạn, tour, địa danh, hãng hàng không"),
        new("am-thuc", "Ẩm thực và nấu ăn", "Nguyên liệu, kỹ thuật nấu, món Việt và thế giới, nhà hàng"),
        new("giai-tri", "Phim ảnh, âm nhạc và giải trí", "Điện ảnh, truyền hình, âm nhạc, hòa nhạc, nghệ sĩ, giải thưởng"),
        new("chinh-tri", "Chính trị và thời sự", "Bầu cử, chính phủ, ngoại giao, quốc phòng, tổ chức quốc tế"),
        new("o-to", "Ô tô và giao thông", "Xe điện, động cơ, an toàn, mua bán xe, hãng xe, luật giao thông"),
        new("bat-dong-san", "Bất động sản và xây dựng", "Nhà ở, xây dựng, mua bán, cho thuê, nội thất"),
        new("mang-xa-hoi", "Mạng xã hội và sáng tạo nội dung", "YouTube, TikTok, người sáng tạo, chỉ số, kiếm tiền, thuật toán"),
    ];

    public static bool Exists(string id) => All.Any(t => t.Id == id);

    /// <summary>"" (glossary chung) hoặc id một chủ đề có thật. Khác thì trả null.</summary>
    public static string? Clean(string? id)
    {
        var s = (id ?? "").Trim();
        return s == "" || Exists(s) ? s : null;
    }
}
