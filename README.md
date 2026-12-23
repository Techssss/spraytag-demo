# SprayTag Lab — demo phòng thủ giả lập, deploy được lên Render

Repo demo: **https://github.com/Techssss/spraytag-demo** · Báo cáo nghiên cứu đầy đủ: [`../distributed-spray-research/REPORT.md`](../distributed-spray-research/REPORT.md) (local, không nằm trong repo demo).

Demo live cho đồ án môn bảo mật: một **hệ thống phòng thủ giả lập** (dashboard + API + server xác thực với tài khoản giả) và một **red-team console** CLI để tấn công chính hệ thống đó ngay trong lúc thuyết trình.

- **Legacy v1** = `detector.py` copy nguyên trạng từ [Techssss/distributed-spray-ips](https://github.com/Techssss/distributed-spray-ips) (không sửa một dòng).
- **SprayTag v2** = `detector_v2.py` — hướng phòng thủ mới lấy *credential + identity* làm trung tâm, chặn đúng những đòn bypass v1.
- Toàn bộ tài khoản, mật khẩu và IP đều là **giả**. Không dùng cho hệ thống thật.

| Legacy v1 — bị bypass | SprayTag v2 — chặn & thu hồi phiên |
| --- | --- |
| ![Dashboard v1 sau đòn password spray](docs/preview-v1.png) | ![Dashboard v2 sau đòn credential stuffing](docs/preview-v2.png) |

## Có gì trong này

| Thành phần | Vai trò |
| --- | --- |
| `demo_server.py` | Web service stdlib (không cần cài package), bind `0.0.0.0:$PORT`, phục vụ dashboard + API |
| `demo_lab.py` | Lab: 7 tài khoản giả, PBKDF2, session, MFA OTP, đồng hồ mô phỏng, event feed, logic trả lời của v1/v2 |
| `user_store.py` | SQLite identity store với profile giả lập, password digest, trạng thái và metadata user |
| `detector.py`, `detector_v2.py` | Bản sao nguyên văn 2 detector từ nghiên cứu (`../distributed-spray-research/`) |
| `attack_tool.py` | Red-team console: banner, màu, tiến trình từng request, verdict, telemetry, 5 act trong `chain` |
| `web/` | Dashboard realtime (HTML/CSS/JS thuần, không CDN, không phụ thuộc ngoài) |
| `render.yaml` | Blueprint deploy Render (free plan, region Singapore, health check `/healthz`) |
| `DEMO_SCRIPT.md` | Kịch bản thuyết trình từng phút + Q&A + xử lý sự cố |
| `HOW_IT_WORKS.md` | Giải thích cơ chế bên dưới cho cả nhóm: luồng request, vì sao từng act ra kết quả đó, cách kể trong ~10 phút |
| `TEAM_ROLES.md` | Phân công vai trò 5 thành viên, phạm vi phụ trách, ma trận file và nguyên tắc phối hợp |

## Deploy lên Render (free)

### Cách 1 — Blueprint (khuyến nghị, ~2 phút)

1. Push riêng thư mục `spraytag-demo/` lên một GitHub repo (repo mới, không đụng repo gốc).
2. Vào [dashboard.render.com](https://dashboard.render.com) → **New → Blueprint** → chọn repo đó → **Apply**.
3. Render đọc `render.yaml` và tự cấu hình:
   - Runtime: Python, Plan: Free, Region: Singapore
   - Build command: `pip install -r requirements.txt`
   - Start command: `python demo_server.py`
   - Health check: `/healthz`
   - Env: `PYTHON_VERSION=3.11`, `DEMO_MODE=v2`
4. Đợi deploy xanh → mở `https://<tên-service>.onrender.com`. Trong bài demo có thể đổi tên service thành `spraytag-demo` để URL đẹp: `https://spraytag-demo.onrender.com`.

### Cách 2 — Web Service thủ công

**New → Web Service** → chọn repo → điền:

| Trường | Giá trị |
| --- | --- |
| Language / Runtime | Python |
| Root Directory | `spraytag-demo` (nếu push cả thư mục cha) hoặc để trống (nếu push riêng thư mục demo) |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python demo_server.py` |
| Health Check Path | `/healthz` |
| Environment Variables | `PYTHON_VERSION=3.11`, `DEMO_MODE=v2` |
| Instance Type | Free |

### Lưu ý khi dùng free tier

- **Cold start:** service free tự ngủ sau ~15 phút không có request; request đầu tiên có thể chờ 30–60 giây. Trước khi thuyết trình, mở sẵn dashboard và chạy `python attack_tool.py --target https://<tên>.onrender.com --mode recon` để đánh thức.
- **State nằm trong RAM:** instance ngủ/restart là lab reset về mặc định; nút **Reset lab** trên dashboard (hoặc `POST /api/reset`) cũng đưa về trạng thái sạch bất cứ lúc nào.
- Auto-deploy mỗi lần push (do `autoDeploy: true` trong `render.yaml`).

## Chạy local

Không cần `pip install` gì cả — chỉ cần Python 3.11+.

```powershell
cd spraytag-demo
python demo_server.py        # http://127.0.0.1:8000 (đổi cổng: $env:PORT=9000)
```

Mở dashboard ở cửa sổ 1, terminal ở cửa sổ 2:

```powershell
# Kịch bản đầy đủ 5 act, chờ Enter giữa các act để thuyết trình
python attack_tool.py --target http://127.0.0.1:8000 --mode chain --present

# Hoặc tự bấm từng đòn (mỗi lệnh tự reset lab về defense tương ứng)
python attack_tool.py --target http://127.0.0.1:8000 --mode spray  --defense v1
python attack_tool.py --target http://127.0.0.1:8000 --mode poison --defense v1
python attack_tool.py --target http://127.0.0.1:8000 --mode spray  --defense v2
python attack_tool.py --target http://127.0.0.1:8000 --mode poison --defense v2
python attack_tool.py --target http://127.0.0.1:8000 --mode stuff  --defense v2
```

> Trên Windows nên dùng `127.0.0.1` thay vì `localhost` (localhost có thể bị ưu tiên IPv6 `::1` và cộng thêm ~2 giây mỗi request). `attack_tool.py` đã tự đổi `localhost` → `127.0.0.1` giúp bạn, nhưng trình duyệt thì không.

### Kiểm thử xác thực và phiên

```powershell
python -m unittest discover -s tests -v
```

Bộ kiểm thử tự mở API trên một cổng loopback tạm và mô phỏng tín hiệu detector để kiểm tra MFA, hạn phiên và thu hồi token.

## Attack console — các chế độ

```text
python attack_tool.py --target <URL> --mode <mode> [--defense v1|v2] [--present]
```

| `--mode` | Kịch bản | Kết quả trên v1 | Kết quả trên v2 |
| --- | --- | --- | --- |
| `recon` | Chỉ xem telemetry + danh sách account, không gửi login | — | — |
| `spray` | 2 IP xoay vòng, 1 mật khẩu `Summer2026!` thử lần lượt `minhquan02..vietlong07`, `xuanphong01` thử cuối | **BYPASSED** `200` (session issued) | **BLOCKED** `202` (MFA required) |
| `brute` | 5 lần sai cùng IP, lần 6 bị chặn; thêm 1 lần sai từ IP khác; mật khẩu đúng từ IP thứ 3 | **BYPASSED** `200` | **BLOCKED** `202` (lần 6: `429` trước khi băm) |
| `slow` | Mỗi 10 giây mô phỏng thử một account, IP mới mỗi lần | **BYPASSED** `200` | **BLOCKED** `202` |
| `stuff` | 5 account (`minhquan02..ngocanh06`) đăng nhập đúng bằng mật khẩu rò rỉ chung `Leaked#2026`, mỗi login một IP | **STUFFING SUCCEEDED** (5 phiên, không cảnh báo) | **STUFFING CAUGHT** (lần 5 `202`, thu hồi 4 phiên trước) |
| `poison` | 7 failure từ 3 IP với `xuanphong01` + 2 username giả `acctX`, `acctY`; sau đó victim đăng nhập đúng | **VICTIM LOCKED OUT** `202` | Phase 2: cùng mật khẩu sai `Poison2026!` cho 3 account → fanout alert nhưng victim vẫn `200` (**POISONING FAILED — VICTIM OK**) |
| `waitout` | Lấy `202`, tua đồng hồ ảo +61s rồi thử lại | **WAIT-OUT BYPASSED** (`202 → 200` sau 61s) | **STICKY FLAG HELD 61s** (vẫn `202`; hết hạn sau 30 phút → `200`) |
| `chain` | Chạy 5 act: v1 spray → v1 poison → v2 spray → v2 poison → v2 stuffing, in bảng **DEMO SUMMARY** đối chiếu | 2/2 kỳ vọng đúng | 3/3 kỳ vọng đúng |

Flags hữu ích:

| Flag | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `--defense v1\|v2` | `v2` | Defense dùng cho act lẻ; `chain` tự chạy cả hai |
| `--present` | tắt | Chờ Enter trước khi bắt đầu / giữa các act |
| `--delay` | `0.15` | Nghỉ giữa các request (giây) |
| `--users` | `xuanphong01..vietlong07` | Danh sách account cách nhau bởi dấu phẩy |
| `--target-user` | `xuanphong01` | Account nạn nhân |
| `--password` | `Summer2026!` | Mật khẩu đúng của nạn nhân |
| `--allow-remote` | tắt | Cho phép target không phải localhost/`*.onrender.com` (demo LAN, tự chịu trách nhiệm) |
| `--no-color` | tắt | Tắt màu ANSI (khi copy log / terminal không hỗ trợ) |
| `--timeout` | `10` | Timeout HTTP (giây) |

- `--target` có thể viết tắt không cần scheme: `spraytag-demo.onrender.com` → tự thêm `https://`.
- Mặc định tool **từ chối** target lạ (chỉ localhost, `127.0.0.1`, `::1`, `0.0.0.0` và `*.onrender.com`) để tránh gõ nhầm sang hệ thống thật.
- Đổi defense bằng `--defense` sẽ tự reset lab; trong `chain` mỗi act cũng tự reset.
- Attack tool tự đọc `proxy.txt` và xoay một proxy cho mỗi request. Riêng `brute` đọc `sticky_proxy.txt` và giữ một proxy cố định cho toàn bộ chuỗi. Server luôn ghi IP kết nối thật.

## Dashboard

Mở `http://127.0.0.1:8000` (local) hoặc URL Render. Dashboard tự poll `/api/state` mỗi 0.8 giây, không cần reload.

- **Thanh trên:** nút chuyển `Legacy v1` / `SprayTag v2` (đổi detector ngay, không reset state); `+60s` / `+30m` tua đồng hồ mô phỏng; `Reset lab`.
- **Last credential verdict:** kết quả lần đăng nhập gần nhất — đỏ `BYPASSED` (v1 để lọt), xanh `BLOCKED — MFA REQUIRED` (v2 ép step-up), xanh dương `MFA PASSED` (OTP đúng).
- **Active scenario:** tên kịch bản + mô tả defense đang bật + đồng hồ ảo.
- **Metrics:** Attempts, Failures, MFA gates, Successes, Throttled (429 trước khi băm), Campaigns, Armed fingerprints, Active sessions.
- **Live event stream:** từng request (giờ ảo, IP kết nối, account, surface, result, HTTP status, latency).
- **Detector campaigns:** campaign đang active (risk, targets, lý do, số IP/cặp/surface).
- **Credential fingerprint intel:** armed / fanout / tracked fingerprint (v2); v1 hiển thị 0 và ghi rõ không có lớp credential.
- **Throttle & flagged accounts:** IP đang bị 429, account bị flag (kèm TTL), account velocity risk.
- **Fake accounts:** 7 account, session đang sống, risk, flagged, đánh dấu `TARGET` cho `xuanphong01`.
- **Presenter playbook:** 3 act chính + lệnh copy nhanh.

Mẹo: dùng chung một URL Render cho cả lớp thì mọi người thấy cùng một state — tránh mở hai máy cùng bấm Reset.

## Tài khoản giả, OTP & phiên

| Account | Vai trò | Mật khẩu mặc định |
| --- | --- | --- |
| `xuanphong01` | Nạn nhân / takeover target | `Summer2026!` |
| `minhquan02` | Account bị spray / seed cho stuffing | `Welcome2026!` |
| `hoangnam03` | — | `Password123!` |
| `thuyduong04` | — | `Company@2026` |
| `quocbao05` | — | `Dragon#2026` |
| `ngocanh06` | — | `Sunshine2026!` |
| `vietlong07` | — | `Qwerty2026!` |

- `prepare("stuff")` đổi `minhquan02..ngocanh06` sang mật khẩu rò rỉ chung `Leaked#2026` (act credential stuffing).
- `prepare("spray")` đặt lại `xuanphong01` về `Summer2026!`; `prepare("restore-passwords")` khôi phục toàn bộ mặc định.
- **MFA OTP demo:** mã cố định `246810`; challenge sống 90 giây, thử sai tối đa 3 lần rồi hủy; OTP đúng → cấp session.
- **Session:** sống 300 giây ảo. Khi v2 yêu cầu thu hồi, lab vô hiệu hóa các phiên cấp bằng mật khẩu cho tài khoản liên quan trong chế độ hiện tại.
- PBKDF2-HMAC-SHA256 12.000 vòng cho nhanh khi demo (production khuyến nghị 200.000+ như trong báo cáo nghiên cứu).
- Username không tồn tại vẫn bị băm PBKDF2 với salt giả (giảm user enumeration qua timing).

## API

Base URL: `http://127.0.0.1:8000` hoặc URL Render. Mọi response đều là JSON (trừ trang tĩnh).

| Method | Path | Body / Header | Kết quả |
| --- | --- | --- | --- |
| `GET` | `/healthz` | — | `200 {"status":"ok","mode":...}` |
| `GET` | `/` | — | Dashboard (`web/index.html`) |
| `GET` | `/api/state` | — | Snapshot đầy đủ: mode, clock, label, last_verdict, users, stats, events, campaigns, signals, config |
| `GET` | `/api/config` | — | target, users, mode, OTP hint |
| `POST` | `/api/login` | `{"username","password","surface"?}` | `200` session_token · `202` mfa_required + challenge_id + expires_in · `401` invalid_credentials · `429` rate_limited + retry_after · `400` invalid_request |
| `POST` | `/api/verify_otp` | `{"challenge_id","code"}` | `200` session_token · `401` invalid_otp + remaining_attempts · `404` challenge_not_found / `401` challenge_expired |
| `GET` | `/api/me` | Header `Authorization: Bearer <token>` | `200` account + expires_in · `401` invalid_session |
| `POST` | `/api/mode` | `{"mode":"v1"\|"v2"}` | `200` state mới |
| `POST` | `/api/reset` | `{"mode":"v1"\|"v2"}` (mặc định `v2`) | `200` state sạch |
| `POST` | `/api/advance` | `{"seconds": <số>}` | `200 {"clock","advanced"}` |
| `POST` | `/api/prepare` | `{"scenario":"stuff"\|"spray"\|"restore-passwords"}` | `200` state mới |
| `POST` | `/api/label` | `{"label": "<tối đa 120 ký tự>"}` | `200` state mới |

- `surface`: `"api"` (mặc định) hoặc `"web"`.
- IP được lấy từ `X-Forwarded-For` do reverse proxy tin cậy chuyển tiếp, rồi fallback về socket kết nối. Không có trường IP giả lập trong API.
- Biến môi trường: `PORT` (Render tự cấp), `HOST` (mặc định `0.0.0.0`), `DEMO_MODE` (`v1`/`v2`, mặc định `v2`), `DEMO_VERBOSE=1` (log request ra stderr), `TRUST_PROXY_HEADERS=1` (mặc định, đọc IP client từ `X-Forwarded-For`).

## Vì sao v1 bị bypass và v2 chặn thế nào (tóm tắt để thuyết trình)

| Khía cạnh | Legacy v1 (`detector.py` gốc) | SprayTag v2 (`detector_v2.py`) |
| --- | --- | --- |
| Đơn vị phát hiện | Đồ thị IP–account, cửa sổ 60s | Fingerprint mật khẩu `HMAC_K(password)` + identity (account/IP) |
| Điều kiện tạo campaign | Component ≥ 3 IP; cạnh khi 2 IP chia sẻ ≥ 2 account; tổng ≥ 5 failure | Armed fingerprint (1 failure là đủ) được dùng để đăng nhập thành công; fanout ≥ 3 account/24h; success-burst ≥ 5 account từ ≥ 3 IP/10 phút |
| Spray 2 IP | Lọt — không đủ 3 IP, cặp IP không chia sẻ account | Chặn — fingerprint của mật khẩu bị spray đã "arm" → `202` |
| Slow / xoay IP / 1 IP mỗi lượt | Lọt — không tạo cạnh, cửa sổ 60s quên nhanh | Bắt qua armed/fanout fingerprint + account velocity giảm theo half-life |
| Wait-out | Chỉ cần chờ 61s | Flag dính theo TTL 30 phút |
| Lockout poisoning | 7 failure / 3 IP / 2 username giả khóa được nạn nhân | Chỉ account có **mật khẩu thật** trùng fingerprint đang bị spray mới bị gate; spray mật khẩu sai chỉ tạo cảnh báo fanout, không khóa victim |
| Deque flush | 512 failure rác đẩy sạch campaign | Bằng chứng nằm ở map theo key, không bị FIFO eviction (theo nghiên cứu) |
| Credential stuffing | Vô hình (0 failure → 0 campaign) | Success-burst: phiên thứ 5 bị `202`, các phiên trước bị thu hồi |
| Brute 1 IP | Không rate limit | 429 trước khi băm PBKDF2; `ip_threshold` / `account_threshold` có thật |
| Phiên trước cảnh báo | Không bị thu hồi | Flag hồi tố + thu hồi phiên khi campaign mạnh |

> Bảng đầy đủ 13 kịch bản tấn công v1, 15 kịch bản đánh giá v2, số đo complexity bomb (~79ms median) và các giới hạn còn mở nằm trong `../distributed-spray-research/REPORT.md`.

### Giới hạn còn mở của v2 (nói thẳng khi bảo vệ)

- **First-hit ordering:** nếu mật khẩu đúng được dùng thành công ngay lần đầu ở tài khoản hợp lệ (chưa từng fail ở đâu) thì không có failure nào để arm → `200`. Cần lớp success-side anomaly (baseline device/IP) cho project tiếp theo.
- **Velocity poisoning:** 6 lần sai trên một account từ 2 IP vẫn ép được `202` (trade-off availability của account step-up toàn cục).
- **Memory-exhaustion flush:** vượt giới hạn fingerprint, fingerprint ít gặp bị loại — chi phí cao nhưng cần thiết kế state bounded cẩn thận.
- **Không có password telemetry** (SSO/IdP ngoài): tắt lớp fingerprint, cần giữ graph v1 làm fallback/advisory.
- **HMAC key & privacy:** key phải quản lý bằng KMS/HSM và xoay epoch; TTL 30 phút có thể bị wait-out nếu attacker ngừng 30 phút; throttle theo IP ảnh hưởng NAT dùng chung.

## Giới hạn của bản demo

- Identity profile và password digest nằm trong SQLite `spraytag.db`; session, event và detector state vẫn nằm trong RAM. Render free có thể reset cả hai khi restart hoặc redeploy.
- IP trong event là IP client được reverse proxy tin cậy chuyển tiếp. Nếu không có header hợp lệ, server dùng IP socket.
- Server không có xác thực cho API điều khiển (`/api/reset`, `/api/mode`, ...) — đây là lab giả, đừng gắn dữ liệu thật hay mật khẩu thật vào.
- `detector.py` và `detector_v2.py` được copy nguyên văn; mọi thay đổi của demo nằm ở `demo_lab.py`, `demo_server.py`, `web/`, `attack_tool.py`.
- Repo gốc `Techssss/distributed-spray-ips` không bị sửa; bản clone đối chiếu nằm ở `../distributed-spray-research/reference-ips/`.

## Kịch bản thuyết trình

Xem [DEMO_SCRIPT.md](DEMO_SCRIPT.md) — chuẩn bị trước giờ G, thoại từng phút cho 5 act, lệnh dự phòng và Q&A. Muốn hiểu sâu cơ chế để cả nhóm nắm trước khi trình bày thì đọc [HOW_IT_WORKS.md](HOW_IT_WORKS.md).
