# P01: J1 và chẩn đoán gripper

Giới hạn người vận hành xác nhận J1 0..90°. Cập nhật nguồn chuẩn C, kiểm thử web và giới hạn firmware cho mọi đường phát xung J1. Bắt buộc xác lập mốc sau khởi động; đổi chiều J1 làm mất mốc. Giới hạn chỉ đúng khi mốc được căn tại J1 0° thật.

Kiểm tra LEDC attach/write và thông báo thất bại, không đổi chân, tần số hay hành trình servo chưa được đo. Build firmware và kiểm thử C. Không nạp, không mở Serial, không phát xung. Đo điện thực tế và nghiệm thu gripper cần người vận hành. Động học thuận chờ kích thước và quy ước góc, chỉ triển khai sau nghiệm thu gripper.
