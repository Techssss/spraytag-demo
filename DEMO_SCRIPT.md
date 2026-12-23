# DEMO SCRIPT — SprayTag Lab (khoảng 8–10 phút)

Tài liệu cho người trình bày. Mọi lệnh chạy từ thư mục `spraytag-demo/`.
Toàn bộ account/mật khẩu/IP đều là dữ liệu giả trong lab.

---

## 0. Trước giờ G (làm trước 10 phút)

- [ ] Deploy Render đã xanh; mở sẵn `https://<tên-service>.onrender.com` trên trình duyệt, **để tab đó hiển thị**.
- [ ] Đánh thức service và làm nóng lab:
  ```powershell
  $LAB = "https://<tên-service>.onrender.com"     # local: $LAB = "http://127.0.0.1:8000"
  python attack_tool.py --target $LAB --mode recon
  ```
  Nếu vừa mở tab mà dashboard trống/đang quay, chờ 30–60 giây (free tier cold start) rồi bấm F5; chạy lại `recon` lần nữa.
- [ ] Bấm **Reset lab** trên dashboard để bắt đầu sạch (về `SprayTag v2`).
- [ ] Mở terminal cạnh trình duyệt (hoặc chia đôi màn hình: **trái = terminal, phải = dashboard**). Terminal nên rộng ≥ 120 cột, font ≥ 14, nền tối, dùng Windows Terminal để có màu.
- [ ] Chạy thử `python attack_tool.py --target $LAB --mode recon` để chắc chắn kết nối OK, rồi **Reset lab** lại.
- [ ] Chuẩn bị sẵn kịch bản dự phòng: `python demo_server.py` chạy local ở terminal khác + `$LAB = "http://127.0.0.1:8000"` (nếu mạng phòng thi / Render có vấn đề).
- [ ] Tắt thông báo desktop, tắt tab thừa. Không mở hai máy cùng bấm Reset vào một URL (chung state).

> **Mẹo trình bày:** trong lúc chạy `--present`, attack console tự reset lab trước mỗi act. Bạn chỉ cần canh dashboard và bấm Enter khi nói xong ý. Trên Render nên thêm `--delay 0.4` để từng dòng chạy chậm, kịp chỉ tay lên màn hình.

---

## 1. Mở đầu (khoảng 45 giây)

**Lời thoại:**

> "Repo gốc là một hệ thống IPS chống distributed password spraying: dùng đồ thị IP–account trong cửa sổ 60 giây, đủ điều kiện thì bắt người dùng nhập TOTP. Nhóm em red-team chính implementation gốc và tìm ra 13 kịch bản bypass; đồng thời đề xuất hướng phòng thủ mới **SprayTag** — chuyển trọng tâm từ *topology nguồn* sang *credential và identity*. Đây là demo live: bên trái là red-team console, bên phải là dashboard của lab giả lập. Tất cả tài khoản, mật khẩu, IP đều là giả. Lab đang chạy trên Render, hai chế độ phòng thủ: **Legacy v1** là code gốc, **SprayTag v2** là prototype mới."

Chỉ nhanh vào dashboard: 7 account giả, `user01` là nạn nhân; thanh trên có nút chuyển v1/v2, +60s/+30m và Reset.

---

## 2. Kịch bản chính — 5 act (khoảng 6–7 phút)

Chạy một lần duy nhất:

```powershell
python attack_tool.py --target $LAB --mode chain --present --delay 0.4
```

Console in banner, hỏi `Press Enter to start the demo...` → bấm Enter khi bắt đầu nói về Act 1.

### ACT 1/5 — Password spray trên Legacy v1 (`BYPASSED`, HTTP 200) — ~60 giây

**Lệnh tự chạy:** `--mode spray --defense v1` · 7 request: `user02..user07` sai, `user01` đúng.

**Lời thoại:**

> "Kịch bản kinh điển: một mật khẩu ứng viên `Summer2026!` rò rỉ từ đâu đó, thử lần lượt 7 tài khoản. Kẻ tấn công chỉ dùng **2 IP** xoay vòng. Sáu lần đầu sai → 401. Lần thứ 7 trúng `user01` → **200, session được cấp luôn, không có MFA**."

Chỉ dashboard: verdict đỏ **BYPASSED**, scenario "Password spray", metrics Failures 6 / Successes 1 / Campaigns 0, event stream đầy đủ 7 dòng có tag `SIM`.

> "Vì sao v1 mù? Điều kiện đồ thị là component phải có **≥ 3 IP**, và chỉ nối cạnh khi hai IP cùng nhắm **≥ 2 account**. Ở đây chỉ có 2 IP, hơn nữa hai IP nhắm các account rời nhau — không có cạnh nào, không có campaign. Hai bộ đếm `ip_threshold` / `account_threshold` của v1 chỉ để hiển thị chứ không chặn."

Bấm Enter sang Act 2.

### ACT 2/5 — Lockout poisoning trên Legacy v1 (`VICTIM LOCKED OUT`, HTTP 202) — ~75 giây

**Lệnh tự chạy:** `--mode poison --defense v1` · 7 failure từ 3 IP với `user01` + 2 username giả `acctX`, `acctY`; sau đó victim đăng nhập đúng.

**Lời thoại:**

> "Đòn thứ hai không cần biết mật khẩu thật. Kẻ tấn công gửi 7 lần sai từ 3 IP, dùng 2 username giả `acctX`, `acctY` trộn với `user01`. Lần này đồ thị đủ điều kiện: 3 IP, mỗi cặp IP chia sẻ ít nhất 2 account → **campaign risk 52** xuất hiện. Ngay sau đó, chính chủ `user01` đăng nhập bằng mật khẩu đúng `Summer2026!` → **202 MFA required**."

Chỉ dashboard: verdict đỏ **VICTIM LOCKED OUT**, campaign `risk=52`, targets `acctX, acctY, user01`, Failures 7 / Campaigns 1 / Sessions 0.

> "Đây là lockout poisoning: 7 request rẻ tiền khóa được nạn nhân. Nếu kẻ tấn công cứ 30 giây refresh campaign một lần thì nạn nhân bị khóa vĩnh viễn — và nếu tài khoản chưa bật TOTP khả dụng thì coi như mất tài khoản."

Bấm Enter sang Act 3.

### ACT 3/5 — Cũng password spray đó, nhưng bật SprayTag v2 (`BLOCKED — MFA REQUIRED`, HTTP 202) — ~75 giây

**Lệnh tự chạy:** `--mode spray --defense v2` · đúng kịch bản Act 1 (2 IP, 1 mật khẩu, `user01` cuối).

**Lời thoại:**

> "Giờ bật SprayTag v2 và lặp lại y hệt đòn vừa rồi. Sáu lần sai ở `user02..user07` không chỉ là 401 — mỗi lần, hệ thống tính `HMAC_K(password)` và **arm** fingerprint của `Summer2026!` trong 24 giờ. Đến lần thứ 7, khi chính mật khẩu đó đăng nhập thành công vào `user01` → hệ thống thấy đây là mật khẩu vừa bị spray → **202, buộc MFA, không cấp session**. Không phụ thuộc số IP, không phụ thuộc cửa sổ 60 giây."

Chỉ dashboard: verdict xanh **BLOCKED — MFA REQUIRED**, scenario đổi sang SprayTag v2; **Armed fingerprints 1**, Fanout alert 1, campaign `risk 95`, `user01=sprayed_password_used`; account `user01` bị flag 30m; Sessions 0.

> "Điểm mấu chốt: bằng chứng nằm ở *mật khẩu*, không nằm ở *IP*. Đổi bao nhiêu IP, chậm bao nhiêu giây cũng không giúp được, vì mật khẩu vẫn là một."

Bấm Enter sang Act 4.

### ACT 4/5 — Lockout poisoning trên SprayTag v2 (`POISONING FAILED — VICTIM OK`) — ~75 giây

**Lệnh tự chạy:** `--mode poison --defense v2`, gồm 2 phase:

1. Phase 1: 7 failure với **mật khẩu khác nhau** trên `user01`, `acctX`, `acctY` → victim đăng nhập đúng → **200** (không có campaign).
2. Phase 2 (tự reset lab): cùng một mật khẩu **sai** `Poison2026!` cho cả `user01`, `acctX`, `acctY` → fanout alert xuất hiện, nhưng victim đăng nhập đúng → vẫn **200**.

**Lời thoại:**

> "Đòn poisoning ở Act 2 giờ chạy lại trên v2. Phase 1: mỗi lần một mật khẩu sai khác nhau — không fingerprint nào trùng mật khẩu thật của `user01`, nên victim đăng nhập bình thường. Phase 2 khó hơn: kẻ tấn công cố tình spray *cùng một mật khẩu sai* vào cả `user01` lẫn 2 username giả để ép fanout. Hệ thống có cảnh báo fanout — nhưng vì mật khẩu bị spray **không phải** mật khẩu thật của `user01`, nó không khóa nạn nhân."

Chỉ dashboard: verdict **POISONING FAILED — VICTIM OK**; Campaigns 0; Fingerprint intel: tracked 1, **fanout alert 1**, armed 0; user01 vẫn có session.

> "Đây là **real-tag binding**: chỉ tài khoản sở hữu đúng mật khẩu đang bị spray mới bị gate. Spray mật khẩu sai thì chỉ tạo cảnh báo, không biến thành vũ khí khóa tài khoản. Đúng lỗ hổng đã hạ v1 ở Act 2."

Bấm Enter sang Act 5.

### ACT 5/5 — Credential stuffing trên SprayTag v2 (`STUFFING CAUGHT`, HTTP 202 + thu hồi phiên) — ~75 giây

**Lệnh tự chạy:** `--mode stuff --defense v2` · `prepare("stuff")` đặt `user02..user06` dùng chung mật khẩu rò rỉ `Leaked#2026`; 5 lần đăng nhập thành công từ 5 IP khác nhau; sau đó tool kiểm tra lại các session cũ qua `/api/me`.

**Lời thoại:**

> "Kịch bản cuối là credential stuffing — chỗ v1 hoàn toàn mù vì không có failure nào. 5 tài khoản dùng chung một mật khẩu rò rỉ, mỗi lần đăng nhập từ một IP khác. Bốn lần đầu thành công bình thường và được cấp session — vì lúc đó chưa có gì bất thường. Đến lần thứ 5, v2 thấy **5 account khác nhau đăng nhập thành công lần đầu từ 5 nguồn trong vài giây** → success-burst: lần thứ 5 bị **202**, đồng thời toàn bộ phiên cấp trước đó bị **thu hồi**. Tool vừa gọi `/api/me` bằng 4 token cũ: cả 4 đều 401."

Chỉ dashboard: verdict xanh **BLOCKED — MFA REQUIRED** cho `user06`; event stream có dòng `REVOKED` (session_revoked), `CAMPAIGN`, 4 `SUCCESS` cũ; campaign `risk 95`, targets `user02..user06`; 5 account bị flag 30m; Active sessions 0; metrics Failures 0 / Successes 4 / MFA gates 1 — "không có một failure nào mà vẫn bắt được".

Console in bảng **DEMO SUMMARY**:

```text
║ ✓ v1  password spray          BYPASSED        200                ║
║ ✓ v1  lockout poisoning       LOCKED          202                ║
║ ✓ v2  password spray          BLOCKED         202                ║
║ ✓ v2  poisoning               POISON-PROOF    200                ║
║ ✓ v2  credential stuffing     CAUGHT          202                ║
```

### Kết (khoảng 45–60 giây)

> "Tóm lại: v1 bị bypass bằng 2 IP, 7 request poisoning và mù với credential stuffing. SprayTag v2 chặn cả ba, không tạo false positive trên các fixture benign trong nghiên cứu, và thu hồi được cả những phiên đã cấp trước khi phát hiện. Nhóm em cũng ghi rõ giới hạn còn mở: first-hit ordering, velocity poisoning, memory exhaustion, quản lý HMAC key và ảnh hưởng NAT của throttle theo IP. Hướng tiếp theo là thêm lớp success-side anomaly và đưa state ra Redis/KMS cho production. Cảm ơn mọi người."

---

## 3. Nếu thiếu giờ — chạy nhanh (~3–4 phút)

```powershell
python attack_tool.py --target $LAB --mode chain --delay 0.15
```

Không dùng `--present`: tool tự chạy 5 act (nghỉ 0.8s giữa các act) và in bảng summary. Người trình bày chỉ nói 1–2 câu cho mỗi verdict, nhấn mạnh Act 1 → Act 3 (v1 bypass → v2 chặn) và Act 5 (stuffing).

---

## 4. Màn bonus (nếu giảng viên muốn xem thêm)

| Lệnh | Kể điều gì |
| --- | --- |
| `python attack_tool.py --target $LAB --mode stuff --defense v1` | **STUFFING SUCCEEDED**: đúng kịch bản Act 5 nhưng trên v1 — 5 phiên sống, 0 cảnh báo, 0 campaign. |
| `python attack_tool.py --target $LAB --mode brute --defense v1` | 5 lần sai cùng IP rồi mật khẩu đúng từ IP khác → **BYPASSED** (v1 không có rate limit, ngưỡng chỉ hiển thị). |
| `python attack_tool.py --target $LAB --mode brute --defense v2` | Lần thứ 6 cùng IP bị **429 trước khi băm PBKDF2**; thêm 1 lần sai từ IP thứ hai đẩy account velocity quá ngưỡng → mật khẩu đúng bị **202**. |
| `python attack_tool.py --target $LAB --mode slow --defense v1` rồi `--defense v2` | Slow spray 10 giây/lần: v1 lọt; v2 bắt bằng fingerprint + account velocity (không reset khi đổi IP). |
| `python attack_tool.py --target $LAB --mode waitout --defense v1` | Nhận 202, tua +61s → **200** (cửa sổ 60s quên hết). |
| `python attack_tool.py --target $LAB --mode waitout --defense v2` | Vẫn **202** sau 61s; flag dính đủ 30 phút (tua +1801s) rồi mới hết. |
| Bấm `+60s` / `+30m` trên dashboard | Tua đồng hồ ảo thủ công: xem flag TTL hết dần, session hết hạn, risk account giảm theo half-life. |
| Bấm đổi `Legacy v1` ↔ `SprayTag v2` trên dashboard | Đổi detector ngay; hai detector giữ state riêng, `Reset lab` xóa cả hai. |
| Gọi OTP đúng (legitimate user) | Sau khi nhận 202, gọi `POST /api/verify_otp` với `{"challenge_id": "...", "code": "246810"}` → 200 + session; dashboard hiện `MFA PASSED`. Nhập sai 3 lần → challenge bị hủy. |

---

## 5. Q&A — câu hỏi thường gặp

**Hỏi: Vì sao trả `202` mà không phải `401`?**
Lab trả `401 invalid_credentials` khi mật khẩu sai. Sau khi xác minh đúng mật khẩu, nếu tài khoản nằm trong một campaign đang hoạt động, lab trả `202 mfa_required` kèm `challenge_id`. Phản hồi này xác nhận bước mật khẩu đã qua. Lab chỉ cấp phiên sau khi OTP hợp lệ.

**Hỏi: Sao không khóa tài khoản luôn cho an toàn?**
Khóa cứng có thể khiến người dùng hợp lệ mất quyền truy cập khi lưu lượng của bên khác kích hoạt cảnh báo. Ở Act 2, nhãn `VICTIM LOCKED OUT` chỉ việc người dùng bị buộc qua MFA. Họ vẫn có thể lấy phiên nếu hoàn tất OTP.

**Hỏi: Thu hồi phiên ở Act 5 khác yêu cầu MFA thế nào?**

`202` giữ lượt đăng nhập hiện tại ở bước chờ OTP. Thu hồi phiên vô hiệu hóa các token đã cấp bằng mật khẩu cho tài khoản liên quan trong chế độ hiện tại. Trong Act 5, bốn token cũ đều trả `401 invalid_session` khi gọi `/api/me`.

**Hỏi: Vì sao trong Act 4 phase 2, hệ thống báo fanout mà nạn nhân vẫn đăng nhập được?**
Vì mật khẩu bị thử không khớp với mật khẩu thật của `user01`. Fanout cảnh báo việc cùng một mật khẩu được thử trên nhiều tài khoản. Trong lớp fingerprint, tín hiệu này chỉ dẫn tới MFA khi có liên kết với mật khẩu thật của tài khoản. Các lớp khác, như account velocity, có thể yêu cầu MFA theo tín hiệu riêng.

**Hỏi: Nếu kẻ tấn công đoán đúng mật khẩu ngay lần đầu tiên, chưa từng fail ở đâu?**
Đó là giới hạn **first-hit ordering** — v2 không thấy failure nào nên không arm fingerprint → `200`. Nhóm em ghi rõ trong báo cáo; cần lớp success-side anomaly (baseline thiết bị/IP/giờ đăng nhập) cho hướng tiếp theo.

**Hỏi: Velocity poisoning có làm khóa oan người dùng không?**
Có, ở mức trade-off: 6 lần sai trên một account từ 2 IP vẫn đẩy velocity qua ngưỡng → nạn nhân nhận `202`. Đây là lựa chọn availability-vs-security đã phân tích trong REPORT.md; giảm thiểu bằng MFA fallback và phân tầng phản ứng.

**Hỏi: HMAC key để ở đâu? Có lộ mật khẩu không?**
Detector không lưu plaintext, chỉ giữ fingerprint `HMAC_K(password)` (key cố định trong demo). Production: key trong KMS/HSM, xoay theo epoch; server auth vẫn băm PBKDF2 như thường (demo dùng 12k vòng cho nhanh, production 200k+).

**Hỏi: Vì sao source IP ghi `10.x` mà request thật đến từ một máy?**
Demo chạy trên một máy/Render nên IP nguồn được mô phỏng qua header `X-Demo-Source` (hoặc field `source` trong body); dashboard gắn tag `SIM`. Detector xử lý chuỗi source y như IP thật; ở nghiên cứu, PoC HTTP thật dùng `127.0.0.x` loopback.

**Hỏi: Vì sao gọi là "distributed spray" mà demo chỉ có 2 IP?**
Chính vì v1 chỉ cần 2 IP là đủ bypass — đó là phát hiện F1 trong báo cáo. Các kịch bản botnet 1 IP/lượt, overlap-1 chain, deque flush, complexity bomb đã kiểm chứng trong `experiments.py` (xem REPORT.md) và không đưa hết lên demo cho gọn.

**Hỏi: False positive trên người dùng bình thường?**
Nghiên cứu chạy 3 fixture benign (`shared_workstations`, `shared_gateway`, `control_disjoint`) — v2 cho 0 campaign, hết false positive đã biết của v1 trên `shared_workstations`. Giới hạn còn lại: NAT dùng chung có thể gặp 429 oan và success-burst có thể bắt nhầm nhóm dùng chung mật khẩu tạm.

**Hỏi: Dữ liệu lưu ở đâu? Restart có mất không?**
Toàn bộ in-memory trong một process; restart/sleep trên Render là mất, lab về mặc định. Đây là demo học thuật, chưa phải production.

---

## 6. Xử lý sự cố nhanh

| Hiện tượng | Cách xử lý |
| --- | --- |
| Dashboard trắng / quay hoài, `recon` báo cannot reach | Free tier đang ngủ: chờ 30–60s, F5, chạy lại `recon`. Nếu vẫn lỗi, chuyển sang chạy local (`python demo_server.py`, `$LAB = "http://127.0.0.1:8000"`). |
| Console in `refusing non-lab target` | Target phải là `*.onrender.com` hoặc localhost/127.0.0.1. URL Render có thể viết không cần `https://`. Domain riêng/LAN: thêm `--allow-remote` và chỉ trỏ vào lab của mình. |
| Ký tự khung bị lỗi / không màu | Dùng Windows Terminal; hoặc thêm `--no-color` để dùng bản chữ thuần. Tool đã tự đặt stdout UTF-8. |
| Bấm Enter trong `--present` không thấy gì | Console đang ở cuối output; cuộn xuống hoặc nhấn Enter. Trong PowerShell, `input()` hoạt động bình thường. |
| State trên dashboard bị lệch (ai đó bấm nhầm) | Bấm **Reset lab** hoặc chạy `python attack_tool.py --target $LAB --mode recon` — mỗi act của tool cũng tự reset trước khi chạy. |
| Render báo deploy fail | Xem log Build: kiểm tra repo có đủ `demo_server.py`, `demo_lab.py`, `detector.py`, `detector_v2.py`, `web/`, `requirements.txt`, `render.yaml`; dùng cách 2 (Web Service thủ công) với đúng Build/Start command. |
| `python` không nhận trong PowerShell | Thử `py -3 attack_tool.py ...` hoặc dùng Anaconda Prompt / Windows Terminal. |
| Máy chiếu độ phân giải thấp (1366×768) | Thu nhỏ trình duyệt còn 80–90%; dashboard đã responsive: dưới 980px về 1 cột, metrics còn 4 cột. Terminal đặt font 12–13 cho vừa đủ 5–7 dòng mỗi act. |
