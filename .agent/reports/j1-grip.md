# J1 và kẹp / PASS phần mềm, chưa nghiệm thu phần cứng

- Đảo mức DIR J1 trên cả `motion` và `esp32dev`. Giữ J2/J3; cần căn lại và kiểm tra chiều dương trên máy. Kết quả GPIO giả không chứng minh chiều vật lý.
- `motion` đổi mã cấu hình từ 1 sang 2 để web không kết nối nhầm firmware cũ. Vị trí đã dạy cfg cũ không tự nạp, không bị xóa. Phải dạy lại sau xác nhận mốc.
- Phím `c` menu không tự đóng 180° nữa. Web tiếp tục yêu cầu góc đóng tường minh; không tự nhả hoặc ngắt PWM khi dừng vì vật có thể rơi. Servo không đo lực.
- `make test`: GPIO giả PASS, 30/30 bài Python PASS, bao gồm từ chối cfg cũ và bỏ qua điểm cũ. Build `pio run -d firmware -e esp32dev -e motion`: hai môi trường PASS. Không nạp firmware, không thử máy, chưa xác định nguyên nhân tiếng LM2596.
- Theo dõi sụt áp/dòng/nhiệt và xử lý nguồn, tải trước khi thử lại. Cần xác nhận góc đóng không kẹt đối với từng vật; không xem sửa phần mềm là bảo vệ quá dòng.
