# Tuyên Bố Miễn Trừ Trách Nhiệm (Disclaimer)

Vui lòng đọc kỹ trước khi cài đặt hoặc sử dụng **T550Stream**:

## 1. Về các tên gọi "Bit-Perfect", "Hi-Res Audio", "MQA Passthrough", "DSD", "Ultra Low Jitter"
- Tất cả các thuật ngữ và nhãn hiển thị trong giao diện hoặc tài liệu của dự án — bao gồm **`Bit-Perfect`**, **`Hi-Res Audio`**, **`MQA Passthrough`**, **`Native DSD`**, **`DoP`** và **`Ultra Low Jitter`** — **CHỈ LÀ TÊN GỌI CHẾ ĐỘ CẤU HÌNH PHẦN MỀM** (tắt phần mềm mixer/resample của MPD, đặt thông số buffer/period và đọc lại thông số từ `/proc/asound/.../hw_params` và file nhạc).
- **Chưa kiểm định chất lượng âm học / đo kiểm phòng Lab:** Dự án này **CHƯA được đo kiểm chứng thực tế bằng thiết bị đo âm thanh chuyên dụng** (như Audio Precision, máy phân tích jitter, máy hiện sóng đo bit-transparency) và **không mang chứng nhận thương hiệu chính thức** từ MQA Ltd., JAS (Hi-Res Audio), Roon Labs hay bất kỳ tổ chức âm thanh nào.

## 2. An toàn phần cứng & Hệ điều hành ("AS-IS")
- Phần mềm được cung cấp nguyên trạng (**"AS IS"**) theo giấy phép [MIT License](LICENSE), không có bảo đảm về tính ổn định trên mọi bo mạch hay DAC cụ thể.
- Việc flash ROM/Armbian lên **FPT Play Box T550** hoặc tinh chỉnh xung nhịp CPU/kernel trên **Intel N100** có thể gây lỗi khởi động nếu thao tác sai hoặc nguồn điện không ổn định. Luôn sao lưu dữ liệu quan trọng trước khi thực hiện.
- Dự án gắn ổ đĩa USB kho nhạc theo cờ **Chỉ đọc (`ro`)** nhằm giảm nguy cơ mất file nhạc, nhưng người dùng vẫn nên có bản sao lưu (backup) riêng cho thư viện nhạc của mình.

## 3. Dịch vụ bên thứ ba & Dữ liệu Metadata
- Các tính năng kết nối streaming (TIDAL, YouTube Music, Spotify, Radio) hoặc tra cứu thông tin miễn phí (Deezer, Wikipedia, MusicBrainz, Cover Art Archive, iTunes) phụ thuộc vào API công khai hoặc tài khoản hợp pháp của chính người dùng.
- Kho mã nguồn này **không chứa** bất kỳ tài khoản, mật khẩu, cookie, token hay thông tin cá nhân nào. Khi tự triển khai, mỗi người dùng tự chịu trách nhiệm bảo mật tài khoản và khóa truy cập của thiết bị nhà mình.
