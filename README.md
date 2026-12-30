# T550Stream — Hệ Thống Nghe Nhạc Mạng & Thư Viện Đa Người Dùng

**T550Stream** biến chiếc **FPT Play Box T550** (ARM64) hoặc **Mini PC Intel N100** (Ubuntu/Debian `x86_64`) thành một đầu phát nhạc & kho nhạc Web cho cả gia đình hoặc nhóm bạn (~10 người nghe song song).

> **QUAN TRỌNG — ĐỌC KỸ TRƯỚC KHI DÙNG ([DISCLAIMER.md](DISCLAIMER.md)):**
> - Các nhãn như **`Bit-Perfect`**, **`Hi-Res Audio`**, **`MQA Passthrough`**, **`Native DSD`**, **`DoP`**, **`Ultra Low Jitter`** trong giao diện **chỉ là tên gọi chế độ cấu hình phần mềm** (tắt software mixer, giữ thông số gốc khi phát qua MPD/ALSA), **CHƯA được đo kiểm định chất lượng âm thanh bằng thiết bị đo phòng Lab chuyên dụng**.
> - Mã nguồn sạch 100%, **không chứa tài khoản, mật khẩu hay thông tin cá nhân nào**.

---

## Mục Lục Dành Cho Người Mới (Low-Tech Friendly)
1. [Thiết bị nào chạy được? (T550 vs Intel N100)](#1-thiết-bị-nào-chạy-được-fpt-play-box-t550-vs-igam3-intel-n100)
2. [Chuẩn bị trước khi cài (5 phút)](#2-chuẩn-bị-trước-khi-cài)
3. [Cài đặt tự động chỉ với 1 bước](#3-hướng-dẫn-cài-đặt-từng-bước-ai-cũng-làm-được)
4. [Cách sử dụng hằng ngày & Mời bạn bè vào nghe chung](#4-hướng-dẫn-sử-dụng--chia-sẻ-cho-nhóm-bạn)
5. [Đưa web ra Internet miễn phí (Cloudflare Tunnel)](#5-đưa-cổng-nhạc-ra-internet-an-toàn-không-mở-port-modem)
6. [Báo cáo kỹ thuật (`/report`) & Hỏi đáp nhanh](#6-báo-cáo-kỹ-thuật-report)

---

## 1. Thiết bị nào chạy được? (FPT Play Box T550 vs iGam3 Intel N100)

| Hạng mục | **FPT Play Box T550** (`ARM64`) | **iGam3 Intel N100** (`x86_64`) |
|---|---|---|
| **Hệ điều hành** | Debian / Armbian `aarch64` (đã flash vào eMMC hoặc thẻ nhớ) | Ubuntu Server / Desktop (`22.04` / `24.04` / `26.04`) hoặc Debian `12`/`13` |
| **Ưu điểm** | Nhỏ gọn, rất rẻ, không quạt (0dB), có **cổng quang Optical S/PDIF** phía sau | CPU N100 cực khỏe, mở trang/tìm kiếm/quét ổ nhạc hàng chục nghìn bài tức thì |
| **RAM** | ~`2 GB` (bộ cài tự bật **1 GB ZRAM Swap** chống tràn RAM) | `8 GB – 16 GB` (rất dư dả, thoải mái 10+ người nghe song song) |
| **Cắm USB & DAC** | **Cổng USB 2.0 ĐEN:** cắm ổ cứng nhạc<br>**Cổng USB 3.0 XANH:** cắm USB DAC (hoặc dùng cổng Optical phía sau) | Tự động dò mọi **USB DAC** gắn ngoài hoặc ngõ **HDMI / Audio** trên mainboard |

---

## 2. Chuẩn bị trước khi cài

1. **Một trong hai thiết bị trên** đã cài sẵn Linux (Ubuntu hoặc Armbian/Debian) và **có kết nối mạng** (dây LAN hoặc Wi-Fi).
2. **Ổ cứng / USB chứa nhạc** (định dạng `exFAT`, `NTFS`, `FAT32` hoặc `ext4` đều nhận).
   - *Mẹo:* Hệ thống tự gắn ổ nhạc ở chế độ **Chỉ đọc (Read-Only)** nên không bao giờ làm hỏng hay xóa nhầm file nhạc của bạn.
3. **(Tùy chọn)** Một USB DAC cắm vào cổng USB nếu muốn xuất nhạc ra dàn loa/amply. Nếu chỉ nghe trên điện thoại/máy tính qua trình duyệt thì **không cần DAC vẫn dùng bình thường**.

---

## 3. Hướng dẫn cài đặt từng bước (Ai cũng làm được)

### Bước 1: Mở cửa sổ dòng lệnh (Terminal) trên box / Mini PC
- **Cách 1 (Ngồi trực tiếp tại máy N100 có màn hình):** Bấm tổ hợp phím `Ctrl + Alt + T`.
- **Cách 2 (Điều khiển từ máy tính Windows/Mac khác cùng Wi-Fi):**
  - Trên Windows mở **PowerShell** (hoặc Mac mở **Terminal**), gõ lệnh sau (thay `user` và `IP_CUA_BOX` bằng thông tin máy của bạn, ví dụ `root@192.168.1.50`):
    ```bash
    ssh root@192.168.1.50
    ```

### Bước 2: Tải mã nguồn & chạy bộ cài tự động
Copy nguyên khối lệnh dưới đây, dán vào Terminal rồi bấm **Enter**:

```bash
sudo apt-get update && sudo apt-get install -y git
git clone https://github.com/letulong/T550Stream.git
cd T550Stream
sudo bash install.sh
```

Trong lúc chạy, bộ cài sẽ hỏi bạn **4 câu đơn giản** (nếu không muốn nghĩ nhiều cứ bấm **Enter** để chọn mặc định):
1. `Ten hien thi thiet bi`: Bấm **Enter** (hoặc gõ tên bạn thích, ví dụ `Phong Nhac Nha Toi`).
2. `Cong HTTP Web UI [4535]`: Bấm **Enter** giữ nguyên `4535`.
3. `Ten tai khoan Admin [admin]`: Gõ tên tài khoản chủ phòng (ví dụ `tuananh` hoặc bấm **Enter** chọn `admin`).
4. `Mat khau Admin`: Gõ mật khẩu riêng của bạn (khi gõ sẽ không hiện chữ để bảo mật, gõ xong bấm **Enter**; nếu bỏ trống hệ thống sẽ tự tạo một mật khẩu và in ra cuối màn hình).

> Chờ khoảng **2–4 phút** để máy tự tải `MPD`, `Python`, cấu hình USB và khởi động dịch vụ.

### Bước 3: Mở trình duyệt & Nghe nhạc
Khi màn hình hiện dòng **`CAI DAT THANH CONG T550Stream!`** kèm đường link dạng `http://192.168.1.50:4535/`, bạn mở điện thoại hoặc máy tính cùng Wi-Fi, gõ đúng link đó vào Chrome/Safari và đăng nhập bằng tài khoản **Admin** vừa tạo!

---

## 4. Hướng dẫn sử dụng & Chia sẻ cho nhóm bạn

### A. Hai chế độ phát nhạc thông minh
1. **`DAC` (Chỉ Admin thấy):** Phát trực tiếp qua dàn loa/USB DAC/cổng Optical gắn ở box. Chế độ này chạy ngầm trên box nên bạn tắt điện thoại hay bấm `F5` nhạc vẫn hát liên tục.
2. **`Thiết bị này` (Mặc định cho mọi bạn bè / Listener):** Phát nhạc trực tiếp lên điện thoại, tai nghe hoặc USB DAC di động cắm vào máy của từng người. Mỗi bạn nghe một bài khác nhau độc lập hoàn toàn.

### B. Tạo tài khoản cho bạn bè (~10 người nghe song song)
- Tài khoản ngoài Admin (vai trò **Listener**) **chỉ xem thư mục, tìm bài và nghe trên `Thiết bị này`** — không thấy và không bấm nhầm vào dàn DAC hay nút tắt máy của chủ nhà.
- **Cách tạo:** Admin bấm tab **Engine UAPP** → kéo xuống mục **Quản lý Người dùng & Phân quyền** → nhập tên đăng nhập + mật khẩu cho bạn bè → bấm **+ Thêm người nghe**.

### C. Tìm kiếm tiếng Việt có dấu / không dấu & Phòng nghe Online
- Bấm **`⌘K` / `Tìm nhanh...`** ở góc trái: gõ `bang kieu` hay `bằng kiều`, `buoc chan le loi` hay `lệ quyên` đều tìm tức thời cả **Thư mục**, **Nghệ sĩ**, **Album** và **Bài hát**.
- Ngay trang chủ có mục **Gu nghe của bạn (Vibe)** và **Ai đang online** để cả nhóm biết bạn nào đang nghe bài gì.

### D. Mẹo dùng trên iPhone / Android mượt như App
- Trên iPhone (Safari): bấm nút **Chia sẻ (Share)** → **Thêm vào Màn hình chính (Add to Home Screen)**. Biểu tượng **T550Stream** sẽ hiện như một ứng dụng độc lập toàn màn hình.

### E. Tắt máy nghỉ ngơi (Chỉ Admin)
- Bấm nút đỏ **Turn Off hệ thống** ở góc dưới bên trái (hoặc cuối trang **Engine UAPP**) và xác nhận. Hệ thống sẽ dừng nhạc, đồng bộ đĩa và tắt nguồn an toàn sau vài giây.

---

## 5. Đưa cổng nhạc ra Internet an toàn (Không mở port Modem)

Muốn đi làm hoặc bạn bè ở xa vẫn truy cập vào nghe nhạc qua `https://nhac-cua-ban.com`, cách dễ và an toàn nhất là dùng **Cloudflare Tunnel** (miễn phí):
1. Vào [Cloudflare Zero Trust](https://one.dash.cloudflare.com/) → **Networks → Tunnels → Create a tunnel**.
2. Chọn **Cloudflared**, làm theo 2 dòng lệnh Cloudflare cấp để cài lên box/N100.
3. Ở bước **Public Hostname**, trỏ tên miền của bạn tới `http://127.0.0.1:4535`.
4. Xong! Cloudflare tự cấp chứng chỉ HTTPS khóa xanh bảo mật.

---

## 6. Báo cáo kỹ thuật (`/report`)

### Kiến trúc hệ thống
- **Audio Backend:** `MPD` (cổng `127.0.0.1:6600`) điều khiển ngõ ra ALSA (`USB DAC` / `Optical S/PDIF` / `HDMI`), hỗ trợ giải mã nguyên khung **CUE sheet** (nhiều bảng mã UTF-8/GB18030/CP1252) và **SACD ISO** (ScarletBook TOC -> stream `.dsf` trực tiếp).
- **Web Portal & Indexer (`app/`):** Python HTTP Server đa luồng (`FastThreadingHTTPServer`) + SQLite WAL index (`library_indexer.py`) theo từng UUID ổ đĩa + trình phân tích header tệp âm thanh thuần Python (`FLAC`, `WAV`, `ALAC`, `DSF`/`DFF`, nhận diện cờ MQA).
- **Audio Range Streaming:** Hỗ trợ đầy đủ `HTTP 206 Partial Content` (`bytes=start-end`, `bytes=start-`, suffix `bytes=-N`) theo chuẩn RFC 9110 để iOS Safari / Android tua nhanh mượt mà.
- **Metadata Hub (`metadata_hub.py`):** Tùy chọn tra cứu không cần API key từ Deezer, Wikipedia (`vi`/`en`), MusicBrainz + Cover Art Archive và iTunes (lưu cache SQLite 30 ngày, đối chiếu khớp chặt tên nghệ sĩ/album).
- **Bảo mật & Phân quyền:**
  - Mật khẩu băm `PBKDF2-SHA256` (200.000 vòng) kèm salt ngẫu nhiên trong `/etc/lemina-relax/users.json` (`0640`).
  - Cookie phiên `HMAC-SHA256` gắn `HttpOnly; SameSite=Lax`, chống brute-force (`429` khi sai nhiều lần), kiểm tra CSRF header `X-Lemina-Client`, chống SSRF DNS rebinding cho luồng stream URL, và chống path traversal/symlink thoát khỏi thư mục nhạc.
  - Phân quyền Admin vs Listener chặt ở tầng API (`HTTP 403` cho mọi thao tác phần cứng/UAPP/Turn Off).
- **Bộ nhớ & Độ bền:** Bật ZRAM `1 GB` (`lzo-rle`, `vm.swappiness=10`) tự động cho máy RAM <= 2.5 GB; gắn ổ nhạc USB chế độ `ro,noatime`.

### Các lệnh kiểm tra nhanh khi cần
```bash
# Kiểm tra trạng thái hoạt động các dịch vụ
sudo systemctl status mpd lemina-relax

# Kiểm tra ổ nhạc USB đã gắn chỉ đọc (ro) chưa
findmnt /var/lib/mpd/music/*

# Xem log nếu có lỗi
sudo journalctl -u lemina-relax -n 50 --no-pager

# Chạy bộ kiểm thử tự động (trên máy phát triển)
python3 -m unittest discover -s tests -v
```

### Gỡ cài đặt (nếu muốn)
```bash
sudo bash scripts/uninstall.sh
```
*(Không làm ảnh hưởng tới ổ cứng chứa nhạc của bạn.)*
