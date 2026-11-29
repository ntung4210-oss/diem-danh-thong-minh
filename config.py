"""Cấu hình chung của hệ thống điểm danh.

Sửa các giá trị trong file này cho phù hợp với trường, không cần sửa mã ở nơi khác.
"""
import os

THU_MUC = os.path.dirname(os.path.abspath(__file__))

# --- Tên trường và logo (màn hình khởi động) ---------------------------------------------
TEN_TRUONG = "FPT School"
# Đặt file logo chính thức của trường vào thư mục static/ với một trong các tên dưới đây.
# Không có file thì màn hình khởi động dùng biểu tượng mặc định của phần mềm.
LOGO_FILES = ["logo_truong.png", "logo_truong.svg", "logo_truong.jpg"]
GIAY_MAN_HINH_KHOI_DONG = 1.8   # thời gian hiện màn hình khởi động (giây), 0 = tắt

# --- Cơ sở dữ liệu và khóa mã hóa --------------------------------------------
DB_PATH = os.path.join(THU_MUC, "diem_danh.db")
# Khóa mã hóa embedding. File này được tạo tự động ở lần chạy đầu.
# KHÔNG đưa file này lên mạng / Git, và cất riêng khỏi file CSDL.
KEY_PATH = os.path.join(THU_MUC, "secret.key")

# --- Nhận diện ----------------------------------------------------------------
THRESH = 0.50   # ngưỡng cosine: chọn lại bằng thực nghiệm ở giai đoạn 2/5
MARGIN = 0.05   # vùng "cần kiểm tra": [THRESH - MARGIN, THRESH + MARGIN)
DET_SIZE = 1280         # kích thước ảnh đưa vào bộ phát hiện (640 nhanh hơn, 1280 bắt mặt nhỏ tốt hơn)
CANH_DAI_TOI_DA = 2000  # thu nhỏ ảnh điện thoại về cạnh dài này trước khi xử lý
SO_ANH_DANG_KY = (3, 5) # số ảnh đăng ký tối thiểu / tối đa mỗi học sinh

# Đặt biến môi trường DEMO=1 để chạy giao diện mà không cần InsightFace
# (kết quả nhận diện là giả lập, chỉ dùng để thử giao diện).
DEMO = os.environ.get("DEMO") == "1"

# Bản 3.0: ảnh lớp chụp bằng webcam hoặc tải lên (điện thoại). Tối đa bao nhiêu ảnh cho một lần điểm danh
# (lớp đông có thể chụp 2–3 ảnh, mỗi ảnh một phần lớp; một em có trong nhiều ảnh chỉ được tính một lần).
SO_ANH_TOI_DA = 3

# --- Trạng thái điểm danh -------------------------------------------------------
# Đổi danh sách này cho giống các trạng thái của ứng dụng quản lý của trường.
# Phần tử đầu tiên là "có mặt", phần tử thứ hai là trạng thái mặc định khi không nhận ra.
TRANG_THAI = ["CÓ MẶT", "VẮNG", "ĐI MUỘN", "VẮNG CÓ PHÉP"]
CO_MAT, VANG = TRANG_THAI[0], TRANG_THAI[1]

# Điều kiện thử nghiệm để ghi kèm mỗi buổi (giai đoạn 5). Để trống nếu dùng bình thường.
DIEU_KIEN = ["Chuẩn", "Thiếu sáng", "Ngồi xa", "Khẩu trang"]

# --- Thống kê trang chủ (bản 2.0) ---------------------------------------------------------
NGUONG_THUONG_XUYEN_VANG = 0.20    # vắng từ 20% số buổi trở lên = thường xuyên vắng (có phép vẫn tính)
NGUONG_THUONG_XUYEN_CO_MAT = 0.90  # có mặt từ 90% số buổi trở lên = thường xuyên có mặt (đi muộn tính là có mặt)
SO_BUOI_TOI_THIEU = 3              # dưới 3 buổi đã xác nhận thì chưa kết luận "thường xuyên"
TRANG_THAI_CO_MAT = ["CÓ MẶT", "ĐI MUỘN"]
TRANG_THAI_CO_PHEP = ["VẮNG CÓ PHÉP"]
NAM_HOC_MAC_DINH = "2026–2027"    # gợi ý khi thêm lớp mới
HOC_KY = [  # (tên, ngày bắt đầu, ngày kết thúc) - sửa theo lịch năm học của trường
    ("Học kỳ I 2026–2027", "2026-09-05", "2027-01-16"),
    ("Học kỳ II 2026–2027", "2027-01-18", "2027-05-31"),
]

# --- Xuất file cho ứng dụng của trường ----------------------------------------------
# Tên cột trong file xuất: khóa bên trái là dữ liệu của hệ thống, giá trị bên phải
# là tên cột trong FILE MẪU của ứng dụng trường (đổi cho giống hệt file mẫu).
# Thêm dòng "lop": "lop" nếu file mẫu có cột lớp.
COT_XUAT = {
    "ma_hs": "ma_hs",
    "ho_ten": "ho_ten",
    "ngay": "ngay",
    "tiet": "tiet",
    "trang_thai": "trang_thai",
}
DINH_DANG_NGAY = "%Y-%m-%d"   # ví dụ ứng dụng cần 16/10/2026 thì đổi thành "%d/%m/%Y"

# --- Bảo mật phiên đăng nhập --------------------------------------------------------
SECRET_KEY_PATH = os.path.join(THU_MUC, "flask_secret.key")
PHUT_HET_PHIEN = 60          # không tích "Ghi nhớ đăng nhập": tự đăng xuất sau 60 phút không thao tác
NGAY_GHI_NHO_DANG_NHAP = 7   # có tích "Ghi nhớ đăng nhập": giữ đăng nhập 7 ngày (chỉ nên tích trên máy riêng)
PHUT_GIU_ANH_XEM_TRUOC = 30  # ảnh lớp (chỉ trong RAM) bị xóa sau 30 phút nếu chưa xác nhận
