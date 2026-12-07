"""Liệt kê các thiết bị loopback (Windows) để chọn thiết bị cần dịch.

  python tools/list_audio_devices.py

Muốn dùng thiết bị khác thiết bị mặc định, đặt biến môi trường trước khi chạy ứng dụng:
  set LOOPBACK_DEVICE=Headphones        (một phần tên là đủ, không phân biệt hoa thường)
"""
import pyaudiowpatch as pa

p = pa.PyAudio()
host = p.get_host_api_info_by_type(pa.paWASAPI)
default = p.get_device_info_by_index(host["defaultOutputDevice"])
print(f"Thiết bị phát mặc định của Windows: {default['name']}\n")
print("Các thiết bị loopback có thể dịch:")
for lb in p.get_loopback_device_info_generator():
    mark = "  <- mặc định" if default["name"] in lb["name"] else ""
    print(f"  - {lb['name']}  ({int(lb['defaultSampleRate'])}Hz, {lb['maxInputChannels']} kênh){mark}")
p.terminate()
