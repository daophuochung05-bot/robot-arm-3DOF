# Báo cáo động học thuận robot 3 khớp và kẹp MG90S

**24/12/2026 · Đối chiếu bản lắp SolidWorks và STL; chưa nghiệm thu tọa độ trên máy.**

## 1. Kết quả

Từ ba góc J1, J2, J3, chương trình tính tâm khuỷu, tâm mặt gá, tâm vùng tiếp xúc hai ngàm (TCP) và vectơ hướng kẹp. Đây là tư thế dự đoán từ mô hình, không phải phản hồi encoder. Mô hình không tính động lực học, giải ngược XYZ hoặc tự chạy A → B.

Ba agent lần lượt phân tích các chi tiết Moveo, dựng lại tâm kẹp từ CAD và sửa điều khiển MG90S. Phần tích hợp dùng một hàm C `arm_forward()` cho cả ESP32 và Python, tránh hai công thức khác nhau.

## 2. Truy nguyên kích thước

Nguồn Moveo: `BCN3D-Moveo-master/BCN3D-Moveo-master/STL files/`, các thư mục `Articulation 1` đến `Articulation 3`. Phương pháp: khớp đường tròn vào vành lỗ trục trên lưới STL, đo khoảng cách tới mặt ghép phẳng, rồi cộng các đoạn cùng trục. Tọa độ chi tiết là cục bộ, không lấy hiệu trực tiếp giữa hai file khác hệ.

| Tham số C | Mặc định (mm) | Căn cứ |
|---|---:|---|
| `height_mm` H | 231,5 | Bản lắp: 247,5 từ đáy tấm gỗ tới J2 trừ 16 chiều dày gỗ. Kiểm tra chéo bằng mặt lăn ổ bi. |
| `upper_mm` U | 221,124 | `2M2H/2M2M` từ tâm vai đến mặt ghép 78,524 + `3M1` đến tâm khuỷu 142,6. |
| `forearm_mm` F | 127,5 | `3M2/3M2C`: tâm khuỷu cách mặt X=0 một đoạn 127,5. |
| `tool_mm` T | 123,274 | Giả thiết vỏ `final.STL` dài 60 ghép thẳng, không chồng lấn, sau cơ cấu kẹp dài tới TCP 63,274. Không cộng cổ tay Moveo gốc. |

Nguồn kẹp: `Robot arm two-finger gripper - 7130255/`. Từ `Part2.SLDPRT`, lấy tâm vùng tiếp xúc mỗi ngàm, biến đổi theo hai bản sao trong `Assem1.SLDASM`. Hai điểm trong hệ lắp là (-4,921; 64,602; -26,776) và (-44,686; 61,947; -23,125) mm. Trung điểm cách mặt sau cơ cấu Y=0 khoảng 63,274 mm theo trục tiếp cận. Đầu ngón xa hơn tâm tiếp xúc khoảng 15 mm.

### Kiểm tra chéo ngày 24/12: bốn agent đo độc lập theo từng cụm

1. **Bản lắp Moveo.** Ghép các biến đổi chi tiết lồng nhau từ `CAD files/BCN3D Moveo assembly.SLDASM`. Theo trục Y của SolidWorks (trục Z của robot), đáy `Base fusta-1` ở −64,856281 mm, tâm trục `Smooth bar 8mm x 140mm-1` ở 182,643719 mm. Mặt trên gỗ ở −48,856281 mm. Chênh lệch là 231,5 mm. Khoảng cách hai trục song song J2 và J3 (`Smooth bar 8mm x 121mm-1`) là 221,1237928 mm.
2. **Mặt cắt STL.** Cao độ trục con lăn `1M2` 58,5 + bán kính 625ZZ 8 + mặt lăn đến mặt gá `1M1` 25 + chiều cao `2M1` 140 = 231,5 mm. Cách cộng chiều cao bao trước đây bỏ sót 1 mm khe giữa hai mặt. Vì vậy Z tăng 1 mm ở mọi tư thế, X và Y không đổi.
3. **Mặt ghép.** `final.STL` là vỏ 78 × 60 × 70 mm tương ứng `Part6`, không nằm trong `Assem1.SLDASM`. Hai mẫu lỗ 54 × 40 và 38 × 50 mm không xác lập được liên kết với `3M2/3M2C` và `Part1`. Với gá đồng trục, J3 → TCP = 250,774 mm + bề dày đệm − độ lồng. Muốn chốt hai số cuối bằng CAD cần bản lắp chứa cả ba cụm hoặc STEP đã lắp đúng tọa độ.
4. **Hai ngàm.** Tâm vùng tiếp xúc hai ngàm lệch theo trục 2,6552 mm trong tư thế đã lưu. Giữ giá trị trung bình 63,274 mm để tái hiện tư thế này. Nếu giả định thanh răng dày 7 mm nằm giữa rãnh 10 mm thì khoảng cách danh nghĩa là 13 + (10 − 7)/2 + 15 + 34 = 63,5 mm. Có thể nhập `tool_mm=123.5` để so sánh; khi đó Z tại mốc là 703,624 mm. Không coi số lẻ CAD là dung sai thực tế.

## 3. Hệ tọa độ và thuật toán

Gốc tại hình chiếu trục đế lên mặt gỗ. X sang phải, Y về trước theo J1=0, Z lên. J1 dương quay từ +Y về +X. J2 dương nghiêng từ phương thẳng đứng về trước; J3 dương gập tiếp theo cùng chiều, **tương đối** với tay trên. Giả định hai trục gập song song, tâm vai trên trục đế và kẹp thẳng hàng với cẳng tay. Mô hình không mô tả góc xoắn độc lập quanh trục kẹp.

Mặc định tay duỗi đứng tại (0,0,0). Nếu J2 đứng và J3 vuông góc hướng trước ở mốc, đặt `elbow_zero_deg=90`. Đổi góc mốc không thay đổi giới hạn góc lệnh. Nếu cơ cấu truyền làm J3 phụ thuộc J2 hoặc gá lệch trục, cần sửa mô hình chứ không chỉ chỉnh chiều dài.

```text
q = góc quy đổi từ số xung nguyên, đơn vị độ
k = π / 180
yaw = k × q1
a = k × (q2 + shoulder_zero_deg)
b = a + k × (q3 + elbow_zero_deg)
u(t) = (sin(yaw) sin(t), cos(yaw) sin(t), cos(t))
Khuỷu = (0, 0, H) + U × u(a)
Mặt gá = Khuỷu + F × u(b)
TCP = Mặt gá + T × u(b)     Hướng kẹp = u(b)
```

`arm_forward` từ chối góc không hữu hạn hoặc ngoài J1 [0,90], J2 [-100,100], J3 [-90,90]. Chiều dài 0..5000 mm, U và F phải dương; góc mốc ±180°. Đây là kiểm tra dữ liệu, không phải kiểm tra va chạm.

## 4. Quy trình sử dụng

1. Từ `robot-arm-pick-place/`, chạy `make test`, rồi `make web`. Mở http://127.0.0.1:8000/.
2. Bấm **Đặt lại** để xóa thông số từ URL cũ. Mở **Kích thước CAD và tư thế 0°**. Dùng H=231,5 và T=123,274 theo mô hình trên. Thay đổi trên web không ghi vào ESP32; để đồng bộ cần cập nhật `arm_geometry` trong `firmware/lib/ArmMath/arm.c` và build lại.
3. Nhập góc A/B và chọn **Tính XYZ và số xung**. Web tính góc sau làm tròn xung, hiện hai tư thế và khoảng cách thẳng, không phải chiều dài quỹ đạo. Cảnh báo Z âm chỉ kiểm tra TCP tại A/B, không xét mút ngàm hay vùng mạch điện.
4. Trên firmware mới, Serial 115200: căn cơ khí từng khớp đúng mốc trước khi chọn khớp và gửi `0`. Sau khi đủ ba mốc, `fk` in XYZ từ bộ đếm mà không di chuyển. Reset làm mất cả ba mốc, `r` làm mất mốc khớp đang chọn. Không đặt `0` tùy ý để vượt qua cảnh báo.
5. Người vận hành xác nhận `g0` mở và `g180` đóng hết khi không vật. `o` mở, `c` không còn tự đóng; cần chọn `g<góc>` phù hợp vật. PWM GPIO 21 chỉ khởi tạo khi nhận lệnh servo. Không coi góc lệnh là lực kẹp hay vị trí đo được. Tránh ép kẹp khi vật ngăn đóng hết.

## 5. Kiểm thử và nghiệm thu

Các ví dụ sau chỉ dùng để kiểm tra tính toán trên web, không phải lệnh chạy máy:

| J1, J2, J3 (°) | X (mm) | Y (mm) | Z (mm) |
|---|---:|---:|---:|
| 0, 0, 0 | 0 | 0 | 703,398 |
| 0, 0, 90 | 0 | 250,774 | 452,624 |
| 90, 90, 0 | 471,898 | 0 | 231,500 |
| 0, 90, -90 | 0 | 221,124 | 482,274 |

- `make -B test`: 9/9 đạt. `server/test_arm.py` đối chiếu mốc 0 với số liệu bản lắp và mặt cắt STL, 4 tư thế giải tích, 60 tổ hợp bằng phép quay tuần tự độc lập, độ dài vectơ hướng, giá trị lỗi, lượng tử xung và HTTP 200.
- `~/.platformio/penv/bin/pio run -d firmware`: build esp32dev thành công trên Arduino ESP32 4.0.0. `git diff --check` không báo lỗi. Chưa flash, chưa mở Serial, chưa kiểm tra bố cục trong trình duyệt hay đo sai số trên robot.
- Tại ít nhất ba tư thế đã xác nhận an toàn, ghi góc, XYZ dự đoán và XYZ đo trực tiếp. Tính sai số `sqrt(ΔX² + ΔY² + ΔZ²)` theo mm, lặp lại từ hai chiều để đánh giá độ rơ. So sánh với dung sai gắp trước khi duyệt máy.
- Nếu sai lệch Z gần như cố định, kiểm tra H; nếu lệch theo hướng cẳng tay, kiểm tra T; nếu lệch đổi dấu khi gập, kiểm tra quy ước J3. Không chạy tự động dựa vào báo cáo này: J2/J3 chưa chặn xung tại biên, và bộ đếm không phát hiện trượt bước.
