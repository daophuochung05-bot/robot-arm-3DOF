# RobotArm: quy ước cho agent

Đọc `README.md`, `docs/robot.md`, `.agent/plans/roadmap.md` và báo cáo liên quan trước khi sửa. Các đường dẫn plans/ và reports/ bên dưới tính từ `.agent/`. Viết kế hoạch và báo cáo bằng tiếng Việt. Dùng tên biến có đơn vị `_deg`, `_steps`, `_us`. Thứ tự luôn là J1 đế, J2 vai, J3 khuỷu. Kẹp độc lập.

## Quy trình

1. Planner chọn một ID đủ điều kiện trong roadmap. Tạo `plans/<ID>.md` theo mẫu, ghi rõ file được sửa và tiêu chí kiểm thử. Nếu thiếu số đo, đánh dấu BLOCKED thay vì đoán.
2. Executor chỉ làm một ID đã duyệt. Core phụ trách C thuần; Firmware phụ trách I/O, thời gian và trạng thái; Web phụ trách UI, lưu cấu hình và giao tiếp. Không giao hai agent sửa cùng file đồng thời.
3. Reviewer kiểm tra diff, chạy lại test, tìm trường hợp sai đơn vị, mất mốc, dừng giữa chừng, lệnh lặp. Ghi `reports/<ID>.md` theo mẫu, cập nhật trạng thái. Phân biệt PASS trên máy tính và PASS trên thiết bị.

## Ràng buộc

- `BCN3D-Moveo-master/` chỉ tham khảo. Không sửa `.pio/`, không đưa file sinh ra vào mã nguồn.
- Không tự flash, mở Serial, kích servo hay phát xung. Thử thật cần người vận hành phê duyệt và giám sát tại chỗ.
- C thuần không phụ thuộc Arduino. Chỉ adapter C++ chạm GPIO. Không đưa logic phát xung vào Python hoặc trình duyệt.
- Không coi số xung là phản hồi encoder. Không tự chạy lại sau lỗi, reset hoặc mất kết nối. Không bỏ kiểm tra giới hạn ở ESP32 dù web đã kiểm tra.
- Chạy `make test` từ gốc. Khi sửa firmware, chạy thêm `pio run -d firmware` nếu có PlatformIO. Báo rõ lệnh chưa chạy và nguyên nhân.
