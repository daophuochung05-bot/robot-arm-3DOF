# Hợp đồng điều khiển v1

## Điều kiện vận hành

`make web` chạy mô phỏng nhanh gấp 10, kể cả tăng/giảm tốc và chờ kẹp. Không đồng nghĩa với tốc độ đạt được trên máy. Dùng `/control`, không dùng nút trên trang tính FK để điều khiển. Một lần bấm chỉ chạy một chuỗi.

**Chưa duyệt P01 cho máy thật.** Phải kiểm tra độc lập chiều, mốc 0, hành trình đã chừa biên, tốc độ từng trục không tải, độ trễ dừng, điểm trung gian, khả năng giữ tải và dừng khẩn phần cứng. GPIO33 và nút web không thay thế mạch an toàn. Khi dừng, ngừng phát bước, không cắt nguồn và không nhả kẹp. Đỡ chống rơi khi thao tác. Giới hạn xung không nhận biết mất bước.

Sau nghiệm thu tại chỗ: môi trường `motion` phải có trên ESP32, đóng Serial Monitor, cài `python3 -m pip install -r server/requirements.txt` trong venv và build `make server/arm.so`. Chế độ Serial yêu cầu `python3 server/app.py --port <cổng-đã-xác-minh> --hardware-approved`. Đây là xác nhận thủ công, không phải tự kiểm tra an toàn. Chỉ mở cổng khi bấm Kết nối, thao tác này có thể reset ESP32. Không mở cổng nếu chưa được phép. Không đưa web ra LAN.

`server/poses-serial.json` lưu cấu hình và tên cổng; không nhận file mô phỏng. Cổng không phải số nhận dạng duy nhất của robot. Xóa và dạy lại sau khi thay máy, đổi mốc hoặc đổi cấu hình. Lệnh zero không thực hiện homing. Mốc 0 phải được căn đồng thời tại ba trục. Không giữ kẹp ở vị trí ép vật khiến servo bị kẹt.

## UART

Serial 115200 JSON một dòng LF, tối đa 256 byte không tính LF. Chế độ máy riêng, không nhận lệnh menu. Mọi request có `id` nguyên dương tăng dần, `cmd` chuỗi. `hello` mở phiên mới, hủy chuyển động, xóa mốc, trả `session` số nguyên dương ngẫu nhiên 31 bit. Lệnh sau có `session` và `cfg:2` (đảo hướng J1 so với cfg:1; thang 2750/2000/8100). Client kiểm tra cfg ngay trong hello và không điều khiển firmware cũ. STOP luôn ưu tiên, kể cả khác phiên. Không tự gửi lại.

- `status` là heartbeat mỗi 250 ms. Khi đang chạy mất heartbeat >1000 ms hoặc GPIO33 thấp: dừng, hủy, FAULT và mất mốc. Không tự chạy lại. `reset` xác nhận lỗi khi nút đã nhả, về UNREFERENCED. `stop` vào FAULT, giữ lệnh kẹp cuối.
- `zero` xác nhận cả ba khớp tại mốc cơ khí cùng lúc, không chuyển động. `move` nhận `joint` 1..3, `deg` tuyệt đối theo giới hạn CAD, `speed` 1..5 °/s. `grip` nhận `angle` nguyên 0..180. Chỉ từ READY, một lệnh tại một thời điểm. Gripper chờ 700 ms, không xác nhận lực.
- Mọi phản hồi gồm `id,session,cfg,event,state,steps` (mảng 3 số nguyên có dấu). `state` = UNREFERENCED/READY/MOVING/FAULT. `event` = `done` cho lệnh tức thời kể cả status/hello, `ack` rồi `done` cùng id cho move/grip. `error` kèm `error` chuỗi khi từ chối hoặc hủy. Không gửi log khác. Không nhận lệnh chuyển động trong FAULT.

## API nội bộ Python

`serial_bridge.Bridge(port=None)` mock mặc định, `connect()`, `close()`, `execute(cmd, **params)` đồng bộ trả dict phản hồi cuối hoặc raise, tự heartbeat kể cả khi đang chờ, `stop()` gọi được từ thread khác, `snapshot()` trả dict gồm `connected` bool, `state`, `steps`, `mode` = mock/serial, `error` chuỗi. Không tự nối lại. Main tạo một instance, không tự kết nối.

## API web localhost

GET `/api/status` trả JSON `connected,state,steps,mode,error,angles` (3 độ từ xung), `busy` bool, `activity` chuỗi, `poses` object ánh xạ tên thành mảng 3 góc, `revision` số nguyên. POST `/api/command` JSON, header `X-Robot: 1`, body `cmd` và `revision` hiện tại (stop miễn revision); trả snapshot hoặc lỗi HTTP 4xx JSON `error`. HTTP 200 chỉ xác nhận nhận lệnh. Chờ hết `busy`, kiểm tra `error` và `state`.

GET và POST dùng chung `X-Tab` riêng cho mỗi trang. UI hỏi trạng thái mỗi 400 ms. Khi chạy, nếu tab phát lệnh ngừng hỏi hơn 2 giây, server yêu cầu STOP. Đây không phải giới hạn thời gian dừng khẩn. STOP cho phép từ tab khác. Nếu Python tắt đột ngột thì watchdog UART trên ESP32 độc lập với trình duyệt.

Lệnh `connect,disconnect,stop,reset,zero,move,grip` như trên; `teach` với `name` trong `A_top,A,via,B_top,B` lưu vị trí hiện tại; `clear` xóa tất cả; `cycle` nhận `speeds` mảng 3 số 1..5, `order` chuỗi hoán vị '123', `close_angle` nguyên 1..180. Chuỗi mở → A_top → A → đóng → A_top → via nếu có → B_top → B → mở → B_top. Dùng thứ tự trục đã chọn cho mỗi đoạn, phải kiểm tra các tư thế trung gian. Trang `/control` độc lập, `/` xem trước. Không điều khiển bằng XYZ.
