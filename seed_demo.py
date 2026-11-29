"""Tạo dữ liệu GIẢ để thử giao diện: 2 tài khoản, lớp 10A1 có 40 học sinh giả, một ảnh lớp minh họa.

Chạy: DEMO=1 python seed_demo.py   (Windows PowerShell: $env:DEMO="1"; python seed_demo.py)
Sau khi thử xong, xóa diem_danh.db và secret.key trước khi nhập dữ liệu thật.
"""
import os

import cv2
import numpy as np
from werkzeug.security import generate_password_hash

import config
import db
from face_engine import demo_layout

HO = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Vũ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương"]
DEM = ["Văn", "Thị", "Minh", "Ngọc", "Đức", "Thu", "Gia", "Thanh", "Quốc", "Bảo"]
TEN = ["An", "Bình", "Châu", "Dũng", "Giang", "Hà", "Hải", "Hùng", "Khánh", "Lan", "Linh", "Long",
       "Mai", "Nam", "Nga", "Phong", "Phúc", "Quân", "Quỳnh", "Sơn", "Tâm", "Thảo", "Trang", "Tuấn",
       "Uyên", "Việt", "Vy", "Yến", "Huy", "Nhi", "Khoa", "Hiếu", "My", "Tú", "Đạt", "Hương", "Kiên",
       "Lâm", "Ngân", "Trí"]


CHU_CAI = ["A", "Ă", "Â", "B", "C", "D", "Đ", "E", "Ê", "G", "H", "I", "K", "L", "M", "N", "O", "Ô", "Ơ",
           "P", "Q", "R", "S", "T", "U", "Ư", "V", "X", "Y"]


_GOC = {"Ă": "A", "Â": "A", "Đ": "D", "Ê": "E", "Ô": "O", "Ơ": "O", "Ư": "U"}
_DUOI = {"Ă": "XYA", "Â": "XZA", "Đ": "XYD", "Ê": "XYE", "Ô": "XYO", "Ơ": "XZO", "Ư": "XYU"}


def ma_11a(i):
    """Mã học sinh lớp 11A, không dùng số: FHP31 + XX + chữ cái tên (chữ có dấu dùng XY/XZ để không trùng)."""
    chu = CHU_CAI[i]
    return "FHP31" + _DUOI.get(chu, "XX" + chu)


def ve_lop_minh_hoa(path, w=1920, h=1080):
    """Ảnh lớp học dạng hình vẽ (không phải người thật), khớp vị trí với DemoEngine."""
    rng = np.random.default_rng(7)
    img = np.zeros((h, w, 3), np.uint8)
    for y in range(h):  # tường + sàn
        c = (228 - y * 30 // h, 232 - y * 25 // h, 236 - y * 20 // h) if y < h * .45 else (168, 186, 205)
        img[y] = c
    cv2.rectangle(img, (int(w * .3), int(h * .03)), (int(w * .7), int(h * .16)), (70, 95, 60), -1)  # bảng
    cv2.rectangle(img, (int(w * .3), int(h * .03)), (int(w * .7), int(h * .16)), (110, 130, 150), 6)
    boxes = demo_layout(w, h)
    for r in range(5):  # vẽ từ dãy cuối lên dãy đầu: học sinh rồi tới bàn của dãy đó
        for b in boxes[r * 8:(r + 1) * 8]:
            x1, y1, x2, y2 = b
            s = x2 - x1
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            ao = tuple(int(v) for v in rng.choice([(200, 120, 60), (235, 235, 240), (60, 80, 170), (90, 150, 90)]))
            cv2.ellipse(img, (cx, y2 + s // 2), (int(s * .75), int(s * .6)), 0, 180, 360, ao, -1)   # vai áo
            da = tuple(int(v) for v in rng.choice([(150, 185, 225), (130, 170, 215), (165, 195, 235)]))
            cv2.ellipse(img, (cx, cy + s // 12), (int(s * .36), int(s * .45)), 0, 0, 360, da, -1)  # mặt
            cv2.ellipse(img, (cx, cy - s // 6), (int(s * .4), int(s * .3)), 0, 180, 360, (40, 40, 45), -1)  # tóc
            for dx in (-1, 1):
                cv2.circle(img, (cx + dx * s // 7, cy + s // 20), max(2, s // 22), (40, 40, 50), -1)
            cv2.ellipse(img, (cx, cy + s // 4), (s // 9, s // 22), 0, 0, 180, (70, 70, 140), max(1, s // 40))
        t = r / 4
        size = h * (0.075 + 0.05 * t)
        y = int(h * (0.20 + 0.62 * t) + size * 0.95)
        span = w * (0.62 + 0.30 * t)
        cv2.rectangle(img, (int((w - span) / 2) - 20, y), (int((w + span) / 2) + 20, y + int(h * (.03 + .02 * t))),
                      (80, 120, 165), -1)
    img = cv2.GaussianBlur(img, (3, 3), 0)
    cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, 90])


def _lich_su_gia(rng):
    """12 buổi đã xác nhận trong 3 tuần gần đây; vài em hay vắng để thấy thống kê."""
    from datetime import date, timedelta
    hay_vang = {"HS007": .45, "HS015": .3, "HS031": .25}
    d = date.today() - timedelta(days=20)
    k = 0
    while k < 12:
        d += timedelta(days=1)
        if d.weekday() >= 5 or d >= date.today():
            continue
        tiet = int(rng.integers(1, 6))
        nguoi = "giaovien" if k % 3 else "giaovien2"
        sid = db.tao_hoac_lay_buoi("10A1", d.isoformat(), tiet, nguoi, "Chuẩn")
        tt = {}
        for i in range(40):
            ma = f"HS{i + 1:03d}"
            p = hay_vang.get(ma, .03)
            r = rng.random()
            tt[ma] = ("VẮNG CÓ PHÉP" if rng.random() < .3 else "VẮNG") if r < p else ("ĐI MUỘN" if r > .985 else "CÓ MẶT")
        with db.connect() as con:
            for ma, t in tt.items():
                may = db.MAY_CO_MAT if t in ("CÓ MẶT", "ĐI MUỘN") else db.MAY_KHONG
                con.execute("UPDATE records SET trang_thai=?, ket_qua_may=?, do_tin_cay=? WHERE session_id=? AND ma_hs=?",
                            (t, may, float(rng.uniform(.6, .85)) if may == db.MAY_CO_MAT else None, sid, ma))
            con.execute("UPDATE sessions SET xac_nhan_luc=?, quet_xong_luc=?, giay_quet=?, so_anh=1, so_mat=? WHERE id=?",
                        (f"{d.isoformat()}T{6 + tiet:02d}:45:00", f"{d.isoformat()}T{6 + tiet:02d}:44:20",
                         float(rng.uniform(6, 14)), sum(t != "VẮNG" for t in tt.values()), sid))
        if k % 4 == 1:  # vài buổi có 1 cặp đổi chỗ
            pt = {}
            for i in range(40):
                h, c = divmod(i, 8)
                ma = f"HS{i + 1:03d}"
                pt[f"{h},{c}"] = {"tt": "dung_cho" if tt[ma] in ("CÓ MẶT", "ĐI MUỘN") else "vang", "ma_cho": ma,
                                  "ma_ngoi": ma if tt[ma] in ("CÓ MẶT", "ĐI MUỘN") else None}
            for a, b in (("1,2", "3,5"),):
                ma_a, ma_b = pt[a]["ma_cho"], pt[b]["ma_cho"]
                pt[a].update(tt="sai_cho", ma_ngoi=ma_b)
                pt[b].update(tt="sai_cho", ma_ngoi=ma_a)
            db.luu_cho_ngoi_buoi(sid, pt)
        k += 1


def main():
    db.init_db()
    db.tao_user("quantri", "Nhóm Nghiên Cứu", generate_password_hash("quantri123"), "quan_tri")
    db.tao_user("giaovien", "Cô Nguyễn Thu Hà", generate_password_hash("giaovien123"))
    rng = np.random.default_rng(42)
    for i in range(40):
        ten = f"{HO[i % len(HO)]} {DEM[(i * 7) % len(DEM)]} {TEN[i]}"
        v = rng.normal(size=512).astype(np.float32)
        db.luu_hoc_sinh(f"HS{i + 1:03d}", ten, "10A1", v / np.linalg.norm(v), 4, True)
    # Bản 2.0: GVCN, giáo viên bộ môn, sơ đồ lớp và lịch sử điểm danh GIẢ để thử trang chủ
    db.tao_user("giaovien2", "Thầy Trần Văn Bình", generate_password_hash("giaovien123"))
    db.gan_chu_nhiem("10A1", "giaovien")
    db.gan_phan_cong("10A1", ["giaovien2"])
    db.tao_lop("10A2", "10", config.NAM_HOC_MAC_DINH)   # lớp mới, chưa có học sinh / sơ đồ
    db.gan_phan_cong("10A2", ["giaovien", "giaovien2"])
    cho = {f"HS{i + 1:03d}": (i // 8, i % 8) for i in range(40)}
    db.luu_so_do("10A1", 5, 8, 2, cho, "giaovien", "Sơ đồ đầu năm học")
    # Lớp 11A: 27 em, tên theo chữ cái, mã FHP31XXA… (không có số); sơ đồ 6 hàng × 5 chỗ (bàn 3 + bàn 2),
    # hàng 6 cột 3–5 không xếp ai. GVCN: Phạm Văn A (phamvana / giaovien123)
    db.tao_user("phamvana", "Phạm Văn A", generate_password_hash("giaovien123"))
    db.tao_lop("11A", "11", config.NAM_HOC_MAC_DINH)
    for i, chu in enumerate(CHU_CAI[:27]):
        v = rng.normal(size=512).astype(np.float32)
        db.luu_hoc_sinh(ma_11a(i), f"Học sinh {chu}", "11A", v / np.linalg.norm(v), 4, True)
    db.luu_so_do("11A", 6, 5, 3, {ma_11a(i): (i // 5, i % 5) for i in range(27)}, "phamvana", "Sơ đồ lớp 11A")
    db.gan_chu_nhiem("11A", "phamvana")
    _lich_su_gia(rng)
    os.makedirs(os.path.join(config.THU_MUC, "anh_lop"), exist_ok=True)
    ve_lop_minh_hoa(os.path.join(config.THU_MUC, "anh_lop", "demo_lop_hoc.jpg"))
    print("Đã tạo dữ liệu demo. Tài khoản: quantri / quantri123 (quản trị), "
          "giaovien / giaovien123 (GVCN 10A1), giaovien2 / giaovien123 (giáo viên bộ môn), "
          "phamvana / giaovien123 (Phạm Văn A, GVCN 11A)")


if __name__ == "__main__":
    main()
