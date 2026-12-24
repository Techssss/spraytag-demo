# Attack Runbook theo phiên bản

## Chuẩn bị chung

```powershell
python demo_server.py
```

Tool tự đọc `proxy.txt` để xoay IP. `brute` và `poison` tự đọc
`sticky_proxy.txt` theo policy của từng kịch bản. Server lấy IP từ kết nối thật.

---

# Nhóm 1 — Legacy v1

## Password spray

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode spray --defense v1 --no-color
```

Expected: các account khác `401`, target thường `200`. V1 có thể bị bypass khi
mỗi IP chỉ nhắm một account và không tạo graph campaign.

## Brute force

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode brute --defense v1 --no-color
```

Dùng một proxy cố định trong `sticky_proxy.txt`. Failure trả `401`.

## Low-and-slow spraying

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode slow --defense v1 --no-color
```

Request được giãn trong cửa sổ 60 giây. Target thường `200`.

## Lockout poisoning

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode poison --defense v1 --no-color
```

`sticky_proxy.txt` được chia theo nhóm để tạo graph. Expected: v1 tạo campaign
và target nhận `202 mfa_required`.

## Wait-out

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode waitout --defense v1 --no-color
```

Campaign có thể hết sau `+61s`, lần thử sau có thể `200`.

## Credential stuffing

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode stuff --defense v1 --no-color
```

V1 không có success-burst hoặc password fingerprint layer.

---

# Nhóm 2 — SprayTag v2

## Password spray

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode spray --defense v2 --no-color
```

Expected: target thường `202 mfa_required`.

## Brute force

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode brute --defense v2 --no-color
```

Dùng một proxy cố định trong `sticky_proxy.txt`. Sau ngưỡng failure, IP nhận
`429 rate_limited`.

## Low-and-slow spraying

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode slow --defense v2 --no-color
```

Fingerprint, account velocity hoặc sticky flag có thể khiến target `202`.

## Lockout poisoning

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode poison --defense v2 --no-color
```

Fanout alert có thể xuất hiện, nhưng real-password binding giúp target vẫn có
thể `200` khi password poisoning là password sai.

## Wait-out

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode waitout --defense v2 --no-color
```

Flag giữ sau `+61s` và hết theo TTL 30 phút ảo.

## Credential stuffing

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode stuff --defense v2 --no-color
```

Success-burst bị phát hiện ở login thứ năm, trả `202` và thu hồi session trước.

---

# Chạy chuỗi và kiểm thử

Chạy đủ sáu case trên v1 rồi sáu case tương ứng trên v2 bằng một lệnh:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_all_attacks.ps1
```

Thứ tự chạy là `spray`, `brute`, `slow`, `poison`, `waitout`, `stuff` trên v1,
sau đó lặp lại đúng thứ tự trên v2. Mỗi case tự reset lab qua attack tool.

```powershell
python attack_tool.py --target https://spraytag-demo.onrender.com --mode chain --present --no-color
python distributed-spray-research/experiments.py
python distributed-spray-research/poc_http.py
```

Nếu proxy trả `403`, lỗi TLS hoặc timeout, tool sẽ thử proxy kế tiếp.
