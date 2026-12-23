# Mô tả chi tiết vai trò từng thành viên — SprayTag Lab

> File làm việc nội bộ (chưa commit). Vai trò lấy theo bảng phân công của nhóm. Mọi đường dẫn tính từ thư mục `spraytag-demo/`, riêng artifact nghiên cứu nằm ở `../distributed-spray-research/` (local, không nằm trong repo demo).
>
> Quy ước: **Tấn công** = đòn red-team; **Phòng thủ** = cơ chế phát hiện / phản ứng; **Đánh giá** = benchmark, kiểm chứng; **Hạ tầng** = service, deploy.

## 0. Bảng nhanh

| # | Thành viên | Vai trò | Làm gì (một câu) | File chính |
| --- | --- | --- | --- | --- |
| 1 | **Nguyễn Đức Minh Nghĩa** | Trưởng nhóm · Detection Engine & Dashboard | Thiết kế engine phát hiện v1/v2, làm dashboard realtime, tích hợp và điều phối nhóm | `detector.py`, `detector_v2.py`, `web/`, `HOW_IT_WORKS.md`, `docs/` |
| 2 | **Trần Trung Nghĩa** | Red Team · Nghiên cứu tấn công | Nghiên cứu bypass v1 và xây red-team console bắn HTTP thật để trình diễn | `attack_tool.py`, `DEMO_SCRIPT.md` (phần act), `experiments.py` (kịch bản tấn công) |
| 3 | **Nguyễn Thái Nguyên** | Benchmark & Evaluation | Chạy benchmark 13 kịch bản v1 + 15 đánh giá v2, đo hiệu năng, kiểm thử hồi quy, ghi số liệu và giới hạn | `../distributed-spray-research/{experiments.py, lab_v2.py, results.json, poc_http.py, REPORT.md}` |
| 4 | **Nguyễn Từ Anh Nguyên** | Blue Team · Response & Authentication | Thiết kế xác thực, MFA step-up, thu hồi phiên và phản ứng phòng thủ trong lab | `demo_lab.py` (auth, session, OTP, response) |
| 5 | **Võ Nhật Nguyên** | Backend & Infrastructure | Xây HTTP service stdlib, API, static server và đưa demo lên Render | `demo_server.py`, `render.yaml`, `requirements.txt`, `.python-version`, `.gitignore` |

---

## 1. Nguyễn Đức Minh Nghĩa — Trưởng nhóm · Detection Engine & Dashboard

### 1.1. Làm gì trong dự án

- **Trưởng nhóm:** chốt hướng kỹ thuật (chuyển từ phát hiện theo topology IP sang phát hiện theo credential + identity), phân công 5 vai trò, ghép các phần của 4 thành viên còn lại thành một demo chạy được, thống nhất câu chuyện thuyết trình.
- **Detection Engine:**
  - Giữ `detector.py` (Legacy v1) nguyên trạng làm baseline của repo gốc để so sánh.
  - Thiết kế và hoàn thiện `detector_v2.py` (SprayTag v2) với 6 lớp phòng thủ.
- **Dashboard realtime (`web/`):** viết toàn bộ HTML/CSS/JS thuần, không dùng CDN hay thư viện ngoài.
- **Tài liệu & hình ảnh:** viết `HOW_IT_WORKS.md` (giải thích cơ chế cho cả nhóm), chụp `docs/preview-v1.png`, `docs/preview-v2.png`; tổng hợp `TEAM_ROLES.md`.

### 1.2. Chỗ nào (file / hàm / dòng)

| Việc | File | Vị trí | Ghi chú |
| --- | --- | --- | --- |
| Baseline v1 (không sửa) | `detector.py` | `SprayDetector` L25–100 | `__init__` L26 (`window=60`, `threshold=5`, `deque(maxlen=512)`), `record_failure` L32, `signals` L35, `_campaigns` L50 |
| Engine v2 | `detector_v2.py` | `SprayDetectorV2` L54–315 | Tham số mặc định L57–74; `fingerprint` L117; `_flag` L127; `_flag_known_tag_holders` L148; `_observe_failure_fingerprint` L152; `_prune_fingerprints` L176; `source_throttled` L208 / `source_retry_after` L217; `record_failure` L225; `record_success` L241; `signals` L273 |
| Dashboard — khung trang | `web/index.html` | 265 dòng | Topbar + toggle mode L17–41; verdict L45–50; metrics L73–114; live event stream L117–151; campaigns L153–165; fingerprint intel L167–189; throttle/flagged/risk L191–210; fake accounts L213–222; playbook L224–254 |
| Dashboard — logic | `web/app.js` | 308 dòng | `renderVerdict` L74, `renderFeed` L108, `renderCampaigns` L135, `renderSignals` L158, `renderUsers` L182, `render` L195, `refresh` L226 (poll 0.8s ở L307), `setMode` L242, `advance` L251, `reset` L261, `copyCommand` L271, `wire` L287 |
| Dashboard — giao diện | `web/style.css`, `web/favicon.svg` | ~20.7 KB CSS | Dark theme, grid/scanline, responsive 800px và 1440px, không tràn layout |
| Tài liệu cơ chế | `HOW_IT_WORKS.md` | — | Sơ đồ kiến trúc, luồng request, giải thích v1/v2, kịch bản kể 10 phút, Q&A |
| Ảnh preview | `docs/preview-v1.png`, `docs/preview-v2.png` | — | Nhúng trong `README.md` |

### 1.3. Phòng thủ như thế nào (phần ông này phải giải thích được)

**Legacy v1 — `detector.py`:** chỉ thấy failure, dựng đồ thị 2 phía IP–account trong cửa sổ 60 giây:

- Hai IP có cạnh khi cùng nhắm **≥ 2 account** (`_campaigns` L60–65).
- Component phải có **≥ 3 IP** (L80) và **≥ 3 target** (mỗi target bị ≥ 2 IP trong component nhắm tới) (L82–87) mới thành campaign.
- `ip_threshold` / `account_threshold` (≥ 5 failure) chỉ để hiển thị, không chặn gì (L40–47).
- Risk minh hoạ: `min(40, 8·IP) + min(40, 8·target) + min(10, 2·cặp) + 10 nếu nhiều surface` (L93–95).

**SprayTag v2 — `detector_v2.py`:** đổi câu hỏi từ *"các IP có bắt tay nhau không?"* sang *"mật khẩu này đã thất bại ở đâu, và ai thật sự sở hữu nó?"*:

| Lớp | Cơ chế | Ngưỡng mặc định | Vị trí code |
| --- | --- | --- | --- |
| Fingerprint arm/fanout | `fp = HMAC-SHA256(K, password)`; lưu `{account: lần cuối thấy}` theo fp, không lưu plaintext; ≥ 1 account fail → **armed**; ≥ 3 account / 24h → **fanout alert** | `fp_gate_threshold=1`, `fp_alert_threshold=3`, `fp_window=86400s`, `flag_ttl=1800s` | `fingerprint` L117; `_observe_failure_fingerprint` L152–174 |
| Real-password-tag binding | Login đúng ghi `HMAC(password)` làm real tag của account (`_real_tag`, `_tag_holders`); chỉ flag `sprayed_password_used` khi fp đang armed trùng **đúng mật khẩu thật** | — | `record_success` L245–255 |
| Retroactive flag + thu hồi phiên | Khi fp vừa đủ điều kiện arm → flag ngay các account đã từng có real tag bằng fp đó (`_flag_known_tag_holders`); `signals()` trả `revoke_accounts` cho campaign mạnh | TTL flag 1800s | `_flag_known_tag_holders` L148; `signals` L286–309 |
| Account velocity | `value = value · 0.5^(Δt/3600) + 1`; ≥ 5 → flag `account_velocity` (weak, risk 75) | `account_half_life=3600s`, `account_threshold=5.0` | `record_failure` L231–236 |
| Success-burst | ≥ 5 account có lần login thành công đầu tiên trong 10 phút từ ≥ 3 nguồn → flag tất cả `success_burst` (strong, risk 95) | `success_threshold=5`, `success_min_sources=3`, `success_window=600s` | `record_success` L257–270 |
| Source throttle | ≥ 5 failure / 60s / IP → source đó bị throttle; `retry_after = failure_cũ_nhất + 60 − now` | `source_threshold=5`, `source_window=60s` | `_note_source_failure` L199; `source_throttled` L208; `source_retry_after` L217 |
| Flag sticky & gộp campaign | Flag sticky TTL 30 phút; reason mạnh không bị reason yếu rút ngắn/thay thế; gom strong (risk 95) / weak (risk 75) thành campaign | `flag_ttl=1800s` | `_flag` L127–140; `signals` L273–315 |
| Chống eviction | Quyết định dựa vào map theo key (`_fp_attempts`, `_armed`, `_fanout`, `_real_tag`, `_account_value`, `_flagged`); `failures = deque(maxlen=512)` chỉ để hiển thị | `max_fingerprints=100_000` (van an toàn: loại 10% ít gặp khi vượt) | `__init__` L91–114; `_prune_fingerprints` L176–196 |

### 1.4. Tấn công liên quan phải nắm để giải thích

- Vì sao **spray 2 IP** thủng v1: không đủ component ≥ 3 IP, 2 IP không chia sẻ account → 0 cạnh → 0 campaign.
- Vì sao **poison 7 failure / 3 IP** khóa được nạn nhân ở v1: 3 IP có cạnh (cùng nhắm ≥ 2 account), 3 target (`user01`, `acctX`, `acctY`) → campaign risk 62 → victim nhận 202.
- Vì sao **waitout 61s** thủng v1: cửa sổ 60s xoá sạch failure; v2 giữ flag 30 phút (sticky TTL).
- Vì sao **stuffing** vô hình với v1: chỉ ghi failure, 5 login đúng → 0 failure → 0 campaign; v2 bắt bằng success-burst và thu hồi 4 phiên cũ.

### 1.5. Đầu ra & bằng chứng

- `detector.py` + `detector_v2.py` chạy đúng đặc tả, được `demo_lab.py` dùng qua `detectors["v1" | "v2"]`.
- Dashboard hoạt động ở 800px và 1440px, không lỗi console; hiển thị đúng verdict, feed, campaign, fingerprint intel, users khi chạy `attack_tool.py`.
- Bộ tài liệu `HOW_IT_WORKS.md`, `TEAM_ROLES.md`, ảnh preview.

---

## 2. Trần Trung Nghĩa — Red Team · Nghiên cứu tấn công

### 2.1. Làm gì trong dự án

- **Nghiên cứu tấn công repo gốc:** đọc `detector.py` + `server.py` của repo `Techssss/distributed-spray-ips`, chỉ ra 6 giả định ngầm và 10 lỗ hổng/kỹ thuật bypass (F1–F10); đề xuất hướng khắc phục cho v2.
- **Xây red-team console `attack_tool.py`:** công cụ dòng lệnh chỉ dùng thư viện chuẩn, gửi HTTP thật tới lab, tự reset lab trước mỗi act, in tiến trình từng request, verdict và telemetry.
- **Viết kịch bản demo:** 5 act trong `chain --present` (dùng khi thuyết trình), cùng lệnh cho từng mode lẻ; phối hợp với Đức Minh Nghĩa (Detection) và Từ Anh Nguyên (Blue Team) để xác nhận đòn nào bị chặn, đòn nào lọt.

### 2.2. Nghiên cứu tấn công gì (13 kịch bản v1 — `../distributed-spray-research/experiments.py`)

| ID / Kỹ thuật | Ý tưởng tấn công | Kết quả trên v1 | Hàm trong `experiments.py` | Có trong `attack_tool.py`? |
| --- | --- | --- | --- | --- |
| Baseline classic | Nhiều IP, chia sẻ account, trong 60s | v1 bắt được (1 campaign) — đối chứng | `v1_classic_baseline` L74 | Không (chỉ trong nghiên cứu) |
| F1 — Spray 2 IP | 2 IP xoay vòng × 7 account, 1 mật khẩu | `campaigns=0`, victim `200` | `v1_two_source_spray` L111 | `--mode spray --defense v1` |
| F2 — Overlap-1 chain | 6 IP, mỗi cặp chỉ chung 1 account → không có cạnh | 0 campaign, victim `200` | `v1_chain_overlap_one` L129 | Không |
| F3 — Botnet 1 IP/lượt | Mỗi IP chỉ thử 1 lần / 1 account | 0 campaign, `200`; threshold chỉ hiển thị | `v1_one_ip_per_attempt_pool` L150, `v1_multi_ip_single_account` L174, `v1_single_source_bruteforce` L93 | `--mode brute` (1 IP brute + xoay IP) |
| F4 — Slow spray | 1 lần / 10 giây, vượt cửa sổ 60s | 0 cảnh báo, `200` | `v1_slow_spray` L192 | `--mode slow --defense v1` (tua clock ảo +10s/lần) |
| F5 — Wait-out TOTP | Dựng campaign → chờ 61s → đăng nhập lại | `202` → chờ 61s → `200` | `v1_wait_out_totp` L234 | `--mode waitout --defense v1` |
| F6 — Pre-alert session | Login đúng **trước** khi campaign hình thành; session cũ không bị thu hồi | Session cũ vẫn `/api/me` `200` | `v1_pre_alert_session_survives` L259 | Không (thể hiện gián tiếp qua `stuff`) |
| F7 — Deque flush | 21 failure thật + 512 failure rác đẩy khỏi deque 512 | Campaign `1 → 0`, victim `200` | `v1_deque_flush` L212 | Không |
| F8 — Lockout poisoning | 7 failure / 3 IP / `user01` + `acctX` + `acctY` (mật khẩu sai) | Campaign `(3 IP, 3 target, risk 62)` → victim `202` (bị khóa oan) | `v1_poisoning_7_events` L284 | `--mode poison --defense v1` |
| F9 — Complexity bomb | 512 failure rác, 512 IP cùng `user01` | `signals()` median ~79.3 ms (O(s²) `combinations`, chạy trong lock) | `v1_complexity_bomb` L319 | Không |
| F10 — Credential stuffing | 5 account dùng chung mật khẩu rò rỉ, 5 IP, toàn login đúng | `failures=0`, 0 campaign, cả 5 `200` | `v1_credential_stuffing_blind` L339 | `--mode stuff --defense v1` (trong `chain` chỉ chạy v2) |

Ngoài ra còn các biến thể trong báo cáo: distributed brute 1 account (6 IP × 6 mật khẩu unique), unique-password spray rounds, low-and-slow 10 phút/lần, velocity poisoning — dùng làm đầu vào cho v2 (xem mục 4 của file này).

### 2.3. Công cụ tấn công — `attack_tool.py` (675 dòng)

| Thành phần | Vị trí | Việc làm |
| --- | --- | --- |
| Hằng số lab | L24–37 | `KNOWN_PASSWORD="Summer2026!"`, `STUFF_PASSWORD="Leaked#2026"`, `DEFAULT_USERS=user01..user07`, `TARGET_USER="user01"` |
| Màu terminal | `C` L41–52, `enable_ansi` L93 | ANSI color, tôn trọng `NO_COLOR` / `--no-color` |
| HTTP client | `Api` L103–171 | `_request` L108 (urllib, timeout, bắt lỗi HTTP), `state` L142, `login` L145, `me` L154 (kiểm tra token cũ), `reset` L157, `mode` L160, `advance` L163, `prepare` L166, `label` L169 |
| In ấn | `banner` L174, `act_header` L191, `attempt` L215, `telemetry` L245, `verdict` L282 | In từng request kèm status/latency thật; đọc state in campaign/flag/fingerprint; verdict màu xanh/đỏ |
| Target an toàn | `normalize_target` L567, `target_is_allowed` L586 | Tự thêm `http(s)://`, đổi `localhost` → `127.0.0.1` (tránh IPv6 chậm trên Windows); chỉ cho phép `localhost`, `127.0.0.1`, `::1`, `0.0.0.0`, `*.onrender.com`; ngoài danh sách phải có `--allow-remote` (L628–632) |
| Mode `recon` | `run_recon` L504 | Chỉ đọc `/api/state`, không gửi login |
| Mode `spray` | `run_spray` L301 | 2 IP `10.20.0.10/.11`, thử `args.users` với 1 mật khẩu, victim luôn thử cuối |
| Mode `brute` | `run_brute` L332 | 5 lần sai từ `10.30.0.1` → lần 6 cùng IP (v2 phải 429) → thêm 1 lần sai từ `.2` → đúng từ `.3` |
| Mode `slow` | `run_slow` L359 | 4 failure cách nhau 10s ảo, mỗi lần 1 IP mới → victim từ IP mới |
| Mode `poison` | `_poison_events` L417, `run_poison` L429 | Phase 1: 7 failure / 3 IP / mật khẩu khác nhau trên `user01`, `acctX`, `acctY` rồi victim login. Phase 2 (chỉ v2): cùng mật khẩu sai `Poison2026!` trên 3 account → kiểm tra real-tag binding |
| Mode `waitout` | `run_waitout` L464 | v1: dựng campaign → `202` → `+61s` → `200`. v2: arm fp bằng 1 failure `user02` → `202` → `+61s` vẫn `202` → `+1801s` → `200` |
| Mode `stuff` | `run_stuff` L383 | Gọi `prepare("stuff")` (seed `Leaked#2026` cho `user02..06`) → 5 login từ 5 IP → kiểm tra 4 token cũ qua `/api/me` |
| Mode `chain` | `run_chain` L515 | 5 act liên tiếp kèm bảng tổng kết ✓/✗; `--present` chờ Enter giữa các act |
| Cờ CLI | `main` L595–671 | `--target`, `--mode`, `--defense`, `--users`, `--target-user`, `--password`, `--delay`, `--timeout`, `--present`, `--allow-remote`, `--no-color` |

**Nguyên tắc:** mỗi dòng terminal là một request HTTP thật; không có output dựng sẵn. `attempt()` L215 đo `time.perf_counter()` quanh request, `telemetry()` L245 đọc state thật từ `/api/state`.

### 2.4. Phòng thủ mà Red Team phải kiểm chứng (đối chiếu v2)

| Đòn trong demo | v1 | v2 (kỳ vọng) | Cơ chế v2 chặn |
| --- | --- | --- | --- |
| `spray` | `200` BYPASSED | `202` BLOCKED — MFA REQUIRED | Fingerprint `Summer2026!` fail ở `user02..07` → armed + fanout → `user01` login đúng bằng chính fp đó → `sprayed_password_used`, risk 95 |
| `poison` phase 1 | `202` VICTIM LOCKED OUT | `200` — victim OK; không campaign | Mỗi mật khẩu sai là fp khác nhau, chỉ gặp 1 account → không ai bị flag; phase 2 mới có fanout |
| `poison` phase 2 | — | `200` POISON-PROOF — khóa không được nạn nhân | Cùng fp sai trên 3 account → fanout alert, nhưng fp ≠ real tag của `user01` → không flag `user01` |
| `waitout` | `202` → 61s → `200` | `202` → 61s vẫn `202` → +30m → `200` | Flag sticky TTL 30 phút |
| `stuff` | `200` ×5, 5 session sống | 4 phiên `200` rồi bị thu hồi, acc thứ 5 `202` CAUGHT | Success-burst: 5 account mới / 5 nguồn trong 10 phút → flag cả 5, revoke session cũ, gate acc thứ 5 |
| `brute` | 6 lần sai vẫn `401`, đúng → `200` | Lần 6 từ cùng IP → `429`; đúng từ IP khác → `202` | Source throttle 5/60s; account velocity ≥ 5 → flag weak, risk 75 |
| `slow` | `200` BYPASSED | `202` BLOCKED | Fingerprint window 24h, không phụ thuộc khoảng cách 10s |

Kết quả `chain`: 5/5 ✓ (`v1 spray BYPASSED`, `v1 poison LOCKED`, `v2 spray BLOCKED`, `v2 poison POISON-PROOF`, `v2 stuff CAUGHT` với 4 session bị thu hồi).

### 2.5. Đầu ra & bằng chứng

- `attack_tool.py` chạy được với local (`http://127.0.0.1:8000`) và Render (`*.onrender.com`).
- Kết quả từng mode trên v1/v2; bằng chứng bypass v1 dùng khi trình bày.
- Các lệnh mẫu và mẹo xử lý sự cố nằm trong `DEMO_SCRIPT.md` và `README.md` mục "Attack console".

---

## 3. Nguyễn Thái Nguyên — Benchmark & Evaluation

### 3.1. Làm gì trong dự án

- Xây / duy trì khung benchmark cho nghiên cứu: lab v2 kế thừa lab gốc, bộ 13 kịch bản tấn công v1 + 15 đánh giá v2, PoC HTTP thật, thu thập kết quả vào JSON.
- Đo lường, kiểm chứng và tổng hợp số liệu vào báo cáo; nêu rõ cả giới hạn còn mở của v2 (không chỉ báo cáo điểm tốt).
- Kiểm thử hồi quy bản demo trước khi bàn giao: bộ 55 kiểm tra HTTP (bao phủ API, static, CORS, path traversal, mã 200/202/401/429/400, OTP, thu hồi phiên, mode, advance, reset, prepare), kiểm tra cú pháp, chạy lại chain sau mỗi thay đổi.

### 3.2. Chỗ nào (artifact nghiên cứu — `../distributed-spray-research/`)

| File | Vai trò | Điểm chính |
| --- | --- | --- |
| `lab_v2.py` (116 dòng) | Lab mô phỏng dùng `SprayDetectorV2`, subclass `Lab` của repo gốc | `LabV2` L37; `set_password` L56; `login` L62 (chặn throttle 429 trước khi băm mật khẩu L70–74; truyền `password` vào `record_failure`/`record_success` L80, L88; trả `202` + challenge khi account nằm trong campaign L90–97); `_revoke_sessions` L101; `_check_campaigns` L108 (campaign mạnh chứa `sprayed_password_used` / `success_burst` → thu hồi phiên) |
| `experiments.py` (828 dòng) | Bộ kịch bản đánh giá | 13 hàm `v1_*` (L74–354): baseline, single-source brute, two-source spray, overlap-1 chain, 1 IP/lượt, multi-IP 1 account, slow spray, deque flush, wait-out TOTP, pre-alert session, poisoning 7 sự kiện, complexity bomb, credential stuffing. 15 hàm `v2_*` (L362–795): classic hit, topology evasions, order evasion + retroactive revocation, single-IP brute throttle, distributed brute, unique-password spray rounds, low-and-slow, sticky flag wait-out, deque flush, poisoning (a)/(b), velocity poisoning residual, stuffing success-burst, benign cases, no password telemetry, half-life table. `main` L797 ghi `results.json` |
| `results.json` | Kết quả thô | `meta` (Python 3.11.9), `v1_attacks` (13 mục), `v2_prototype` (15 mục) |
| `poc_http.py`, `poc_http_results.json` | PoC qua HTTP thật trên loopback (`HTTPConnection(source_address=('127.0.0.x', 0))`) | `serve` L32, `post_login` L39, `get_me` L53, `demo_v1` L63, `demo_v2` L119, `main` L185; kết quả: v1 2-IP spray 14/14 `401` rồi victim `200`, pre-alert session sống sót; v2 1 failure → hit `202`, poisoning sai → victim `200`, brute 1 IP lần 6 `429` |
| `REPORT.md` (545 dòng) | Báo cáo nghiên cứu đầy đủ | §0 TL;DR L10; §1 phương pháp L38; §2 sáu giả định ngầm v1 L75; §3 F1–F10 L88; §4 thiết kế SprayTag L185; §5 kết quả v2 L297; §6 so sánh v1/v2 L334; §7 giới hạn/trade-off R1–R7 L357; §8 related work L402; §9 lộ trình SprayTag-IPS L430; §10 kết luận L503 |
| `run.log` | Log lần chạy | Dùng đối chiếu khi cần |

### 3.3. Đánh giá như thế nào (số liệu & kết luận chính)

- **13 kịch bản v1:** chỉ baseline classic bị bắt; toàn bộ F1–F10 bypass được (chi tiết bảng mục 2.2). Đáng chú ý: poisoning 7 sự kiện → campaign risk 62 khóa oan `user01`; complexity bomb `signals()` median ~79.3 ms (mẫu 76.5–119.9 ms); credential stuffing 5/5 success → 0 tín hiệu.
- **15 đánh giá v2:** tất cả đòn bypass đã lên kế hoạch đều bị chặn theo bộ test, cụ thể:
  - `v2_classic_hit_after_failures`: 3 failure cùng `PASSWORD` → `user01` login → `202`, campaign `sprayed_password_used`, risk 95.
  - `v2_topology_evasions`: 2 IP, overlap-1 3 IP, slow 30s/lần, slow 30 phút/lần (cùng `PASSWORD`) → tất cả `202` (bất biến topology/pacing).
  - `v2_order_evasion_and_retroactive_revocation`: login đúng trước (`200`) → sau failure cùng mật khẩu → session cũ bị thu hồi, relogin `202`.
  - `v2_single_ip_brute_throttle`: 5×`401` rồi lần 6 `429 retry_after=59.4`; victim từ IP khác `200`.
  - `v2_distributed_brute_single_account`: 6 failure / 6 IP / 6 mật khẩu unique → cảnh báo ở failure 6, risk 6.0 → victim `202`.
  - `v2_unique_password_spray_rounds`: 7 account × 6 vòng → vòng 6 flag cả 7; victim `202` (đổi mật khẩu mỗi lần chỉ trì hoãn).
  - `v2_low_and_slow_single_account`: 1 guess / 10 phút, IP mới → cảnh báo ở failure 7, risk 5.08 → `202`.
  - `v2_wait_out_sticky_flag`: t=1s `202`, t=62s `202`, t=1863s `200` (sticky 30 phút).
  - `v2_deque_flush`: 512 noise không xoá được fanout/armed → probe `202`.
  - `v2_poisoning`: (a) 7 sự kiện poisoning mật khẩu khác nhau → victim `200`; (b) cùng mật khẩu sai `Poison2026!` cho 3 account → chỉ fanout, victim `200`.
  - `v2_velocity_poisoning_residual`: 5 failure IP1 (lần 5 bị 429) + 1 failure IP2 → campaign velocity 6.0 → victim `202` (trade-off còn mở).
  - `v2_credential_stuffing_success_burst`: status `[200, 200, 200, 200, 202]`, 4 session cũ bị revoke, campaign `success_burst(5 accounts)` risk 95.
  - `v2_benign_cases`: `shared_workstations`, `shared_gateway`, `control_disjoint` → 0 campaign, 0 flag, max risk 3.0/1.0/3.0; `distributed_spray` với mật khẩu sai → fanout=1 nhưng probe `200` (không khóa nạn nhân).
  - `v2_no_password_telemetry`: không có password → 0 campaign (giới hạn cần fallback graph).
  - `v2_half_life_table`: bảng suy giảm velocity theo half-life 1 giờ.
- **Giới hạn còn mở (R1–R7 trong `REPORT.md` §7):** R1 first-hit ordering (đúng ngay lần đầu, chưa từng fail → `200`); R2 velocity poisoning (6 failure / 2 IP vẫn ép được `202`); R3 memory-exhaustion flush fingerprint table (100k unique password); R4 không có password telemetry; R5 sticky TTL & wait-out phiên bản dài (> 30 phút); R6 false positive của success-burst; R7 per-IP throttle ảnh hưởng NAT dùng chung + quản lý HMAC key.
- **Kiểm thử demo:** 55/55 kiểm tra HTTP pass trên server sạch (cổng 8000); `py_compile` sạch; `attack_tool.py --mode chain --present` cho 5/5 ✓. Lưu ý: script kiểm thử HTTP chạy local trong thư mục tạm, **không nằm trong repo** (repo demo không có test tự động).

### 3.4. Đầu ra & cách trình bày

- Bảng kết quả + số liệu đo (`results.json`, `poc_http_results.json`, `REPORT.md` §5–§6).
- Trả lời câu hỏi: "v2 chặn được gì so với v1, đo bằng cách nào, chi phí bao nhiêu, còn lỗ hổng nào, đã test hồi quy chưa?".
- Người cung cấp số liệu khi nhóm bị hỏi trong Q&A; chịu trách nhiệm tính trung thực của số báo cáo.

---

## 4. Nguyễn Từ Anh Nguyên — Blue Team · Response & Authentication

### 4.1. Làm gì trong dự án

- Thiết kế và cài đặt **luồng xác thực + phản ứng** trong `demo_lab.py`: xác minh mật khẩu PBKDF2, cấp/quản lý session, OTP challenge, thu hồi phiên, thống kê event cho dashboard.
- Quyết định **hệ thống trả gì cho người dùng** khi có tín hiệu tấn công: `429` trước khi băm, `202 mfa_required` thay vì cấp session, `401` khi sai, `200` khi hợp lệ; đảm bảo không khóa oan người dùng thật.
- Kiểm chứng hành vi từng act (202 có kèm challenge không, token cũ có bị 401 không, OTP sai có trừ lượt không…) và chuẩn bị phần Q&A về response.

### 4.2. Chỗ nào (file / hàm / dòng)

| Việc | Hàm / vị trí trong `demo_lab.py` | Ghi chú |
| --- | --- | --- |
| Hằng số người dùng & TTL | L29–48 | `TARGET="user01"`, `KNOWN_PASSWORD`, `STUFF_PASSWORD="Leaked#2026"`, `DEMO_OTP="246810"`, `SESSION_TTL=300.0`, `CHALLENGE_TTL=90.0`, `CHALLENGE_ATTEMPTS=3`, `DEMO_USERS`, `DEMO_PASSWORDS`, `USERNAME_RE`, `SOURCE_RE` |
| Đồng hồ ảo | `SimClock` L52–68 | Dùng chung cho detector + session + challenge; `advance`/`reset` |
| Khởi tạo lab | `DemoLab._init_state` L97–115 | Tạo 2 detector (`v1`: `SprayDetector(window=60, threshold=5)`, `v2`: `SprayDetectorV2`), users, sessions, challenges, events (`deque(maxlen=800)`), stats |
| Băm mật khẩu | `_set_password_unlocked` L116, `_verify` L121–130 | PBKDF2-HMAC-SHA256 12.000 vòng; user không tồn tại vẫn băm salt giả để latency tương đương |
| Session | `_new_session` L171, `_prune_sessions` L164, `me` L431 | Token `secrets.token_urlsafe(24)`, TTL 300s; `/api/me` trả `401 invalid_session` nếu không có/hết hạn/bị thu hồi |
| Thu hồi phiên | `_revoke_sessions` L185–202 | Xoá mọi token của account trong tập bị thu hồi, ghi event `session_revoked` |
| Xử lý campaign | `_check_campaigns` L212–238, `_matching_campaign` L240–244 | Phát event `campaign` khi có campaign mới; v2 thu hồi phiên nếu `signals["revoke_accounts"]` (strong); gate login nếu account nằm trong `campaign.targets` |
| Luồng login | `login` L247–371 | Xem sơ đồ 4.3 |
| OTP | `verify_otp` L373–429 | Đúng → session + event `mfa_passed`; sai → trừ lượt (`mfa_failed`), trả `remaining_attempts`; hết hạn → `401 challenge_expired`; hết lượt → xoá challenge; không có → `404 challenge_not_found` |
| Điều khiển lab | `reset` L445, `set_mode` L451, `advance` L462, `prepare` L470, `set_label` L487 | `set_mode` xoá session/challenge khi đổi v1↔v2; `prepare("stuff")` đặt `Leaked#2026` cho `user02..06`; `advance` giới hạn 0..7 ngày |
| State cho dashboard | `state` L492, `state_unlocked` L496–592 | Trả stats, events, campaigns, signals (flagged_accounts, account_risk, armed/fanout/tracked fingerprints), users, config ngưỡng v1/v2 |

### 4.3. Luồng xác thực & phản ứng (phòng thủ như thế nào)

```text
POST /api/login
  ├─ username không khớp USERNAME_RE ──────────────────────► 400 invalid_request
  ├─ [chỉ v2] detector.source_throttled(source) ───────────► 429 rate_limited + retry_after (L266–283)
  ├─ _verify(username, password) = False
  │     ├─ v1: detector.record_failure(source, user, surface)          (không có password)
  │     ├─ v2: detector.record_failure(..., password=password)         (để tính HMAC fingerprint)
  │     ├─ _check_campaigns(mode) → event campaign nếu có
  │     └─ event failure → 401 invalid_credentials                       (L285–303)
  └─ _verify = True
        ├─ v2: detector.record_success(..., password=password)           (real tag + success-burst)
        ├─ campaigns = _check_campaigns(mode)
        │     └─ v2: nếu signals["revoke_accounts"] → _revoke_sessions(...)
        ├─ username nằm trong campaign.targets?
        │     ├─ CÓ  → tạo challenge TTL 90s / 3 lượt → event mfa_required
        │     │         → 202 mfa_required { challenge_id }  (CHƯA cấp session)   (L310–345)
        │     └─ KHÔNG → _new_session(..., TTL 300s) → event success
        │                 → 200 authenticated { session_token }                    (L347–371)
```

**Bảng phản hồi (response matrix):**

| Tình huống | HTTP | `status` | Session? | Event |
| --- | --- | --- | --- | --- |
| Sai mật khẩu (kể cả username lạ) | `401` | `invalid_credentials` | Không | `failure` |
| v2: IP đã có ≥ 5 failure / 60s | `429` | `rate_limited` + `retry_after` | Không | `rate_limited` (không ghi failure) |
| Đúng mật khẩu, account trong campaign | `202` | `mfa_required` + `challenge_id` | Không (chờ OTP) | `mfa_required` |
| Đúng mật khẩu, không bị gate | `200` | `authenticated` + `session_token` | Có (TTL 300s) | `success` |
| OTP đúng (`246810`) | `200` | `authenticated` + `session_token` | Có (TTL 300s) | `mfa_passed` |
| OTP sai | `401` | `invalid_otp` + `remaining_attempts` | Không | `mfa_failed` |
| Challenge hết hạn / hết lượt / không tồn tại | `401` / `401` / `404` | `challenge_expired` / `challenge_exhausted` / `challenge_not_found` | Không | — |
| Token hợp lệ | `200` | `ok` + `account`, `expires_in` | — | — |
| Token bị thu hồi / hết hạn | `401` | `invalid_session` | — | (đã có `session_revoked` khi thu hồi) |

**Nguyên tắc phòng thủ của Blue Team:**

- **Không khóa cứng tài khoản:** gate bằng `202` + MFA (có đường thoát cho người dùng thật), không dùng `401`/`429` để khoá account; `202` không tiết lộ mật khẩu đúng hay sai cho kẻ tấn công.
- **Thu hồi phiên là phản ứng mạnh:** campaign `sprayed_password_used` hoặc `success_burst` (risk 95) → mọi session cũ của account bị xoá; kẻ tấn công giữ token cũ cũng không dùng được (`/api/me` → 401).
- **Chống brute challenge:** OTP chỉ 3 lượt, TTL 90 giây, mỗi challenge dùng 1 lần rồi xoá.
- **Throttle theo nguồn:** 429 chỉ áp cho IP đang lạm dụng; IP khác vẫn đăng nhập bình thường; request bị 429 không bị tính là failure (không "tự bắn vào chân").
- **Chống lockout poisoning nhờ real-tag binding (phối hợp Detection):** mật khẩu sai không bao giờ làm account thật bị flag; chỉ ai sở hữu đúng mật khẩu đang bị spray mới bị gate.
- **Sticky flag TTL 30 phút:** account bị flag vẫn bị gate qua các lần thử lại trong 30 phút (vượt wait-out 61 giây của v1).
- **Trung thực dữ liệu:** user không tồn tại vẫn băm PBKDF2 để thời gian phản hồi tương đương (giảm enumeration qua timing).

### 4.4. Đầu ra & kiểm chứng

- Luồng auth + response hoàn chỉnh trong `demo_lab.py`; phối hợp Võ Nhật Nguyên nối vào `demo_server.py` (`/api/login`, `/api/verify_otp`, `/api/me`), và Nguyễn Đức Minh Nghĩa lấy stats/events/signals cho dashboard.
- Kỳ vọng kiểm chứng được trên từng act: `spray` v2 → `202` không có `session_token`; `brute` v2 → lần 6 `429`, victim `202`; `poison` v2 → `200` cho cả 2 phase; `waitout` v2 → `202` sau 61s, `200` sau +1801s; `stuff` v2 → 4 token cũ `/api/me` trả `401`, account thứ 5 `202`.

---

## 5. Võ Nhật Nguyên — Backend & Infrastructure

### 5.1. Làm gì trong dự án

- Xây **web service backend** bằng thư viện chuẩn Python (`demo_server.py`): phục vụ dashboard tĩnh + toàn bộ API lab, chạy được cả local và Render.
- Đóng gói & cấu hình **hạ tầng deploy**: `render.yaml`, `requirements.txt`, `.python-version`, `.gitignore`; tạo/xác minh repo GitHub `Techssss/spraytag-demo`, hướng dẫn Render Blueprint.
- Gia cố server cho demo thực tế: CORS, chặn path traversal, giới hạn body, ẩn traceback socket noise, cờ môi trường.

### 5.2. Chỗ nào (file / hàm / dòng)

| Việc | File | Vị trí | Ghi chú |
| --- | --- | --- | --- |
| Hằng số | `demo_server.py` | L23–38 | `ROOT`, `WEBROOT`, `MAX_BODY=16*1024`, `ALLOW_SOURCE_HEADER` (đọc `DEMO_ALLOW_SOURCE_HEADER`), bảng `MIME` |
| Server đa luồng | `demo_server.py` | `DemoHTTPServer` L41–54 | `ThreadingHTTPServer`, `daemon_threads=True`, `allow_reuse_address=True`; `handle_error` L49 bỏ qua `ConnectionResetError`/`ConnectionAbortedError`/`BrokenPipeError` cho log Render gọn |
| Handler | `demo_server.py` | `Handler` L57–246 | `protocol_version="HTTP/1.1"`, `log_message` L62 (chỉ log khi `DEMO_VERBOSE=1`) |
| CORS / bảo mật header | `demo_server.py` | `_cors` L66–74 | `Access-Control-Allow-Origin: *`, methods, headers (`Content-Type, Authorization, X-Demo-Source`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` |
| Ghi/đọc response | `demo_server.py` | `_send_bytes` L76, `_send_json` L87, `_error` L91 | `Cache-Control: no-store` cho API; `HEAD` không ghi body |
| Đọc JSON | `demo_server.py` | `_read_json` L94–108 | Body > 16 KB → `close_connection=True` + `ValueError` (trả `400`); JSON lỗi / không phải object → `400` |
| Nguồn mô phỏng | `demo_server.py` | `_source` L110–117 | Ưu tiên `body.source`, rồi header `X-Demo-Source` (nếu bật); khớp `SOURCE_RE` → `simulated=True`; không có → IP kết nối thật (`simulated=False`) |
| `OPTIONS` / `HEAD` | `demo_server.py` | `do_OPTIONS` L120 (`204`), `do_HEAD` L126 | — |
| `GET` routes | `demo_server.py` | `do_GET` L129–157 | `/healthz`, `/api/healthz` L131; `/api/state` L134; `/api/me` L137 (Bearer token); `/api/config` L143; `/api/*` lạ → `404`; còn lại → static |
| `POST` routes | `demo_server.py` | `do_POST` L159–217 | `/api/login` L169; `/api/verify_otp` L180; `/api/reset` L186; `/api/mode` L190 (chỉ `v1`/`v2`); `/api/advance` L197; `/api/label` L205; `/api/prepare` L208; lỗi → `400`/`404`/`500` |
| Static + SPA fallback | `demo_server.py` | `_serve_static` L220–246 | Chuẩn hoá path, chặn `..` và `resolve().relative_to(WEBROOT)` (path traversal → 404); file không tồn tại → trả `index.html`; MIME + cache (`no-cache` cho html, `max-age=60` cho asset) |
| Khởi động | `demo_server.py` | `main` L248–272 | `HOST` (mặc định `0.0.0.0`), `PORT` (mặc định `8000`, lỗi → 8000), `DEMO_MODE` (mặc định `v2`), tạo `DemoLab(mode=mode)` + `DemoHTTPServer`, `serve_forever()` |
| Blueprint Render | `render.yaml` | 15 dòng | `type: web`, `name: spraytag-demo`, `runtime: python`, `plan: free`, `region: singapore`, `buildCommand: pip install -r requirements.txt`, `startCommand: python demo_server.py`, `healthCheckPath: /healthz`, `autoDeploy: true`, env `PYTHON_VERSION=3.11`, `DEMO_MODE=v2` |
| Không phụ thuộc ngoài | `requirements.txt` | 2 dòng comment | Demo dùng stdlib; file tồn tại để Render có bước build chuẩn |
| Pin phiên bản Python | `.python-version` | — | `3.11` |
| Loại file rác | `.gitignore` | — | `__pycache__/`, `*.py[cod]`, `*.log`, `*.pid`, `.env`, `.venv/`, `venv/` |
| Hướng dẫn deploy | `README.md` | mục "Deploy lên Render (free)" | Cách 1 Blueprint, Cách 2 Web Service thủ công, lưu ý free tier |

### 5.3. Hợp đồng API (cho người khác gọi)

| Method | Endpoint | Body / Header | Trả về |
| --- | --- | --- | --- |
| `GET` | `/healthz`, `/api/healthz` | — | `200 {"status":"ok","mode":...}` (Render health check) |
| `GET` | `/api/state` | — | Toàn bộ state lab (stats, events, campaigns, signals, users, config) |
| `GET` | `/api/me` | `Authorization: Bearer <token>` | `200` session còn sống / `401 invalid_session` |
| `GET` | `/api/config` | — | target, users, mode, OTP hint |
| `POST` | `/api/login` | `{username, password, source?, surface?}` + optional `X-Demo-Source` | `200`/`202`/`401`/`429`/`400` |
| `POST` | `/api/verify_otp` | `{challenge_id, code}` | `200` + session / `401` / `404` |
| `POST` | `/api/reset` | `{mode}` | State lab mới |
| `POST` | `/api/mode` | `{mode}` — `"v1"` hoặc `"v2"` | State sau khi đổi mode |
| `POST` | `/api/advance` | `{seconds}` | `{clock, advanced}` |
| `POST` | `/api/label` | `{label}` | State |
| `POST` | `/api/prepare` | `{scenario}` — `"stuff"`, `"spray"`, `"restore-passwords"` | State |
| `OPTIONS` | `*` | — | `204` + CORS headers |

### 5.4. Biến môi trường

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `PORT` | `8000` (Render tự cấp) | Cổng lắng nghe |
| `HOST` | `0.0.0.0` | Địa chỉ bind |
| `DEMO_MODE` | `v2` | Detector khởi động (`v1` hoặc `v2`) |
| `DEMO_VERBOSE` | `0` | `1` → in access log từng request ra stderr |
| `DEMO_ALLOW_SOURCE_HEADER` | `1` | `0` → tắt header `X-Demo-Source`, chỉ nhận `source` trong body |

### 5.5. Vận hành & deploy

- Chạy local: `python demo_server.py` → mở `http://127.0.0.1:8000`; kiểm tra health: `GET /healthz`.
- Render: **New → Blueprint** → chọn repo `Techssss/spraytag-demo` → **Apply** (repo chỉ chứa thư mục demo nên không cần Root Directory; `render.yaml` đã cấu hình sẵn). Nếu làm thủ công: Runtime Python, Build `pip install -r requirements.txt`, Start `python demo_server.py`, Health Check `/healthz`, env `PYTHON_VERSION=3.11`, `DEMO_MODE=v2`.
- Lưu ý free tier: service ngủ sau ~15 phút không có request (request đầu tiên đánh thức, có thể chậm); state nằm trong RAM → restart/ngủ là mất state, lab về mặc định.
- Bàn giao: service truy cập được từ trình duyệt (dashboard) và từ `attack_tool.py` (`--target https://<service>.onrender.com`), log sạch khi client đóng kết nối đột ngột.

---

## 6. Một request đi qua tay ai (end-to-end)

| Bước | Việc | File / hàm (dòng) | Người phụ trách |
| --- | --- | --- | --- |
| 1 | Người trình bày chạy `python attack_tool.py --mode chain --present` | `attack_tool.py` `main` L595, `run_chain` L515 | Trần Trung Nghĩa |
| 2 | Console gửi `POST /api/login` kèm header `X-Demo-Source` | `attack_tool.py` `Api.login` L145, `attempt` L215 | Trần Trung Nghĩa |
| 3 | Server nhận request, đọc JSON, lấy `source` | `demo_server.py` `_read_json` L94, `_source` L110, `do_POST` L159 | Võ Nhật Nguyên |
| 4 | Lab kiểm tra throttle (v2), xác minh PBKDF2 | `demo_lab.py` `login` L247 (throttle L266), `_verify` L121 | Nguyễn Từ Anh Nguyên |
| 5 | Sai → `detector.record_failure(..., password=...)`; đúng → `detector.record_success(...)` | `demo_lab.py` L285–306 → `detector.py` L32 / `detector_v2.py` L225, L241 | Nguyễn Đức Minh Nghĩa (engine) + Nguyễn Từ Anh Nguyên (gọi đúng chỗ) |
| 6 | Detector tính campaign / flag / armed / fanout / revoke_accounts | `detector_v2.py` `_observe_failure_fingerprint` L152, `record_success` L241, `signals` L273; `detector.py` `signals` L35, `_campaigns` L50 | Nguyễn Đức Minh Nghĩa |
| 7 | Lab quyết định response: thu hồi phiên, tạo challenge `202` hoặc cấp session `200`; ghi event | `demo_lab.py` `_check_campaigns` L212, `_revoke_sessions` L185, `login` L310–371 | Nguyễn Từ Anh Nguyên |
| 8 | Server trả JSON + status; dashboard poll `/api/state` 0.8s | `demo_server.py` `_send_json` L87, `do_GET` L134; `web/app.js` `refresh` L226, `render` L195 | Võ Nhật Nguyên (API) + Nguyễn Đức Minh Nghĩa (dashboard) |
| 9 | Console in status/latency, đọc state in campaign/fingerprint, kết luận verdict; kiểm tra token cũ qua `/api/me` | `attack_tool.py` `attempt` L215, `telemetry` L245, `verdict` L282; `me` L154 | Trần Trung Nghĩa |
| 10 | Kiểm chứng kết quả bằng bộ benchmark / test hồi quy | `../distributed-spray-research/experiments.py`, `results.json`, `poc_http.py`; bộ 55 check HTTP local | Nguyễn Thái Nguyên |
| 11 | Triển khai: Render đọc `render.yaml`, health check `/healthz`, chạy `python demo_server.py` | `render.yaml`, `demo_server.py` `main` L248, `/healthz` L131 | Võ Nhật Nguyên |

---

## 7. Ai làm gì trong 5 act của `chain`

| Act | Lệnh / mode | Kết quả kỳ vọng | Ai chạy | Ai giải thích cơ chế |
| --- | --- | --- | --- | --- |
| 1 | `v1 spray` (`run_spray`, `--defense v1`) | `200` BYPASSED — victim nhận session | Trần Trung Nghĩa | Nguyễn Đức Minh Nghĩa: 2 IP không đủ component ≥ 3 IP, 2 IP không chia sẻ account → 0 cạnh → 0 campaign |
| 2 | `v1 poison` (`run_poison`, `--defense v1`) | `202` VICTIM LOCKED OUT | Trần Trung Nghĩa | Nguyễn Đức Minh Nghĩa: 3 IP × 3 target (2 giả + `user01`) → campaign risk 62; Nguyễn Từ Anh Nguyên: gate `202` + challenge dù kẻ tấn công không biết mật khẩu |
| 3 | `v2 spray` (`run_spray`, `--defense v2`) | `202` BLOCKED — MFA REQUIRED | Trần Trung Nghĩa | Nguyễn Đức Minh Nghĩa: fp `Summer2026!` armed (≥ 1) + fanout (≥ 3) → `user01` login đúng bằng fp đó → `sprayed_password_used` risk 95; Nguyễn Từ Anh Nguyên: `202`, chưa cấp session |
| 4 | `v2 poison` (`run_poison`, `--defense v2`) | Phase 1 `200`; phase 2 `200` POISON-PROOF | Trần Trung Nghĩa | Nguyễn Đức Minh Nghĩa: phase 1 mỗi mật khẩu sai 1 account → không flag; phase 2 cùng fp sai trên 3 account → chỉ fanout alert, không trùng real tag; Nguyễn Từ Anh Nguyên: victim vẫn đăng nhập `200` |
| 5 | `v2 stuff` (`run_stuff`, `--defense v2`) | 4 phiên `200` → bị thu hồi; acc thứ 5 `202` CAUGHT; 4 token cũ `401` | Trần Trung Nghĩa | Nguyễn Đức Minh Nghĩa: `fresh=5`, `sources=5` trong 10 phút → `success_burst(5 accounts)` risk 95; Nguyễn Từ Anh Nguyên: revoke 4 session cũ + `202` cho acc thứ 5; Nguyễn Thái Nguyên: đối chiếu kết quả benchmark `v2_credential_stuffing_success_burst` |

Tổng kết cuối `chain`: cả 5 dòng đều ✓; câu chốt: *"v1 bị bypass 2 lần; SprayTag v2 chặn cùng những đòn đó và thu hồi được phiên đã cấp."*

---

## 8. Ma trận file — người phụ trách

| File / nhóm file | Phụ trách chính | Phối hợp / ghi chú |
| --- | --- | --- |
| `detector.py` | Nguyễn Đức Minh Nghĩa (giữ nguyên bản gốc) | Baseline v1; không sửa |
| `detector_v2.py` | Nguyễn Đức Minh Nghĩa | Trần Trung Nghĩa thử đòn, Nguyễn Thái Nguyên benchmark |
| `web/index.html`, `web/style.css`, `web/app.js`, `web/favicon.svg` | Nguyễn Đức Minh Nghĩa | Võ Nhật Nguyên cung cấp API `/api/state`, `/api/mode`, `/api/advance`, `/api/reset` |
| `attack_tool.py` | Trần Trung Nghĩa | Nguyễn Thái Nguyên kiểm chứng kết quả; Võ Nhật Nguyên đảm bảo endpoint |
| `DEMO_SCRIPT.md` (phần act/lệnh) | Trần Trung Nghĩa | Nguyễn Đức Minh Nghĩa tổng hợp kịch bản; cả nhóm rà soát Q&A |
| `demo_lab.py` — auth, session, OTP, revoke, `_check_campaigns`, `prepare` | Nguyễn Từ Anh Nguyên | Nguyễn Đức Minh Nghĩa định nghĩa signals; Võ Nhật Nguyên gọi từ server; Nguyễn Đức Minh Nghĩa đọc state cho dashboard |
| `demo_lab.py` — `SimClock`, `demo_users`, `state_unlocked` (contract dữ liệu) | Nguyễn Từ Anh Nguyên + Võ Nhật Nguyên | Nguyễn Đức Minh Nghĩa tiêu thụ field cho dashboard; Trần Trung Nghĩa đọc field cho telemetry |
| `demo_server.py` | Võ Nhật Nguyên | Tất cả endpoint đi qua đây |
| `render.yaml`, `requirements.txt`, `.python-version`, `.gitignore` | Võ Nhật Nguyên | Repo GitHub `Techssss/spraytag-demo`, Render Blueprint |
| `README.md` (deploy, tổng quan, API, bảng so sánh) | Nguyễn Đức Minh Nghĩa tổng hợp | Võ Nhật Nguyên (deploy), Trần Trung Nghĩa (attack console), Nguyễn Thái Nguyên (bảng so sánh) |
| `HOW_IT_WORKS.md`, `TEAM_ROLES.md`, `ROLE_DETAILS.md` | Nguyễn Đức Minh Nghĩa tổng hợp | Cả nhóm rà soát phần vai trò của mình |
| `docs/preview-v1.png`, `docs/preview-v2.png` | Nguyễn Đức Minh Nghĩa | Ảnh dashboard thật |
| `../distributed-spray-research/experiments.py`, `lab_v2.py`, `results.json`, `run.log`, `poc_http.py`, `poc_http_results.json` | Nguyễn Thái Nguyên | Trần Trung Nghĩa (kịch bản tấn công), Nguyễn Đức Minh Nghĩa (`detector_v2.py` gốc nghiên cứu), Nguyễn Từ Anh Nguyên (logic response trong `LabV2`) |
| `../distributed-spray-research/REPORT.md` | Nguyễn Thái Nguyên tổng hợp số liệu | Cả nhóm đóng góp nội dung theo phần; không nằm trong repo demo |
| `../distributed-spray-research/reference-ips/` | Không ai sửa | Bản clone repo gốc để đối chiếu, giữ nguyên trạng |

---

## 9. Ghi chú phạm vi & file không nằm trong repo

- `ROLE_DETAILS.md` (file này) là bản mô tả chi tiết, đang để **untracked** theo yêu cầu — chưa commit, chưa push. Bản tóm tắt đã commit trước đó là `TEAM_ROLES.md` (commit `e59d718`).
- Artifact nghiên cứu (`experiments.py`, `lab_v2.py`, `results.json`, `poc_http*`, `REPORT.md`, `reference-ips/`) nằm ở `../distributed-spray-research/`, **không** nằm trong repo GitHub `spraytag-demo`.
- Bộ 55 kiểm tra HTTP dùng để kiểm chứng demo chạy local trong thư mục tạm, **không** có trong repo demo; nếu nhóm muốn giữ làm regression test lâu dài thì nên đưa vào repo (hiện repo chỉ có code + tài liệu).
- Repo gốc `Techssss/distributed-spray-ips` và bản clone `../distributed-spray-research/reference-ips/` không bị sửa.
