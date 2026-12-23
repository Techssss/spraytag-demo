# Phân tích các kịch bản tấn công trên Legacy v1

Tài liệu này mô tả riêng phần traffic tấn công được tạo cho Legacy v1 trong
`attack_tool.py`. Các tài khoản và mật khẩu đều là dữ liệu giả lập của lab.

Attack tool hiện không gửi IP trong body hoặc header. Các IP minh họa trong các
bảng dưới đây mô tả các kết nối cần có trong kịch bản. Khi chạy thật, dùng
`proxy.txt` được attack tool tự đọc khi chạy trên URL public để mỗi request đi
qua IP proxy thật. Kịch bản brute force cố định proxy đầu tiên để giữ một IP.

## Cách chạy chung

Khởi động server:

```powershell
python demo_server.py
```

Mỗi kịch bản chạy trong terminal khác:

```powershell
python attack_tool.py --target http://127.0.0.1:8000 --mode <mode> --defense v1
```

`--defense v1` làm lab reset về trạng thái Legacy v1 trước khi phát traffic.
Các IP như `10.20.0.10` là IP mô phỏng được gửi trong request để tạo
ra topology tấn công có thể tái lập.

## 1. Password spraying

Lệnh:

```powershell
python attack_tool.py --target http://127.0.0.1:8000 --mode spray --defense v1
```

Chuỗi request:

| Thứ tự | IP | Account | Password | Kết quả xác thực |
|---:|---|---|---|---|
| 1 | `10.20.0.10` | `minhquan02` | `Summer2026!` | sai |
| 2 | `10.20.0.11` | `hoangnam03` | `Summer2026!` | sai |
| 3 | `10.20.0.10` | `thuyduong04` | `Summer2026!` | sai |
| 4 | `10.20.0.11` | `quocbao05` | `Summer2026!` | sai |
| 5 | `10.20.0.10` | `ngocanh06` | `Summer2026!` | sai |
| 6 | `10.20.0.11` | `vietlong07` | `Summer2026!` | sai |
| 7 | `10.20.0.10` | `xuanphong01` | `Summer2026!` | đúng |

Mục tiêu của attack là tìm account dùng password ứng viên bằng cách thử cùng
một password trên nhiều account. Victim `xuanphong01` luôn được thử cuối để quan sát
kết quả sau khi các account khác đã nhận password đó.

## 2. Brute force một account

Lệnh:

```powershell
python attack_tool.py --target http://127.0.0.1:8000 --mode brute --defense v1
```

Chuỗi request nhắm vào `xuanphong01`:

| Giai đoạn | IP | Password | Mục đích |
|---|---|---|---|
| 1 | `10.30.0.1` | `Guess#2026-00` đến `Guess#2026-04` | 5 lần đoán sai liên tiếp |
| 2 | `10.30.0.1` | `Guess#2026-06` | lần sai thứ 6 từ cùng IP |
| 3 | `10.30.0.2` | `Guess#2026-07` | tiếp tục sau khi đổi IP |
| 4 | `10.30.0.3` | `Summer2026!` | thử password đúng từ IP thứ ba |

Mục tiêu của attack là thử nhiều password trên một account, sau đó đổi IP
trước khi gửi password đúng.

## 3. Low-and-slow spraying

Lệnh:

```powershell
python attack_tool.py --target http://127.0.0.1:8000 --mode slow --defense v1
```

Chuỗi request:

| Thứ tự | IP | Account | Password | Sau request |
|---:|---|---|---|---|
| 1 | `10.40.0.10` | `minhquan02` | `Summer2026!` | tua đồng hồ 10 giây |
| 2 | `10.40.0.11` | `hoangnam03` | `Summer2026!` | tua đồng hồ 10 giây |
| 3 | `10.40.0.12` | `thuyduong04` | `Summer2026!` | tua đồng hồ 10 giây |
| 4 | `10.40.0.13` | `quocbao05` | `Summer2026!` | tua đồng hồ 10 giây |
| 5 | `10.40.0.50` | `xuanphong01` | `Summer2026!` | kết thúc vòng spray |

Mục tiêu của attack là giữ mật độ request thấp bằng cách giãn các lần thử và
đổi IP giữa các account.

## 4. Lockout poisoning

Lệnh:

```powershell
python attack_tool.py --target http://127.0.0.1:8000 --mode poison --defense v1
```

Bảy request đầu dùng password sai và trộn account thật với username giả:

| Thứ tự | IP | Account | Password |
|---:|---|---|---|
| 1 | `10.60.0.1` | `xuanphong01` | `PoisonA1!` |
| 2 | `10.60.0.1` | `acctX` | `PoisonA2!` |
| 3 | `10.60.0.2` | `xuanphong01` | `PoisonB1!` |
| 4 | `10.60.0.2` | `acctX` | `PoisonB2!` |
| 5 | `10.60.0.2` | `acctY` | `PoisonB3!` |
| 6 | `10.60.0.3` | `acctX` | `PoisonC1!` |
| 7 | `10.60.0.3` | `acctY` | `PoisonC2!` |

Sau đó attack gửi thêm một request hợp lệ:

| IP | Account | Password |
|---|---|---|
| `10.60.0.50` | `xuanphong01` | `Summer2026!` |

Mục tiêu của attack là tạo một tập failure trông giống campaign phân tán, rồi
quan sát trạng thái của victim khi victim dùng password thật.

## 5. Wait-out

Lệnh:

```powershell
python attack_tool.py --target http://127.0.0.1:8000 --mode waitout --defense v1
```

Kịch bản bắt đầu bằng đúng 7 request poisoning ở trên. Tiếp theo:

1. `xuanphong01` đăng nhập bằng `Summer2026!` từ `10.70.0.50`.
2. Đồng hồ mô phỏng tiến lên 61 giây.
3. `xuanphong01` thử lại bằng `Summer2026!` từ `10.70.0.51`.

Mục tiêu của attack là chờ dữ liệu cũ ra khỏi khoảng thời gian theo dõi rồi thử
lại cùng credential.

## 6. Credential stuffing

Lệnh:

```powershell
python attack_tool.py --target http://127.0.0.1:8000 --mode stuff --defense v1
```

Lab trước tiên đặt password chung `Leaked#2026` cho năm account. Sau đó gửi:

| Thứ tự | IP | Account | Password |
|---:|---|---|---|
| 1 | `10.50.0.10` | `minhquan02` | `Leaked#2026` |
| 2 | `10.50.0.11` | `hoangnam03` | `Leaked#2026` |
| 3 | `10.50.0.12` | `thuyduong04` | `Leaked#2026` |
| 4 | `10.50.0.13` | `quocbao05` | `Leaked#2026` |
| 5 | `10.50.0.14` | `ngocanh06` | `Leaked#2026` |

Mục tiêu của attack là sử dụng một credential bị lộ trên nhiều account khác
nhau, mỗi lần từ một IP khác.

## 7. Recon

Lệnh:

```powershell
python attack_tool.py --target http://127.0.0.1:8000 --mode recon
```

`recon` chỉ đọc `/api/state`, danh sách account và cấu hình demo. Nó không gửi
request đăng nhập.

## Tóm tắt

| Mode | Kiểu traffic | Account chính | Đặc điểm |
|---|---|---|---|
| `spray` | một password, nhiều account | `xuanphong01..vietlong07` | victim thử cuối |
| `brute` | nhiều password, một account | `xuanphong01` | đổi IP sau nhiều failure |
| `slow` | một password, nhiều account | `minhquan02..quocbao05`, rồi `xuanphong01` | cách nhau 10 giây |
| `poison` | failure trộn account thật và giả | `xuanphong01`, `acctX`, `acctY` | 3 IP, 7 failure |
| `waitout` | poisoning rồi thử lại | `xuanphong01` | chờ 61 giây |
| `stuff` | một credential đúng, nhiều account | `minhquan02..ngocanh06` | mỗi account một IP |
| `recon` | đọc telemetry | không có login | không tạo attack traffic |

