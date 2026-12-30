# T550Stream — Hướng Dẫn Toàn Tập Tự Làm Đầu Phát Nhạc Mạng & Kho Nhạc Gia Đình

Biến chiếc **FPT Play Box T550** (ARM64) hoặc **Mini PC iGam3 Intel N100** (Ubuntu/Debian `x86_64`) thành máy nghe nhạc trung tâm cho cả nhà và nhóm bạn (~10 người nghe song song) — giao diện tiếng Việt trực quan trên trình duyệt điện thoại, máy tính bảng và PC.

> ⚠️ **TUYÊN BỐ MIỄN TRỪ TRÁCH NHIỆM & LƯU Ý KỸ THUẬT ([DISCLAIMER.md](DISCLAIMER.md)):**
> 1. **Tên gọi chuẩn âm thanh chưa kiểm định chất lượng:** Toàn bộ các nhãn hiển thị trong phần mềm như **`Bit-Perfect`**, **`Hi-Res Audio`**, **`MQA Passthrough`**, **`Native DSD`**, **`DoP`**, **`Ultra Low Jitter`** **CHỈ LÀ TÊN GỌI CHẾ ĐỘ CẤU HÌNH PHẦN MỀM** (tắt software mixer/EQ của MPD, giữ thông số đầu ra từ trình điều khiển ALSA), **CHƯA được đo kiểm định chất lượng âm thanh bằng thiết bị đo phòng Lab chuyên dụng** (Audio Precision, máy phân tích jitter, máy hiện sóng đo bit-transparency) và **không phải chứng nhận thương hiệu chính thức**.
> 2. **Sử dụng tự nguyện (`AS-IS`):** Người dùng tự chịu trách nhiệm khi cài Linux/Armbian lên phần cứng của mình. Luôn sao lưu dữ liệu cá nhân trước khi thao tác.
> 3. **Bảo mật sạch 100%:** Mã nguồn công khai này **không chứa** bất kỳ tài khoản, mật khẩu, token hay địa chỉ máy cá nhân nào.

---

## Mục Lục Hướng Dẫn Chi Tiết (Cho Người Không Rành Công Nghệ)

1. [Hệ thống này làm được những gì?](#1-hệ-thống-này-làm-được-những-gì)
2. [So sánh 2 phần cứng: FPT Play Box T550 & iGam3 Intel N100](#2-so-sánh-2-phần-cứng-fpt-play-box-t550--igam3-intel-n100)
3. [Bước 0 — Chuẩn bị máy chạy Linux (T550 & N100)](#3-bước-0--chuẩn-bị-máy-chạy-linux-t550--n100)
4. [Bước 1 — Cắm dây, tìm địa chỉ IP & Mở cửa sổ lệnh](#4-bước-1--cắm-dây-tìm-địa-chỉ-ip--mở-cửa-sổ-lệnh)
5. [Bước 2 — Cài đặt T550Stream chỉ bằng 1 cụm lệnh](#5-bước-2--cài-đặt-t550stream-chỉ-bằng-1-cụm-lệnh)
6. [Bước 3 — Hướng dẫn sử dụng hằng ngày trên điện thoại & máy tính](#6-hướng-dẫn-sử-dụng-hằng-ngày-cho-người-mới)
7. [Bước 4 — Chia sẻ bạn bè (~10 người) & Đưa web ra Internet (Cloudflare Tunnel)](#7-bước-4--chia-sẻ-nhóm-bạn--đưa-ra-internet-miễn-phí)
8. [Xử lý các lỗi hay gặp (Troubleshooting)](#8-xử-lý-các-lỗi-hay-gặp-troubleshooting)
9. [Báo cáo kỹ thuật hệ thống (`/report`)](#9-báo-cáo-kỹ-thuật-hệ-thống-report)

---

## 1. Hệ thống này làm được những gì?

- **Nghe kho nhạc từ ổ cứng/USB cắm trực tiếp:** Tự động gắn ổ nhạc theo chế độ **Chỉ đọc (`ro`)** — cắm rút an toàn, không bao giờ xóa nhầm hay hỏng nhạc. Hỗ trợ `FLAC`, `WAV`, `ALAC`, `MP3`, `DSD` (`.dsf`/`.dff`), tự động tách bài trong file gộp **`.cue`** (hỗ trợ tiếng Việt, tiếng Trung GB18030/Big5) và **`.iso` (SACD ScarletBook)**.
- **Hai chế độ phát tách biệt:**
  - **`DAC` (Chỉ Admin):** Xuất nhạc qua USB DAC hoặc cổng Optical/HDMI gắn trên box để nghe dàn loa lớn (bấm `F5` hay tắt điện thoại nhạc vẫn chạy liên tục).
  - **`Thiết bị này` (Mặc định cho mọi bạn bè / Listener):** Nghe nhạc trực tiếp trên loa điện thoại, tai nghe hoặc USB DAC di động cắm vào máy của từng người; `F5` tự nhớ vị trí đang nghe.
- **Tìm kiếm tiếng Việt thông minh (`⌘K`):** Gõ **không dấu hoặc có dấu** (`bang kieu` ↔ `bằng kiều`, `dem dong` ↔ `đêm đông`, `buoc chan le loi`) đều tìm ra **Thư mục lồng sâu**, **Nghệ sĩ**, **Album** và **Bài hát** trong tích tắc.
- **Tự lấy ảnh Nghệ sĩ, Tiểu sử & Thông tin đĩa nhạc miễn phí:** Tự kết nối Deezer, Wikipedia (Tiếng Việt / Anh), MusicBrainz và iTunes (không cần API key, lưu cache cục bộ, có nút Bật/Tắt cho Admin).
- **Phân quyền 2 lớp + Gu nghe (Vibe) & Phòng nghe Online:** Admin toàn quyền dàn máy và nút **Turn Off tắt máy nghỉ ngơi**; bạn bè chỉ duyệt nhạc và nghe trên thiết bị cá nhân, tự chọn *Gu nghe (Vibe)* và nhìn thấy *Ai đang online*.
- **Kết nối nguồn Online (Chỉ Admin):** Hỗ trợ OAuth TIDAL, YouTube Music (tìm & phát công khai, tùy chọn cookie Liked), Spotify URL Lookup và Radio FLAC.

---

## 2. So sánh 2 phần cứng: FPT Play Box T550 & iGam3 Intel N100

| Tiêu chí | **FPT Play Box T550** (`ARM64`) | **iGam3 Intel N100** (`x86_64`) |
|---|---|---|
| **Chip & RAM** | Amlogic S905X2 (4 nhân ARM64), ~`2 GB` RAM | Intel N100 (4 nhân `x86_64`), `8–16 GB` RAM |
| **Hệ điều hành cài sẵn** | Phải chạy **Linux Debian / Armbian (`aarch64`)**<br>*(Không chạy được trên Android TV gốc)* | **Ubuntu Server / Desktop** (`22.04`, `24.04`, `26.04`) hoặc **Debian `12`/`13`** |
| **Cổng cắm ổ nhạc & DAC** | • **Cổng USB 2.0 (màu ĐEN):** cắm ổ cứng/USB nhạc<br>• **Cổng USB 3.0 (màu XANH):** cắm USB DAC<br>• **Cổng Optical (SPDIF) phía sau:** nối thẳng vào DAC/Amply rời | • Cắm USB DAC & ổ nhạc vào bất kỳ cổng USB nào<br>• Hỗ trợ cả ngõ Audio/HDMI trên thân máy |
| **Tối ưu RAM thấp** | Bộ cài tự bật thêm **1 GB ZRAM Swap** nén RAM | Dư dả RAM, có thể bật hoặc bỏ qua ZRAM |
| **Trải nghiệm thực tế** | Gọn nhẹ, không quạt êm ru `0dB`, tiết kiệm điện | Xử lý thư viện `20.000+` bài & 10 luồng song song cực nhanh |

---

## 3. Bước 0 — Chuẩn bị máy chạy Linux (T550 & N100)

### Trường hợp A: Bạn dùng **iGam3 Intel N100** (Hoặc Mini PC `x86_64` khác)
1. Tải **Ubuntu Server 24.04 LTS** (hoặc Ubuntu Desktop nếu muốn dùng màn hình chuột) từ trang chủ [ubuntu.com/download](https://ubuntu.com/download).
2. Tải phần mềm [Rufus](https://rufus.ie/) (Windows) hoặc [balenaEtcher](https://etcher.balena.io/) (Mac/Windows) để ghi file ISO Ubuntu vào 1 chiếc USB trắng (`>= 8 GB`).
3. Cắm USB vào Mini PC N100, bật máy và bấm phím Boot Menu (`F7`, `F11` hoặc `Delete` tùy mainboard) → chọn boot từ USB → cài Ubuntu vào ổ SSD của N100.
   - *Lưu ý lúc cài Ubuntu:* nhớ tick mục **Install OpenSSH Server** để sau này ngồi máy tính khác điều khiển từ xa cho tiện.

### Trường hợp B: Bạn dùng **FPT Play Box T550** (`Amlogic S905X2`)
- Box T550 mặc định chạy Android TV của FPT, nên trước hết box cần được chạy **Armbian / Debian ARM64** (boot từ thẻ nhớ SD hoặc nạp vào eMMC theo hướng dẫn cộng đồng Amlogic `meson-g12a` / `u200`).
- Sau khi box T550 đã lên màn hình Linux (Armbian/Debian) và vào được Wi-Fi hoặc cắm dây mạng LAN là có thể cài **T550Stream** ngay ở bước dưới.

---

## 4. Bước 1 — Cắm dây, tìm địa chỉ IP & Mở cửa sổ lệnh

1. **Cắm dây mạng LAN** từ Router Wi-Fi nhà bạn vào box T550 hoặc N100 (ưu tiên LAN dây để ổn định nhất).
2. **Cắm ổ cứng chứa nhạc** vào cổng USB (nếu dùng T550 hãy cắm ổ nhạc vào **cổng USB màu ĐEN**, cắm USB DAC vào **cổng USB màu XANH**).
3. **Tìm địa chỉ IP của box:**
   - Nếu cắm màn hình & bàn phím vào box/N100: đăng nhập rồi gõ lệnh:
     ```bash
     hostname -I
     ```
     Số hiện ra đầu tiên (ví dụ `192.168.1.50` hoặc `192.168.50.37`) chính là **IP của box**.
   - Nếu không có màn hình: mở trang quản trị Router Wi-Fi nhà bạn (hoặc tải app **Fing** trên điện thoại cùng Wi-Fi) để xem IP của thiết bị tên `debian`, `armbian` hoặc `ubuntu`.
4. **Kết nối từ xa từ máy tính khác cùng Wi-Fi:**
   - **Trên Windows 10/11:** bấm nút Start → gõ `PowerShell` → mở **Windows PowerShell**.
   - **Trên MacBook:** bấm `Cmd + Space` → gõ `Terminal` → mở **Terminal**.
   - Gõ lệnh sau (thay `root` bằng tên user Ubuntu nếu bạn dùng user thường, và thay `192.168.1.50` bằng IP box vừa tìm được):
     ```bash
     ssh root@192.168.1.50
     ```
   - Nếu máy hỏi `Are you sure you want to continue connecting (yes/no/[fingerprint])?` → gõ **`yes`** rồi bấm **Enter**.
   - Khi hỏi mật khẩu: gõ mật khẩu Linux của bạn rồi bấm **Enter**. *(Lưu ý quan trọng: trên Linux lúc gõ mật khẩu màn hình sẽ **không hiện dấu sao `*` hay chữ gì cả** — đây là bình thường, cứ gõ đúng rồi Enter là vào!)*

---

## 5. Bước 2 — Cài đặt T550Stream chỉ bằng 1 cụm lệnh

Copy nguyên 4 dòng sau, dán vào cửa sổ Terminal / PowerShell đang kết nối với box rồi bấm **Enter**:

```bash
sudo apt-get update && sudo apt-get install -y git
git clone https://github.com/letulong/T550Stream.git
cd T550Stream
sudo bash install.sh
```

### Trả lời 4 câu hỏi ngắn lúc cài (rất dễ):
1. **`Ten hien thi thiet bi [T550Stream ...]:`**
   → Bấm **Enter** để dùng mặc định, hoặc gõ tên phòng nhạc của bạn (ví dụ `Nhac Phong Khach`).
2. **`Cong HTTP Web UI [4535]:`**
   → Bấm **Enter** giữ nguyên `4535`.
3. **`Ten tai khoan Admin [admin]:`**
   → Gõ tên đăng nhập của chủ nhà (chỉ dùng chữ thường/số, không dấu cách, ví dụ `tuananh` hoặc bấm **Enter** để dùng `admin`).
4. **`Mat khau Admin (bo trong de tu tao ngau nhien):`**
   → Gõ mật khẩu của riêng bạn (không hiện chữ khi gõ) rồi bấm **Enter**. Nếu bạn bấm Enter bỏ trống, bộ cài sẽ tự tạo mật khẩu ngẫu nhiên an toàn và in rõ trên màn hình khi cài xong.

Chờ khoảng **2–4 phút** (tùy tốc độ mạng) để máy tải MPD, Python và thiết lập toàn bộ dịch vụ. Khi thấy khung thông báo:
```text
================================================================
  CAI DAT THANH CONG T550Stream!
  Truy cap Web UI : http://192.168.1.50:4535/
  Tai khoan Admin : ...
================================================================
```
là hoàn tất! Hãy chụp ảnh hoặc lưu lại địa chỉ Web & mật khẩu đó.

*(Mẹo dành cho người muốn cài tự động hoàn toàn không cần bấm Enter: chạy `sudo bash install.sh --non-interactive --admin-user tenban --admin-pass matkhaucuaban`.)*

---

## 6. Bước 3 — Hướng dẫn sử dụng hằng ngày cho người mới

### 6.1. Mở web nghe nhạc & Chờ quét ổ cứng lần đầu
- Trên điện thoại hoặc máy tính cùng Wi-Fi, mở Chrome/Safari vào địa chỉ **`http://<IP_CUA_BOX>:4535/`** (ví dụ `http://192.168.1.50:4535/`).
- Đăng nhập bằng tài khoản **Admin** vừa tạo.
- **Lần đầu tiên cắm ổ cứng mới:** Thanh thông báo ở Trang chủ sẽ báo *"Đang lập chỉ mục..."*. Tùy dung lượng kho nhạc (ví dụ `20.000` bài lossless mất khoảng 1–3 phút), **bạn vẫn duyệt mục `Thư mục` và nghe nhạc ngay lập tức** trong lúc máy quét nền. Từ các lần rút/cắm lại sau chỉ mất ~2–5 giây.
- Nếu vừa tháo ổ đĩa ra chép thêm bài mới rồi cắm lại, vào **Engine UAPP → bấm `Rescan Library`** để cập nhật ngay.

### 6.2. Phân biệt 2 nút chọn vùng phát ở thanh trên cùng
- **`DAC • ...` (Chỉ Admin thấy):** Nhạc phát ra cổng USB DAC / Optical nối vào dàn âm thanh chính. Đóng trình duyệt hay bấm `F5` dàn vẫn hát tiếp.
- **`Thiết bị này` (Mặc định cho mọi bạn bè / Listener):** Nhạc phát thẳng ra loa điện thoại, tai nghe Bluetooth, hoặc USB DAC di động cắm vào chính điện thoại/laptop của bạn đó.

### 6.3. Tìm bài nhanh (`⌘K`) & Xem ảnh Nghệ sĩ
- Bấm **`Tìm nhanh...`** ở góc trái (hoặc phím `⌘K` / `Ctrl+K`).
- Gõ **có dấu hoặc không dấu** (ví dụ `bang kieu` hay `bằng kiều`, `loi cu ta ve`...) sẽ hiện ngay **Nghệ sĩ**, **Album**, **Thư mục** và **Bài hát**. Nhấn `Enter` để xem đầy đủ danh sách và bấm **Phát tất cả**.
- Bấm vào tab **Thư viện → Nghệ sĩ** để xem ảnh chân dung + tiểu sử nghệ sĩ tự động lấy từ Wikipedia/Deezer/MusicBrainz (Admin có thể tắt/bật tính năng này trong **Engine UAPP → Ảnh Nghệ sĩ & Thông tin Online**).

### 6.4. Dùng trên iPhone / Android mượt như App riêng
- **iPhone (Safari):** Mở trang web → bấm biểu tượng **Chia sẻ (ô vuông có mũi tên lên)** → chọn **Thêm vào Màn hình chính (Add to Home Screen)** → bấm **Thêm**.
- **Android (Chrome):** Bấm menu `⋮` góc phải → chọn **Cài đặt ứng dụng / Thêm vào màn hình chính**.

### 6.5. Tắt máy nghỉ ngơi (Chỉ Admin)
- Khi không nghe nữa, bấm nút đỏ **Turn Off hệ thống** ở góc dưới cột trái (hoặc kéo xuống cuối tab **Engine UAPP**) và bấm **OK**.
- Hệ thống sẽ dừng MPD an toàn, lưu đĩa và tắt nguồn sau vài giây. *(Lưu ý: sau khi tắt hẳn nguồn, lần sau muốn bật lại chỉ cần bấm nút nguồn vật lý trên box hoặc rút/cắm lại điện.)*

---

## 7. Bước 4 — Chia sẻ nhóm bạn & Đưa ra Internet miễn phí

### 7.1. Tạo tài khoản cho bạn bè (~10 người nghe song song)
1. Đăng nhập bằng tài khoản **Admin**.
2. Vào tab **Engine UAPP** → kéo xuống mục **Quản lý Người dùng & Phân quyền**.
3. Nhập **Tên đăng nhập** + **Mật khẩu** cho từng người bạn → bấm **+ Thêm người nghe**.
4. Tài khoản bạn bè (vai trò **Listener**) mặc định tự khóa ở **`Thiết bị này`**, không nhìn thấy và không chỉnh được dàn DAC hay tắt máy của bạn.
5. Ở Trang chủ, mỗi người chọn **Gu nghe (Vibe)** của riêng mình và xem **Ai đang online** đang nghe bài gì.

### 7.2. Mở ra Internet bằng Cloudflare Tunnel (Miễn phí, không cần mở port Modem)
Nếu muốn ra ngoài quán cà phê hoặc gửi link `https://nhac.tenmiencuaban.com` cho bạn bè nghe từ xa mà không phải đụng vào cài đặt port phức tạp của Modem nhà mạng:
1. Đăng ký tài khoản miễn phí tại [Cloudflare](https://dash.cloudflare.com/) và trỏ 1 tên miền về Cloudflare.
2. Vào [Cloudflare Zero Trust](https://one.dash.cloudflare.com/) → **Networks → Tunnels → Create a tunnel → Cloudflared**.
3. Copy 2 dòng lệnh cài đặt Cloudflare đưa cho hệ điều hành máy bạn (`Debian/Ubuntu amd64` cho N100 hoặc `arm64` cho T550) và chạy trên box.
4. Ở bước **Public Hostname**, điền:
   - Subdomain/Domain: ví dụ `relax.tenmiencuaban.com`
   - Service Type: `HTTP`
   - URL: **`127.0.0.1:4535`**
5. Lưu lại là xong! Bạn đã có web nghe nhạc `HTTPS` ổ khóa xanh truy cập mọi nơi.

---

## 8. Xử lý các lỗi hay gặp (Troubleshooting)

| Tình huống gặp phải | Cách xử lý nhanh trong 1 phút |
|---|---|
| **Quên mật khẩu Admin** | Mở SSH/Terminal trên box chạy:<br>`cd T550Stream && sudo bash scripts/reset-password.sh admin MatKhauMoi123` |
| **Cắm USB nhạc mới chưa thấy bài** | 1. Kiểm tra ổ nhạc có hiện trong mục **Thư mục** chưa.<br>2. Nếu mới chép thêm bài, vào **Engine UAPP → `Rescan Library`**.<br>3. Hoặc chạy lệnh `findmnt /var/lib/mpd/music/*` để xem ổ đã mount `ro` chưa. |
| **Nghe DAC bị im hoặc sai cổng ra** | Vào **Engine UAPP → Chế độ xuất DAC (`Output Mode`)** chọn đúng USB Audio DAC hoặc Optical → bấm **Áp dụng cấu hình**, kiểm tra volume trên amply/DAC. |
| **Vào web bằng điện thoại thấy giao diện cũ** | Kéo xuống để trình duyệt tải lại (hard refresh), hoặc tắt mở lại app ở màn hình chính. |
| **Muốn cập nhật bản mới từ GitHub** | Chạy trên box:<br>`cd T550Stream && git pull && sudo bash install.sh --non-interactive` |
| **Muốn gỡ bỏ hoàn toàn khỏi máy** | Chạy: `cd T550Stream && sudo bash scripts/uninstall.sh` *(không đụng tới ổ nhạc của bạn)*. |

---

## 9. Báo cáo kỹ thuật hệ thống (`/report`)

### Kiến trúc & Thành phần mã nguồn
```text
T550Stream/
├── install.sh                    # Bộ cài tự động đa kiến trúc (ARM64 T550 & x86_64 N100)
├── DISCLAIMER.md                 # Tuyên bố miễn trừ trách nhiệm & quy ước tên gọi Bit-Perfect
├── LICENSE                       # MIT License
├── app/
│   ├── server.py                 # Web Portal HTTP đa luồng, RBAC, Range 206 streaming, Presence
│   ├── library_indexer.py        # Lập chỉ mục SQLite WAL theo UUID ổ đĩa + tìm kiếm tiếng Việt không dấu
│   ├── metadata_hub.py           # Tra cứu miễn phí (Deezer, Wikipedia, MusicBrainz, iTunes) + cache SQLite
│   ├── container_parser.py       # Tách bài cho Album gộp .cue & SACD .iso (ScarletBook + Plain DSD stream)
│   ├── streaming_hub.py          # Tìm & phát TIDAL / YouTube Music / Spotify / Radio FLAC
│   └── static/                   # Giao diện Studio Hi-Fi thuần Vanilla JS/CSS + PWA Manifest (zero innerHTML)
├── scripts/
│   ├── lemina-audio-ctl.py       # Controller điều khiển /etc/mpd.conf, ALSA, ZRAM & Turn Off (root oneshot)
│   ├── lemina-usb-music.sh       # Script tự nhận & mount ổ USB/SSD kho nhạc chế độ chỉ đọc (ro)
│   ├── reset-password.sh         # Công cụ đặt lại mật khẩu Admin khẩn cấp
│   └── uninstall.sh              # Gỡ sạch systemd service & udev rules
└── tests/
    └── test_relax_ui.py          # Bộ kiểm thử bảo mật, phân quyền, range 206, tìm kiếm & parser
```

### Danh sách tính năng bảo mật & hiệu năng đã kiểm thử (`27/27` Unit Tests PASS)
1. **Bảo vệ kho nhạc Read-Only:** `lemina-usb-music.sh` bảo vệ tuyệt đối phân vùng gốc (eMMC trên T550, NVMe/SATA trên N100 via `lsblk -no pkname`) và chỉ mount ổ nhạc ngoài với cờ `ro,noatime`.
2. **Xác thực & Phân quyền RBAC:** Băm mật khẩu `PBKDF2-SHA256` (200.000 vòng + salt), cookie phiên `HMAC-SHA256` (`HttpOnly`, `SameSite=Lax`), khóa brute-force `HTTP 429`, kiểm tra header CSRF `X-Lemina-Client`, chặn `HTTP 403` toàn bộ API điều khiển phần cứng/DAC/Turn Off đối với tài khoản Listener.
3. **Chống lỗ hổng Web/SSRF/Traversal:** `safe_rel_path()` chặn path traversal và symlink thoát ra ngoài `music_root`; `validate_stream_url()` chặn dải IP loopback/LAN/metadata chống DNS rebinding; giao diện frontend không sử dụng `innerHTML`/`outerHTML`/`document.write`.
4. **Hiệu năng nhúng ARM64 & đa luồng:** Hỗ trợ `HTTP 206 Partial Content` (kể cả suffix `bytes=-N`) cho iOS Safari, đọc socket MPD có đệm (`64 KiB` buffer), cache LRU `96 MiB` cho ảnh bìa, tự bật `1 GB ZRAM (lzo-rle)` cho thiết bị RAM thấp (`<= 2.5 GB`), và trả về danh sách Album/Nghệ sĩ/Tìm kiếm trực tiếp từ SQLite WAL + RAM cache.
