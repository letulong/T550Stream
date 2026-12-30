# Hướng Dẫn Chi Tiết Cài Ubuntu Server Cho Mini PC iGam3 Intel N100

> Hướng dẫn từng màn hình cho người chưa từng cài Linux: biến chiếc Mini PC **iGam3 Intel N100** (hoặc bất kỳ Mini PC `x86_64` nào) thành đầu phát nhạc + kho nhạc gia đình siêu nhanh.

---

## 1. Bạn cần chuẩn bị gì?
- **1 Mini PC iGam3 Intel N100** (hoặc Mini PC chip Intel/AMD `x86_64` có RAM từ `4 GB` trở lên).
- **1 chiếc USB trống** (`>= 8 GB` — lưu ý toàn bộ dữ liệu trên USB cài Win/Ubuntu này sẽ bị xóa sạch).
- **1 bàn phím USB + màn hình HDMI** (chỉ cần cắm lúc cài Ubuntu lần đầu trong 10 phút; cài xong rút cất đi, điều khiển từ xa qua Web & SSH).
- **1 dây mạng LAN** nối từ Router Wi-Fi vào cổng mạng của N100.

---

## 2. Bước A — Tải Ubuntu Server 24.04 LTS & Tạo USB cài đặt

1. Tải bộ cài **Ubuntu Server 24.04 LTS (64-bit PC / AMD64)** từ trang chính thức:
   - Link tải: https://ubuntu.com/download/server *(bấm **Download Ubuntu Server 24.04.x LTS**, file nặng ~2.6 GB, đuôi `.iso`)*.
   - *(Nếu bạn thích có màn hình chuột bàn phím như Windows vẫn dùng được: tải **Ubuntu Desktop 24.04 LTS**, các bước cài đặt tương tự.)*
2. Tải công cụ ghi USB **[Rufus](https://rufus.ie/)** (cho Windows) hoặc **[balenaEtcher](https://etcher.balena.io/)** (cho Mac/Windows).
3. Cắm chiếc USB trắng vào máy tính và mở **Rufus**:
   - **Device:** Chọn đúng tên chiếc USB của bạn.
   - **Boot selection:** Bấm **SELECT** → chọn file `ubuntu-24.04-live-server-amd64.iso` vừa tải.
   - **Partition scheme:** Chọn **`GPT`**.
   - **Target system:** Chọn **`UEFI (non CSM)`**.
   - Bấm **START** → nếu hỏi *Write in ISO Image mode / DD mode*, giữ mặc định **ISO Image mode** → bấm **OK** → chờ 3–5 phút tới khi thanh xanh báo **READY**.

---

## 3. Bước B — Khởi động N100 từ USB & Cài Ubuntu từng màn hình

1. Cắm **USB cài Ubuntu**, **bàn phím**, **dây HDMI lên màn hình** và **dây mạng LAN** vào chiếc iGam3 N100.
2. Bấm nút nguồn bật N100 và **bấm liên tục phím Boot Menu** ngay lúc màn hình mới sáng:
   - Trên đa số Mini PC iGam3 N100 là phím **`F7`** hoặc **`F11`** (một số máy dùng **`F12`** hoặc **`Delete`** để vào BIOS chọn tab Boot).
3. Trong bảng Boot Menu hiện ra, dùng phím mũi tên chọn dòng bắt đầu bằng **`UEFI: [tên USB của bạn]`** rồi bấm **Enter**.
4. Chọn dòng đầu tiên **`Try or Install Ubuntu Server`** → Enter.
5. Điền tuần tự các màn hình cấu hình (dùng phím mũi tên `↑ ↓`, `Space` để tick chọn, `Tab` để nhảy nút, `Enter` để xác nhận):
   - **Language:** Chọn `English` → Enter.
   - **Installer update:** Nếu có hỏi cập nhật installer, chọn `Continue without updating` cho nhanh.
   - **Keyboard configuration:** Giữ mặc định `English (US)` → **Done**.
   - **Type of install:** Giữ mặc định `Ubuntu Server` → **Done**.
   - **Network connections:** Đảm bảo cổng LAN `eth0` / `enp...` đã tự nhận địa chỉ IP (ví dụ `192.168.1.xx`). Bấm **Done**.
   - **Configure proxy:** Để trống → **Done**.
   - **Configure Ubuntu archive mirror:** Giữ mặc định → **Done**.
   - **Guided storage configuration:** Giữ mặc định `Use an entire disk` (cài vào ổ SSD của N100) → **Done** → màn hình xác nhận tiếp theo bấm **Done** → chọn **`Continue`** (cảnh báo xóa dữ liệu trên SSD của máy N100).
   - **Profile setup:** Điền thông tin đăng nhập của riêng bạn:
     - `Your name:` Ví dụ `Long`
     - `Your server's name:` Ví dụ `n100-music`
     - `Pick a username:` Ví dụ `audio` *(đây là tên user Linux dùng để SSH)*
     - `Choose a password:` Nhập mật khẩu dễ nhớ và xác nhận lại lần nữa → **Done**.
   - **Upgrade to Ubuntu Pro:** Chọn `Skip for now` → **Continue**.
   - **SSH Setup (QUAN TRỌNG NHẤT):**
     - Di chuyển tới ô **`[ ] Install OpenSSH server`** → bấm **phím cách (`Space`)** cho hiện dấu **`[X]`** → di chuyển xuống **Done**.
   - **Featured Server Snaps:** Không cần chọn gì → bấm xuống **Done**.
6. Chờ 5–10 phút để máy chép hệ điều hành vào SSD. Khi góc dưới hiện chữ **`Reboot Now`**, bấm Enter → khi màn hình nhắc rút USB thì rút chiếc USB cài đặt ra rồi bấm Enter.

---

## 4. Bước C — Lấy địa chỉ IP & Chống máy tự ngủ

1. Sau khi N100 khởi động lại vào màn hình đen gõ chữ (`n100-music login:`):
   - Nhập `username` và `password` bạn vừa tạo ở bước trên.
2. Gõ lệnh kiểm tra IP:
   ```bash
   hostname -I
   ```
   Ghi lại địa chỉ IP đầu tiên (ví dụ `192.168.1.60`).
3. *(Khuyên làm nếu bạn cài bản **Ubuntu Desktop** để máy không bao giờ tự ngắt nhạc khi tắt màn hình)*:
   ```bash
   sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
   ```
4. Bây giờ bạn có thể **cất bàn phím và màn hình HDMI**, ngồi trên máy tính chính mở PowerShell (Windows) hoặc Terminal (Mac) gõ:
   ```bash
   ssh audio@192.168.1.60
   ```

---

## 5. Bước tiếp theo: Cài T550Stream
Quay lại [README.md](../README.md#6-bước-3--cài-đặt-t550stream-3-cách-siêu-dễ) và chọn **1 trong 3 cách** (khuyên dùng **Cách 1** hoặc **file `.deb` trong GitHub Releases**):

```bash
curl -fsSL https://raw.githubusercontent.com/letulong/T550Stream/main/bootstrap.sh | sudo bash
```

Trên máy Intel N100 (`x86_64`) có `8–16 GB RAM`, bộ cài tự nhận diện kiến trúc `x86_64` và chạy trực tiếp trên RAM vật lý tốc độ cao (quét hàng chục nghìn bài lossless trong nháy mắt).
