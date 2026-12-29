# RobotArm / Điều khiển theo góc và dạy điểm A → B

Robot 3 khớp và kẹp MG90S. `make web` mặc định dùng **mô phỏng ×10**, không mở USB. Phần mềm đã thử với GPIO và Serial giả. Chưa nghiệm thu trên máy thật. Web không tự giải XYZ, kiểm tra va chạm hoặc tính mô-men tải.

## Chạy trên máy tính

Linux, Python 3, Make, trình biên dịch C. Từ thư mục `robot-arm-pick-place/`:

```sh
make test
make web
```

Mở http://127.0.0.1:8000/control để dạy điểm. Trang http://127.0.0.1:8000/ vẫn là máy tính ngoại tuyến; thay đổi thang đo hoặc hình học ở đó không đổi bộ điều khiển. Dừng chương trình bằng Ctrl+C.

## Trạm 5 bi

Mở http://127.0.0.1:8000/station sau `make web`. Chọn **Kết nối**, xác nhận và đặt mốc mô phỏng, **Nạp mẫu mô phỏng** rồi xác nhận. Tại mục 06 chọn **Xem trước đường đi**, duyệt từng bước và **Chạy mô phỏng một lần**. Có thể chọn một dòng hoặc cả năm, đích riêng hoặc `BIN` chung. Demo dùng góc giả, không tự chuyển tọa độ lỗ CAD thành góc máy.

[Báo cáo trạm và sơ đồ tọa độ](.agent/reports/station.md). Tính năng trạm không chạy trên Serial. Màn hình A/B cũ vẫn độc lập; xóa A/B không xóa các tư thế trạm.

## Thử mô phỏng

1. Kiểm tra dòng **MÔ PHỎNG ×10**. Bấm **Kết nối**, xác nhận mốc giả lập rồi **Đặt mốc 0° cả ba khớp**. Trạng thái chuyển sang READY.
2. Nhập góc tuyệt đối và tốc độ 1–5 °/s cho một khớp, bấm **Chạy**. Đợi READY rồi điều chỉnh các khớp còn lại. Thử cả mở và đặt góc kẹp.
3. Bấm **Dạy** tại `A_top` khi đã tới tư thế tiếp cận. Lặp lại cho `A`, `B_top`, `B` và `via` nếu cần. Dữ liệu mô phỏng lưu trong `server/poses-mock.json`, tách khỏi dữ liệu Serial. Đổi quy ước mốc hoặc lắp lại cơ khí phải xóa và dạy lại.
4. Chọn tốc độ từng khớp, một thứ tự trục cho toàn chuỗi và góc đóng. Xem bảng tư thế trung gian, xác nhận rồi chạy **một** chu trình. Nếu thứ tự trục không phù hợp mọi đoạn thì không chạy. Khi quay lại từ điểm gắp, thứ tự khớp không tự đảo.
5. Thử **DỪNG** giữa chừng. Kiểm tra FAULT, xóa lỗi và chốt lại mốc. Không tự chạy tiếp. Giữ tab điều khiển hoạt động, không mở nhiều tab để điều khiển đồng thời.

## Hai bản firmware

`pio run -d firmware` mặc định build `esp32dev` (menu tay cũ). `pio run -d firmware -e motion` build bộ điều khiển JSON cho web, **không nhận các phím menu**. Hai lệnh chỉ build. Không dùng menu tay cho giao thức web. Xem [giao thức và điều kiện dùng Serial](docs/motion.md) và [báo cáo thử nghiệm](.agent/reports/motion.md).

## Động học thuận

Mở **Kích thước CAD và tư thế 0°** để kiểm tra mô hình rồi chọn **Tính XYZ và số xung**. Tọa độ tính từ góc sau làm tròn xung. Tâm vai cao 231,5 mm so với mặt trên tấm gỗ theo bản lắp Moveo. Vị trí gá kẹp vẫn là giả thiết. [Báo cáo Markdown: số đo CAD, công thức và kiểm thử](docs/bao-cao-dong-hoc-thuan.md).

Chỉ với menu `esp32dev`, Serial 115200: sau khi căn đúng và đặt `0` cho từng khớp, gửi `fk` để xem XYZ ước tính từ bộ đếm. Lệnh không di chuyển robot. Nếu đổi chiều `r`, phải căn lại khớp đó. `o` tương đương `g0` (mở); `c` không còn tự đóng. Nhập `g<góc>` đã kiểm tra phù hợp vật. Không dùng 180° nếu vật ngăn đóng hết.

Chiều DIR J1 đã đảo theo phản hồi người vận hành, chưa kiểm tra lại trên máy. Cần căn lại mốc và xác minh góc dương trong vùng an toàn trước khi dùng. Các điểm đã dạy theo chiều cũ không được tự nạp; cần dạy lại. Xem [an toàn kẹp](docs/robot.md).

## Cấu trúc

- `server/`: `app.py`, `controller.py`, `station.py`, `serial_bridge.py`, ba giao diện và kiểm thử. Python gọi C qua ctypes. Chỉ Serial thật cần pyserial.
- `firmware/src/motion/`: kiểm tra giới hạn cả ba trục, phát xung không chặn và xử lý giao thức.
- `firmware/lib/ArmMath/`: lõi C quy đổi, lưu thang đo và giới hạn mặc định.
- `firmware/src/main.cpp`: chương trình Serial C++ điều khiển thực tế. J1 bị chặn trong 0..90° sau khi đặt mốc, J2/J3 **chưa có giới hạn khi phát xung**. Build bằng `pio run -d firmware`. PWM chỉ khởi tạo khi có lệnh servo.
- [Hướng dẫn phần cứng](docs/robot.md): GPIO, lấy mốc, kiểm tra kẹp và tốc độ.
- [Quy tắc agent](AGENTS.md), [kế hoạch](.agent/plans/roadmap.md), [báo cáo](.agent/reports/).

Sau reset cần căn J1 tại mốc 0° thực rồi chọn `1`, gửi `0` mới cho phép J1 chạy. Đổi chiều bằng `r` cũng yêu cầu căn và chốt lại mốc. Bộ đếm không phát hiện trượt bước; giới hạn không bảo vệ được khi đặt sai mốc hoặc robot va chạm.

Tính `round(góc × xung_90 / 90)` riêng cho A và B, giới hạn xung nguyên vào phía trong biên. Góc ngoài biên bị từ chối. Góc quy đổi ngược là `xung × 90 / xung_90`. Chênh lệch bằng `B_steps - A_steps`, không phải lệnh di chuyển từ vị trí hiện tại chưa biết.

Không dùng bản xem trước để xác nhận an toàn quỹ đạo. Xem [số đo ban đầu](.agent/reports/P01.md) trước khi tích hợp phần cứng.
