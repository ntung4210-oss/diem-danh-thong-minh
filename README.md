# Điểm danh thông minh: web điểm danh bằng webcam và ảnh chụp

> **Bản đăng GitHub.** Kho mã này chỉ có mã nguồn và ảnh lớp minh họa (hình vẽ). Không có dữ liệu học sinh, ảnh thật, cơ sở dữ liệu (`diem_danh.db`) hay khóa mã hóa (`secret.key`). Hai file này tự tạo khi chạy phần mềm và đã được `.gitignore` chặn, **không bao giờ đưa chúng lên GitHub**.
>
> Mô hình nhận diện của InsightFace được tải về khi cài đặt (không nằm trong kho mã) và chỉ dùng cho mục đích nghiên cứu phi thương mại. Logo trường không kèm theo: đặt file logo vào thư mục `static/` trên máy của bạn.


Phần mềm này chạy trên **máy tính của giáo viên**. Trình duyệt mở tại `http://127.0.0.1:5000`, và chỉ chính máy đó truy cập được.

## Cách nhanh nhất (Windows): bấm đúp

1. Cài **Python 3.11** từ python.org, **tích ô "Add python.exe to PATH"**.
2. Đặt thư mục `diem_danh` ở chỗ cố định, ví dụ `C:\diem_danh` (không để trong Downloads).
3. Bấm đúp **`CAI_DAT.bat`** (chỉ một lần trên mỗi máy): cài thư viện, tải mô hình AI, tạo tài khoản quản trị.
4. Hằng ngày: bấm đúp **`CHAY_DIEM_DANH.bat`**. Trình duyệt tự mở. Đóng cửa sổ đen để tắt phần mềm.

Mẹo: chuột phải `CHAY_DIEM_DANH.bat` > *Send to* > *Desktop (create shortcut)* để có biểu tượng ngoài màn hình.

**Chuyển sang máy khác:** chép cả thư mục *trừ* `venv`, kèm 2 file `diem_danh.db` và `secret.key`, rồi chạy lại `CAI_DAT.bat` trên máy mới.

## 1. Cài đặt thủ công (một lần)

```bash
python -m venv venv
venv\Scripts\activate          # Windows  (Linux/Mac: source venv/bin/activate)
pip install -r requirements.txt
```

- Nếu `pip install insightface` báo lỗi biên dịch trên Windows, cài **Microsoft C++ Build Tools** rồi chạy lại lệnh trên.
- Lần chạy đầu, InsightFace tự tải bộ mô hình `buffalo_l` (khoảng 300 MB), nên máy cần có mạng.

## 2. Tạo tài khoản

```bash
flask --app app tao-tai-khoan quantri "Nhóm nghiên cứu" --quan-tri
flask --app app tao-tai-khoan coha "Cô Nguyễn Thu Hà"
```

Lệnh sẽ hỏi mật khẩu. Có hai loại tài khoản:

- **Quản trị** (`--quan-tri`): được đăng ký và xóa học sinh.
- **Giáo viên**: được điểm danh, xác nhận và xuất file.

## 3. Chạy

```bash
python app.py
```

Sau đó mở trình duyệt tại http://127.0.0.1:5000.

### Thử giao diện khi chưa có InsightFace (chế độ demo)

```bash
# Windows PowerShell:  $env:DEMO="1"; python seed_demo.py; python app.py
DEMO=1 python seed_demo.py     # tạo lớp 10A1 với 40 học sinh GIẢ và ảnh lớp minh họa ở anh_lop/
DEMO=1 python app.py
```

Đăng nhập bằng `giaovien` / `giaovien123` hoặc `quantri` / `quantri123`, rồi tải ảnh `anh_lop/demo_lop_hoc.jpg` lên. Ở chế độ demo, kết quả nhận diện là **giả lập**. **Thử xong, xóa `diem_danh.db` và `secret.key`** trước khi nhập học sinh thật.

## 4. Cấu trúc

| File | Vai trò |
|---|---|
| `config.py` | Ngưỡng nhận diện, danh sách trạng thái, tên cột và định dạng ngày khi xuất file. **Chỉnh tại đây.** |
| `face_engine.py` | Lõi nhận diện InsightFace (SCRFD + ArcFace), ghép một-một mặt ↔ học sinh, vẽ khung |
| `db.py` | SQLite: users, students (embedding **mã hóa**), sessions, records |
| `app.py` | Flask: đăng nhập, 3 màn hình, xuất file |
| `export.py` | Xuất CSV/Excel theo `config.COT_XUAT` |
| `evaluate.py` | GĐ5: tính Precision/Recall/thời gian từ các buổi đã xác nhận |
| `seed_demo.py` | Tạo dữ liệu giả để thử giao diện |
| `templates/`, `static/` | Giao diện (HTML/CSS/JS, không cần Internet) |

## 5. Bảo vệ dữ liệu

- **Ảnh đăng ký** chỉ được xử lý trong bộ nhớ (RAM) và không bao giờ ghi ra ổ đĩa. Hệ thống chỉ lưu embedding đã mã hóa bằng Fernet (AES-128 + HMAC).
- **Ảnh lớp** đã vẽ khung chỉ nằm trong RAM. Ảnh bị xóa khi giáo viên bấm *Xác nhận*, hoặc sau 30 phút, hoặc khi tắt chương trình.
- **Khóa mã hóa** nằm trong `secret.key`. Hãy **cất riêng khỏi `diem_danh.db`** và không đưa lên Git hay mạng. Mất khóa thì phải đăng ký lại học sinh.
- **Rút khỏi nghiên cứu:** trang Đăng ký có nút *Rút khỏi nghiên cứu*, xóa embedding và mọi bản ghi điểm danh của em đó.
- **Kết thúc đề tài:** xóa `diem_danh.db`, `secret.key` và thư mục `anh_lop/`.

## 6. Đánh giá (giai đoạn 5)

Khi tạo buổi, chọn **Điều kiện thử nghiệm**. Sau khi xác nhận, chạy:

```bash
python evaluate.py --csv du_lieu_thuc_nghiem/ket_qua.csv
```

Script so **gợi ý của máy** (lưu trước khi giáo viên sửa) với **trạng thái cuối cùng** sau khi giáo viên duyệt. Giáo viên phải đối chiếu trạng thái cuối cùng với điểm danh thủ công song song. Kết quả gồm TP/FP/FN, Precision, Recall, thời gian quét và thời gian sửa của từng buổi và từng điều kiện.

## 7. Bản 1.1: màn hình khởi động và sơ đồ lớp

- **Logo trường:** chép file logo chính thức vào `static/` và đặt tên `logo_truong.png` (hoặc `.svg`, `.jpg`). Tên trường và thời gian hiện màn hình khởi động chỉnh trong `config.py` (`TEN_TRUONG`, `GIAY_MAN_HINH_KHOI_DONG`). Màn hình khởi động chỉ hiện một lần mỗi phiên trình duyệt; bấm vào màn hình để bỏ qua.
- **Sơ đồ lớp:** tài khoản quản trị vào mục *Sơ đồ lớp* để kéo thả học sinh vào chỗ ngồi rồi bấm *Lưu sơ đồ*. Ở màn hình xác nhận, giáo viên chọn *Sơ đồ lớp* để xem và bấm vào từng chỗ để đổi nhanh Có mặt ↔ Vắng.
- **Nâng cấp từ bản 1.0:** chép đè các file `.py`, `templates/`, `static/`. **Không** xóa `diem_danh.db` và `secret.key`. Khi chạy, phần mềm tự thêm 2 bảng mới (`class_layout`, `seats`) mà không sửa dữ liệu cũ.

## 8. Bản 1.2: giáo viên chủ nhiệm

- Quản trị vào *Sơ đồ lớp*, chọn lớp, rồi chọn **Giáo viên chủ nhiệm** trong ô chọn. Cách khác: `flask --app app gan-chu-nhiem coha 10A1`.
- **GVCN** thấy mục *Sơ đồ lớp* và chỉ sửa được sơ đồ lớp mình chủ nhiệm.
- **Giáo viên bộ môn** không thấy mục này; ở màn hình xác nhận chỉ xem sơ đồ và bấm đổi trạng thái điểm danh.
- Nâng cấp: chép đè như bản 1.1. Phần mềm tự thêm bảng `chu_nhiem`, không sửa dữ liệu cũ.

## 9–10. Bản 1.4–1.5 (đã thay ở bản 3.0)

Bản 1.4–1.5 dùng camera cố định / camera IP của trường và tự học vị trí chỗ ngồi. Từ bản 3.0 phần này được bỏ, thay bằng chụp webcam hoặc tải ảnh và bấm 4 góc trên từng ảnh (mục 14).

## 11. Bản 2.0: trang chủ, phân quyền, phiên bản sơ đồ

- **Trang chủ:** thống kê (số buổi, tỉ lệ có mặt trung bình, tỉ lệ học sinh thường xuyên có mặt, học sinh thường xuyên vắng), biểu đồ theo buổi, lịch sử điểm danh. Bấm một buổi để xem lại sơ đồ lớp lúc đó (ai có mặt, vắng, ngồi sai chỗ). Ngưỡng và học kỳ chỉnh trong `config.py` (`NGUONG_THUONG_XUYEN_VANG`, `NGUONG_THUONG_XUYEN_CO_MAT`, `HOC_KY`).
- **Ghi nhớ đăng nhập:** tích ô ở trang đăng nhập để giữ đăng nhập 7 ngày (chỉ trên máy riêng).
- **Phân quyền:** quản trị gán GVCN và phân công giáo viên bộ môn ở *Sơ đồ lớp*. GVCN điểm danh như giáo viên thường và xem được buổi của mọi giáo viên trong lớp mình (chỉ xem). Giáo viên bộ môn chỉ điểm danh lớp được phân công.
- **Màn hình điểm danh:** sơ đồ lớp hiện tại ở bên trái, hai nút chụp ảnh ở bên phải (bản 3.0: *Chụp bằng webcam* và *Tải ảnh lên*).
- **Quản lý sơ đồ lớp:** sơ đồ hiện tại, lịch sử chỉnh sửa (xem lại, khôi phục), nút *Tạo sơ đồ lớp mới* (chép từ sơ đồ hiện tại hoặc xếp từ đầu). Mỗi buổi điểm danh gắn với phiên bản sơ đồ lúc đó; các buổi trước bản 2.0 được gắn tạm với sơ đồ có sẵn.
- **Dữ liệu mới:** kết quả chỗ ngồi của từng buổi (bảng `buoi_cho_ngoi`) được lưu để xem lại lịch sử; xóa khi học sinh rút khỏi nghiên cứu và khi kết thúc đề tài.
- **Nâng cấp từ 1.x:** chép đè mã như các lần trước, giữ `diem_danh.db` và `secret.key`. Phần mềm tự thêm các bảng mới. Sau nâng cấp, quản trị nên **phân công giáo viên bộ môn** cho từng lớp, vì giáo viên chưa được phân công sẽ không điểm danh được lớp nào.

## 12. Bản 2.1

- **Lớp học** (quản trị): thêm lớp, sửa, đổi tên (học sinh, sơ đồ, lịch sử đi theo), chuyển học sinh sang lớp khác, xóa lớp khi không còn học sinh. Đăng ký học sinh chọn lớp từ danh sách.
- **Điểm danh phải có sơ đồ lớp:** lớp chưa có sơ đồ thì hai nút quét bị khóa; GVCN có nút tạo sơ đồ ngay tại đó.
- **Lịch sử điểm danh** (trang chủ) và **lịch sử chỉnh sửa sơ đồ:** hiện 10 mục gần nhất, có bộ lọc và nút *Xem thêm*. Trang chủ có thêm khoảng thời gian *Tùy chọn* (từ ngày, đến ngày).
- Lược bỏ các dòng gợi ý và chú thích thừa.
- Nâng cấp từ 2.0: chép đè mã như thường lệ; các lớp đã có được tự đưa vào danh sách lớp.

## 13. Bản 2.2

- **Tài khoản** (quản trị): thêm tài khoản (họ tên, tên đăng nhập, mật khẩu, vai trò, môn dạy, email, số điện thoại), sửa thông tin, gán lớp chủ nhiệm và lớp dạy, đặt lại mật khẩu, khóa hoặc mở khóa, xóa. Tài khoản đã điểm danh hoặc đã sửa sơ đồ chỉ khóa được, không xóa, để lịch sử ghi đúng người. Luôn phải còn ít nhất một quản trị đang hoạt động.
- **Đổi mật khẩu**: mọi người tự đổi mật khẩu của mình (nút ở góc dưới thanh bên). Mật khẩu ít nhất 6 ký tự.
- Tài khoản bị khóa sẽ bị đăng xuất ngay và không đăng nhập được nữa.
- Nâng cấp từ 2.1: chép đè mã; bảng tài khoản tự được thêm các cột mới, tài khoản cũ giữ nguyên.

## 14. Bản 3.0: webcam và ảnh chụp, không cần camera cố định

- **Chụp ảnh lớp:** ở màn hình điểm danh bấm **Chụp bằng webcam** (chụp ngay trên trình duyệt) hoặc **Tải ảnh lên** (ảnh chụp bằng điện thoại). Tối đa 3 ảnh mỗi lần điểm danh (`SO_ANH_TOI_DA` trong `config.py`); lớp đông có thể chụp mỗi ảnh một phần lớp, em có trong nhiều ảnh chỉ tính một lần. Chụp từ phía bàn giáo viên.
- **Đối chiếu chỗ ngồi bằng 4 góc:** sau khi nhận diện, phần mềm mở trang *Đối chiếu chỗ ngồi*. Với mỗi ảnh, bấm 4 chỗ ở 4 góc phần lớp có trong ảnh theo thứ tự hiện bên trái (kèm tên em ngồi ở chỗ đó). Phần mềm hiện chấm ở mọi chỗ ngồi; kéo các góc nếu chấm lệch. Ảnh có một phần lớp thì chọn *Từ cột* / *Đến cột*. Bấm **Đối chiếu chỗ ngồi**, hoặc **Bỏ qua, chỉ điểm danh**.
- Phần mềm nhớ 4 góc của lần trước (bảng `goc_anh`, chỉ là tọa độ 4 điểm): đặt máy ở chỗ cũ thì chỉ cần bấm xác nhận. Nút *Căn lại 4 góc* ở trang kết quả khi ảnh còn trong bộ nhớ.
- **Đã bỏ:** camera IP (RTSP), trang hiệu chỉnh camera, tự học vị trí chỗ ngồi, file `camera_source.py`. Khi nâng cấp, địa chỉ camera đã lưu (bảng `camera_nguon`) và vị trí tự học (bảng `camera_calib`) được xóa tự động.
- **Webcam không mở được:** cho phép trình duyệt dùng camera (biểu tượng ổ khóa cạnh thanh địa chỉ), tắt các phần mềm khác đang dùng webcam.
- Nâng cấp từ 2.2: chép đè mã như thường lệ (giữ `diem_danh.db` và `secret.key`). Nên xóa file `camera_source.py` và `templates/calibrate.html` cũ nếu còn.

## 15. Ảnh lớp minh họa cho video demo (bản 3.0.1)

- `python tao_anh_demo.py` tạo trong `anh_lop/`: `demo_ca_lop.png` (cả lớp), `demo_nua_trai.png`, `demo_nua_phai.png` (mỗi ảnh nửa lớp) và bản đã đánh dấu màu `*_danh_dau.jpg`. Ảnh là hình vẽ, không phải học sinh thật.
- Dùng với lớp 10A1 của `seed_demo.py`, ở **chế độ demo**, bấm **Tải ảnh lên** (giữ nguyên file PNG: ảnh mang kèm vị trí khuôn mặt nên khung nhận diện nằm đúng trên mặt từng em). Bộ nhận diện thật không dùng phần này.
- Kịch bản có sẵn trong ảnh: 2 em vắng (HS034, HS039), 2 em đổi chỗ (HS024, HS040), 1 người không nhận ra ở chỗ HS002, 2 em sát ngưỡng (HS011, HS029).
- Lớp **10A3** (27 em, mã 01A–27A, sơ đồ 6 hàng × 5 chỗ, bàn 3 + bàn 2): `anh_lop/demo_10A3.png`. Hàng 6: cột 1 có em 26A, cột 2 em 27A vắng, cột 3–5 không xếp ai.
- Lớp **10A3** (bản 3.0.2): 27 em, mã 01A–27A, sơ đồ 6 hàng × 5 chỗ (bàn 3 chỗ + bàn 2 chỗ), hàng 6 cột 3–5 không xếp ai. Ảnh `demo_10A3.png`: em 27A (hàng 6, cột 2) vắng, 26 em còn lại đúng chỗ. Đăng nhập `giaovien` (GVCN 10A1 và 10A3).
- Bản 3.0.2 còn sửa: đối chiếu 4 góc tính cả lối đi giữa các bàn (lớp có bàn 3 + bàn 2 trước đây có thể bỏ sót vài em ở hàng cuối); sơ đồ "Nhìn từ bàn giáo viên" nhóm bàn đúng khi các bàn có số chỗ khác nhau.
- **Lớp 11A (bản 3.0.2):** 27 học sinh “Học sinh A” … “Học sinh V” (theo bảng chữ cái tiếng Việt), mã FHP31XXA… (không có số; chữ có dấu dùng XY/XZ, ví dụ Ă = FHP31XYA); GVCN Phạm Văn A (`phamvana` / `giaovien123`). Sơ đồ 6 hàng × 5 chỗ (bàn 3 + bàn 2), hàng 6 cột 3–5 trống. Ảnh `demo_11A_nua_trai.png`, `demo_11A_nua_phai.png`: 26 em đúng chỗ, em ở hàng 6 cột 2 (Học sinh V) vắng.
