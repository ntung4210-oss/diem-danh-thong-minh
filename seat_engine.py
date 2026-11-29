"""Đối chiếu vị trí khuôn mặt trong ảnh với sơ đồ chỗ ngồi (bản 3.0: ảnh chụp bằng webcam/điện thoại).

Mỗi ảnh được chụp từ phía bàn giáo viên, góc chụp mỗi lần một khác. Sau khi nhận diện, giáo viên
bấm 4 chỗ ở 4 góc của phần lớp có trong ảnh; phần mềm suy ra vị trí mọi chỗ ngồi bằng phép biến
đổi phối cảnh (homography) rồi ghép từng khuôn mặt với chỗ gần nhất. Vị trí khuôn mặt chỉ dùng
trong RAM, không ghi vào CSDL.
"""
import numpy as np

# Trạng thái của một chỗ ngồi sau khi đối chiếu
DUNG_CHO = "dung_cho"        # đúng em được xếp ngồi ở đây
SAI_CHO = "sai_cho"          # một em khác (đã nhận ra) đang ngồi ở đây
KIEM_TRA = "kiem_tra"        # đúng em nhưng độ tin cậy sát ngưỡng
XAC_MINH = "xac_minh"        # có khuôn mặt ở đây nhưng không nhận ra là ai
VANG = "vang"                # không có ai, em được xếp ở đây cũng không có trong ảnh
TRONG = "trong"              # không có ai ở đây (em được xếp ở đây đang ngồi chỗ khác / chỗ trống)
CO_MAT_KHONG_RO = "co_mat"   # em có mặt (đã nhận ra) nhưng khuôn mặt nằm ngoài sơ đồ

TI_LE_KHOANG_CACH = 0.6      # khuôn mặt phải cách điểm chỗ ngồi < 0,6 × khoảng cách tới chỗ bên cạnh
LOI_DI = 0.5                 # lối đi giữa hai bàn rộng khoảng nửa chỗ ngồi (dùng khi suy ra vị trí từ 4 góc)
LECH_TI_LE_ANH = 0.05        # ảnh khác tỉ lệ khung của lần trước > 5% thì không gợi ý lại 4 góc cũ


def khoang_cach_lan_can(pts):
    """Khoảng cách từ mỗi điểm tới điểm gần nhất khác nó (đơn vị pixel)."""
    if len(pts) < 2:
        return np.full(len(pts), 1e9)
    d = np.linalg.norm(pts[:, None, :] - pts[None, :, :], axis=2)
    np.fill_diagonal(d, np.inf)
    return d.min(axis=1)


def ghep_mat_voi_cho(faces, w, h, diem):
    """faces: list dict có 'bbox'. diem: {"h,c": [x, y]} tỉ lệ 0..1.

    Trả về {chỉ số mặt: "h,c"} (ghép một-một, ưu tiên cặp gần nhất) và list chỉ số mặt ngoài sơ đồ.
    """
    keys = list(diem)
    if not keys or not faces:
        return {}, list(range(len(faces)))
    pts = np.array([[diem[k][0] * w, diem[k][1] * h] for k in keys])
    nn = khoang_cach_lan_can(pts)
    tam = np.array([[(f["bbox"][0] + f["bbox"][2]) / 2, (f["bbox"][1] + f["bbox"][3]) / 2] for f in faces])
    d = np.linalg.norm(tam[:, None, :] - pts[None, :, :], axis=2) / nn[None, :]  # khoảng cách tương đối
    ghep, da_dung = {}, set()
    for i, j in zip(*np.unravel_index(np.argsort(d, axis=None), d.shape)):
        if d[i, j] > TI_LE_KHOANG_CACH:
            break
        if i in ghep or j in da_dung:
            continue
        ghep[int(i)] = keys[j]
        da_dung.add(j)
    return ghep, [i for i in range(len(faces)) if i not in ghep]


def toa_do_cot(so_cot, cho_moi_ban=None):
    """Tọa độ ngang của từng cột theo hướng nhìn của ảnh (đơn vị: một chỗ ngồi), có tính lối đi giữa các bàn."""
    if not cho_moi_ban or cho_moi_ban < 1:
        return [float(t) for t in range(so_cot)]
    ban_cuoi = (so_cot - 1) // cho_moi_ban
    return [t + LOI_DI * (ban_cuoi - (so_cot - 1 - t) // cho_moi_ban) for t in range(so_cot)]


def diem_tu_4_goc(goc, so_hang, so_cot, tu, den, cho_moi_ban=None):
    """Vị trí mọi chỗ ngồi trong ảnh từ 4 góc giáo viên bấm.

    goc: 4 điểm [x, y] (tỉ lệ 0..1 của ảnh) theo thứ tự: hàng đầu-bên trái ảnh, hàng đầu-bên phải ảnh,
    hàng cuối-bên phải ảnh, hàng cuối-bên trái ảnh. tu, den: cột theo hướng nhìn của ảnh (0 = cột ngoài
    cùng bên trái ảnh). Ảnh chụp từ phía bàn giáo viên nên bên trái ảnh là bên phải học sinh:
    cột ảnh t ứng với cột sơ đồ c = so_cot - 1 - t. Trả về {"h,c": [x, y]} hoặc None nếu 4 điểm không hợp lệ.
    """
    import cv2
    if so_hang < 2 or not 0 <= tu < den < so_cot or len(goc) != 4:
        return None
    u = toa_do_cot(so_cot, cho_moi_ban)
    src = np.float32([[u[tu], 0], [u[den], 0], [u[den], so_hang - 1], [u[tu], so_hang - 1]])
    dst = np.float32(goc)
    # 4 điểm phải tạo thành tứ giác lồi (không thẳng hàng, không bấm chéo thứ tự)
    def _cheo(a, b):
        return float(a[0] * b[1] - a[1] * b[0])
    cheo = [_cheo(dst[(k + 1) % 4] - dst[k], dst[(k + 2) % 4] - dst[(k + 1) % 4]) for k in range(4)]
    if not (all(c > 1e-6 for c in cheo) or all(c < -1e-6 for c in cheo)):
        return None
    H = cv2.getPerspectiveTransform(src, dst)
    cot = [(t, h) for h in range(so_hang) for t in range(tu, den + 1)]
    luoi = np.float32([[u[t], h] for t, h in cot])
    pts = cv2.perspectiveTransform(luoi.reshape(-1, 1, 2), H).reshape(-1, 2)
    return {f"{h},{so_cot - 1 - t}": [float(x), float(y)] for (t, h), (x, y) in zip(cot, pts)}


def quan_sat_tu_anh(faces, w, h, diem):
    """Từ một ảnh: list quan sát {"cho": "h,c" | None, "ma_hs", "tt", "score", "i"}."""
    ghep, _ = ghep_mat_voi_cho(faces, w, h, diem)
    return [{"cho": ghep.get(i), "ma_hs": f["ma_hs"], "tt": f["tt"], "score": f["score"], "i": i}
            for i, f in enumerate(faces)]


_UU_TIEN = {"ok": 3, "kiem_tra": 2, "la": 1}


def phan_tich(quan_sat, cho_xep, co_mat, layout):
    """Gộp quan sát của mọi ảnh trong buổi và đánh dấu từng chỗ ngồi.

    cho_xep: {ma_hs: [h, c]} theo sơ đồ lớp. co_mat: tập mã HS hệ thống đã nhận ra trong buổi.
    Trả về {"cho": {"h,c": {...}}, "tong": {...}, "can_xac_minh": [ma_hs chưa nhận ra nhưng có người lạ ở chỗ]}.
    """
    ai_o_cho = {f"{h},{c}": ma for ma, (h, c) in cho_xep.items()}
    # chọn quan sát tốt nhất cho mỗi chỗ
    tai_cho = {}
    for q in quan_sat:
        if not q["cho"]:
            continue
        cu = tai_cho.get(q["cho"])
        if cu is None or (_UU_TIEN[q["tt"]], q["score"]) > (_UU_TIEN[cu["tt"]], cu["score"]):
            tai_cho[q["cho"]] = q
    # em đã nhận ra đang ngồi ở đâu (chỗ có điểm cao nhất)
    em_o = {}
    for k, q in tai_cho.items():
        if q["ma_hs"] and q["tt"] != "la":
            if q["ma_hs"] not in em_o or q["score"] > tai_cho[em_o[q["ma_hs"]]]["score"]:
                em_o[q["ma_hs"]] = k
    ket_qua, can_xac_minh = {}, []
    for h in range(layout["so_hang"]):
        for c in range(layout["so_cot"]):
            k = f"{h},{c}"
            s, q = ai_o_cho.get(k), tai_cho.get(k)
            o = {"ma_cho": s, "ma_ngoi": None, "score": None}
            if q and q["ma_hs"] and q["tt"] != "la" and em_o.get(q["ma_hs"]) == k:
                o["ma_ngoi"], o["score"] = q["ma_hs"], q["score"]
                if q["ma_hs"] == s:
                    o["tt"] = DUNG_CHO if q["tt"] == "ok" else KIEM_TRA
                else:
                    o["tt"] = SAI_CHO
            elif q:  # khuôn mặt lạ (hoặc trùng với một quan sát tốt hơn ở chỗ khác)
                o["tt"] = XAC_MINH
                if s and s not in co_mat:
                    can_xac_minh.append(s)
            elif s and s in co_mat:
                o["tt"] = TRONG if s in em_o else CO_MAT_KHONG_RO
                o["dang_o"] = em_o.get(s)
            elif s:
                o["tt"] = VANG
            else:
                o["tt"] = TRONG
            ket_qua[k] = o
    tong = {t: sum(o["tt"] == t for o in ket_qua.values())
            for t in (DUNG_CHO, SAI_CHO, KIEM_TRA, XAC_MINH, VANG, CO_MAT_KHONG_RO)}
    tong["ngoai_so_do"] = sum(1 for q in quan_sat if not q["cho"])
    return {"cho": ket_qua, "tong": tong, "can_xac_minh": can_xac_minh}
