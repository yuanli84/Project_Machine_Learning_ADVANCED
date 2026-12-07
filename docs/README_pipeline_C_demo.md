# Dịch phụ đề video EN→VI (chạy local)

> **Cài trên máy khác (laptop):** xem [HUONG_DAN_CAI_DAT.md](HUONG_DAN_CAI_DAT.md).

Đưa một video tiếng Anh vào, app nhận dạng lời nói, dịch sang tiếng Việt và phát video với phụ đề song ngữ
(tiếng Anh ở trên, tiếng Việt ở dưới). Màn hình chia 8 phần cho video, 2 phần bên phải cho danh sách câu.

```
Electron + React ── thư viện video, trình xem 8:2 với phụ đề song ngữ, thuật ngữ
      │  REST (tải video, xuất .srt)  +  SignalR (tiến độ, từng câu vừa dịch xong)
ASP.NET Core (.NET 10) ─ SQLite (video, câu phụ đề, thuật ngữ), hàng đợi, quản lý và tự khởi động lại engine
      │  stdin/stdout, mỗi dòng một JSON
Engine Python ───── faster-whisper (thời gian từng từ) → gom từ thành câu → Marian/NLLB (CTranslate2) → thuật ngữ
```

| Thư mục | Nội dung |
|---|---|
| `backend/pipeline_c/` | Engine Python (xem `backend/pipeline_c/README.md`) |
| `backend/TranslatorApi/` | Backend .NET 10 |
| `frontend/` | Electron + React + TypeScript (Vite) |

## Cài đặt (làm một lần)
Cần: Python 3.10+, .NET 10 SDK, Node.js 20+.

```
cd backend\pipeline_c
pip install -r requirements.txt
python tools\convert_mt.py --kind marian     # tải và convert model dịch (bắt buộc)
python tools\convert_mt.py --kind nllb       # tuỳ chọn: chậm hơn, thường dịch tốt hơn

cd ..\..\frontend
npm install
```
Model Whisper không cần tải trước: lần đầu dùng model nào, app tự tải về `backend/pipeline_c/models/whisper` (cần Internet).

Nếu `python` trên máy không phải bản đã cài thư viện trên, đặt đường dẫn đúng trong
`backend/TranslatorApi/appsettings.json` (`Engine:Python`), ví dụ `python.exe` trong venv.

## Chạy
Từ thư mục gốc dự án:
```
npm run setup      # lần đầu: cài thư viện giao diện (frontend/node_modules)
npm run dev:all
```
(Tương đương `cd frontend && npm install && npm run dev:all`.)
Chạy backend, Vite và Electron trong cùng một terminal (log có nhãn `[api]`, `[vite]`, `[app]`); Electron chỉ mở khi
backend và Vite đã lên. Backend tự chạy engine Python. Đợi góc trái dưới báo "Sẵn sàng". Đóng cửa sổ app hoặc Ctrl+C là tắt cả ba.

Chạy từng phần riêng (khi gỡ lỗi):
```
cd backend\TranslatorApi && dotnet run -c Release     # http://127.0.0.1:5050
cd frontend && npm run dev                            # Electron thấy backend đang chạy thì không chạy thêm
```

## Dùng
1. Tab **Dịch video**: chọn model nhận dạng (`small.en` cân bằng, `base.en` khi máy yếu, `medium.en` chính xác hơn) và model dịch.
2. Kéo video vào hoặc bấm **Chọn video**. App tải lên, tự bắt đầu dịch và mở trình xem.
3. Câu hiện dần bên phải khi dịch xong. Câu đang nói được tô sáng; bấm một câu để tua tới đó.
4. Bật/tắt tiếng Anh hoặc tiếng Việt, **Xuất phụ đề** ra `.srt` (song ngữ, chỉ Anh, chỉ Việt), nút **Toàn màn hình** giữ phụ đề.
5. Tab **Thuật ngữ**: ép cách dịch thuật ngữ. Vế trái là từ tiếng Anh (`machine learning` → `học máy`; hai vế giống nhau
   như `Spotify` → `Spotify` là giữ nguyên) hoặc từ tiếng Việt trong bản dịch (`đèn vàng` → `đèn natri`).
   **Nhập từ file CSV** → chọn `glossary.csv` (1.172 mục có sẵn). Áp dụng cho lần dịch sau, video đã dịch thì bấm **Dịch lại**.

Dịch không cần giao diện (tiện để đánh giá):
```
cd backend\pipeline_c
python main.py video.mp4 --whisper small.en --srt both     # in từng câu, ghi video.both.srt
```

## API backend
| | |
|---|---|
| `GET /api/health`, `GET /api/capabilities` | trạng thái engine; model Whisper và model dịch đang có |
| `PUT /api/videos?name=` (thân = file) | tải video lên |
| `GET /api/videos`, `GET /api/videos/{id}`, `DELETE /api/videos/{id}` | danh sách, chi tiết kèm câu, xoá |
| `GET /api/videos/{id}/file` | phát video (hỗ trợ tua) |
| `POST /api/videos/{id}/process` `{whisper?, mt?}`, `POST /api/videos/{id}/cancel` | dịch (xếp hàng), huỷ |
| `GET /api/videos/{id}/export?lang=en\|vi\|both` | tải `.srt` |
| `GET/POST /api/glossary`, `PUT/DELETE /api/glossary/{id}`, `POST /api/glossary/import` | thuật ngữ |
| SignalR `/hub` | server → client: `state`, `video`, `cue`, `videoDeleted` |

## Đã kiểm tra
Chạy thật trên Linux (màn hình ảo) với video mẫu 33 giây: tải lên, dịch (5 câu), bố cục 8:2, tiếng Anh trên tiếng Việt,
tô sáng và tua theo câu, ẩn/hiện từng ngôn ngữ, xuất SRT, huỷ, xoá, thuật ngữ được áp dụng; Electron mở một cửa sổ.
Chưa chạy trên Windows thật; chưa đóng gói `.exe`.

## Giới hạn đã biết
- Dịch từng câu riêng, chưa dùng ngữ cảnh cả video (đại từ, tên riêng có thể không nhất quán).
- Câu dài hơn 28 từ được tách ở dấu phẩy cho dễ đọc (chỉnh ở `engine/config.py`, `SentenceCfg`).
- Trình xem dùng Chromium: mkv/avi hoặc mã hoá lạ có thể không phát được (bản dịch vẫn tạo bình thường). Đổi sang MP4 (H.264 + AAC) để xem.
- Thuật ngữ tiếng Anh dùng cách "giữ chỗ" khi dịch: hoạt động tốt với cụm danh từ, không dùng cho động từ.
- Backend chỉ nghe `127.0.0.1`, không có xác thực. Đừng mở ra mạng.
