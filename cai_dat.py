"""Chạy một lần trên mỗi máy (CAI_DAT.bat gọi file này): tạo CSDL, tài khoản quản trị, tải mô hình AI."""
import getpass

from werkzeug.security import generate_password_hash

import db

print("=" * 60)
print(" CÀI ĐẶT ĐIỂM DANH THÔNG MINH")
print("=" * 60)
db.init_db()

if db.co_quan_tri():
    print("[OK] Đã có tài khoản quản trị (dữ liệu cũ được giữ nguyên).")
else:
    print("\nTạo tài khoản QUẢN TRỊ cho nhóm (dùng để đăng ký học sinh).")
    print("Lưu ý: khi gõ mật khẩu, màn hình KHÔNG hiện chữ, đó là bình thường.\n")
    u = input("Tên đăng nhập [quantri]: ").strip() or "quantri"
    ten = input("Họ tên hiển thị [Nhóm nghiên cứu]: ").strip() or "Nhóm nghiên cứu"
    while True:
        p1 = getpass.getpass("Mật khẩu: ")
        p2 = getpass.getpass("Gõ lại mật khẩu: ")
        if p1 and p1 == p2:
            break
        print("  Hai lần gõ không khớp hoặc để trống, thử lại.\n")
    db.tao_user(u, ten, generate_password_hash(p1), "quan_tri")
    print(f"[OK] Đã tạo tài khoản quản trị: {u}")

print("\nĐang kiểm tra mô hình AI (lần đầu tải khoảng 280 MB, cần mạng)...")
try:
    from face_engine import InsightFaceEngine
    InsightFaceEngine()
    print("[OK] Mô hình AI sẵn sàng.")
except Exception as e:  # vẫn cho chạy ở chế độ demo
    print("[CẢNH BÁO] Chưa dùng được InsightFace:", e)
    print("  Web vẫn mở được nhưng kết quả nhận diện sẽ là giả lập.")

print("\nXONG! Từ giờ chỉ cần bấm đúp CHAY_DIEM_DANH.bat")
