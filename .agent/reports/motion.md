# P02–P05 / 24-12-2026 / PASS mô phỏng, BLOCKED nghiệm thu thiết bị

Đã thực hiện kế hoạch `../plans/motion.md`. Ba phần việc song song: firmware C/Arduino, cầu nối Serial và giao diện. Tích hợp Python điều phối, lưu điểm, kiểm thử HTTP. Agent rà soát độc lập phát hiện trường hợp mất tab chủ, STOP cạnh tranh lệnh cũ và mô phỏng thời gian cố định. Đã thêm mã tab, kiểm tra hủy trong khóa gửi lệnh, mô phỏng ×10 theo trễ xung. Bộ đổi `arm_target` làm tròn hướng vào trong biên; firmware kiểm tra cả trước khi phát từng bước.

- `make -B test`: bộ thử C GPIO giả PASS; 28/28 bài Python PASS. Bao gồm 9 bài FK và web cũ, 14 bài bridge, 4 bài HTTP điều khiển, 1 bài nối Python qua pipe tới C thực. Kiểm tra ACK/DONE, mất ACK, sai phiên, heartbeat, STOP, reset, giới hạn, đồng bộ J2, dạy/lưu và chạy chuỗi có điểm tránh.
- `~/.platformio/penv/bin/pio run -d firmware -e esp32dev -e motion`: cả hai môi trường build thành công. Motion RAM 7,9%, flash 23,5%. Kiểm tra cú pháp JS bằng Node đạt, chưa thử trình duyệt trực quan.
- Không mở cổng thật, không upload hoặc phát xung thật. Chưa đo tải, nhiệt servo, mô-men, sai số, va chạm, độ trễ dừng và tần số thực. Không chứng nhận máy an toàn từ test mô phỏng. Không có mô hình động lực học mô-men: cần khối lượng, quán tính, trọng tâm, tải và đặc tính truyền động. TCP giữa hai ngón xanh còn chờ xác nhận.
- Quy trình: [README](../../README.md) và [giao thức](../../docs/motion.md). Tiếp theo là nghiệm thu P01, thử không tải từng khớp và xác nhận đường đi có người giám sát, không tự chạy lặp.
