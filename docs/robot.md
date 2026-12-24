# Căn chuẩn và kiểm tra phần cứng

## GPIO hiện tại

| Khớp | STEP / DIR | Chiều w / s | Xung trên 90° | Khoảng góc tạm tính |
|---|---|---|---:|---|
| J1 đế | 16 / 17 | phải / trái | 2750 | 0…90° |
| J2 vai | 18 / 19 và 22 / 23 | tiến / lùi | 2000 | -100…100° |
| J3 khuỷu | 25 / 26 | tiến / lùi | 8100 | -90…90° |

Hai driver vai nhận cùng số xung. Chưa xác nhận EN và DIP vi bước. GPIO 33 dùng pull-up, nhấn nối GND; phần mềm đọc nút không thay thế dừng khẩn phần cứng. Đỡ tay chống rơi trước khi ngắt lực giữ. Không chỉnh bằng tay khi động cơ còn giữ lực.

## Mốc 0° không phải điểm chặn

1. Chọn tư thế lặp lại được, không sát biên. J1 có hai vạch trùng nhau trên đế và bàn xoay. J2 có thể dùng dưỡng vuông so với mặt đế đã cân bằng. J3 dùng dưỡng giữa hai đoạn tay, không chỉ đo độ nghiêng so với sàn. Nếu tay thẳng sát biên, chọn tư thế gập giữa hành trình.
2. Ghi ảnh tư thế và góc chuẩn. Với menu hiện tại, chỉ đặt `0` cho từng khớp khi đã căn đúng **mốc 0° đã chọn**; `h` chỉ trả bộ đếm về 0. Sau reset, trượt bước hoặc di chuyển bằng tay, phải căn lại. Thử căn lặp 5 lần và đo độ lệch tại đầu kẹp.
3. Nếu đổi gốc, đo lại biên theo gốc mới và chừa khoảng dừng. Không mặc định các khoảng góc cũ còn đúng. Không chạy cho tới khi kẹt: mất bước không tạo được tín hiệu tham chiếu.
4. Nâng cấp: mỗi khớp một công tắc hoặc Hall đặt trước chặn cơ khí. Dò chậm, lùi nhả, tiếp cận lại cùng chiều, có giới hạn thời gian và số bước. Gán góc đã đo tại cảm biến, không nhất thiết là 0°.

## MG90S và chẩn đoán

- `o`/`g0` mở; `g180` là vị trí đóng hết khi không vật, không phải góc kẹp chung. `c` không còn tự đóng 180°. Firmware không tự gửi góc lúc boot. Khi thử riêng, tháo liên kết kẹp và cố định thân servo. Dừng nếu servo gằn, nóng hoặc kẹt. Không dùng `gt` khi có tải.
- Nếu LM2596 phát tiếng tích khi đang kẹp: dừng, giữ/đỡ vật an toàn rồi ngắt nguồn servo; kiểm tra sụt áp, nhiệt, dòng, nguồn vào và đấu dây. Tiếng tích có thể do quá dòng hoặc sụt áp nhưng chưa xác định được nếu chưa đo. Không tăng dòng bằng cách bỏ bảo vệ hay cho rằng đổi góc đã sửa nguồn.
- Servo vị trí tiếp tục tạo lực khi không đến được góc lệnh: chọn thủ công góc phù hợp từng vật, giảm yêu cầu lực, không ra lệnh đóng hết qua vật. Không tự ngắt PWM hay tự mở khi dừng vì vật có thể rơi. Nếu cần duy trì lực an toàn cần thiết kế cơ khí/cảm biến lực và nguồn phù hợp.
- Xác nhận dây theo đúng phiên bản. Dùng nguồn 5 V ổn áp riêng nếu phù hợp thông số servo, đủ dòng đỉnh, chung GND với ESP32. Không cấp servo từ 3V3. Kiểm tra sụt áp ngay tại servo.
- Sau lệnh `g90`, đo GPIO 21 và tại đầu tín hiệu servo so với GND: chu kỳ 20 ms, xung giữa khoảng 1,47 ms. Nếu không có xung, kiểm tra LEDC và phiên bản Arduino-ESP32. Thử servo riêng bằng bộ kiểm tra servo.
- Nếu nguồn và PWM đều đúng nhưng mức 3,3 V không được nhận, dùng buffer không đảo 74AHCT125 cấp 5 V, /OE nối GND, tụ 100 nF sát IC. Không đưa 5 V vào GPIO ESP32. Không dùng mạch ULN đảo mức như buffer không đảo.

Đồng hồ ở chế độ DC thường hiển thị trung bình PWM, không phải đỉnh: với xung 1,47 ms mỗi 20 ms, đỉnh 3,3 V cho khoảng 0,24 V; đỉnh 5 V cho khoảng 0,37 V. Số 0,1..0,4 V vì vậy chưa chứng minh tín hiệu yếu. Dùng oscilloscope/logic analyzer hoặc đồng hồ đo tần số và độ rộng xung:

1. Tháo servo và cơ cấu kẹp khỏi tín hiệu; lấy GND ESP32 làm mốc đo. Cố định lệnh `g90`, không dùng `gt` khi đo. GPIO 21 dự kiến đỉnh gần 3,3 V, chu kỳ 20 ms, HIGH khoảng 1,47 ms.
2. Đo đầu ra module so với GND chung: chu kỳ và độ rộng tương tự, đỉnh gần 5 V. Nếu đầu vào đúng nhưng đầu ra sai, kiểm tra loại module, chân LV/HV và nguồn 3,3 V/5 V, GND, chiều kênh và pull-up theo sơ đồ module; không giả định module là buffer chủ động.
3. Nối servo và đo lại tín hiệu cùng điện áp nguồn ngay tại servo khi hoạt động. Nếu xung đúng nhưng không hoạt động, kiểm tra dòng nguồn, dây, thử servo tester hoặc servo khác. Không kết luận `OK` từ Serial nghĩa là servo đã quay.

## Tốc độ khi chạy lần lượt

Với `k = xung_90 / 90` và `d` là nửa chu kỳ tính bằng µs, tốc độ danh định là `500000 / (d × k)` °/s. Để không vượt tốc độ đặt `v`, chọn `ceil(500000 / (v × k))` và không thấp hơn độ trễ tối thiểu đã kiểm chứng cho khớp.

| Khớp | d hiện tại lúc chạy đều | Tốc độ lý thuyết | d minh họa cho 5°/s |
|---|---:|---:|---:|
| J1 | 1800 µs | 9,09°/s | 3273 µs |
| J2 | 1200 µs | 18,75°/s | 4500 µs |
| J3 | 800 µs | 6,94°/s | 1112 µs |

5°/s chỉ là ví dụ, chưa áp dụng. Lệnh `v` hiện nhập µs, không phải °/s. Tăng/giảm tốc 120 bước, chi phí GPIO và tải làm tốc độ thực khác bảng. Đo tần số STEP trên đoạn đều và đo độc lập góc đi được theo thời gian bằng video hoặc encoder. Kiểm tra cả hai chiều, sai lệch sau khi quay về, từng mức tải và toàn bộ các tư thế trung gian trước khi duyệt chuỗi.
