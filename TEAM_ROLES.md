# Phân công vai trò thành viên — SprayTag Lab

Tài liệu ghi lại vai trò của từng thành viên trong nhóm và ánh xạ sang phần việc, file cụ thể của bản demo `spraytag-demo` (kèm artifact nghiên cứu local `../distributed-spray-research/`).

## 1. Bảng phân công

| Thành viên | Vai trò | Phụ trách chính trong repo |
| --- | --- | --- |
| **Nguyễn Đức Minh Nghĩa** | Trưởng nhóm – Detection Engine & Dashboard | `detector.py`, `detector_v2.py`, `web/`, `HOW_IT_WORKS.md`, `docs/` |
| **Trần Trung Nghĩa** | Red Team – Nghiên cứu tấn công | `attack_tool.py`, kịch bản tấn công trong `DEMO_SCRIPT.md` |
| **Nguyễn Thái Nguyên** | Benchmark & Evaluation | `experiments.py`, `lab_v2.py`, `results.json`, `poc_http*`, bộ test HTTP, số liệu trong `REPORT.md` |
| **Nguyễn Từ Anh Nguyên** | Blue Team – Response & Authentication | phần xác thực & phản ứng trong `demo_lab.py` (PBKDF2, session, OTP, thu hồi phiên) |
| **Võ Nhật Nguyên** | Backend & Infrastructure | `demo_server.py`, `render.yaml`, `requirements.txt`, `.python-version`, hạ tầng Render |

## 2. Luồng phối hợp giữa các vai trò

```text
Red Team ──(đòn tấn công mới)──► Detection Engine ──(signal / campaign)──► Blue Team
   ▲                                    │                                     │
   │                                    ▼                                     ▼
Benchmark ◄──(kết quả đo, hồi quy)── Backend / Infrastructure ◄──(auth + response)
   │                                    │
   └────────(số liệu, giới hạn)────────┴──► Dashboard ──► Trưởng nhóm tích hợp & trình bày
```

- **Red Team** tìm đường bypass và xây công cụ tấn công thật.
- **Detection Engine** biến phát hiện thành thuật toán (fingerprint, velocity, success-burst…).
- **Blue Team** quyết định hệ thống phản ứng thế nào (MFA step-up, thu hồi phiên, tránh lockout oan).
- **Backend & Infrastructure** đưa tất cả lên service chạy được local và Render.
- **Benchmark & Evaluation** đo, kiểm chứng và ghi nhận cả giới hạn còn mở.
- **Dashboard + Trưởng nhóm** hiển thị realtime, tích hợp và điều phối buổi trình bày.

## 3. Chi tiết từng vai trò

### Nguyễn Đức Minh Nghĩa — Trưởng nhóm · Detection Engine & Dashboard

**Tóm tắt:** Điều phối chung, thiết kế engine phát hiện cho cả hai phiên bản và xây dashboard realtime để cả nhóm trình diễn.

**Phụ trách chính:**

- **Detection Engine (`detector.py`, `detector_v2.py`)**
  - Giữ `detector.py` nguyên trạng làm baseline **Legacy v1**: đồ thị IP–account, cửa sổ 60 giây, component ≥ 3 IP, cạnh khi 2 IP chia sẻ ≥ 2 account, target ≥ 2 IP, giữ campaign khi ≥ 3 target.
  - Thiết kế **SprayTag v2** trong `detector_v2.py` với 6 lớp:
    1. Keyed HMAC-SHA256 password fingerprint + arm (≥ 1 account fail) / fanout alert (≥ 3 account / 24h).
    2. Real-password-tag binding — chỉ gate account có real tag trùng fingerprint đang bị spray.
    3. Retroactive flagging + revoke session khi campaign mạnh.
    4. Account velocity giảm theo half-life 1 giờ, ngưỡng 5.
    5. Success-burst: ≥ 5 account mới đăng nhập thành công từ ≥ 3 nguồn trong 10 phút.
    6. Source-scoped throttle: ≥ 5 failure / 60 giây / IP → 429 trước khi băm mật khẩu.
  - State enforcement nằm trong map theo key, không bị deque `maxlen=512` xoá.
- **Dashboard (`web/index.html`, `web/style.css`, `web/app.js`, `web/favicon.svg`)**
  - HTML/CSS/JS thuần, không CDN, không phụ thuộc ngoài; poll `/api/state` mỗi 0.8 giây.
  - Hiển thị: verdict card, metrics, event stream, campaign của detector, fingerprint intel, throttle / flagged / risk, bảng tài khoản giả, playbook, toggle `v1 ↔ v2`, nút `+60s`, `+30m`, Reset lab.
  - Responsive ở 800px và 1440px; không tràn layout, không lỗi console.
- **Tài liệu & tích hợp**
  - `HOW_IT_WORKS.md` (giải thích cơ chế cho cả nhóm), ảnh preview `docs/preview-v1.png`, `docs/preview-v2.png`.
  - Chốt câu chuyện xuyên suốt: *v1 hỏi "các IP có bắt tay nhau không?"; v2 hỏi "mật khẩu này đã thất bại ở đâu, và ai thật sự sở hữu nó?"*.
  - Phân công, ghép các phần (detector + auth + backend + red-team console) và điều phối buổi thuyết trình.

**Bàn giao:** hai detector hoạt động đúng đặc tả, dashboard realtime, phần giải thích "vì sao v1 thủng — vì sao v2 chặn".

---

### Trần Trung Nghĩa — Red Team · Nghiên cứu tấn công

**Tóm tắt:** Đóng vai kẻ tấn công: nghiên cứu repo gốc để tìm bypass, xây công cụ tấn công thật và kịch bản demo cho buổi trình bày.

**Phụ trách chính:**

- **Nghiên cứu tấn công**
  - Phân tích `detector.py` (v1): nhận diện giả định "IP phải bắt tay nhau trong 60 giây" và "chỉ thấy failure" → đề xuất hướng khắc phục cho v2.
  - Các đòn đã kiểm chứng: password spray 2 IP, overlap-1 chain, botnet 1 IP/lượt, wait-out 60 giây, lockout poisoning (7 failure / 3 IP / 2 username giả + nạn nhân), credential stuffing vô hình (0 failure), deque flush 512, complexity bomb.
  - Phối hợp với Benchmark ghi nhận kết quả từng đòn trên v1 và v2.
- **Red-team console (`attack_tool.py`)**
  - HTTP client thật, chỉ dùng thư viện chuẩn; tự chuẩn hoá target (`localhost` → `127.0.0.1`, thêm `https://` cho `*.onrender.com`).
  - Allowlist mục tiêu: `localhost`, `127.0.0.1`, `::1`, `0.0.0.0`, `*.onrender.com`; ngoài danh sách phải có `--allow-remote`.
  - 8 chế độ: `recon`, `spray`, `brute`, `slow`, `stuff`, `poison`, `waitout`, `chain`.
  - Mỗi act tự reset lab, in banner + tiến trình từng request + verdict + telemetry; kiểm tra session cũ qua `/api/me` để chứng minh phiên đã bị thu hồi.
- **Kịch bản demo**
  - `chain --present`: 5 act liên tiếp — v1 spray `BYPASSED` → v1 poison `LOCKED` → v2 spray `BLOCKED` → v2 poison `POISON-PROOF` → v2 stuffing `CAUGHT` (kèm 4 session bị thu hồi).
  - Phần lệnh và thoại cho từng act trong `DEMO_SCRIPT.md`; ghi chú các mode dự phòng và cờ `--present`, `--delay`, `--defense`.

**Bàn giao:** `attack_tool.py` chạy được cả local lẫn Render, kết quả từng mode trên v1/v2, kịch bản tấn công dùng khi trình bày.

---

### Nguyễn Thái Nguyên — Benchmark & Evaluation

**Tóm tắt:** Đo lường, kiểm chứng và đánh giá công bằng giữa Legacy v1 và SprayTag v2; đảm bảo demo luôn tái lập được.

**Phụ trách chính:**

- **Khung benchmark & lab đánh giá** (`distributed-spray-research/`: `lab_v2.py`, `experiments.py`, `results.json`, `poc_http.py`, `poc_http_results.json`, `run.log`)
  - Chạy 13 kịch bản tấn công trên v1 và 15 đánh giá trên v2; đối chiếu kết quả mong đợi (PASS/FAIL).
  - Đo chi phí hiệu năng của complexity bomb (median ~79 ms) và kiểm chứng qua HTTP thật.
  - Tổng hợp số liệu, bảng so sánh và phần đánh giá trong `REPORT.md`.
- **Kiểm thử hồi quy demo**
  - Bộ 55 kiểm tra HTTP (local) bao phủ: `/healthz`, static + fallback, `/api/config`, `/api/login` (200/202/401/429/400), `/api/verify_otp`, `/api/me`, `/api/mode`, `/api/reset`, `/api/advance`, `/api/prepare`, `/api/label`, CORS và chặn path traversal.
  - Chạy lại sau mỗi thay đổi ở server / detector / attack tool để phát hiện hồi quy trước giờ G.
- **Trung thực khoa học**
  - Ghi rõ giới hạn còn mở của v2 thay vì chỉ báo cáo điểm tốt: first-hit ordering, velocity poisoning, memory flush khi vượt 100k fingerprint, HMAC key cần KMS/HSM, throttle theo IP ảnh hưởng NAT dùng chung.
  - Chuẩn bị số liệu trả lời các câu hỏi kiểu "v2 tốt hơn v1 bao nhiêu, đánh đổi gì, còn lỗ hổng nào?".

**Bàn giao:** bảng kết quả v1/v2 kèm số đo, bằng chứng 15/15 đánh giá v2 đạt kỳ vọng theo bộ test, danh sách giới hạn còn mở.

---

### Nguyễn Từ Anh Nguyên — Blue Team · Response & Authentication

**Tóm tắt:** Thiết kế cách hệ thống xác thực người dùng và phản ứng khi bị tấn công: chặn kẻ tấn công, thu hồi phiên nguy hiểm nhưng không khóa oan người dùng thật.

**Phụ trách chính:**

- **Xác thực & phiên (`demo_lab.py`)**
  - Kiểm tra mật khẩu bằng PBKDF2-HMAC-SHA256 (12.000 vòng cho demo); username không tồn tại vẫn băm với salt giả để thời gian phản hồi tương đương.
  - Session token ngẫu nhiên (`secrets.token_urlsafe`), TTL 300 giây; `/api/me` trả `401 invalid_session` khi token hết hạn hoặc đã bị thu hồi.
- **Step-up MFA**
  - Sau khi xác minh đúng mật khẩu, nếu tài khoản nằm trong campaign đang hoạt động, trả `202 mfa_required` kèm `challenge_id`. Phiên chỉ được cấp sau khi OTP hợp lệ.
  - Challenge TTL 90 giây, tối đa 3 lượt, OTP demo `246810`; đúng OTP mới cấp session + event `mfa_passed`; sai trừ lượt (`mfa_failed`); hết hạn hoặc hết lượt thì xoá challenge.
- **Phản ứng & thu hồi**
  - `_check_campaigns` ghi event campaign khi detector tạo campaign mới.
  - Khi v2 đưa tài khoản vào danh sách thu hồi (`sprayed_password_used`, `success_burst`), lab thu hồi các phiên cấp bằng mật khẩu của tài khoản đó trong chế độ hiện tại và ghi `session_revoked`. Token bị thu hồi trả `401 invalid_session` khi gọi `/api/me`.
  - Flag sticky TTL 30 phút giữ hiệu lực gate qua đòn `waitout`.
  - Giới hạn theo nguồn trả `429` trước bước kiểm tra mật khẩu và ghi sự kiện `rate_limited` riêng.
- **Cân bằng bảo mật – khả dụng**
  - Trong kịch bản poisoning của demo, real-tag binding giữ cho cảnh báo fanout từ mật khẩu sai không tự kích hoạt MFA đối với nạn nhân. Các tín hiệu khác, như account velocity, vẫn có thể yêu cầu MFA.
  - Kiểm chứng hành vi từng act (`spray`, `brute`, `poison`, `waitout`, `stuff`): mã trả về, session bị thu hồi, thông điệp lỗi; đóng góp phần Q&A về response cho `DEMO_SCRIPT.md`.

**Bàn giao:** luồng auth + response hoàn chỉnh, thống nhất giữa `demo_lab.py`, `demo_server.py`, `attack_tool.py` và dashboard.

---

### Võ Nhật Nguyên — Backend & Infrastructure

**Tóm tắt:** Xây web service chạy thật (không phụ thuộc package ngoài) và đưa demo lên Render, đảm bảo mọi thành phần gọi nhau ổn định khi trình diễn.

**Phụ trách chính:**

- **Backend (`demo_server.py`)**
  - HTTP server stdlib (`ThreadingHTTPServer`), bind `0.0.0.0:$PORT` (local mặc định 8000).
  - Routing:
    - `GET /healthz`, `/api/healthz`, `/api/state`, `/api/me`, `/api/config`.
    - `POST /api/login`, `/api/verify_otp`, `/api/reset`, `/api/mode`, `/api/advance`, `/api/label`, `/api/prepare`.
  - Static `web/` với MIME chuẩn, SPA fallback về `index.html`, chặn path traversal; CORS + `OPTIONS 204`; `HEAD`.
  - Giới hạn body 16 KB (trả 400 và đóng kết nối nếu vượt), xử lý lỗi JSON; nuốt traceback `ConnectionResetError` / `BrokenPipeError` để log Render gọn.
  - Biến môi trường: `PORT`, `HOST`, `DEMO_MODE` (`v1`/`v2`, mặc định `v2`), `DEMO_VERBOSE`, `DEMO_ALLOW_SOURCE_HEADER`.
  - Nguồn IP mô phỏng: nhận `source` trong body hoặc header `X-Demo-Source` (khớp regex IP), không có thì lấy IP kết nối thật; state dùng chung qua `DemoLab` có khóa.
- **Đóng gói & deploy Render**
  - `render.yaml`: Blueprint free plan, region Singapore, Python, build `pip install -r requirements.txt`, start `python demo_server.py`, health check `/healthz`.
  - `requirements.txt`, `.python-version` (3.11), `.gitignore`; README phần deploy; repo GitHub `Techssss/spraytag-demo`.
- **Vận hành & sự cố**
  - Chạy local, kiểm tra `/healthz` + dashboard + API; hướng dẫn tạo Blueprint trên Render.
  - Lưu ý free tier: service ngủ sau ~15 phút không request, state trong RAM reset khi restart.

**Bàn giao:** service truy cập được qua URL Render (và local), API ổn định cho dashboard + attack tool, tài liệu deploy.

---

## 4. Ma trận file — người phụ trách

| File / nhóm file | Phụ trách chính | Phối hợp |
| --- | --- | --- |
| `detector.py`, `detector_v2.py` | Nguyễn Đức Minh Nghĩa | Trần Trung Nghĩa (đòn tấn công), Nguyễn Thái Nguyên (benchmark) |
| `web/` | Nguyễn Đức Minh Nghĩa | Võ Nhật Nguyên (hợp đồng API `/api/state`) |
| `attack_tool.py` | Trần Trung Nghĩa | Nguyễn Thái Nguyên (kiểm chứng), Võ Nhật Nguyên (endpoint) |
| `demo_lab.py` (xác thực, session, OTP, response) | Nguyễn Từ Anh Nguyên | Nguyễn Đức Minh Nghĩa (detector signals), Võ Nhật Nguyên (gọi từ server) |
| `demo_server.py`, `render.yaml`, `requirements.txt`, `.python-version`, `.gitignore` | Võ Nhật Nguyên | Cả nhóm kiểm thử trước demo |
| `experiments.py`, `lab_v2.py`, `results.json`, `poc_http*` (trong `distributed-spray-research/`) | Nguyễn Thái Nguyên | Trần Trung Nghĩa (kịch bản tấn công) |
| `README.md`, `HOW_IT_WORKS.md`, `DEMO_SCRIPT.md`, `docs/` | Nguyễn Đức Minh Nghĩa (tổng hợp) | Cả nhóm rà soát phần vai trò mình |

## 5. Nguyên tắc phối hợp

- **Không sửa repo gốc** `Techssss/distributed-spray-ips`; mọi thay đổi nằm trong `spraytag-demo` (và artifact nghiên cứu local).
- **Thay đổi ở một lớp phải được lớp liên quan kiểm chứng:**
  - Thêm đòn tấn công → Benchmark chạy lại kịch bản trên cả v1/v2.
  - Đổi detector → Dashboard hiển thị đúng + chạy lại bộ 55 check HTTP.
  - Đổi `demo_server.py` / `demo_lab.py` → chạy lại bộ 55 check HTTP.
- **Khi trình bày:** trưởng nhóm mở đầu và chốt; Red Team cầm terminal chạy `chain --present`; Detection giải thích vì sao v1 thủng / v2 chặn; Blue Team giải thích `202`, OTP, thu hồi phiên; Backend nói pipeline deploy; Benchmark đưa số liệu và giới hạn; cả nhóm nhận Q&A theo phần mình.

## 6. Tài liệu liên quan

- [README.md](README.md) — tổng quan repo, deploy Render, API, so sánh v1/v2.
- [HOW_IT_WORKS.md](HOW_IT_WORKS.md) — giải thích cơ chế chi tiết cho cả nhóm.
- [DEMO_SCRIPT.md](DEMO_SCRIPT.md) — kịch bản thuyết trình, Q&A, xử lý sự cố.
- `../distributed-spray-research/REPORT.md` — báo cáo nghiên cứu đầy đủ (local).
