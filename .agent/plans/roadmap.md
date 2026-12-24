# Kế hoạch gắp A → B

24/12: P02–P05 đã có phần mềm và kiểm thử không phần cứng theo [báo cáo motion](../reports/motion.md). P01 và P05 vẫn cần nghiệm thu trên máy. Không dùng kết quả mô phỏng để duyệt chạy thật.

MVP nhập góc khớp, tính XYZ làm đầu ra. Chạy lần lượt từng khớp theo thứ tự đã kiểm tra cho từng đoạn, tốc độ tính theo °/s. Các đường dẫn plans/ và reports/ tính từ `.agent/`.

| ID | Agent / phụ thuộc | Công việc và điều kiện hoàn thành |
|---|---|---|
| P00 | Core + Web | PASS trên Linux. Xem trước không Serial. Ba hệ số độc lập, góc âm, làm tròn, từ chối dữ liệu sai. Xem `reports/P00.md`. |
| FK | Core + Web + Firmware | PASS phần mềm, chờ đo máy. [Báo cáo động học thuận](../../docs/bao-cao-dong-hoc-thuan.md). |
| P01 | Planner + người vận hành / P00 | Chốt quy ước chiều, mốc cơ khí, giới hạn, tải, biên kẹp, cơ chế dừng và giữ tải. Ghi số đo theo `plans/P01.md`. Chưa đủ dữ liệu thì khóa chạy thật. |
| P02 | Firmware / P01 | Tách GPIO khỏi `firmware/src/main.cpp`, lập lịch không chặn, trạng thái `UNREFERENCED → READY → MOVING`, lỗi vào `FAULT`. Sau reset cần xác lập mốc. Kiểm thử bằng GPIO giả: tốc độ riêng từng trục, J2 hai kênh cùng số xung, dừng hủy hàng đợi, không tự tiếp tục, từ chối vượt biên cả sau làm tròn. |
| P03 | Planner + Firmware / P02 | Đặc tả Serial 115200 JSON từng dòng có phiên, ID, phiên bản cấu hình, `status`, `move_abs`, `grip`, `stop`. Phân biệt nhận lệnh với hoàn thành. Test khung lỗi/quá dài, ID trùng, reset, timeout, mất liên lạc khi chạy. Không dùng parser menu cũ cho giao thức máy. |
| P04 | Web / P03 | Một tiến trình sở hữu cổng; ghi cấu hình có phiên bản, vô hiệu hóa pose cũ khi đổi mốc. Chỉ chạy khi ESP32 xác nhận cấu hình, mốc và trạng thái. Dùng thiết bị giả kiểm tra hai tab, mất ACK và hủy chuỗi. |
| P05 | QA + người vận hành / P04 | Dạy thêm A_trên, B_trên và điểm tránh vật. Xác minh toàn đường đi, tốc độ, gia tốc và dừng an toàn trước thử không tải, rồi tải nhẹ có giám sát. Ghi sai số và số chu kỳ đạt so với tiêu chí P01. |

Chuỗi dự kiến: mở → A_trên → A → đóng → A_trên → điểm tránh → B_trên → B → mở → B_trên. Chờ hoàn thành từng lệnh và thời gian ổn định kẹp. Không suy ra điểm “trên” bằng cách cộng góc cố định. Hai pose hợp lệ không chứng minh đoạn nối không va chạm.

Prompt mẫu: `Đọc AGENTS.md. Làm Planner cho P02, kiểm tra điều kiện P01, chỉ soạn .agent/plans/P02.md; không sửa code, không truy cập thiết bị.`
