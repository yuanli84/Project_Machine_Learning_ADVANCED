/** Phím tắt và cách dùng app hiệu quả. Mọi nội dung ở đây phải khớp với tính năng thật của app. */

const K = ({ k }: { k: string }) => (
  <>{k.split("+").map((x, i) => <span key={i}>{i > 0 && "+"}<kbd>{x}</kbd></span>)}</>
);

const SHORTCUTS: { keys: string; what: string; where: string }[] = [
  { keys: "Ctrl+Alt+L", what: "Khoá hoặc mở khoá cửa sổ phụ đề nổi. Khi khoá, chuột bấm xuyên qua phụ đề để điều khiển video phía sau.", where: "Mọi lúc" },
  { keys: "Ctrl+Alt+K", what: "Mở ô \"Bạn đang xem gì?\" ngay trên phụ đề nổi để đổi ngữ cảnh mà không cần mở app.", where: "Mọi lúc" },
  { keys: "Enter", what: "Áp dụng ngữ cảnh vừa gõ; app bật glossary chủ đề phù hợp cho cả ba chức năng dịch.", where: "Ô ngữ cảnh" },
  { keys: "Esc", what: "Đóng ô ngữ cảnh trên phụ đề nổi, hoặc huỷ khoanh vùng màn hình.", where: "Ô ngữ cảnh, khoanh vùng" },
  { keys: "Ctrl+V", what: "Dán ảnh vừa chụp hoặc sao chép để dịch ngay.", where: "Dịch hình ảnh, chế độ Ảnh" },
];

export function HelpTab() {
  return (
    <div className="page">
      <div className="page-head">
        <h1>Hướng dẫn</h1>
        <p className="muted">Các phím tắt và cách dùng app hiệu quả.</p>
      </div>

      <section className="card">
        <h2>Phím tắt</h2>
        <table className="help-keys">
          <thead><tr><th>Phím</th><th>Tác dụng</th><th>Dùng ở đâu</th></tr></thead>
          <tbody>
            {SHORTCUTS.map((s) => (
              <tr key={s.keys}><td className="nowrap"><K k={s.keys} /></td><td>{s.what}</td><td>{s.where}</td></tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="card">
        <h2>Bắt đầu nhanh</h2>
        <h3>Dịch trực tiếp</h3>
        <p>Mở video, livestream hoặc cuộc họp trên máy, vào tab Dịch trực tiếp và bấm "Bắt đầu dịch". App nghe âm thanh đang phát trên
          máy và hiện phụ đề tiếng Việt trên cửa sổ nổi. Bản dịch tạm xuất hiện khi câu có khoảng bốn, năm từ, rồi được thay
          bằng bản chốt chính xác hơn sau khoảng hai giây.</p>
        <h3>Dịch hình ảnh</h3>
        <p>Với ảnh, kéo thả, dán bằng <K k="Ctrl+V" /> hoặc chọn tệp. Với chữ trên màn hình, chọn chế độ Màn hình, bấm
          "Khoanh vùng trên màn hình" rồi kéo chuột quanh chỗ có chữ cần dịch, sau đó bấm "Bắt đầu đọc màn hình". Bản dịch hiện trên
          cửa sổ phụ đề nổi, câu cũ được đẩy lên trên để đọc lại; đặt phụ đề nổi ra ngoài khung đã khoanh.</p>
        <h3>Dịch video</h3>
        <p>Kéo tệp video vào tab Dịch video. App chép lời và dịch toàn bộ video; bấm "Xem" để mở trình xem với phụ đề song ngữ.
          Bấm vào một câu trong danh sách để tua tới đoạn đó; nút "Xuất phụ đề" lưu tệp .srt tiếng Anh, tiếng Việt hoặc song ngữ.</p>
      </section>

      <section className="card">
        <h2>Dùng hiệu quả</h2>
        <ul className="help-tips">
          <li><b>Nhập ngữ cảnh trước khi xem.</b> Gõ ví dụ "trận bóng Ngoại hạng Anh" hay "F1 chặng Monaco" vào ô Bạn đang xem
            gì, hoặc bấm <K k="Ctrl+Alt+K" /> khi đang xem. App bật bảng thuật ngữ theo chủ đề nên tên riêng và thuật ngữ
            được dịch đúng hơn.</li>
          <li><b>Chỉnh cửa sổ phụ đề nổi.</b> Bấm <K k="Ctrl+Alt+L" /> để mở khoá, kéo để di chuyển, kéo mép trên hoặc dưới để
            phụ đề hiện nhiều dòng hơn và đọc lại được câu trước. Chỉnh xong thì khoá lại để bấm xuyên xuống video. Cỡ chữ,
            độ đậm của nền và việc hiện câu tiếng Anh gốc chỉnh ở tab Cài đặt.</li>
          <li><b>Khoanh vùng càng sát càng tốt.</b> Khi dịch chữ trên màn hình, vùng nhỏ giúp đọc nhanh hơn và không dịch nhầm
            chữ khác. Đặt cửa sổ phụ đề nổi ra ngoài vùng đọc để app không đọc lại chính bản dịch.</li>
          <li><b>Chọn tốc độ đọc màn hình hợp lý.</b> 4 lần mỗi giây cho phụ đề đổi nhanh, 1 lần mỗi giây nếu máy yếu.</li>
          <li><b>Máy yếu hoặc thấy trễ.</b> Trong Cài đặt, chọn Whisper base.en thay cho small.en để bản chốt ra nhanh hơn;
            lần đầu chọn cần có mạng để app tải mô hình.</li>
          <li><b>Thêm từ của riêng bạn.</b> Tab Thuật ngữ cho phép thêm tên người, tên riêng hay cách dịch mong muốn; các mục
            được áp dụng cho cả ba chức năng.</li>
          <li><b>Xem lại câu đã dịch.</b> Bật lưu lịch sử trong Cài đặt, mục Quyền riêng tư; câu từ giọng nói và từ màn hình
            đều được lưu trên máy này ở tab Lịch sử.</li>
          <li><b>Khi gặp lỗi.</b> Bấm "Khởi động lại engine" ngay dưới thông báo lỗi, không cần tắt app.</li>
        </ul>
      </section>
    </div>
  );
}
