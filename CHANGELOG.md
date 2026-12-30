# Lịch Sử Phiên Bản (Changelog)

## [v1.0.0] — 2026-12-30
### Tính năng mới & Đóng gói phát hành
- **Hỗ trợ đa nền tảng:** Chạy mượt trên **FPT Play Box T550 (`ARM64` Armbian/Debian)** với tự động bật **1 GB ZRAM Swap** và **Mini PC iGam3 Intel N100 (`x86_64` Ubuntu/Debian)**.
- **Quản lý kho nhạc Read-Only & Lập chỉ mục thông minh:** Gắn ổ USB/HDD nhạc chế độ chỉ đọc (`ro`), chỉ mục SQLite WAL theo UUID ổ đĩa, hỗ trợ tách bài tự động cho Album gộp **`.cue`** (Việt/Trung/UTF-8) và **`.iso` (SACD ScarletBook)**.
- **Tìm kiếm tiếng Việt không dấu (`⌘K`):** Tìm nhanh Thư mục lồng sâu, Nghệ sĩ, Album và Bài hát.
- **Metadata miễn phí & Lưu cache cục bộ:** Tự tra cứu ảnh Nghệ sĩ, tiểu sử và ảnh Album qua Deezer, Wikipedia (VI/EN), MusicBrainz và iTunes (có công tắc bật/tắt).
- **2 chế độ phát tách biệt & Phân quyền ~10 người:** `DAC` (Optical/USB DAC cho Admin) và `Thiết bị này` (mặc định cho Listener + nhớ vị trí khi `F5`), hỗ trợ HTTP `206 Partial Content` (kể cả suffix `bytes=-N` trên iOS Safari), *Gu nghe (Vibe)*, *Ai đang online*, và nút **Turn Off hệ thống** chỉ dành cho Admin.
- **Đóng gói phát hành:** Hỗ trợ cài 1 dòng lệnh (`bootstrap.sh`), gói `.deb` (`t550stream_1.0.0_all.deb`), gói nén `.tar.gz`, và container image đa kiến trúc (`ghcr.io/letulong/t550stream`).
- **Tuyên bố minh bạch:** Ghi rõ tại `DISCLAIMER.md` rằng mọi nhãn như `Bit-Perfect`, `Hi-Res Audio`, `MQA Passthrough`, `Native DSD`, `DoP` chỉ là tên gọi chế độ phần mềm, chưa qua đo kiểm phòng Lab.
