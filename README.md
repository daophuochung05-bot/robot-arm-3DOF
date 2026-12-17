# RobotArm / Xem trước gắp A → B

Đồ án cánh tay 3 khớp và kẹp MG90S. Web hiện chỉ tính toán ngoại tuyến; ESP32 vẫn chạy menu Serial riêng. Chưa có chế độ gắp tự động.

## Chạy trên máy tính

Linux, Python 3, Make, trình biên dịch C. Từ thư mục `robot-arm-pick-place/`:

```sh
make test
make web
```

Mở http://127.0.0.1:8000/ và nhập số xung đo được trên 90° cho từng khớp. Nhập góc A, B so với cùng mốc 0°. Các giá trị chỉ dùng cho lần tính trên web, không ghi vào ESP32. Dừng bằng Ctrl+C.

## Cấu trúc

- `server/`: `app.py`, `index.html` và kiểm thử. Python gọi C qua ctypes, không cần pip.
- `firmware/lib/ArmMath/`: lõi C quy đổi, lưu thang đo và giới hạn mặc định.
- `firmware/src/main.cpp`: chương trình Serial C++ cũ, **chưa áp dụng các giới hạn mới**. Mở `firmware/` trong PlatformIO hoặc build bằng `pio run -d firmware`. Không tự flash. Khởi động có phát PWM servo.
- [Hướng dẫn phần cứng](docs/robot.md): GPIO, lấy mốc, kiểm tra kẹp và tốc độ.
- [Quy tắc agent](AGENTS.md), [kế hoạch](.agent/plans/roadmap.md), [báo cáo](.agent/reports/).

Tính `round(góc × xung_90 / 90)` riêng cho A và B, giới hạn xung nguyên vào phía trong biên. Góc ngoài biên bị từ chối. Góc quy đổi ngược là `xung × 90 / xung_90`. Chênh lệch bằng `B_steps - A_steps`, không phải lệnh di chuyển từ vị trí hiện tại chưa biết.

Không dùng bản xem trước để xác nhận an toàn quỹ đạo. Xem [số đo ban đầu](.agent/reports/P01.md) trước khi tích hợp phần cứng.
