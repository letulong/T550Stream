# T550Stream — Hồi Sinh FPT Play Box T550 & Mini PC iGam3 N100 Thành Đầu Phát Nhạc Gia Đình

<p align="center">
  <a href="https://github.com/letulong/T550Stream/releases"><img src="https://img.shields.io/badge/Release-v1.0.0-1152d4?style=flat-square" alt="Release v1.0.0"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-0e8a16?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Hardware-T550%20ARM64%20%7C%20N100%20x86__64-0a66c2?style=flat-square" alt="T550 ARM64 and N100 x86_64">
  <a href="https://github.com/letulong/T550Stream/actions/workflows/ci.yml"><img src="https://github.com/letulong/T550Stream/actions/workflows/ci.yml/badge.svg" alt="CI Status"></a>
  <a href="https://github.com/letulong/T550Stream/pkgs/container/t550stream"><img src="https://img.shields.io/badge/Package-GHCR%20Docker-2496ed?style=flat-square" alt="GHCR Container"></a>
  <a href="DISCLAIMER.md"><img src="https://img.shields.io/badge/Audio%20Modes-Software%20Labels%20Only-d97706?style=flat-square" alt="Disclaimer"></a>
</p>

<p align="center">
  <img src="app/static/og-share.jpg" alt="T550Stream — Pure Digital Audio & Mr. White Vibes" width="760">
</p>

<p align="center">
  <strong>Biến TV Box cũ bỏ xó hoặc Mini PC tiết kiệm điện thành Network Music Streamer & Kho nhạc Lossless cho cả nhà (~10 người nghe cùng lúc).</strong><br>
  Hỗ trợ điều phối <strong>MPD • HQPlayer NAA • AirPlay • Roon Bridge • Spotify Connect • DLNA • Squeezelite</strong>, phát <strong>TIDAL • YouTube Music • Radio FLAC • .CUE / .ISO SACD</strong> trực quan 100% tiếng Việt trên Safari, Chrome & PC.
</p>

### Thông Tin Dự Án (About)
| Hạng mục | Chi tiết |
|---|---|
| **Phiên bản hiện tại** | `v1.0.0` ([CHANGELOG.md](CHANGELOG.md) • [Releases](https://github.com/letulong/T550Stream/releases)) |
| **Gói cài đặt phát hành** | `t550stream_1.0.0_all.deb` • `T550Stream-v1.0.0.tar.gz` • `ghcr.io/letulong/t550stream:latest` |
| **Phần cứng hỗ trợ** | **FPT Play Box T550** (Amlogic S905X2 `ARM64`) & **Mini PC iGam3 Intel N100** (`x86_64`) |
| **Giao thức Streamer / Endpoint** | **MPD 6600**, **HQPlayer NAA**, **AirPlay (Shairport-Sync)**, **Roon Bridge**, **Spotify Connect**, **DLNA/UPnP**, **Squeezelite**, **Wi-Fi Portal** + **Claim DAC / Eco Standby** |
| **Ngõ ra & Nguồn phát** | **USB Audio DAC (UAC2)**, **Optical SPDIF**, **HDMI** • **TIDAL (OAuth)**, **YouTube Music**, **Spotify Link**, **Radio FLAC** • Ổ cứng Read-Only (`ro`) `.CUE` / `.ISO SACD` |
| **Hệ điều hành nền** | Armbian / Debian (`12`/`13` `arm64`), Ubuntu Server / Desktop (`22.04`/`24.04`) |
| **Bảo mật & Giấy phép** | [MIT License](LICENSE) • [Security Policy](SECURITY.md) • [Contributing](CONTRIBUTING.md) • [Disclaimer](DISCLAIMER.md) |

> ⚠️ **TUYÊN BỐ MIỄN TRỪ TRÁCH NHIỆM & QUY ƯỚC KỸ THUẬT ([DISCLAIMER.md](DISCLAIMER.md)):**
> 1. **Tên gọi chuẩn âm thanh chưa kiểm định chất lượng:** Toàn bộ các nhãn hiển thị trong phần mềm như **`Bit-Perfect`**, **`Hi-Res Audio`**, **`MQA Passthrough`**, **`Native DSD`**, **`DoP`**, **`Ultra Low Jitter`** **CHỈ LÀ TÊN GỌI CHẾ ĐỘ CẤU HÌNH PHẦN MỀM** (tắt software mixer/EQ của MPD, giữ nguyên luồng số tới trình điều khiển ALSA), **CHƯA được đo kiểm định chất lượng âm thanh bằng thiết bị đo phòng Lab chuyên dụng** (Audio Precision, máy phân tích jitter, máy hiện sóng đo bit-transparency) và **không phải chứng nhận thương hiệu chính thức**.
> 2. **Sử dụng tự nguyện (`AS-IS`):** Người dùng tự chịu trách nhiệm khi nạp Armbian/cài Linux lên phần cứng của mình. Luôn sao lưu dữ liệu cá nhân trước khi thao tác.
> 3. **Bảo mật sạch 100%:** Mã nguồn công khai và các gói đóng gói `.deb` / `.tar.gz` **không chứa** bất kỳ tài khoản, mật khẩu, token hay địa chỉ máy cá nhân nào.

---

## Mục Lục Hướng Dẫn Chi Tiết (Từng Bước Cho Người Mới)

1. [Tại sao tận dụng FPT Play Box T550 & Mini PC iGam3 Intel N100?](#1-tại-sao-tận-dụng-fpt-play-box-t550--mini-pc-igam3-intel-n100)
2. [Hệ thống này làm được những gì?](#2-hệ-thống-này-làm-được-những-gì)
3. [Chuẩn bị đồ nghề trước khi bắt đầu](#3-chuẩn-bị-đồ-nghề-trước-khi-bắt-đầu)
4. [Bước 1 — Cài hệ điều hành Linux từ đầu](#4-bước-1--cài-hệ-điều-hành-linux-từ-đầu-cho-t550--igam3-n100)
5. [Bước 2 — Cắm dây, tìm IP & Mở cửa sổ lệnh SSH](#5-bước-2--cắm-dây-tìm-địa-chỉ-ip--mở-cửa-sổ-lệnh-ssh)
6. [Bước 3 — Cài đặt T550Stream (1 dòng lệnh, gói `.deb` Releases, hoặc Git)](#6-bước-3--cài-đặt-t550stream-3-cách-siêu-dễ)
7. [Bước 4 — Kiểm tra DAC, Optical & Ổ cứng nhạc sau khi cài xong](#7-bước-4--kiểm-tra-dac-optical--ổ-cứng-nhạc-sau-khi-cài-xong)
8. [Bước 5 — Hướng dẫn sử dụng hằng ngày cho người mới](#8-bước-5--hướng-dẫn-sử-dụng-hằng-ngày-trên-điện-thoại--máy-tính)
9. [Bước 6 — Chia sẻ bạn bè (~10 người) & Đưa Web ra Internet](#9-bước-6--chia-sẻ-nhóm-bạn--đưa-ra-internet-miễn-phí)
10. [Xử lý lỗi hay gặp, cập nhật & gỡ bỏ](#10-xử-lý-các-lỗi-hay-gặp-troubleshooting)
11. [Báo cáo kỹ thuật hệ thống (`/report`)](#11-báo-cáo-kỹ-thuật-hệ-thống-report)

---

## 1. Tại sao tận dụng FPT Play Box T550 & Mini PC iGam3 Intel N100?

Thay vì bỏ ra hàng chục triệu đồng mua một chiếc Music Server / Network Streamer thương mại, rất nhiều anh em đang có sẵn 1 trong 2 thiết bị cực kỳ "ngon - bổ - rẻ" sau đây:

### 1.1. Tận dụng **FPT Play Box T550** (Đầu TV Box cũ bỏ tủ → Đầu phát nhạc 0dB)
Rất nhiều gia đình còn dư chiếc **FPT Play Box T550** sau khi hết hạn gói truyền hình hoặc đổi sang Smart TV. Bên trong chiếc hộp nhỏ xíu này là con chip **Amlogic S905X2 (4 nhân ARM64)** và ~`2 GB RAM` cùng đầy đủ cổng ăn chơi cho người nghe nhạc:
- **Chạy êm tuyệt đối (`0 dB`):** Không có quạt tản nhiệt, không tiếng ồn cơ học, điện năng tiêu thụ chỉ vài Watt — cắm chạy 24/24 cả tháng chỉ tốn vài nghìn tiền điện.
- **Có sẵn cổng Optical (SPDIF) ở mặt sau:** Chỉ cần 1 sợi dây quang cắm thẳng từ T550 vào Amply hoặc DAC rời là lên nhạc ngay, **tách ly nhiễu điện** hoàn toàn, không cần mua thêm bộ chuyển đổi USB-to-Optical.
- **Tách riêng bus USB cho ổ nhạc & USB DAC:** Cổng USB 2.0 (lõi Đen) đọc ổ cứng nhạc rất lành; cổng USB 3.0 (lõi Xanh) kéo tốt đa số USB DAC rời phổ thông.
- **Tối ưu phần mềm cho RAM 2 GB:** Bộ cài T550Stream tự bật thêm **1 GB ZRAM nén RAM** để box chạy mượt cả MPD + Web Portal + tìm kiếm SQLite + tải ảnh nghệ sĩ.

### 1.2. Tận dụng **Mini PC iGam3 Intel N100** (Máy tính mini → Trung tâm nhạc cho cả nhóm)
Nếu bạn đã quen dùng **Mini PC iGam3 Intel N100** (hoặc các dòng Mini PC chạy chip Intel N95/N100/N150 `x86_64`) đang chạy **Ubuntu / Debian**:
- **Sức mạnh vượt trội với giá bình dân:** 4 nhân Intel N100 đời mới + `8–16 GB RAM` + ổ SSD NVMe giúp lập chỉ mục kho nhạc `20.000 – 50.000+` bài Lossless/DSD cực nhanh và phục vụ mượt mà **~10 người nghe song song** qua trình duyệt mà không giật lag.
- **Tái sử dụng linh hoạt trên Ubuntu/Debian có sẵn:** Nếu trước đây bạn từng cài Ubuntu Desktop/Server để làm việc hoặc xem phim, nay chỉ cần chạy thêm 1 dòng cài **T550Stream** là biến thành máy chủ nhạc chuyên dụng, có thể cắm nhiều ổ HDD/SSD dung lượng lớn (4 TB – 16 TB) cùng lúc.
- **Đầy đủ ngõ ra âm thanh:** Dễ dàng cắm USB DAC rời cao cấp hoặc xuất âm thanh số qua HDMI tới Receiver dàn xem phim/nghe nhạc.

### Bảng so sánh nhanh 2 phần cứng

| Tiêu chí | **FPT Play Box T550** (`ARM64`) | **iGam3 Intel N100** (`x86_64`) |
|---|---|---|
| **CPU & RAM** | Amlogic S905X2 (4 nhân ARM64), ~`2 GB` RAM | Intel N100 (4 nhân `x86_64`), `8–16 GB` RAM |
| **Hệ điều hành cài nền** | **Armbian / Debian (`aarch64` / `arm64`)**<br>*(Phải thay Android TV gốc bằng Linux Armbian)* | **Ubuntu Server / Desktop** (`22.04`, `24.04`) hoặc **Debian `12`/`13`** |
| **Ngõ ra dàn âm thanh** | **Optical SPDIF** (rất tiện), **USB DAC rời** (cổng Xanh), HDMI | **USB DAC rời**, ngõ Audio/HDMI trên thân máy |
| **Tải tối ưu** | Phù hợp 1 dàn DAC + 2–5 người nghe web | Phù hợp kho nhạc rất lớn + ~10 người nghe song song |
| **Bộ cài sử dụng** | Dùng chung `bootstrap.sh`, `t550stream_*_all.deb` và `T550Stream.tar.gz` | Dùng chung `bootstrap.sh`, `t550stream_*_all.deb` và `T550Stream.tar.gz` |

---

## 2. Hệ thống này làm được những gì? (Tính năng đầy đủ của một Network Music Streamer)

### A. Chức năng Streamer & Xuất âm thanh số (Pure Digital Transport)
- **Phát độc lập Headless trên Box (Remote Control):** Khi chọn vùng phát **`DAC`**, điện thoại hay máy tính chỉ đóng vai trò tay điều khiển từ xa. Bạn bấm `F5`, khóa màn hình hay tắt trình duyệt thì bộ phát **MPD Daemon** trên T550/N100 vẫn tiếp tục kéo nhạc ra dàn ổn định.
- **Tự dò DAC, USB Topology & Chọn ngõ ra (`ALSA Direct`):** Tự động nhận diện USB DAC (`USB Audio Class 2`) hoặc cho phép ép xuất riêng cổng **USB DAC (`usb_only`)**, **Quang Optical SPDIF (`optical_spdif`)**; hiển thị trực tiếp **USB Topology** (đang cắm ổ nhạc / DAC ở cổng USB nào) và đọc thông số phần cứng thực tế từ `/proc/asound/.../hw_params` (`S16_LE`/`S24_LE`/`S32_LE`, `44.1 kHz` → `384 kHz`, `DSD`) để vẽ **Đường tín hiệu (Signal Path)** theo thời gian thực.
- **Audio Engine tinh chỉnh sâu lấy cảm hứng từ UAPP (USB Audio Player Pro):**
  - **Chế độ cấu hình phần mềm:** Bật/tắt **`Bit-Perfect`** (tắt mixer & EQ phần mềm của MPD), **`MQA Passthrough`**, **`DSD Mode`** (`DoP`, `Native DSD`, `PCM`), hoặc **`Thesycon DSD Workaround`**.
  - **Phát liên tục & Chuyển mẫu:** Hỗ trợ **Gapless Playback** (phát nối tiếp không ngắt quãng giữa các track live/giao hưởng), **Crossfade** (`0/2/4/6s`), **ReplayGain**, **SoXR Resampling (`very high`)** hoặc giới hạn tần số lấy mẫu (`48 / 96 / 192 / 384 kHz` cho DAC/Optical đời cũ).
  - **Tối ưu phần cứng & Độ ổn định:** Chỉnh **Audio Buffer (`4 MB – 64 MB`)**, **ALSA Buffer/Period Time**, khóa **`CPU Governor` (`performance`/`schedutil`)**, tắt **USB Autosuspend**, bật **IRQ Isolation**, tắt Bluetooth giảm nhiễu; hiển thị nhiệt độ CPU, RAM và dung lượng đĩa ngay trên giao diện.
  *(Lưu ý theo [DISCLAIMER.md](DISCLAIMER.md): các tên gọi `Bit-Perfect`, `Hi-Res Audio`, `MQA`, `Native DSD`, `DoP` chỉ là tên gọi chế độ cấu hình phần mềm, chưa đo kiểm bằng thiết bị đo phòng Lab.)*
- **Audio Endpoint Hub (AirPlay, HQPlayer NAA, Roon, Spotify Connect, DLNA, Squeezelite) & Điều phối DAC:**
  Quản lý trạng thái, khởi động lại, bật/tắt độc lập tối đa **8 Endpoint âm thanh mạng** (khi được cài trên box) ngay trên Web UI mà không cần đụng vào dòng lệnh:
  - **MPD (`6600`):** Bộ phát kho nhạc nội bộ & hàng đợi Streaming trung tâm.
  - **HQPlayer NAA (`networkaudiod`):** Biến T550/N100 thành đầu nhận Network Audio Adapter (NAA) chuyên biệt cho phần mềm HQPlayer trên PC.
  - **AirPlay (`shairport-sync`):** Bắn nhạc trực tiếp từ iPhone / iPad / MacBook lên dàn âm thanh qua mạng Wi-Fi.
  - **Roon Bridge (`roonbridge`):** Điểm phát RAAT Endpoint cho người dùng hệ sinh thái Roon.
  - **Spotify Connect (`librespot`):** Chọn loa T550/N100 trực tiếp ngay trong ứng dụng Spotify trên điện thoại.
  - **DLNA / UPnP (`gmediarender`):** Nhận luồng nhạc từ BubbleUPnP, mconnect, Audirvana...
  - **Squeezelite:** Kết nối với máy chủ Lyrion / Logitech Media Server (LMS).
  - **Wi-Fi Captive Portal (`lemina-wifi-portal`):** Điểm phát Wi-Fi cấu hình dự phòng khi mất mạng LAN.
  - **Tính năng `Claim DAC`, `Eco Standby` & `Turn Off`:** Hiển thị chính xác tiến trình nào đang giữ DAC (`ALSA Owner`), bấm **Claim** để nhường quyền xuất DAC sạch sẽ tránh lỗi `Device busy`, bấm **Eco Standby** tắt toàn bộ endpoint phụ không dùng để giảm nhiễu/tiết kiệm điện, hoặc **Turn Off hệ thống** tắt nguồn box an toàn.

### B. Kho nhạc Local, Đọc ID-Tag & Trình quản lý thông minh
- **Gắn ổ đĩa Chỉ đọc (`ro,noatime`) bảo vệ kho nhạc:** Tự động phát hiện cắm/rút ổ USB/HDD/SSD (hỗ trợ `NTFS`, `exFAT`, `FAT32`, `ext4`, `APFS`/`HFS+` tùy nhân Linux), loại trừ tuyệt đối ổ OS hệ thống, rút cắm an toàn không bao giờ xóa nhầm hay hỏng nhạc.
- **Giải mã & Tách bài tự động từ Album gộp (`.CUE` & `.ISO SACD`):** Hỗ trợ đầy đủ `FLAC`, `WAV`, `ALAC/M4A`, `MP3`, `DSD` (`.dsf`/`.dff`), tự động phân tách từng bài bên trong file **`.cue`** (hỗ trợ bảng mã tiếng Việt, tiếng Trung `GB18030`/`Big5`, UTF-8) và ảnh đĩa **`.iso` (SACD ScarletBook)** để phát & tua từng bài riêng lẻ.
- **Lập chỉ mục SQLite WAL theo UUID ổ đĩa:** Quét sâu toàn bộ thư mục lồng nhau trong luồng nền (không khóa web khi mới cắm ổ); nhớ chỉ mục theo UUID từng ổ cứng nên rút ra cắm lại chỉ mất ~2–5 giây.
- **Duyệt Thư mục & Thư viện chuẩn Audiophile:**
  - **Thư mục (Folders):** Lưới thumbnail ghép 4 ảnh bìa (**Folder Mosaic**), xem gộp toàn bộ bài trong thư mục con (`Xem tất cả bài con`), lọc nhanh theo định dạng (`Hi-Res/MQA/DSD`, `Lossless`, `FLAC`, `WAV`, `M4A/ALAC`, `DSD`, `MP3`), bấm xem chi tiết **ID-Tag & kỹ thuật từng bài** (Codec, Sample Rate, Bit Depth, Composer, Label...).
  - **Thư viện (Library):** Duyệt theo **Album**, **Nghệ sĩ** (kèm ảnh tròn + tiểu sử), **Playlist** (tạo/lưu trực tiếp từ Hàng đợi), và **Thể loại (Genres)**.
- **Tìm kiếm tiếng Việt thông minh (`⌘K`):** Gõ **có dấu hoặc không dấu** (`bang kieu` ↔ `bằng kiều`, `dem dong` ↔ `đêm đông`) đều tìm ra **Thư mục**, **Nghệ sĩ**, **Album** và **Bài hát** ngay lập tức.
- **Tự lấy Ảnh bìa, Ảnh Nghệ sĩ & Tiểu sử miễn phí:** Tự trích xuất ảnh bìa nhúng trong file (`ID3 APIC`, `FLAC PICTURE`, `MP4 covr`) + `cover.jpg` với **LRU Cache `96 MiB`**; tự động bổ sung chân dung nghệ sĩ, quốc gia, tiểu sử & ảnh album qua **Deezer, Wikipedia (VI/EN), MusicBrainz & iTunes** (lưu cache cục bộ, có nút Bật/Tắt cho Admin).

### C. Kết nối Nền tảng Nhạc Online Hợp Nhất & Hàng đợi phát (Playing Queue)
- **Hàng đợi phát (Playing Queue) chuẩn quốc tế:** Phát trọn **Thư mục**, **Album**, **Nghệ sĩ**, **Playlist** hoặc danh sách Stream; hỗ trợ **Trộn bài (Shuffle)**, **Lặp lại (Repeat All/One)**, kéo đổi thứ tự bài, chèn bài phát kế tiếp và lưu nhanh Queue thành Playlist.
- **Gom nguồn Streaming đa nền tảng (Chỉ Admin):**
  - **TIDAL (OAuth Device Login):** Đăng nhập chính chủ qua mã xác thực thiết bị ngay trên web (không cần nhập mật khẩu trực tiếp vào server), đồng bộ **TIDAL Yêu thích** & **TIDAL Playlist**, hiển thị rõ nhãn chất lượng nguồn (`FLAC 16/44.1`, `HI-RES FLAC`) và đẩy phát qua DAC.
  - **YouTube Music (`ytmusicapi` + `yt-dlp`):** Tìm kiếm/khám phá công khai không cần tài khoản; dán URL Playlist bất kỳ để nạp cả danh sách; hoặc tùy chọn nạp cookie trình duyệt mở khóa **YT Music Liked** & **YT Music Playlist** cá nhân.
  - **Spotify Link Lookup:** Dán link bài hát hoặc Playlist Spotify để tự động phân tích tên bài/nghệ sĩ và đối chiếu nguồn phát tương ứng.
  - **Radio Paradise FLAC (`Main`, `Mellow`, `Rock`, `Global`):** 4 kênh radio lossless `FLAC 16-bit / 44.1 kHz` nghe miễn phí 24/7.
  - **Tìm chung & Phát tất cả danh sách (`play-batch`):** Tìm kiếm hợp nhất xuyên suốt các nền tảng và nạp cả playlist trực tuyến vào Hàng đợi phát chỉ bằng 1 nút bấm.

### D. Giao diện Studio Hi-Fi, Nghe Đa Thiết Bị & Phân quyền (~10 người)
- **Hai vùng phát tách biệt (`DAC` vs `Thiết bị này`):** Admin điều khiển dàn loa lớn qua **`DAC`**; bạn bè mặc định dùng **`Thiết bị này`** (nghe trực tiếp trên loa điện thoại, tai nghe Bluetooth hoặc USB DAC di động) hỗ trợ chuẩn **`HTTP 206 Partial Content`** (tua mượt cả trên iPhone Safari) và tự nhớ bài/giây đang nghe khi bấm `F5`.
- **Fullscreen Đang phát (Now Playing) & Giao diện Dịu tối:** Nền mờ động trích xuất màu sắc từ chính ảnh bìa Album đang hát, nhãn chất lượng (`Hi-Res Audio`, `DSD`, `FLAC 16/44.1`), thanh tua seeker mượt mà, hỗ trợ **Dark Mode**, thanh điều hướng Mobile & **PWA** cài ra màn hình chính iPhone/Android như App gốc.
- **Phân quyền 2 lớp, Gu nghe (Vibe) & Phòng nghe Online:** Admin quản lý tài khoản bạn bè (`~10` người nghe song song) và khóa chặt toàn bộ API phần cứng (`HTTP 403`) với Listener; mỗi thành viên tự chọn *Gu nghe (Vibe)* và nhìn thấy *Ai đang online* ngay tại Trang chủ.

### Hình Ảnh Giao Diện Thực Tế
| Trang chủ & Hàng đợi DAC | Fullscreen Đang phát (Mờ theo màu bìa) |
|---|---|
| ![Trang chủ T550Stream](docs/screenshots/02-home-portal.png) | ![Đang phát Fullscreen](docs/screenshots/04-now-playing.png) |

| Thư viện Album & Bìa đĩa | Engine UAPP & Phân quyền DAC | Màn hình Đăng nhập Wall Artwork |
|---|---|---|
| ![Thư viện Album](docs/screenshots/03-library-albums.png) | ![Engine UAPP](docs/screenshots/05-engine-uapp.png) | ![Login Wall](docs/screenshots/01-login-wall.png) |

---

## 3. Chuẩn bị đồ nghề trước khi bắt đầu

Nếu bạn chưa từng làm quen Linux, hãy chuẩn bị sẵn 5 thứ đơn giản này trên bàn trước khi bấm bước tiếp theo:
1. **Chiếc box FPT Play Box T550** (kèm thẻ nhớ microSD `8–16 GB` + que tăm) **HOẶC** **Mini PC iGam3 Intel N100** (kèm USB trống `>= 8 GB` để cài Ubuntu).
2. **Ổ cứng / USB chứa sẵn file nhạc** (định dạng NTFS, exFAT, FAT32 hoặc ext4 đều tự nhận hết).
3. **Sợi dây mạng LAN** cắm từ cục Wi-Fi (Router) vào cổng LAN của T550 hoặc N100 *(giúp cài đặt nhanh, không rớt mạng giữa chừng)*.
4. **Dây âm thanh nối dàn:** Sợi dây Optical (cho T550) hoặc dây USB nối vào chiếc **USB DAC** của bạn.
5. **1 máy tính Windows hoặc MacBook** ngồi cùng mạng Wi-Fi với box để copy-paste lệnh cài đặt.

---

## 4. Bước 1 — Cài hệ điều hành Linux từ đầu (Cho T550 & iGam3 N100)

*Nếu box/Mini PC của bạn đã cài sẵn Ubuntu hoặc Armbian rồi thì bỏ qua bước này, nhảy thẳng sang [Bước 2](#5-bước-2--cắm-dây-tìm-địa-chỉ-ip--mở-cửa-sổ-lệnh-ssh).*

### Trường hợp A: Máy của bạn là **FPT Play Box T550**
👉 Mở xem chi tiết từng thao tác tại **[docs/GUIDE_T550.md](docs/GUIDE_T550.md)**
1. Tải **[balenaEtcher](https://etcher.balena.io/)** và file ảnh **Armbian/Debian ARM64** cho chip Amlogic `S905X2` (`meson-g12a`), ghi ra thẻ nhớ microSD.
2. Mở ổ `BOOT` trên thẻ nhớ, chỉnh file `uEnv.txt` (hoặc `extlinux.conf`) chọn đúng `meson-g12a-u200.dtb` (hoặc `meson-g12a-x96-max.dtb`).
3. Rút điện box T550 → cắm thẻ nhớ microSD + dây LAN + HDMI lên TV → lấy **que tăm chọc giữ nút Reset trong lỗ `AV`** → vừa giữ tăm vừa cắm điện 6–8 giây cho máy khởi động vào Linux Armbian.
4. Trên màn hình TV, đặt mật khẩu `root` theo hướng dẫn hiển thị rồi gõ `hostname -I` lấy số IP.

### Trường hợp B: Máy của bạn là **Mini PC iGam3 Intel N100**
👉 Mở xem chi tiết từng màn hình tại **[docs/GUIDE_N100.md](docs/GUIDE_N100.md)**
1. Tải **Ubuntu Server 24.04 LTS (64-bit)** và ghi ra USB trắng bằng **[Rufus](https://rufus.ie/)** (chọn `GPT` + `UEFI`).
2. Cắm USB vào N100, bật máy bấm liên tục **`F7`** hoặc **`F11`** để chọn Boot từ USB.
3. Điền từng màn hình cài Ubuntu theo hướng dẫn tiếng Anh đơn giản — **đặc biệt nhớ bấm `Space` đánh dấu `[X]` ở mục `Install OpenSSH server`** để điều khiển từ xa qua máy tính.
4. Khởi động lại, đăng nhập vào màn hình đen bằng tên + mật khẩu vừa tạo, gõ `hostname -I` lấy số IP.

---

## 5. Bước 2 — Cắm dây, tìm địa chỉ IP & Mở cửa sổ lệnh SSH

### 5.1. Cắm đúng cổng dây (Rất quan trọng với T550)
- **Cắm dây mạng LAN** vào box/N100.
- **Nếu là FPT Play Box T550:**
  - Ổ cứng / USB chứa nhạc → cắm vào **cổng USB 2.0 (lõi nhựa màu ĐEN)**.
  - USB DAC rời → cắm vào **cổng USB 3.0 (lõi nhựa màu XANH)**.
  - Nếu dùng DAC/Amply cổng Quang → cắm dây **Optical (SPDIF)** ở mặt sau box.
- **Nếu là Mini PC iGam3 N100:** Cắm ổ cứng nhạc và USB DAC vào các cổng USB trên máy.

### 5.2. Tìm địa chỉ IP của máy nghe nhạc
- **Cách 1 (Đang cắm màn hình & bàn phím vào box):** Nhìn màn hình gõ `hostname -I` rồi bấm Enter → số đầu tiên (ví dụ `192.168.1.50`) chính là **IP của box**.
- **Cách 2 (Không cắm màn hình):** Tải app miễn phí **Fing** trên iPhone/Android (cùng Wi-Fi với box) → bấm quét mạng → tìm thiết bị mới hiện tên `armbian`, `debian`, hoặc `ubuntu`, ghi lại dãy số IP `192.168.x.x`.

### 5.3. Kết nối từ xa bằng máy tính Windows / MacBook (Không cần đụng vào box nữa)
1. **Mở cửa sổ lệnh:**
   - **Windows 10/11:** Bấm phím Windows (Start) → gõ `PowerShell` → mở **Windows PowerShell**.
   - **MacBook:** Bấm `Cmd + Space` → gõ `Terminal` → mở **Terminal**.
2. **Gõ lệnh đăng nhập vào box** *(thay `192.168.1.50` bằng IP thật của box bạn; nếu dùng Ubuntu N100 thì thay `root` bằng tên user bạn đặt lúc cài Ubuntu, ví dụ `audio`)*:
   ```bash
   ssh root@192.168.1.50
   ```
3. **Lưu ý 2 câu hỏi bình thường của Linux (đừng giật mình):**
   - Nếu hiện `Are you sure you want to continue connecting (yes/no/[fingerprint])?` → gõ đúng 3 chữ **`yes`** rồi bấm **Enter**.
   - Khi hiện `password:` → gõ mật khẩu Linux của bạn rồi bấm **Enter**. **Màn hình sẽ KHÔNG hiện dấu `*` hay chữ gì cả khi bạn gõ mật khẩu** — đây là cơ chế bảo mật chuẩn của Linux, cứ gõ đúng rồi Enter là vào!

---

## 6. Bước 3 — Cài đặt T550Stream (3 cách siêu dễ)

Mọi gói phát hành đóng gói sẵn (`.deb`, `.tar.gz`, `SHA256SUMS.txt`) đều có tại trang **[GitHub Releases](https://github.com/letulong/T550Stream/releases)**. Chọn **1 trong 3 cách** hợp với bạn nhất:

### Cách 1 (Khuyên dùng cho người mới — Copy đúng 1 dòng là tự cài từ A–Z)
Copy nguyên 1 dòng dưới đây, dán vào cửa sổ PowerShell / Terminal đang SSH vào box rồi bấm **Enter**:

```bash
curl -fsSL https://raw.githubusercontent.com/letulong/T550Stream/main/bootstrap.sh | sudo bash
```

*(Gợi ý trên Windows PowerShell: sau khi copy lệnh, chỉ cần **bấm chuột phải** vào màn hình đen PowerShell là tự dán.)*

Bộ cài tự tải gói Release mới nhất, tự nhận diện bạn đang dùng **FPT Play Box T550 (ARM64)** hay **Intel N100 (`x86_64`)**, rồi hỏi lần lượt **4 câu hỏi ngắn**:
1. **`Ten hien thi thiet bi [T550Stream ...]:`**
   → Bấm **Enter** để dùng mặc định, hoặc gõ tên phòng nhạc của bạn (ví dụ `Nhac Phong Khach`) rồi Enter.
2. **`Cong HTTP Web UI [4535]:`**
   → Bấm **Enter** giữ nguyên cổng `4535`.
3. **`Ten tai khoan Admin [admin]:`**
   → Gõ tên đăng nhập của chủ nhà (chữ thường/số, không dấu cách, ví dụ `tuananh` hoặc bấm **Enter** dùng `admin`).
4. **`Mat khau Admin (bo trong de tu tao ngau nhien):`**
   → Gõ mật khẩu đăng nhập Web nghe nhạc của bạn (không hiện chữ khi gõ) rồi Enter. Nếu bạn bấm Enter bỏ trống, bộ cài tự tạo mật khẩu ngẫu nhiên an toàn và in rõ trên màn hình ở bước cuối.

---

### Cách 2 (Cài bằng file đóng gói `.deb` tải từ GitHub Releases)
Phù hợp nếu bạn thích tải thẳng gói `.deb` chuẩn Debian/Ubuntu (`t550stream_latest_all.deb` — chạy chung cho cả **T550 ARM64** và **N100 x86_64**):

```bash
wget https://github.com/letulong/T550Stream/releases/latest/download/t550stream_latest_all.deb
sudo apt-get update && sudo apt-get install -y ./t550stream_latest_all.deb
```
Sau khi `apt` chạy xong, đặt mật khẩu đăng nhập Admin cho Web bằng 1 lệnh:
```bash
sudo t550stream-passwd admin MatKhauMoiCuaBan
```

---

### Cách 3 (Tải gói nén `.tar.gz` từ Releases hoặc Clone Git)
- **Từ gói nén Release `.tar.gz`:**
  ```bash
  wget https://github.com/letulong/T550Stream/releases/latest/download/T550Stream.tar.gz
  tar -xzf T550Stream.tar.gz
  cd T550Stream-v*
  sudo bash install.sh
  ```
- **Hoặc từ mã nguồn Git:**
  ```bash
  sudo apt-get update && sudo apt-get install -y git
  git clone https://github.com/letulong/T550Stream.git
  cd T550Stream
  sudo bash install.sh
  ```

---

### Cách 4 (Dành cho người dùng Docker / GitHub Packages)
Image đa kiến trúc (`linux/amd64` cho Intel N100 & `linux/arm64` cho TV Box ARM64) được phát hành tại **GitHub Packages**:
```bash
docker pull ghcr.io/letulong/t550stream:latest
```
Hoặc dùng file [docker-compose.yml](docker-compose.yml) (chỉ đường dẫn thư mục nhạc của bạn và truyền `--device /dev/snd` nếu phát qua DAC).

⏳ **Chờ khoảng 2–4 phút** (tùy tốc độ mạng) để hệ thống tải `mpd`, `python3`, `alsa-utils`, thư viện âm thanh (`requirements.txt`) và bật các dịch vụ. Khi thấy khung sau hiện lên là thành công:

```text
================================================================
  CAI DAT THANH CONG T550Stream!
  Truy cap Web UI : http://192.168.1.50:4535/
  Tai khoan Admin : admin
================================================================
```
Hãy chụp lại màn hình hoặc ghi chú lại địa chỉ Web & mật khẩu này!

---

## 7. Bước 4 — Kiểm tra DAC, Optical & Ổ cứng nhạc sau khi cài xong

Ngay trong cửa sổ SSH vừa cài xong, bạn gõ thêm 3 lệnh kiểm tra nhanh để đảm bảo dàn máy sẵn sàng 100%:

1. **Xem phần mềm nghe nhạc đã chạy chưa:**
   ```bash
   sudo systemctl status lemina-relax mpd --no-pager
   ```
   Thấy chữ **`active (running)`** là chạy ngon.
2. **Xem Linux đã nhận USB DAC hoặc cổng Optical chưa:**
   ```bash
   aplay -l
   ```
   - Nếu cắm USB DAC: bạn sẽ thấy tên DAC (ví dụ `card 1: DAC [USB Audio DAC]`).
   - Nếu dùng cổng quang **Optical (SPDIF)** trên T550: cổng quang đi qua card tích hợp `MESONG12A` / `AML-AUGESOUND`.
3. **Kiểm tra chắc chắn không bị Mute (tắt tiếng ngầm) trên DAC:**
   - Gõ `alsamixer` → bấm phím **`F6`** chọn đúng tên DAC của bạn → nhìn cột âm lượng bên dưới: nếu thấy chữ **`MM`** màu đỏ/trắng thì bấm phím **`M`** cho nó đổi thành **`OO`** (đã mở tiếng) → bấm **`Esc`** thoát ra.
4. **Kiểm tra ổ cứng chứa nhạc đã tự gắn Chỉ đọc (`ro`) chưa:**
   ```bash
   findmnt /var/lib/mpd/music/*
   ```
   Thấy hiện đường dẫn `/var/lib/mpd/music/<TEN_O_DIA>` kèm chữ **`ro`** là thành công!

---

## 8. Bước 5 — Hướng dẫn sử dụng hằng ngày trên điện thoại & máy tính

### 8.1. Mở Web & Chờ quét ổ cứng lần đầu
1. Cầm điện thoại iPhone/Android hoặc máy tính đang bắt cùng Wi-Fi ở nhà.
2. Mở Safari / Chrome, gõ vào thanh địa chỉ đúng dòng **`http://<IP_CUA_BOX>:4535/`** (ví dụ `http://192.168.1.50:4535/`). *(Nhớ gõ `http://`, không phải `https://` nếu bạn chưa cài Cloudflare Tunnel.)*
3. Đăng nhập bằng tài khoản **Admin** vừa tạo.
4. **Lần đầu cắm ổ cứng mới:** Ở Trang chủ sẽ hiện thanh *"Đang lập chỉ mục..."*. Tùy số lượng nhạc (`20.000` bài lossless mất khoảng 1–3 phút), **bạn KHÔNG phải ngồi chờ — vẫn bấm vào tab `Thư mục` phát nhạc nghe ngay lập tức**. Từ lần cắm rút sau chỉ mất ~2–5 giây.
5. Nếu bạn vừa tháo ổ cứng ra chép thêm bài mới từ máy tính rồi cắm lại vào box: vào **Engine UAPP → bấm `Rescan Library`**.

### 8.2. Phân biệt 2 nút chọn loa phát ở góc trên màn hình
- **`DAC • ...` (Chỉ Admin thấy):** Nhạc phát trực tiếp ra **dàn âm thanh lớn** nối với box qua USB DAC hoặc Optical. Bạn khóa màn hình điện thoại hay tắt trình duyệt thì dàn vẫn hát liên tục.
- **`Thiết bị này` (Mặc định cho mọi bạn bè / Listener):** Nhạc phát ra **loa điện thoại, tai nghe Bluetooth hoặc USB DAC di động** của chính người đang mở web. Nếu lỡ bấm `F5` tải lại trang, web tự nhớ bài và đoạn giây bạn đang nghe dở.

### 8.3. Tìm bài nhanh (`⌘K`), Ảnh Nghệ sĩ & Biến Web thành App điện thoại
- Bấm **`Tìm nhanh...`** (hoặc `⌘K` / `Ctrl+K`), gõ **có dấu hay không dấu** (`bang kieu`, `buoc chan le loi`, `yaositing`...) đều tìm ra **Nghệ sĩ**, **Album**, **Thư mục** và **Bài hát**.
- Vào **Thư viện → Nghệ sĩ** để xem ảnh chân dung + tiểu sử nghệ sĩ tự động tải từ Deezer/Wikipedia/MusicBrainz/iTunes (Admin có nút Bật/Tắt trong **Engine UAPP**).
- **Cài ra màn hình chính điện thoại cho giống App thật:**
  - *iPhone (Safari):* Mở web → bấm nút **Chia sẻ** (hình ô vuông có mũi tên chỉ lên) → chọn **Thêm vào Màn hình chính (Add to Home Screen)** → bấm **Thêm**.
  - *Android (Chrome):* Mở web → bấm dấu **`⋮`** góc phải trên → chọn **Cài đặt ứng dụng / Thêm vào màn hình chính**.

### 8.4. Tắt máy nghỉ ngơi (Chỉ Admin)
- Khi nghe xong muốn tắt box đi ngủ cho bền máy: bấm nút đỏ **Turn Off hệ thống** ở góc dưới bên trái (hoặc cuối tab **Engine UAPP**) → bấm **OK**.
- Hệ thống sẽ dừng MPD an toàn và tắt nguồn sau vài giây. *(Lần sau muốn mở lại chỉ cần bấm nút nguồn trên box hoặc rút/cắm lại dây nguồn.)*

---

## 9. Bước 6 — Chia sẻ nhóm bạn (~10 người) & Đưa ra Internet miễn phí

### 9.1. Tạo tài khoản cho bạn bè (~10 người nghe song song)
1. Đăng nhập bằng tài khoản **Admin**.
2. Vào tab **Engine UAPP** → cuộn xuống mục **Quản lý Người dùng & Phân quyền**.
3. Nhập **Tên đăng nhập** + **Mật khẩu** cho từng người bạn → bấm **+ Thêm người nghe**.
4. Tài khoản bạn bè (vai trò **Listener**) mặc định tự khóa ở chế độ **`Thiết bị này`**, không nhìn thấy dàn DAC phòng khách và không tắt máy chủ được.
5. Ở Trang chủ, mỗi bạn có thể tự chọn **Gu nghe (Vibe)** và xem **Ai đang online** để giao lưu cùng gu nhạc.

### 9.2. Mở Web ra Internet bằng Cloudflare Tunnel (Miễn phí, không cần mở port Modem)
Nếu bạn muốn đi quán cà phê hay cho bạn bè ở xa mở trình duyệt nghe kho nhạc ở nhà qua tên miền `https://nhac.tenmiencuaban.com`:
1. Đăng ký tài khoản miễn phí tại [Cloudflare](https://dash.cloudflare.com/) và trỏ 1 tên miền về Cloudflare.
2. Vào [Cloudflare Zero Trust](https://one.dash.cloudflare.com/) → **Networks → Tunnels → Create a tunnel → Cloudflared**.
3. Copy 2 dòng lệnh cài đặt Cloudflare hiện sẵn theo đúng chip máy bạn (**`arm64`** nếu dùng FPT Box T50, **`amd64`** nếu dùng Intel N100) và dán vào cửa sổ SSH trên box.
4. Ở bước **Public Hostname**, điền:
   - Subdomain/Domain: ví dụ `nhac.tenmiencuaban.com`
   - Service Type: **`HTTP`**
   - URL: **`127.0.0.1:4535`**
5. Lưu lại là xong! Bạn đã có đường link `HTTPS` ổ khóa xanh truy cập an toàn từ khắp mọi nơi.

---

## 10. Xử lý các lỗi hay gặp (Troubleshooting)

| Tình huống gặp phải | Cách tự xử lý nhanh trong 1 phút |
|---|---|
| **Quên mật khẩu Admin** | Mở SSH vào box chạy đúng 1 lệnh:<br>`sudo t550stream-passwd admin MatKhauMoi123` |
| **Cắm USB nhạc mới nhưng không thấy bài** | 1. Mở tab **Thư mục** xem tên ổ đĩa đã hiện chưa.<br>2. Nếu mới chép thêm nhạc vào ổ cũ, vào **Engine UAPP → bấm `Rescan Library`**.<br>3. Nếu vẫn không thấy ổ, vào SSH chạy: `sudo /usr/local/bin/lemina-usb-music.sh scan && findmnt /var/lib/mpd/music/*`. |
| **Nghe DAC không ra tiếng hoặc sai cổng** | 1. Vào **Engine UAPP → Output Mode** chọn đúng USB Audio DAC hoặc Optical → bấm **Áp dụng cấu hình**.<br>2. Mở SSH gõ `alsamixer` → `F6` chọn DAC → nếu thấy `[MM]` thì bấm `M` thành `[OO]`. |
| **Không vào được trang Web `http://IP:4535`** | 1. Kiểm tra điện thoại và box có đang dùng **chung 1 cục Wi-Fi/Router** không.<br>2. Kiểm tra trên SSH xem IP có bị đổi sau khi mất điện không (`hostname -I`), hoặc xem dịch vụ bằng `sudo systemctl status lemina-relax`. |
| **Cập nhật phiên bản mới nhất** | • Nếu cài bằng 1 dòng lệnh / `.deb`: chạy lại<br>`curl -fsSL https://raw.githubusercontent.com/letulong/T550Stream/main/bootstrap.sh | sudo bash -s -- --non-interactive --keep-existing-admin`<br>• Nếu cài bằng Git: `cd T550Stream && git pull && sudo bash install.sh --non-interactive --keep-existing-admin` |
| **Gỡ bỏ hoàn toàn khỏi máy** | Chạy `sudo t550stream-uninstall` *(hoặc `sudo apt remove t550stream` nếu cài từ `.deb` — không đụng chạm hay xóa dữ liệu trong ổ cứng nhạc).* |

---

## 11. Báo cáo kỹ thuật hệ thống (`/report`)

### Kiến trúc & Thành phần mã nguồn + Đóng gói
```text
T550Stream/
├── VERSION                         # Phiên bản phát hành (1.0.0)
├── CHANGELOG.md                    # Nhật ký thay đổi theo phiên bản
├── SECURITY.md                     # Chính sách bảo mật & báo lỗi lỗ hổng
├── CONTRIBUTING.md                 # Hướng dẫn đóng góp & kiểm thử cộng đồng
├── DISCLAIMER.md                   # Tuyên bố miễn trừ trách nhiệm & quy ước tên gọi Bit-Perfect
├── LICENSE                         # MIT License
├── requirements.txt                # Danh sách gói Python (mutagen, ytmusicapi, yt-dlp, tidalapi)
├── bootstrap.sh                    # Bộ tải & cài 1 dòng lệnh từ GitHub Releases
├── install.sh                      # Bộ cài hệ thống đa kiến trúc (ARM64 T550 & x86_64 N100)
├── Dockerfile                      # Container multi-arch cho GitHub Packages (amd64 & arm64)
├── docker-compose.yml              # Mẫu chạy nhanh Docker kèm mount ổ nhạc & /dev/snd
├── docs/
│   ├── GUIDE_T550.md               # Hướng dẫn chi tiết flash Armbian & cắm dây FPT Play Box T550
│   └── GUIDE_N100.md               # Hướng dẫn chi tiết cài Ubuntu Server cho Mini PC iGam3 Intel N100
├── packaging/
│   ├── build-deb.sh                # Đóng gói t550stream_<ver>_all.deb (Debian/Ubuntu ARM64 + x86_64)
│   └── build-release.sh            # Đóng gói tarball release + .deb + SHA256SUMS.txt
├── .github/
│   ├── ISSUE_TEMPLATE/             # Mẫu báo lỗi (Bug Report) & đề xuất tính năng cho người dùng
│   └── workflows/
│       ├── ci.yml                  # Kiểm thử tự động (syntax + unit test + đóng gói thử)
│       └── release.yml             # Tự động build & đăng Release (.deb/.tar.gz) + GHCR Package khi gắn tag v*
├── app/
│   ├── server.py                   # HTTP đa luồng, RBAC, HTTP 206 streaming, Online Presence
│   ├── library_indexer.py          # Lập chỉ mục SQLite WAL theo UUID + tìm kiếm tiếng Việt không dấu
│   ├── metadata_hub.py             # Tra cứu miễn phí (Deezer, Wikipedia, MusicBrainz, iTunes) + cache SQLite
│   ├── container_parser.py         # Tách bài Album gộp .cue & SACD .iso (ScarletBook + Plain DSD)
│   ├── streaming_hub.py            # Tìm & phát TIDAL / YouTube Music / Spotify / Radio FLAC
│   └── static/                     # Giao diện thuần Vanilla JS/CSS + PWA Manifest + OG banner (zero innerHTML)
├── scripts/
│   ├── lemina-audio-ctl.py         # Controller quản lý /etc/mpd.conf, ALSA, ZRAM & Turn Off (root oneshot)
│   ├── lemina-usb-music.sh         # Script nhận & mount ổ USB/SSD kho nhạc chế độ chỉ đọc (ro)
│   ├── docker-entrypoint.sh        # Entrypoint khởi động MPD + server.py trong Docker container
│   ├── reset-password.sh           # Công cụ đặt lại mật khẩu Admin (cài thành t550stream-passwd)
│   └── uninstall.sh                # Gỡ sạch systemd service & udev rules (cài thành t550stream-uninstall)
└── tests/
    └── test_relax_ui.py            # Bộ kiểm thử bảo mật, phân quyền, HTTP 206, tìm kiếm & parser
```

### Danh sách hạng mục bảo mật & hiệu năng đã kiểm thử (`28/28` Unit Tests PASS)
1. **Bảo vệ kho nhạc Read-Only:** `lemina-usb-music.sh` bảo vệ phân vùng gốc (eMMC trên T550, NVMe/SATA trên N100 via `lsblk -no pkname`) và chỉ mount ổ nhạc ngoài với cờ `ro,noatime`.
2. **Xác thực & Phân quyền RBAC:** Băm mật khẩu `PBKDF2-SHA256` (`200.000` vòng + salt), cookie phiên `HMAC-SHA256` (`HttpOnly`, `SameSite=Lax`), chống brute-force `HTTP 429`, kiểm tra CSRF `X-Lemina-Client`, chặn `HTTP 403` toàn bộ API điều khiển DAC/hệ thống/Turn Off đối với tài khoản Listener.
3. **Chống lỗ hổng Web/SSRF/Traversal:** `safe_rel_path()` chặn path traversal và symlink thoát khỏi `music_root`; `validate_stream_url()` chặn dải IP loopback/LAN/metadata; frontend không dùng `innerHTML`/`outerHTML`/`document.write`.
4. **Hiệu năng ARM64 & đa luồng:** Hỗ trợ `HTTP 206 Partial Content` (kể cả suffix `bytes=-N`) cho iOS Safari, đọc socket MPD có đệm (`64 KiB`), cache LRU `96 MiB` cho ảnh bìa, tự bật `1 GB ZRAM (lzo-rle)` cho thiết bị RAM thấp (`<= 2.5 GB`), và truy vấn danh sách Album/Nghệ sĩ/Tìm kiếm trực tiếp từ SQLite WAL + RAM cache.
