# Hướng Dẫn Chi Tiết Cài Linux (Armbian/Debian) Cho FPT Play Box T550

> Tài liệu dành cho người chưa từng làm quen với Linux: làm tuần tự từng bước từ lúc box vẫn đang chạy Android TV cho tới khi sẵn sàng cài **T550Stream**.

---

## 1. Bạn cần chuẩn bị gì?
- **1 chiếc FPT Play Box T550** (chip Amlogic S905X2, RAM 2 GB) kèm **adapter nguồn 12V-1A (hoặc 12V-2A)** chuẩn.
- **1 thẻ nhớ microSD** (`8 GB` hoặc `16 GB` loại tốt, Class 10 / U1 trở lên) + đầu đọc thẻ nhớ gắn vào máy tính.
- **1 que tăm hoặc ghim kẹp giấy** (để nhấn nút Reset ẩn bên trong lỗ `AV`).
- **1 dây mạng LAN** cắm từ Router Wi-Fi tới box (rất nên dùng lúc cài đặt lần đầu để tránh lỗi mạng).
- **1 máy tính Windows hoặc MacBook**.

> ⚠️ **Cảnh báo an toàn:** Thao tác chạy hệ điều hành khác (Armbian) từ thẻ nhớ microSD **không xóa Android gốc trong box** nếu bạn chưa ghi vào eMMC — rút thẻ nhớ ra box vẫn chạy lại bình thường. Tuy nhiên nếu bạn chọn cài đè vào eMMC ở bước nâng cao, Android gốc sẽ bị thay thế hoàn toàn.

---

## 2. Bước A — Tải ảnh hệ điều hành Armbian (ARM64) & Ghi ra thẻ nhớ

1. Trên máy tính, tải công cụ ghi thẻ nhớ miễn phí **[balenaEtcher](https://etcher.balena.io/)** (dễ nhất cho cả Windows & Mac) hoặc **[Rufus](https://rufus.ie/)** (Windows).
2. Tải file ảnh **Armbian / Debian ARM64 cho Amlogic S905X2 (`meson-g12a`)** từ kho ảnh cộng đồng Armbian Amlogic TV Box (chọn bản **Debian Bookworm/Trixie Server — CLI/Minimal**, *không cần tải bản Desktop nặng* vì T550 RAM 2 GB và mình điều khiển hoàn toàn bằng Web UI trên điện thoại).
   - File tải về thường có đuôi `.img.xz` hoặc `.img.gz`.
3. Cắm thẻ nhớ microSD vào máy tính:
   - Mở **balenaEtcher** → bấm **Flash from file** → chọn file `.img.xz` vừa tải.
   - Bấm **Select target** → chọn đúng thẻ nhớ microSD của bạn *(nhìn kỹ dung lượng để không chọn nhầm ổ cứng!)*.
   - Bấm **Flash!** → chờ 3–5 phút cho tới khi báo **Flash Complete!**.

---

## 3. Bước B — Chọn file phần cứng (DTB) cho chip Amlogic S905X2

*(Nếu rút thẻ nhớ ra mà Windows/Mac báo "You need to format the disk", bấm **Cancel / Bỏ qua** tuyệt đối không Format! Chỉ mở phân vùng nhỏ tên **`BOOT`** / `armbi_boot`.)*

1. Mở ổ **`BOOT`** của thẻ nhớ vừa ghi.
2. Kiểm tra trong thư mục `dtb/amlogic/` xem có các file cho chip `S905X2` (`meson-g12a-*`) như:
   - `meson-g12a-u200.dtb`
   - `meson-g12a-x96-max.dtb`
3. Mở file **`uEnv.txt`** (hoặc **`extlinux/extlinux.conf`** tùy bản Armbian) bằng Notepad (Windows) hoặc TextEdit (Mac):
   - Sửa dòng `FDT=` (hoặc `FDT /dtb/amlogic/...`) trỏ tới đúng `meson-g12a-u200.dtb` (nếu mạng LAN không nhận hoặc cổng USB kén, thử đổi sang `meson-g12a-x96-max.dtb`).
   - Lưu file lại và bấm **Eject** (rút thẻ nhớ an toàn).

---

## 4. Bước C — Khởi động lần đầu từ thẻ nhớ (Nhấn giữ nút Reset lỗ AV)

Đây là bước quan trọng nhất với đầu Amlogic:
1. **Rút dây nguồn** khỏi FPT Play Box T550.
2. **Cắm thẻ nhớ microSD** đã chuẩn bị vào khe thẻ nhớ bên hông box.
3. **Cắm dây mạng LAN** và **dây HDMI lên TV/màn hình** (để dễ nhìn lúc cài lần đầu).
4. Tìm lỗ tròn ghi chữ **`AV`** ở mặt sau/cạnh của box T550.
5. Dùng que tăm chọc nhẹ vào lỗ **`AV`** cho tới khi cảm thấy tiếng *"tách"* của nút bấm nhỏ bên trong → **GIỮ YÊN tay không thả**.
6. Tay còn lại **cắm dây nguồn điện** vào box T550 trong khi vẫn giữ tăm thêm khoảng **6–8 giây**, sau đó mới rút tăm ra.
7. Đợi 30–60 giây: màn hình TV sẽ hiện chữ trắng chạy khởi động Linux (**Armbian**) thay vì logo FPT!

---

## 5. Bước D — Khởi tạo tài khoản Linux & Cắm dây đúng chuẩn Audiophile

### 5.1. Thiết lập lần đầu trên màn hình TV
- Khi màn hình dừng lại hỏi **`New root password:`** (hoặc dùng mật khẩu mặc định của bản Armbian bạn tải, thường là `1234`):
  - Đặt một mật khẩu mới cho tài khoản `root` (nhớ kỹ hoặc ghi ra giấy; lúc gõ trên Linux màn hình **không hiện dấu sao**).
- Khi hỏi tạo tài khoản thường (`username`), đặt tên bạn muốn (ví dụ `audio`) rồi Enter theo hướng dẫn.
- Kiểm tra IP mạng của box bằng lệnh:
  ```bash
  hostname -I
  ```
- Từ lúc này, bạn có thể rút HDMI cất đi và ngồi trên máy tính cùng Wi-Fi kết nối vào box bằng lệnh:
  ```bash
  ssh root@<IP_CUA_BOX>
  ```

### 5.2. Cắm đúng cổng phần cứng trên FPT Play Box T550
Trên thân FPT Play Box T550 có 2 cổng USB ở cạnh bên với công suất và bus khác nhau — cắm đúng cổng giúp ổ cứng không bị rớt kết nối và DAC chạy ổn định nhất:

| Cổng trên T550 | Cắm thiết bị gì? | Lý do kỹ thuật |
|---|---|---|
| **USB 2.0 (lõi màu ĐEN)** | **Ổ cứng / USB chứa kho nhạc** | Tương thích tốt, ít nhiễu cho ổ đĩa lưu trữ đọc tuần tự. *(Nếu dùng ổ HDD 2.5" ăn dòng cao, ưu tiên SSD SATA qua box ngoài hoặc HDD có nguồn phụ.)* |
| **USB 3.0 (lõi màu XANH)** | **USB DAC rời** | Băng thông và cấp nguồn sạch/ổn định hơn cho mạch nhận USB Audio Class 2. |
| **Cổng Optical (SPDIF) mặt sau** | **Nối thẳng vào DAC / Amply có cổng Quang** | Tách ly điện hoàn toàn giữa box và dàn âm thanh, **không cần cài driver**, nhận ngay sau khi cài T550Stream. |

### 5.3. (Tùy chọn) Chuyển hệ điều hành từ thẻ nhớ vào eMMC trong máy
Sau khi mọi thứ (LAN, USB, DAC, Optical) đã chạy mượt từ thẻ nhớ, nếu muốn bỏ hẳn thẻ nhớ ra cho gọn:
- Gõ lệnh `sudo armbian-install` (hoặc `nand-sata-install` tùy bản Armbian) → chọn đúng mã chip `S905X2` → chờ sao chép xong → tắt máy, rút thẻ nhớ và bật lại.

---

## 6. Bước tiếp theo: Cài T550Stream
Quay lại [README.md](../README.md#6-bước-3--cài-đặt-t550stream-3-cách-siêu-dễ) và chạy đúng **1 dòng lệnh**:
```bash
curl -fsSL https://raw.githubusercontent.com/letulong/T550Stream/main/bootstrap.sh | sudo bash
```
Bộ cài sẽ tự nhận diện phần cứng `ARM64 (FPT Play Box T550)` và tự bật thêm **1 GB ZRAM Swap** giúp máy RAM 2 GB phát nhạc + tra cứu album mượt mà không bị tràn bộ nhớ.
