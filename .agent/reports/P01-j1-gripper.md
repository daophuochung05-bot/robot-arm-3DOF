# P01 J1 và gripper / BLOCKED nghiệm thu thiết bị

- Người vận hành yêu cầu J1 0..90°, tương ứng 0..2750 xung ở 2750 xung/90°. Web và firmware dùng chung `arm_defaults`. Firmware chặn mỗi xung J1 ở biên và yêu cầu xác lập mốc sau reset hoặc đảo chiều.
- `make test`: 4 nhóm PASS, gồm giới hạn J1 và HTTP. `/home/hungdp/.platformio/penv/bin/pio run -d firmware`: PASS với Arduino ESP32 4.0.0. Chưa có test giả lập GPIO cho kiểm tra J1, chưa flash và chưa thử trên phần cứng.
- LEDC kiểm tra kết quả attach/write; chưa tìm thấy nguyên nhân hỏng trong công thức. Điện áp DC trung bình không chứng minh biên độ đỉnh. Cần đo tần số, độ rộng, mức đỉnh, nguồn servo và xác định module trước khi kết luận. Không xem thông báo gửi PWM là phản hồi vị trí servo.
- Động học thuận chờ nghiệm thu gripper theo yêu cầu, cũng cần đo chiều dài, offset, mốc và chiều góc thực tế. Chưa đủ dữ liệu để cài công thức đúng máy.
