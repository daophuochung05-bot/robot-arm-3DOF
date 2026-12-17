# Khảo sát ban đầu

- Đã xem README và `FIRMWARE/Marlin_BCN3D_Moveo/Configuration.h:477-483` trong cây Moveo lồng nhau. Marlin khai báo X/Y/Z/E, chú thích steps/mm. Không dùng các hằng số đó làm xung/độ. Chưa đối chiếu CAD, STL, BOM hay manual PDF với máy thật.
- `firmware/platformio.ini`: esp32dev, Arduino, 115200. `scripts/post_upload_drain.py` mở cổng sau upload, không phải giao thức vận hành. Cần kiểm tra phiên bản Arduino ESP32 hỗ trợ `ledcAttach` khi build.
- `src/main.cpp:3-74`: PUL/DIR J1 16/17, J2 18/19 và 22/23, J3 25/26. Servo 21 về 90° lúc khởi động, có thể gây chuyển động khi reset. GPIO 33 đọc mức thấp bằng phần mềm, không thay thế mạch dừng khẩn độc lập.
- `main.cpp:96-178`: J2 nhận hai xung song song cho một bước logic. `runExactSteps` chặn, chỉ kiểm tra nút, sau dừng vẫn in hoàn thành. Không dùng chuỗi log này để kích bước tiếp theo.
- `main.cpp:240-275`: `0` gán mốc, `h` chạy theo bộ đếm RAM, không có homing cảm biến. Mở 40°, đóng 120° là giá trị trong code, không phải giới hạn đã nghiệm thu. Không thấy giới hạn mềm từng khớp hay phản hồi vị trí.
