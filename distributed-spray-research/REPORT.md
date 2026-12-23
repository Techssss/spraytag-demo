# SprayTag Lab Evaluation Report

## 1. Mục tiêu

Báo cáo đo lường và kiểm chứng công bằng giữa hai cơ chế phòng thủ trong lab tài khoản giả lập. Legacy v1 dùng đồ thị IP–account trong cửa sổ thời gian ngắn. SprayTag v2 dùng password fingerprint, real-password binding, account velocity, success burst, IP throttle và session revocation.

Mọi tài khoản, mật khẩu, profile và traffic trong lab đều là dữ liệu giả lập.

## 2. Kết quả benchmark

`lab_v2.py` chạy trực tiếp với `DemoLab`, không phụ thuộc browser, Render hoặc độ trễ mạng. `experiments.py` thực hiện 13 acceptance checks cho v1 và 15 acceptance checks cho v2, sau đó ghi kết quả vào `results.json`.

| Detector | Tổng case | PASS | FAIL | Tỷ lệ PASS |
|---|---:|---:|---:|---:|
| Legacy v1 | 13 | 13 | 0 | 100% |
| SprayTag v2 | 15 | 15 | 0 | 100% |
| Tổng cộng | 28 | 28 | 0 | 100% |

Bộ harness hiện có năm hành vi chính là password spray, brute force, low-and-slow spray, lockout poisoning và credential stuffing, cùng replay checks để kiểm tra state leakage. Vì vậy 13/15 hiện là số acceptance checks, chưa phải 28 kịch bản độc lập hoàn toàn.

## 3. HTTP regression

`poc_http.py` tự khởi động server local và chạy 55 kiểm tra HTTP. Bộ kiểm tra bao phủ health check, static file, SPA fallback, login, MFA, session, mode, reset, clock, prepare, label, CORS, HEAD và path traversal.

| Bộ kiểm tra | Tổng | PASS | FAIL |
|---|---:|---:|---:|
| Local HTTP regression | 55 | 55 | 0 |

## 4. Complexity benchmark

`experiments.py` chạy 30 mẫu complexity bomb ở local.

| Đo lường | Giá trị |
|---|---:|
| Samples | 30 |
| Median | 2.104 ms |
| P95 | 3.414 ms |
| Minimum | 0.956 ms |
| Maximum | 3.960 ms |

Đây là số đo của workload và máy hiện tại. Nó chưa xác nhận mức median khoảng 79 ms nêu trong yêu cầu ban đầu. Hai số đo chỉ so sánh được khi cố định cùng workload, phần cứng, phiên bản Python và cách tính latency. Complexity bomb qua HTTP thật chưa được đo trong harness hiện tại.

## 5. Kết quả live attack

### Password spray

Một candidate password được thử trên nhiều account. Khi chạy qua proxy rotation trên URL public, mỗi request có thể đi qua IP egress khác nhau.

| Detector | Kết quả |
|---|---|
| v1 | `200 authenticated`, session được cấp |
| v2 | `202 mfa_required`, session chưa được cấp |

v1 không tạo campaign khi mỗi IP chỉ nhắm một account. v2 nhận diện password fingerprint đã xuất hiện trong failure trước đó và yêu cầu MFA khi credential được dùng thành công trên target.

### Lockout poisoning

Kịch bản dùng proxy sticky theo nhóm để tạo graph:

```text
IP-A → target, acctX
IP-B → target, acctX, acctY
IP-C → acctX, acctY
```

Kết quả live v1:

```text
campaigns = 1
risk = 52
targets = acctX, acctY, xuanphong01
xuanphong01 = 202 mfa_required
```

Kết quả v2 cho phase dùng cùng password sai là victim vẫn đăng nhập được. Fanout alert được ghi nhận nhưng real-password binding không gắn password sai đó với target.

### Credential stuffing

Năm account được cấu hình dùng chung một leaked password. v2 phát hiện success burst ở lần đăng nhập thứ năm, yêu cầu MFA và thu hồi các session trước đó. Legacy v1 không có success-burst hoặc credential fingerprint layer tương ứng.

### Brute force

Brute force dùng `sticky_proxy.txt` để giữ một IP cố định. v2 trả `429` sau ngưỡng failure trong cửa sổ 60 giây. Đây là bài kiểm tra IP throttle và account velocity.

### Low-and-slow và wait-out

Low-and-slow kiểm tra việc giãn request trong cửa sổ 60 giây. Wait-out kiểm tra việc campaign v1 hết hiệu lực sau 61 giây và sticky flag v2 giữ hiệu lực theo TTL 30 phút.

## 6. So sánh cơ chế

| Khía cạnh | Legacy v1 | SprayTag v2 |
|---|---|---|
| Tín hiệu chính | Graph IP–account | Credential và identity |
| Password fingerprint | Không | HMAC fingerprint |
| Success burst | Không | Có |
| Account velocity | Không | Có decay |
| IP throttle | Không tương đương | Có `429` trước PBKDF2 |
| Real-password binding | Không | Có |
| Session revocation | Không | Có cho campaign mạnh |
| Cửa sổ chính | 60 giây | Nhiều cửa sổ theo từng tín hiệu |

Kết quả live cho thấy v2 bắt được các trường hợp v1 bỏ sót, đặc biệt là spray đổi IP và credential stuffing. V2 cũng tăng chi phí khả dụng do MFA, throttle và khả năng flag account hợp lệ dùng chung credential.

## 7. Hạn chế còn mở

1. **First-hit ordering**. Credential đúng xuất hiện trước failure tương ứng thì fingerprint chưa được arm.
2. **Velocity poisoning**. Failure lặp lại trên account có thể đẩy velocity vượt ngưỡng và tạo MFA gate.
3. **Shared-password false positive**. Hai account dùng chung mật khẩu bị spray có thể cùng nhận step-up.
4. **Memory flush**. Fingerprint store có giới hạn 100.000 fingerprint, nên state ít gặp có thể bị eviction khi bị flood.
5. **HMAC key lifecycle**. Production cần KMS/HSM, rotation và quản lý epoch.
6. **IP throttle và NAT**. Nhiều người dùng sau một NAT có thể cùng chịu throttle.
7. **In-memory enforcement state**. Render Free có thể reset session, event và detector state khi restart hoặc recreate service.
8. **Proxy availability**. Proxy có thể trả 403 hoặc lỗi TLS. Attack tool đã có retry proxy lỗi và kiểm tra state/reset response, nhưng live result vẫn phụ thuộc chất lượng proxy.
9. **Benchmark matrix**. Bộ 13/15 hiện là acceptance checks với replay checks, chưa phải danh sách đầy đủ scenario độc lập được nêu trong bàn giao.

## 8. Tái lập kết quả

```powershell
python distributed-spray-research/experiments.py
python distributed-spray-research/poc_http.py
python attack_tool.py --target https://<service>.onrender.com --mode spray --defense v1
python attack_tool.py --target https://<service>.onrender.com --mode spray --defense v2
```

Attack tool tự đọc `proxy.txt` cho mode cần IP rotation. `brute` và `poison` dùng `sticky_proxy.txt` theo policy riêng của từng kịch bản.

## 9. Kết luận

Bộ kiểm tra hiện tại ghi nhận 28/28 acceptance checks và 55/55 HTTP regression checks đạt kỳ vọng. Live demo xác nhận v1 có thể bị bypass bằng password spray và có thể bị kích hoạt nhầm bằng lockout poisoning khi graph đủ điều kiện. v2 phát hiện thêm credential-centric và success-side signals, yêu cầu MFA và thu hồi session trong campaign mạnh. Các số đo hiệu năng hiện tại chỉ là local engineering measurements, và ma trận scenario độc lập cùng HTTP complexity benchmark vẫn cần bổ sung trước khi dùng làm bằng chứng nghiên cứu cuối cùng.
