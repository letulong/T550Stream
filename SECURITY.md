# Chính Sách Bảo Mật (Security Policy)

## 1. Các phiên bản được hỗ trợ
| Phiên bản | Trạng thái hỗ trợ | Ghi chú |
|---|---|---|
| `1.0.x` | Đang hỗ trợ bảo mật | Nhánh phát hành chính trên `main` |

## 2. Cơ chế bảo mật mặc định của T550Stream
- **Bảo vệ kho nhạc Chỉ đọc (`ro`):** Toàn bộ ổ cứng/USB chứa nhạc được gắn qua `lemina-usb-music.sh` bằng cờ `ro,noatime`. Ổ đĩa hệ điều hành (eMMC trên T550, NVMe/SATA trên N100) được loại trừ qua `lsblk -no pkname`.
- **Xác thực bắt buộc khi mở mạng LAN:** `server.py` không cho phép lắng nghe ngoài `127.0.0.1` nếu không bật `--require-auth`.
- **Phân quyền 2 lớp (RBAC):**
  - Mật khẩu lưu dưới dạng `PBKDF2-SHA256` (`200.000` vòng + salt ngẫu nhiên) tại `/etc/lemina-relax/users.json` (quyền `0640`).
  - Cookie phiên ký `HMAC-SHA256` kèm cờ `HttpOnly`, `SameSite=Lax`.
  - Tài khoản bạn bè (`Listener`) bị chặn `HTTP 403` với mọi thao tác điều khiển DAC, ALSA, Turn Off hoặc cấu hình hệ thống.
- **Chống lỗ hổng Web:** Chặn brute-force đăng nhập (`HTTP 429`), kiểm tra header CSRF `X-Lemina-Client`, khóa path traversal (`safe_rel_path`), lọc SSRF (`validate_stream_url`), không dùng `innerHTML`/`outerHTML`/`document.write`.
- **Không thu thập dữ liệu ngầm:** Không chứa bất kỳ tài khoản, mật khẩu, IP hay telemetry gửi về tác giả.

## 3. Báo cáo lỗ hổng bảo mật
Nếu bạn phát hiện lỗ hổng bảo mật nghiêm trọng (RCE, bypass xác thực, leo thang đặc quyền...), vui lòng **không đăng công khai mật khẩu/khai thác trực tiếp lên Issues** trước khi có bản vá. Hãy mở một [GitHub Security Advisory](https://github.com/letulong/T550Stream/security/advisories/new) (Private vulnerability reporting) để nhóm phát triển xử lý kịp thời.
