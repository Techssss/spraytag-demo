# HOW_IT_WORKS — Cách hoạt động của SprayTag Lab (để trình bày cho nhóm)

Tài liệu nội bộ cho nhóm: giải thích hệ thống chạy thế nào, vì sao từng act trong demo ra đúng kết quả đó, và cách kể lại gọn trong ~10 phút. Khi đứng trước lớp thì dùng kèm [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

Toàn bộ tài khoản, mật khẩu, IP đều là dữ liệu giả trong lab.

---

## 1. Bức tranh tổng thể

```text
  Máy trình bày / laptop                        Trình duyệt (dashboard)
  python attack_tool.py                         https://<service>.onrender.com
           │  POST /api/login (JSON + header X-Demo-Source)      │  GET /api/state mỗi 0.8s
           ▼                                                     ▼
  ┌──────────────────────── demo_server.py (Render / local, stdlib) ─────────────────────────┐
  │  phục vụ web/ tĩnh  ·  /api/login  /api/verify_otp  /api/me  /api/state                  │
  │  /api/mode  /api/reset  /api/advance  /api/prepare  /api/label  /healthz                 │
  └─────────────────────────────────────────┬────────────────────────────────────────────────┘
                                            ▼
  ┌──────────────────────────── demo_lab.py (DemoLab) ───────────────────────────────────────┐
  │  users giả (PBKDF2) · sessions (TTL 300s) · OTP challenge (TTL 90s, 3 lần)              │
  │  SimClock (đồng hồ ảo) · events (deque 800) · stats · mode = v1 | v2                     │
  │     ├─ detectors["v1"] = detector.SprayDetector        ← bản gốc, copy nguyên văn        │
  │     └─ detectors["v2"] = detector_v2.SprayDetectorV2   ← SprayTag                        │
  └──────────────────────────────────────────────────────────────────────────────────────────┘
```

| Khối | File | Nhiệm vụ |
| --- | --- | --- |
| Cổng HTTP | `demo_server.py` | Routing API + static, CORS, đọc `PORT` của Render, gắn `DemoLab` dùng chung cho mọi request |
| Lab giả lập | `demo_lab.py` | Xác thực mật khẩu, session, MFA, clock ảo, event feed, quyết định 200/202/401/429 |
| Bộ phát hiện | `detector.py`, `detector_v2.py` | Nhận failure/success, tính campaign / flag / fingerprint; **không tự trả HTTP** |
| Dashboard | `web/` | Poll `/api/state` 0.8 giây/lần, vẽ verdict, metrics, event stream, campaigns, users |
| Red-team console | `attack_tool.py` | HTTP client thật: gửi request, in từng dòng kết quả + verdict + telemetry |

Điểm quan trọng để nói với nhóm:

- **Attack tool không diễn kịch output.** Mỗi dòng trên terminal là một request HTTP thật tới `/api/login`; status, `result` và latency (ms) đều do server trả về / đo thật. Dashboard đổi số vì state trong `DemoLab` đổi thật.
- **Mọi state nằm trong RAM của một process.** Render restart hay ngủ là lab về mặc định; free tier ngủ sau ~15 phút không có request.
- `detector.py` là bản gốc của repo `Techssss/distributed-spray-ips` (không sửa); `detector_v2.py` là prototype nghiên cứu.

---

## 2. Một lần đăng nhập đi qua những gì

```text
POST /api/login { username, password, source?, surface? }
        │
        ▼
[1] Chuẩn hoá
    · username phải khớp regex; surface = api | web
    · source = body.source hoặc header X-Demo-Source (nếu bật); không có thì lấy IP kết nối thật
    · nguồn truyền vào → simulated_source = true → dashboard gắn tag SIM
        │
        ▼   (chỉ khi mode = v2)
[2] Source throttle
    · IP này đã có ≥ 5 failure trong 60 giây ảo chưa?
        ├─ có  → ghi event rate_limited, trả 429 { retry_after } — DỪNG, chưa băm PBKDF2
        └─ không → đi tiếp
        │
        ▼
[3] Kiểm tra mật khẩu bằng PBKDF2-HMAC-SHA256 (12.000 vòng cho nhanh khi demo)
    · username không tồn tại vẫn băm với salt giả để thời gian phản hồi tương đương
        │
        ├── SAI ─► detector.record_failure(source, account, surface[, password])
        │            (v2 kèm password để tính HMAC fingerprint; v1 bỏ qua password)
        │          ► _check_campaigns(mode): có thể tạo campaign / thu hồi session
        │          ► ghi event failure  ► trả 401 invalid_credentials
        │
        └── ĐÚNG ─► (v2) detector.record_success(source, account, surface, password=...)
                      → ghi real tag + xét success-burst + có thể flag sprayed_password_used
                   ► _check_campaigns(mode):
                        v2 thu hồi session của account thuộc campaign mạnh
                   ► account này có nằm trong campaign hiện tại không?
                        ├─ CÓ  → tạo challenge (TTL 90s, 3 lượt), ghi event mfa_required
                        │         ► trả 202 { status: mfa_required, challenge_id } — CHƯA cấp session
                        └─ KHÔNG → tạo session token ngẫu nhiên (TTL 300s), ghi event success
                                  ► trả 200 { status: authenticated, session_token }
```

Mã HTTP trên dashboard:

| Mã | `status` | Ý nghĩa |
| --- | --- | --- |
| `200` | `authenticated` | Mật khẩu đúng + không bị campaign nào gate → **cấp session** |
| `202` | `mfa_required` | Mật khẩu đúng nhưng account đang bị gate → **ép MFA**, chưa có session |
| `401` | `invalid_credentials` | Sai mật khẩu |
| `429` | `rate_limited` | Source bị throttle trước khi kiểm tra mật khẩu (chỉ v2) |
| `400` | `invalid_request` | Username không hợp lệ / JSON lỗi |

Hai API còn lại liên quan tới phiên:

- `POST /api/verify_otp { challenge_id, code }` dùng mã demo cố định `246810`. OTP đúng cấp phiên, ghi `mfa_passed` và xóa challenge. OTP sai trả `401 invalid_otp`, trừ một lượt, ghi `mfa_failed` và xóa challenge khi hết lượt. Khi hết 90 giây, API trả `401 challenge_expired` nếu challenge vẫn còn trong bộ nhớ hoặc `404 challenge_not_found` nếu lab đã dọn nó.
- `GET /api/me` với `Authorization: Bearer <token>`: session còn sống → `200`; đã bị thu hồi hoặc quá 300s ảo → `401 invalid_session`.

Lưu ý: khi **sai mật khẩu**, dù detector vừa tạo campaign thì response vẫn là `401`. Campaign chỉ có tác dụng gate ở **lần đăng nhập đúng** kế tiếp (hoặc ngay lần đúng vừa gây ra campaign).

---

## 3. Legacy v1 — đồ thị IP–account (`detector.py`)

### Cách nó tính

1. Mỗi failure lưu `Failure(ip, account, surface, at)` vào `deque(maxlen=512)`.
2. `signals()` bỏ mọi event có thời điểm `<= now - 60s` (cửa sổ 60 giây).
3. Dựng đồ thị 2 phía IP–account từ các failure còn lại; với mỗi account, đếm mọi cặp IP đã fail trên account đó.
4. **Hai IP có cạnh** khi chúng cùng nhắm **≥ 2 account khác nhau**.
5. Gom IP thành các component liên thông; **chỉ giữ component ≥ 3 IP**.
6. Trong component đó, **target** = account bị **≥ 2 IP** trong component nhắm tới; **chỉ giữ nếu ≥ 3 target**.
7. Risk minh hoạ: `min(40, 8·số_IP) + min(40, 8·số_target) + min(10, 2·số_cặp) + 10 nếu nhiều surface`.
8. `ip_threshold`, `account_threshold` (đếm ≥ 5) chỉ **hiển thị**, không chặn gì.

### Vì sao thủng — map với demo

| Đòn trong demo | v1 thấy gì | Kết quả |
| --- | --- | --- |
| `spray` — 2 IP xoay vòng, 1 mật khẩu, 7 account | 6 failure (user02..07) + 1 success user01; 2 IP nhắm các account rời nhau | Chỉ 2 IP → không đủ component 3 IP; 2 IP không chia sẻ account nào → 0 cạnh → **0 campaign → 200** |
| `poison` — 7 failure từ 3 IP với `user01`, `acctX`, `acctY` | 3 IP: `.1={user01,acctX}`, `.2={user01,acctX,acctY}`, `.3={acctX,acctY}` → cạnh `.1–.2`, `.2–.3`; 3 target | Campaign risk **52**; nạn nhân đăng nhập đúng → **202** (bị khóa dù kẻ tấn công không biết mật khẩu) |
| `waitout` — như trên rồi chờ 61 giây | Tua +61s → mọi failure cũ hơn 60s bị loại | Campaign biến mất → đăng nhập lại **200** |
| `stuff` — 5 account đăng nhập đúng bằng `Leaked#2026` | Chỉ ghi failure → **0 failure** | 0 tín hiệu, 5 session sống bình thường |

Các lỗ hổng khác đã kiểm chứng trong nghiên cứu (không đưa hết vào demo): chuỗi overlap-1, botnet 1 IP/lượt, deque flush 512, complexity bomb O(s²), session trước cảnh báo không bị thu hồi. Chi tiết trong `../distributed-spray-research/REPORT.md`.

---

## 4. SprayTag v2 — 6 lớp (`detector_v2.py`)

Câu hỏi trung tâm đổi từ **"các IP có bắt tay nhau không?"** sang **"mật khẩu này đã thất bại ở đâu, và tài khoản nào thật sự sở hữu nó?"**.

### 4.1 Keyed fingerprint + arm / fanout

- `fp = HMAC-SHA256(K, password)`; `K` là 32 byte ngẫu nhiên sinh lúc khởi tạo detector (demo). Detector **không lưu plaintext**, chỉ lưu `fp` dạng hex.
- Mỗi failure (có password): ghi `fp` vào `_fp_attempts[fp]` = map `{account: lần cuối thấy}`, cửa sổ giữ **24 giờ**.
  - Đủ **≥ 1 account** khác → `_armed[fp] = now + 1800s` (fingerprint "lên cò").
  - Đủ **≥ 3 account** khác trong 24h → `_fanout[fp] = now + 1800s` (cảnh báo fanout).
- Mỗi đăng nhập đúng (đã qua xác thực): `fp = HMAC(password)` chính là **real tag** của account: `_real_tag[account] = fp`, `_tag_holders[fp].add(account)`.
  - Nếu `fp` đang armed → flag account `sprayed_password_used` (strong).
- Ý nghĩa: đổi bao nhiêu IP, chia bao nhiêu đợt, cửa sổ 60 giây hay 60 phút đều không ảnh hưởng — cái bị bám là **giá trị mật khẩu**.

**Demo `spray --defense v2`:** 6 lần sai `Summer2026!` ở `user02..user07` → sau lần đầu fp đã armed, sau lần thứ 3 fp có fanout alert. `user01` đăng nhập đúng bằng chính `Summer2026!` → fp armed + là mật khẩu thật → flag `sprayed_password_used` → campaign **risk 95**, target `user01` → **202**, không cấp session. Dashboard: Armed fingerprints 1, Fanout alert 1, `user01` flagged 30m.

### 4.2 Real-password-tag binding (chống lockout poisoning)

- Account chỉ bị lớp fingerprint flag khi **mật khẩu đăng nhập đúng của chính nó** trùng với fingerprint đang bị spray.
- Spray mật khẩu **sai** (dù cố tình nhắm vào `user01` + account giả) → không account thật nào có real tag bằng fingerprint đó → **không ai bị gate**. Fanout alert vẫn có thể bật (tín hiệu tình báo), nhưng không khóa nạn nhân.

**Demo `poison --defense v2`, phase 1:** 7 mật khẩu sai khác nhau → mỗi fp chỉ gặp 1 account → `armed=7, fanout=0, tracked=7`; `user01` đăng nhập đúng → **200**.
**Phase 2:** cùng mật khẩu sai `Poison2026!` trên `user01`, `acctX`, `acctY` → fp này đủ 3 account → fanout alert bật (`armed=1, fanout=1`); nhưng real tag của `user01` là `HMAC(Summer2026!)`, không phải `Poison2026!` → `user01` vẫn **200** (`POISONING FAILED — VICTIM OK`).

### 4.3 Retroactive flagging + thu hồi phiên

- Khi một fp vừa đủ điều kiện arm, `_flag_known_tag_holders(fp)` lập tức flag những account **đã từng** có real tag bằng fp đó → bắt trường hợp "trúng ngay từ đầu rồi mới thử tiếp account khác" (ordering evasion).
- Trong lab, `_check_campaigns("v2")` dùng danh sách `revoke_accounts` từ detector. Lab thu hồi các phiên cấp bằng mật khẩu cho tài khoản trong danh sách ở chế độ hiện tại và ghi `session_revoked`. Phiên cấp sau khi xác minh OTP nằm ngoài phạm vi thu hồi này.
- Gọi `/api/me` bằng token đã bị thu hồi trả `401 invalid_session`.

### 4.4 Account velocity (decay theo half-life)

- Mỗi failure trên account: `value = value · 0.5^(Δt / 3600) + 1`.
- `value ≥ 5.0` → flag `account_velocity(value)` (mức weak, risk 75). Không reset khi đổi IP.
- 5 lần sai dồn dập là đủ ngưỡng; sai thưa dần thì giá trị tự tàn theo thời gian (half-life 1 giờ).

**Demo `brute --defense v2`:** 5 lần sai `user01` từ `10.30.0.1` → value = 5 → flag. Lần 6 từ cùng IP → **429 trước khi băm**. Thêm 1 lần sai từ `10.30.0.2` (IP mới nên không bị throttle) → value ≈ 6. Mật khẩu đúng từ `10.30.0.3` → account đang bị flag → **202**.

### 4.5 Success-burst (bắt credential stuffing)

- `_successes` giữ `(thời gian, ip, account, surface)` trong 600 giây ảo; `_first_success[account]` là lần đăng nhập thành công đầu tiên.
- `fresh` = các account có lần thành công đầu tiên nằm trong 600 giây; `sources` = các IP có success trong 600 giây.
- `len(fresh) ≥ 5` **và** `sources ≥ 3` → flag mọi account trong `fresh` với `success_burst(N accounts)` (strong, risk 95) → campaign → thu hồi session.

**Demo `stuff --defense v2`:** 4 lần đầu (user02..05, 4 IP khác nhau) chưa đủ ngưỡng → `200` + session. Lần 5 (user06, IP thứ 5) làm `fresh=5`, `sources=5` → burst → flag cả 5 account → campaign risk 95 → 4 session cũ bị thu hồi → `user06` nhận **202**. Attack tool kiểm tra lại 4 token cũ qua `/api/me`: cả 4 đều `401` (`STUFFING CAUGHT`).

### 4.6 Source-scoped throttle

- `_source_failures[ip]` giữ timestamp các failure trong 60 giây ảo; `len ≥ 5` → source bị throttle.
- `retry_after = thời điểm failure cũ nhất + 60 − now`.
- `DemoLab.login` kiểm tra throttle ở **đầu** flow (chỉ v2, trước PBKDF2): trả `429`; request bị 429 **không** được ghi thành failure.
- Throttle theo **nguồn**, không khóa account: IP khác vẫn đăng nhập bình thường; account chỉ bị gate qua velocity / fingerprint.

### 4.7 Vì sao không bị deque flush

- Quyết định enforcement nằm trong các dictionary theo key (`_fp_attempts`, `_armed`, `_fanout`, `_real_tag`, `_tag_holders`, `_account_value`, `_flagged`).
- `failures = deque(maxlen=512)` chỉ còn là "recent view" cho hiển thị; 512 failure rác không xoá được fingerprint hay flag.
- Vẫn còn safety valve `max_fingerprints = 100_000` (loại 10% fingerprint ít gặp khi vượt ngưỡng) — đây là giới hạn đã ghi rõ trong báo cáo, không giấu.

### 4.8 Từ flag ra campaign

- `_flag(account, t, reason)`: sticky, TTL **1800 giây**; nếu đã có flag mạnh thì quan sát yếu không được phép rút ngắn/thay thế nó.
- `signals()` gom account đang bị flag:
  - reason `sprayed_password_used` hoặc `success_burst` → campaign **risk 95** (strong);
  - reason `account_velocity(...)` → campaign **risk 75**.
  - `targets` = các account trong nhóm; `reason` = `"user01=sprayed_password_used; ..."`; `sources`/`surfaces` lấy từ lịch sử account.
- `DemoLab._matching_campaign` gate nếu username đăng nhập nằm trong `targets`; `signals()["flagged_accounts"]` cấp TTL còn lại cho dashboard (chip `30m 00s`).

### Bảng nhớ nhanh

| Cơ chế | Ngưỡng / tham số | Trả lời câu hỏi gì | Bắt đòn nào trong demo |
| --- | --- | --- | --- |
| Fingerprint arm + real tag | 1 account fail là arm; TTL 30m | "Mật khẩu này vừa thất bại ở đâu chưa?" | `spray` (v2) |
| Real-tag binding | Chỉ flag account có real tag = fp | "Ai thật sự sở hữu mật khẩu này?" | `poison` (v2) |
| Fanout alert | ≥ 3 account fail cùng fp / 24h | "Có ai đang spray một mật khẩu?" | `poison` phase 2, `spray` |
| Account velocity | `value ≥ 5`, half-life 1h | "Account này bị đoán quá nhiều chưa?" | `brute`, `spray` đổi IP |
| Success-burst | ≥ 5 account, ≥ 3 nguồn / 10 phút | "Nhiều account cùng đăng nhập đúng bất thường?" | `stuff` |
| Source throttle | ≥ 5 fail / 60s / IP | "Nguồn này đang thử quá nhanh?" | `brute` (429) |
| Sticky flag TTL | 1800s | "Nhớ được bao lâu?" | `waitout` (v2) |

---

## 5. Đồng hồ ảo, nguồn mô phỏng, reset

**SimClock.** Mọi mốc thời gian của detector (cửa sổ 60s, fp_window 24h, half-life 1h, TTL flag 30m, success window 10m), session (300s) và challenge (90s) đều đọc từ `SimClock`. Chỉ latency in trên console là thời gian thực (`time.perf_counter()`). Vì vậy:

- Nút `+60s` / `+30m` trên dashboard = `POST /api/advance` → tăng clock ảo → session/challenge hết hạn, flag quá TTL tự rụng khi `signals()` chạy.
- `waitout` v1: `202` → `+61s` → `200` (cửa sổ 60s quên). `waitout` v2: vẫn `202` sau 61s, chỉ hết sau khi flag 30 phút trôi qua (`+1801s`) → `200`.

**Nguồn mô phỏng.** Request thật luôn đến server từ một máy, nên nguồn được truyền qua `source` trong body hoặc header `X-Demo-Source` (regex IP). Server vẫn xử lý chuỗi đó y như IP thật trong mọi thuật toán, chỉ đánh dấu `simulated_source = true` để dashboard gắn tag `SIM`. Không truyền thì lấy IP kết nối thật (`simulated_source = false`).

**Reset / mode.** `Reset lab` xoá clock, events, sessions, challenges, stats, tạo lại 2 detector và trả password về mặc định. Đổi `Legacy v1` ↔ `SprayTag v2` chỉ chọn detector đang dùng, không xoá state của detector kia; `attack_tool.py` tự reset lab trước mỗi act nên demo luôn tái lập được.

**Password mặc định của lab:** `user01=Summer2026!`, `user02=Welcome2026!`, `user03=Password123!`, `user04=Company@2026`, `user05=Dragon#2026`, `user06=Sunshine2026!`, `user07=Qwerty2026!`. Act `stuff` gọi `prepare("stuff")` để đặt `user02..user06` dùng chung `Leaked#2026`.

---

## 6. Kể cho nhóm trong ~10 phút

1. **1 phút — Bức tranh:** vẽ 4 khối `attack_tool.py → demo_server.py → demo_lab.py (+ 2 detector) → dashboard`. Câu chốt: "red-team console bắn HTTP thật vào một web service; service ghi state vào RAM; dashboard đọc state realtime; mỗi verdict trên màn hình là kết quả thật của code, không phải kịch bản dựng sẵn."
2. **2 phút — Một request:** đi qua sơ đồ mục 2. Nhấn mạnh: v2 chặn theo nguồn (429) trước khi băm; sai mật khẩu → 401 nhưng vẫn nuôi detector; đúng mật khẩu mà account nằm trong campaign → 202 (chưa có session); chỉ OTP đúng mới cấp session.
3. **2 phút — v1:** giải thích điều kiện đồ thị (≥3 IP, cạnh khi chia sẻ ≥2 account, ≥3 target, cửa sổ 60s) rồi chỉ ra 4 đòn thủng: 2 IP, 7-request poisoning, wait-out 61s, stuffing vô hình. Nhấn mạnh: v1 **chỉ** tin vào topology nguồn và **chỉ** thấy failure.
4. **3 phút — v2:** đi theo cặp "câu hỏi → cơ chế → đòn bị bắt" (bảng 4.8). Câu chốt: "v2 không hỏi các IP có bắt tay nhau không, mà hỏi mật khẩu này đã thất bại ở đâu và ai thật sự sở hữu nó."
5. **1 phút — Giới hạn:** first-hit ordering (đúng ngay lần đầu thì chưa có failure → 200, cần lớp success-side anomaly), velocity poisoning (6 lần sai/2 IP vẫn ép được MFA — trade-off availability), memory flush khi vượt 100k fingerprint, HMAC key phải quản lý bằng KMS/HSM khi lên production, 429 theo IP ảnh hưởng NAT dùng chung.
6. **1 phút — Phân công & chạy thử:** một người cầm terminal chạy `chain --present`, một người chỉ dashboard (verdict → campaign → fingerprint → flagged accounts → event stream), một người chốt từng act. Chạy thử một lần trước giờ G theo checklist trong [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

### 5 câu chốt để cả nhóm nhớ

1. v1 hỏi "các IP có bắt tay nhau không?"; v2 hỏi "mật khẩu này đã thất bại ở đâu, và ai thật sự sở hữu nó?".
2. v1 cần **≥3 IP + ≥2 account chung + 60 giây**; v2 chỉ cần **1 failure để arm** và **đúng mật khẩu thật để gate**.
3. v1 chỉ thấy failure; v2 thấy cả thành công (success-burst) và thu hồi được phiên đã cấp.
4. v1 khóa được nạn nhân bằng 7 request mật khẩu sai; v2 không khóa account vì mật khẩu sai (real-tag binding).
5. v1 quên sau 61 giây; v2 nhớ 30 phút và bằng chứng nằm ở map theo key, 512 failure rác không xoá được.

### Câu hỏi nhóm hay hỏi

- **Sao trả 202 mà không khóa luôn?** Sau khi xác minh đúng mật khẩu, lab cho người dùng cơ hội hoàn tất OTP trước khi cấp phiên. Điều này giảm ảnh hưởng của cảnh báo nhầm đến người dùng hợp lệ.
- **Sao stuffing vẫn cho 4 phiên 200 trước khi bắt?** Ngưỡng là 5 account / ≥3 nguồn / 10 phút; trước ngưỡng đó chưa có gì bất thường. Bắt xong thì 4 phiên cũ bị thu hồi ngay nên không dùng được.
- **Vì sao phase 2 poisoning v2 báo fanout mà nạn nhân vẫn vào được?** Fanout chỉ là cảnh báo rằng một mật khẩu bị thử trên nhiều account; mật khẩu bị thử không phải mật khẩu thật của `user01` nên không flag `user01`.
- **Nếu kẻ tấn công đoán đúng ngay lần đầu, chưa fail ở đâu?** Không có failure → không arm → `200`. Đây là first-hit ordering, giới hạn còn mở đã ghi trong báo cáo.
- **Vì sao IP trong demo là `10.x`?** Request thật đi từ một máy; IP nguồn được mô phỏng bằng `X-Demo-Source` (tag `SIM`). Logic detector xử lý source y như IP thật.
- **Vì sao cần clock ảo?** Để demo TTL 30 phút / cửa sổ 60 giây trong vài giây; detector vẫn tính toán trên clock y như khi chạy thật.
