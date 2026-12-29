# Trạm gắp 5 viên bi | 29/12/2026

## Hình học

Nguồn: `/home/hungdp/Downloads/TRAM_DE_THI.SLDPRT` (790342 byte). Hai agent độc lập đối chiếu hình trụ trong dữ liệu Parasolid với đỉnh và vành tròn trên lưới hiển thị SolidWorks. Không cần file CAD khi chạy web. `server/station.py` lưu quy luật bố trí theo kích thước, không phải trình đọc SLDPRT tổng quát.

Trạm 300 × 300 × 50 mm. Tâm mặt đáy là gốc, X sang phải, Z xuống dưới trên sơ đồ, Y là chiều cao. Có 36 lỗ đường kính 7 mm, không phải 36 vị trí gắp đã xác nhận. Không suy ra đường kính bi từ đường kính lỗ.

| Nhóm | Tâm (X, Z), mm | Quy tắc |
|---|---|---|
| Q1 | −75, −75 | Trên trái |
| Q2 | 75, −75 | Trên phải |
| Q3 | −75, 75 | Dưới trái |
| Q4 | 75, 75 | Dưới phải |
| N / E / S / W | Trên hai trục | Khoảng cách đến gốc 37,5; 75; 112,5; 142,5 |

Mỗi Q có C ở tâm và NW, NE, SW, SE với độ lệch ±50/√2 mm theo từng trục. Ví dụ Q1NW = (−110,35534; −110,35534). Tên do phần mềm quy ước, không phải ký hiệu đề thi. Cao độ mép lỗ khác nhau (khoảng 15, 25 hoặc 50 mm), có mặt cong. Không dùng chung một độ cao gắp suy từ mặt đáy. `BIN` là khay ngoài trạm do người dùng chọn, không phải lỗ CAD.

## Quy trình

1. `make web`, mở `/station`, kết nối mô phỏng và xác nhận mốc. Khi chưa có tư thế trạm, có thể nạp mẫu 5 điểm Q1 → BIN. Dữ liệu demo là xung giả lập, không phải nghiệm động học nghịch. Không tự chạy khi nạp.
2. Chọn số dòng, Nguồn/Đích rồi chọn trên sơ đồ hoặc danh sách. Dạy riêng `ID_top` (tiếp cận), `ID` (gắp/thả) và tùy chọn `ID_via` cho nguồn. Thao tác dạy lưu cả ba góc hiện tại. Có thể ghi đè hoặc xóa từng tư thế. Trình duyệt lưu lựa chọn, Python lưu góc theo cấu hình trong `poses-mock.json`.
3. Chọn một hoặc năm dòng, thứ tự khớp từng dòng, tốc độ từng trục và góc đóng. Không lặp nguồn, không dùng nguồn làm đích, chỉ BIN được lặp. Tất cả các điểm phải có trước khi chạy. Duyệt cả đoạn chuyển giữa hai viên. Một lượt: mở → trên nguồn → nguồn → đóng → trên nguồn → điểm tránh nếu có → trên đích → đích → mở → trên đích.
4. `POST /api/preview` chỉ lập kế hoạch. `POST /api/command` kiểm tra lại tab, phiên bản, bước và góc ban đầu. Thay đổi cần xem lại. `completed/total` đếm lượt đã chạy xong, không xác nhận bi đến đích. Dừng hủy phần còn lại và không tự chạy lại.

## Kiểm chứng

- Chrome không giao diện, tệp điểm tạm: tải đủ 36 điểm; kiểm tra chiều rộng trang ở 1280 và 375 px. Thử kết nối → chốt mốc → demo → xem trước → xác nhận → chạy 5 lượt, kết thúc READY tại BIN_top, không lỗi.
- Chạy `make test` để kiểm tra bộ điều khiển C và kiểm thử Python, gồm kiểm tra kế hoạch, khớp lệnh, phân tách A/B, dừng và từ chối chạy station qua Serial.
- Chưa mở cổng, chưa điều khiển máy. Cần xác nhận đề thi, vị trí trạm so với đế, kích thước bi, TCP giữa ngón xanh, giới hạn kẹp, nguồn servo và toàn bộ đường đi trước khi xem xét chạy thật. Không đổi firmware trong đợt này.
