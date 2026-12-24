# Attack Runbook: Legacy v1 và SprayTag v2

## Chuẩn bị

Khởi động server local nếu cần:

```powershell
python demo_server.py
```

Đặt URL mục tiêu trong PowerShell:

```powershell
$target = "https://spraytag-demo.onrender.com"
```

Attack tool tự đọc hai file proxy ở cùng thư mục:

- `proxy.txt` dùng để xoay proxy cho mỗi request.
- `sticky_proxy.txt` dùng cho các kịch bản cần giữ proxy cố định hoặc chia proxy theo nhóm.

Không truyền IP trong JSON hoặc header. Server lấy IP từ kết nối thật hoặc từ header forwarding do reverse proxy tin cậy chuyển tiếp.

## 1. Password spray

Một mật khẩu ứng viên được thử lần lượt trên nhiều account.

### Legacy v1

```powershell
python attack_tool.py --target $target --mode spray --defense v1 --no-color
```

### SprayTag v2

```powershell
python attack_tool.py --target $target --mode spray --defense v2 --no-color
```

Expected outcome:

- v1 thường `200 authenticated` cho target.
- v2 thường `202 mfa_required` cho target.

## 2. Brute force

Nhiều mật khẩu được thử trên một account. Kịch bản này dùng một IP cố định.

### Legacy v1

```powershell
python attack_tool.py --target $target --mode brute --defense v1 --no-color
```

### SprayTag v2

```powershell
python attack_tool.py --target $target --mode brute --defense v2 --no-color
```

Proxy policy: tự đọc `sticky_proxy.txt` và giữ proxy đầu tiên cho toàn bộ chuỗi.

Expected outcome: v2 có thể trả `429 rate_limited` sau ngưỡng failure. v1 không có IP throttle tương đương.

## 3. Low-and-slow spraying

Một mật khẩu được thử thưa trên nhiều account, có tua đồng hồ ảo giữa các request.

### Legacy v1

```powershell
python attack_tool.py --target $target --mode slow --defense v1 --no-color
```

### SprayTag v2

```powershell
python attack_tool.py --target $target --mode slow --defense v2 --no-color
```

Proxy policy: tự đọc `proxy.txt` và xoay proxy cho mỗi request.

## 4. Lockout poisoning

Failure được phân phối trên target và username giả để tạo graph IP–account.

### Legacy v1

```powershell
python attack_tool.py --target $target --mode poison --defense v1 --no-color
```

### SprayTag v2

```powershell
python attack_tool.py --target $target --mode poison --defense v2 --no-color
```

Proxy policy: tự đọc `sticky_proxy.txt` và chia request theo nhóm. Ba proxy đầu tạo graph, proxy tiếp theo dùng cho victim login.

Expected outcome:

- v1 có thể tạo campaign và trả `202 mfa_required` cho target.
- v2 phase dùng password sai thường để target đăng nhập `200`.

## 5. Wait-out

Tạo campaign hoặc flag, tua thời gian ảo rồi đăng nhập lại.

### Legacy v1

```powershell
python attack_tool.py --target $target --mode waitout --defense v1 --no-color
```

### SprayTag v2

```powershell
python attack_tool.py --target $target --mode waitout --defense v2 --no-color
```

Expected outcome:

- v1 có thể mất campaign sau khi tua hơn 60 giây.
- v2 giữ flag theo TTL 30 phút.

## 6. Credential stuffing

Một leaked password được dùng đúng trên nhiều account.

### Legacy v1

```powershell
python attack_tool.py --target $target --mode stuff --defense v1 --no-color
```

### SprayTag v2

```powershell
python attack_tool.py --target $target --mode stuff --defense v2 --no-color
```

Proxy policy: tự đọc `proxy.txt` và xoay proxy cho mỗi request.

Expected outcome: v2 phát hiện success burst, yêu cầu MFA ở login thứ năm và thu hồi các session trước đó.

## 7. Recon

Recon chỉ đọc telemetry, không gửi login và không được tính là attack.

```powershell
python attack_tool.py --target $target --mode recon --no-color
```

## 8. Chạy chuỗi demo

`chain` chạy các act trình diễn chính theo thứ tự v1 spray, v1 poisoning, v2 spray, v2 poisoning và v2 stuffing.

```powershell
python attack_tool.py --target $target --mode chain --present --no-color
```

## 9. Benchmark và regression

Chạy benchmark nội bộ:

```powershell
python distributed-spray-research/experiments.py
```

Chạy 55 HTTP regression checks:

```powershell
python distributed-spray-research/poc_http.py
```

## 10. Nếu proxy lỗi

Attack tool tự thử proxy kế tiếp khi gặp lỗi kết nối hoặc HTTP 403. Nếu không còn proxy hoạt động, tool dừng với thông báo lỗi thay vì ghi kết quả giả.
