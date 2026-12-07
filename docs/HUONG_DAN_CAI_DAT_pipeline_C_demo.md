# Hướng dẫn cài đặt trên máy khác

App chạy hoàn toàn bằng CPU, không cần card NVIDIA.

## 1. Cài phần mềm nền (một lần)

| Phần mềm | Phiên bản | Kiểm tra |
|---|---|---|
| Python | 3.10 trở lên, bản 64-bit. Khi cài tick **"Add python.exe to PATH"** | `python --version` |
| .NET SDK | **10** (không phải 8) | `dotnet --version` |
| Node.js | 20 trở lên | `node --version` |

## 2. Giải nén

Giải nén vào thư mục có đường dẫn ngắn, ví dụ `D:\demo\`.

## 3. Cài thư viện Python

```
cd backend\pipeline_c
pip install faster-whisper "av>=14,<17" ctranslate2 transformers sentencepiece sacremoses
```

Không cần cài `torch`: model dịch đã có sẵn trong `backend\pipeline_c\models\opus-mt-en-vi-ct2`.

## 4. Sửa đường dẫn Python (bắt buộc)

Mở `backend\TranslatorApi\appsettings.json`, sửa dòng `"Python"` thành:

```json
"Python": "python",
```

Nếu máy có nhiều bản Python, chạy `where python` rồi dán đường dẫn của bản đã cài thư viện ở bước 3,
ví dụ `"C:/Users/tenban/AppData/Local/Programs/Python/Python312/python.exe"` (dùng `/`, không dùng `\` đơn).

## 5. Cài giao diện và chạy

Ở thư mục gốc (thư mục chứa file này):

```
npm run setup
npm run dev:all
```

Đợi góc trái dưới báo **"Sẵn sàng"**. Đóng cửa sổ app hoặc bấm Ctrl+C để tắt.

## 6. Chạy thử trước khi đi demo

Lần dịch đầu tiên cần Internet để tải model Whisper `small.en` (khoảng 480MB) và tokenizer của Marian.
Hãy dịch thử một video ngắn ở nhà để tải sẵn; sau đó không cần mạng nữa.

Muốn khỏi tải: chép thư mục `models--Systran--faster-whisper-small.en` từ máy đã chạy được vào
`backend\pipeline_c\models\whisper\`.

## 7. Nhập thuật ngữ

Máy mới bắt đầu với danh sách thuật ngữ trống. Vào tab **Thuật ngữ → Nhập từ file CSV → chọn `glossary.csv`** (1.172 mục).

## Gặp lỗi

| Hiện tượng | Cách xử lý |
|---|---|
| Engine báo `No module named ...` | `appsettings.json` trỏ sai bản Python, làm lại bước 4 |
| `npm run dev:all` báo không thấy `package.json` | Đang đứng sai thư mục; phải ở thư mục chứa file này |
| `dotnet` báo không tìm thấy SDK | Chưa cài .NET 10 |
| `SSL: CERTIFICATE_VERIFY_FAILED` khi tải model | Phần mềm diệt virus đang quét HTTPS: tạm tắt tính năng đó khi tải, hoặc chép sẵn model như bước 6 |
| Dịch chậm | Chọn model nhận dạng `base.en` thay cho `small.en` |
| Video không phát (mkv, avi) | Đổi sang MP4 (H.264 + AAC); phụ đề vẫn được tạo bình thường |
