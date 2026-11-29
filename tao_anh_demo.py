"""Tạo ảnh lớp học minh họa (hình vẽ, không phải người thật) cho video demo, theo các lớp của seed_demo.py.

Chạy: python tao_anh_demo.py
- Lớp 10A1 (40 em, 5 hàng × 8 chỗ): anh_lop/demo_ca_lop.png, demo_nua_trai.png, demo_nua_phai.png
- Lớp 11A (27 em, 6 hàng × 5 chỗ, bàn 3 + bàn 2): anh_lop/demo_11A_nua_trai.png, demo_11A_nua_phai.png
và bản đã đánh dấu màu *_danh_dau.jpg (giống kết quả phần mềm hiển thị).

Mỗi ảnh PNG mang kèm vị trí khuôn mặt và "đáp án" (khóa diem_danh_demo). CHỈ chế độ demo đọc khóa này,
để ở chế độ demo khung nhận diện nằm đúng trên mặt học sinh. Bộ nhận diện thật (InsightFace) không dùng nó.

Kịch bản 10A1: vắng HS034, HS039; HS024 và HS040 ngồi đổi chỗ; người ngồi chỗ HS002 không nhận ra;
HS011, HS029 sát ngưỡng. Kịch bản 11A: 27 em, hàng 6 cột 3–5 không xếp ai, em ngồi hàng 6 cột 2 (Học sinh V, FHP31XXV) vắng, 26 em còn lại đúng chỗ.
(Hàng 1 gần bảng; cột đếm từ trái sang khi nhìn sơ đồ với bảng ở trên, tức bên trái học sinh.)
"""
import json
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw, PngImagePlugin

import face_engine
from seed_demo import ma_11a

W, H, SS = 1920, 1080, 2           # kích thước ảnh, hệ số vẽ phóng to để khử răng cưa
Y_MAT, Y_BAN, Y_MAY = 1.15, 0.75, 3.0               # độ cao mặt, mặt bàn, máy chụp


def vi_tri_cho(nhom_ban, rong_cho=0.6, loi_di=0.9):
    """Vị trí ngang (mét) của từng chỗ theo hướng nhìn của ảnh (trái sang phải) và các bàn (chỉ số chỗ)."""
    x, xs, ban = 0.0, [], []
    for n in nhom_ban:
        ban.append(list(range(len(xs), len(xs) + n)))
        for _ in range(n):
            xs.append(x); x += rong_cho
        x += loi_di - rong_cho
    giua = (xs[0] + xs[-1]) / 2
    return [v - giua for v in xs], ban


class Lop:
    def __init__(self, so_hang, so_cot, nhom_ban_anh, buoc_hang, ma, vang=(), doi_cho=None, khong_nhan_ra=None,
                 sat_nguong=(), z0=2.6, tuong=8.6):
        """ma(h, c) -> mã học sinh xếp ở chỗ đó (None = chỗ không xếp ai). nhom_ban_anh: số chỗ mỗi bàn,
        theo hướng nhìn của ảnh (từ trái ảnh sang phải ảnh)."""
        self.so_hang, self.so_cot, self.ma = so_hang, so_cot, ma
        self.x, self.ban = vi_tri_cho(nhom_ban_anh)
        self.z = [z0 + buoc_hang * h for h in range(so_hang)]
        self.tuong = tuong          # khoảng cách tới tường sau
        self.vang, self.doi_cho = set(vang), doi_cho or {}
        self.khong_nhan_ra, self.sat_nguong = khong_nhan_ra, set(sat_nguong)


LOP_10A1 = Lop(5, 8, [2, 2, 2, 2], 1.1, lambda h, c: f"HS{h * 8 + c + 1:03d}",
               vang={"HS034", "HS039"}, doi_cho={"HS024": "HS040", "HS040": "HS024"},
               khong_nhan_ra="HS002", sat_nguong={"HS011", "HS029"})
# 11A: bàn 3 chỗ bên trái học sinh (cột 1–3), bàn 2 chỗ bên phải (cột 4–5); ảnh chụp từ bàn giáo viên nên đảo lại
LOP_11A = Lop(6, 5, [2, 3], 1.0, lambda h, c: ma_11a(h * 5 + c) if h * 5 + c < 27 else None,
              vang={ma_11a(26)}, z0=3.4, tuong=9.6)


class May:
    """Máy chụp đặt ở bàn giáo viên. f: tiêu cự (px), xc: hướng ngang, cy: dịch dọc, cao: độ cao máy (m)."""
    def __init__(self, f, xc, cy, cao=Y_MAY):
        self.f, self.xc, self.cy, self.cao = f, xc, cy, cao

    def chieu(self, x, y, z):
        return (W / 2 + self.f * (x - self.xc) / z) * SS, (self.cy + self.f * (self.cao - y) / z) * SS


def ve_nguoi(d, may, x, z, ma, rng):
    """Vẽ một học sinh hoạt hình; trả về khung khuôn mặt (pixel ảnh thật)."""
    cx, cy = may.chieu(x, Y_MAT, z)
    r = 0.105 * may.f / z * SS
    da = rng.choice([(241, 200, 166), (226, 180, 140), (205, 156, 115), (233, 190, 152)])
    toc = rng.choice([(35, 28, 26), (52, 38, 30), (24, 22, 24), (70, 50, 36)])
    kieu = rng.randrange(4)
    # thân áo đồng phục
    vx, vy = may.chieu(x, Y_MAT - 0.18, z)
    w_vai = r * 1.9
    d.rounded_rectangle([vx - w_vai, vy, vx + w_vai, vy + r * 3.2], radius=r * 0.9, fill=(244, 246, 250),
                        outline=(200, 206, 220), width=max(1, int(r * 0.06)))
    d.polygon([(vx - r * 0.45, vy + r * 0.05), (vx, vy + r * 0.6), (vx + r * 0.45, vy + r * 0.05)], fill=(40, 70, 160))
    d.rectangle([cx - r * 0.28, cy + r * 0.75, cx + r * 0.28, vy + r * 0.2], fill=tuple(int(v * .93) for v in da))
    # tóc phía sau (tóc dài)
    if kieu == 2:
        d.rounded_rectangle([cx - r * 1.08, cy - r * 0.6, cx + r * 1.08, cy + r * 1.35], radius=r * 0.6, fill=toc)
    # đầu
    d.ellipse([cx - r * 0.92, cy - r * 1.05, cx + r * 0.92, cy + r * 1.0], fill=da)
    # tóc phía trên
    if kieu in (0, 1):
        d.chord([cx - r * 0.98, cy - r * 1.15, cx + r * 0.98, cy + r * 0.55], 180, 360, fill=toc)
        if kieu == 1:
            d.polygon([(cx - r * 0.9, cy - r * 0.35), (cx + r * 0.1, cy - r * 0.95), (cx - r * 0.2, cy - r * 0.2)], fill=toc)
    else:
        d.chord([cx - r * 1.02, cy - r * 1.18, cx + r * 1.02, cy + r * 0.75], 180, 360, fill=toc)
        if kieu == 3:
            d.ellipse([cx + r * 0.55, cy - r * 1.2, cx + r * 1.15, cy - r * 0.6], fill=toc)
    # mắt, lông mày, miệng
    for s in (-1, 1):
        ex = cx + s * r * 0.36
        d.ellipse([ex - r * 0.1, cy - r * 0.02, ex + r * 0.1, cy + r * 0.2], fill=(30, 30, 40))
        d.line([ex - r * 0.18, cy - r * 0.16, ex + r * 0.16, cy - r * 0.2], fill=toc, width=max(1, int(r * 0.08)))
    d.arc([cx - r * 0.3, cy + r * 0.3, cx + r * 0.3, cy + r * 0.65], 20, 160, fill=(150, 70, 70), width=max(1, int(r * 0.09)))
    if rng.random() < 0.18:  # kính
        for s in (-1, 1):
            ex = cx + s * r * 0.36
            d.ellipse([ex - r * 0.24, cy - r * 0.12, ex + r * 0.24, cy + r * 0.3], outline=(40, 40, 60), width=max(1, int(r * 0.07)))
    return [int((cx - r * 0.95) / SS), int((cy - r * 1.1) / SS), int((cx + r * 0.95) / SS), int((cy + r * 1.05) / SS)]


def ve_ghe_trong(d, may, x, z):
    a, b = may.chieu(x - 0.2, Y_BAN + 0.45, z)
    c, e = may.chieu(x + 0.2, Y_BAN + 0.05, z)
    d.rounded_rectangle([a, b, c, e], radius=(c - a) * 0.12, fill=(118, 86, 62))


def ve_ban(d, may, x0, x1, z):
    """Bàn đôi: mặt bàn (hình thang) và mặt trước, đặt trước học sinh 0,45 m."""
    zf, zb = z - 0.45, z - 0.05
    p = [may.chieu(x0 - 0.25, Y_BAN, zb), may.chieu(x1 + 0.25, Y_BAN, zb),
         may.chieu(x1 + 0.25, Y_BAN, zf), may.chieu(x0 - 0.25, Y_BAN, zf)]
    d.polygon(p, fill=(222, 186, 134))
    q = [p[3], p[2], may.chieu(x1 + 0.25, 0.25, zf), may.chieu(x0 - 0.25, 0.25, zf)]
    d.polygon(q, fill=(176, 132, 88))
    d.line([p[3], p[2]], fill=(150, 110, 70), width=SS * 2)


def ve_phong(d, may, zt=8.6):
    # tường sau, sàn
    _, y_san = may.chieu(0, 0, zt)
    d.rectangle([0, 0, W * SS, y_san], fill=(233, 228, 214))
    for i in range(int(y_san), H * SS, 6):
        t = (i - y_san) / max(1, H * SS - y_san)
        d.line([0, i, W * SS, i], fill=(int(205 - 30 * t), int(186 - 30 * t), int(158 - 26 * t)), width=6)
    # cửa sổ, bảng tin, đồng hồ trên tường sau
    for xw in (-3.4, 2.6):
        a, b = may.chieu(xw, 2.6, zt)
        c, e = may.chieu(xw + 1.0, 1.4, zt)
        d.rectangle([a, b, c, e], fill=(190, 220, 240), outline=(240, 240, 240), width=SS * 4)
        d.line([(a + c) / 2, b, (a + c) / 2, e], fill=(240, 240, 240), width=SS * 3)
    a, b = may.chieu(-1.2, 2.5, zt)
    c, e = may.chieu(1.2, 1.5, zt)
    d.rectangle([a, b, c, e], fill=(196, 150, 100), outline=(130, 95, 60), width=SS * 4)
    for k, mau in enumerate([(250, 240, 180), (200, 230, 255), (255, 210, 210), (210, 245, 210)]):
        u = a + (c - a) * (0.08 + 0.23 * k)
        d.rectangle([u, b + (e - b) * 0.2, u + (c - a) * 0.17, b + (e - b) * 0.75], fill=mau)
    ox, oy = may.chieu(0, 2.85, zt)
    rr = 0.18 * may.f / zt * SS
    d.ellipse([ox - rr, oy - rr, ox + rr, oy + rr], fill=(250, 250, 250), outline=(60, 60, 70), width=SS * 3)
    d.line([ox, oy, ox, oy - rr * 0.7], fill=(40, 40, 50), width=SS * 3)
    d.line([ox, oy, ox + rr * 0.5, oy], fill=(40, 40, 50), width=SS * 3)


def tao(ten, may, tu, den, lop=LOP_10A1):
    """tu..den: cột theo hướng nhìn của ảnh có trong ảnh."""
    SO_HANG, SO_COT, X_CHO, Z_HANG = lop.so_hang, lop.so_cot, lop.x, lop.z
    rng_diem = random.Random(ten)
    img = Image.new("RGB", (W * SS, H * SS))
    d = ImageDraw.Draw(img)
    ve_phong(d, may, lop.tuong)
    faces = []
    for h in reversed(range(SO_HANG)):
        z = Z_HANG[h]
        for t in range(SO_COT):
            c = SO_COT - 1 - t                      # cột ảnh t -> cột sơ đồ
            cho = lop.ma(h, c)
            if cho is None:          # chỗ không xếp ai
                ve_ghe_trong(d, may, X_CHO[t], z)
                continue
            ai = lop.doi_cho.get(cho, cho)
            if cho in lop.vang:
                ve_ghe_trong(d, may, X_CHO[t], z)
                continue
            bbox = ve_nguoi(d, may, X_CHO[t], z, ai, random.Random(ai))
            if bbox[0] < 0 or bbox[2] > W or bbox[1] < 0 or bbox[3] > H:
                continue  # mặt bị cắt ở mép ảnh: coi như không phát hiện được
            if cho == lop.khong_nhan_ra:
                faces.append({"bbox": bbox, "ma_hs": None, "tt": "la", "score": None})
            elif ai in lop.sat_nguong:
                faces.append({"bbox": bbox, "ma_hs": ai, "tt": "kiem_tra", "score": round(rng_diem.uniform(0.47, 0.54), 3)})
            else:
                faces.append({"bbox": bbox, "ma_hs": ai, "tt": "ok", "score": round(rng_diem.uniform(0.6, 0.86), 3)})
        for b in lop.ban:
            ve_ban(d, may, X_CHO[b[0]], X_CHO[b[-1]], z)
    img = img.resize((W, H), Image.LANCZOS)
    # 4 góc gợi ý: tâm khuôn mặt ở 4 chỗ góc (hàng đầu/cuối, cột tu/den), theo thứ tự trang Đối chiếu
    goc = []
    for h, t in ((0, tu), (0, den), (SO_HANG - 1, den), (SO_HANG - 1, tu)):
        gx, gy = may.chieu(X_CHO[t], Y_MAT, Z_HANG[h])
        goc.append([round(gx / SS / W, 4), round(gy / SS / H, 4)])
    meta = {"faces": [{**f, "bbox": [round(f["bbox"][0] / W, 4), round(f["bbox"][1] / H, 4),
                                     round(f["bbox"][2] / W, 4), round(f["bbox"][3] / H, 4)]} for f in faces],
            "goc": goc, "tu": tu, "den": den}
    info = PngImagePlugin.PngInfo()
    info.add_text("diem_danh_demo", json.dumps(meta))
    img.save(f"anh_lop/{ten}.png", pnginfo=info, optimize=True)
    # bản đã đánh dấu màu, vẽ giống phần mềm
    arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    jpg = face_engine.ve_ket_qua(arr, faces)
    open(f"anh_lop/{ten}_danh_dau.jpg", "wb").write(jpg)
    print(ten, len(faces), "khuôn mặt")


if __name__ == "__main__":
    tao("demo_ca_lop", May(820, 0.0, 200), 0, 7)
    tao("demo_nua_trai", May(1450, -1.05, -170), 0, 4)
    tao("demo_nua_phai", May(1450, 1.05, -170), 3, 7)
    # 11A: 2 ảnh nửa lớp (cột ảnh 1–3 và 3–5, cột 3 có trong cả hai ảnh)
    tao("demo_11A_nua_trai", May(2000, -0.6, -480, cao=3.6), 0, 2, LOP_11A)
    tao("demo_11A_nua_phai", May(2000, 0.75, -480, cao=3.6), 2, 4, LOP_11A)
