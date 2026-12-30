# Đóng Góp Phát Triển (Contributing to T550Stream)

Chào mừng mọi đóng góp giúp **T550Stream** chạy ổn định hơn trên nhiều dòng TV Box ARM64 (Amlogic/Rockchip) và Mini PC x86_64 (Intel N100/N95/AMD)!

## Quy trình gửi Pull Request
1. Fork repository `https://github.com/letulong/T550Stream` và tạo nhánh mới từ `main`.
2. Đảm bảo **không đưa** bất kỳ tài khoản, mật khẩu, token OAuth, cookie hay địa chỉ IP cá nhân nào vào mã nguồn.
3. Giữ nguyên quy ước trong [DISCLAIMER.md](DISCLAIMER.md): mọi nhãn `Bit-Perfect`, `Hi-Res Audio`, `MQA`, `DSD` đều ghi rõ là tên gọi chế độ phần mềm nếu chưa qua đo kiểm phòng Lab.
4. Chạy bộ kiểm tra trước khi tạo PR:
   ```bash
   bash -n install.sh bootstrap.sh scripts/*.sh packaging/*.sh
   python3 -m py_compile app/*.py scripts/*.py tests/*.py
   node -c app/static/app.js
   python3 -m unittest discover -s tests -v
   ```
5. Nếu bạn test trên một mẫu USB DAC hoặc bo mạch ARM64 mới, hãy mở Issue hoặc ghi rõ model DAC (`aplay -l`), kiến trúc (`uname -m`) và phiên bản nhân Linux (`uname -r`) để mọi người cùng tham khảo.
