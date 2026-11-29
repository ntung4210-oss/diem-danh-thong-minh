"""Lõi nhận diện khuôn mặt (InsightFace: SCRFD phát hiện + ArcFace nhận diện).

Ảnh chỉ được xử lý trong bộ nhớ; không hàm nào trong file này ghi ảnh ra ổ đĩa.
Nếu chưa cài InsightFace hoặc đặt DEMO=1, dùng DemoEngine (kết quả giả lập để thử giao diện).
"""
import hashlib
import time

import cv2
import numpy as np

import config

XANH, VANG_, DO = (60, 160, 40), (0, 170, 235), (60, 60, 220)  # BGR


def doc_anh(data: bytes):
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("File không phải ảnh hợp lệ.")
    h, w = img.shape[:2]
    s = config.CANH_DAI_TOI_DA / max(h, w)
    if s < 1:
        img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    return img


def gan_mot_mot(sims, nguong_duoi):
    """Ghép mỗi khuôn mặt với tối đa một học sinh và ngược lại (tham lam theo điểm giảm dần).

    sims: ma trận (số mặt, số HS). Trả về {chỉ số mặt: (chỉ số HS, điểm)}.
    Tránh lỗi hai khuôn mặt cùng bị gán cho một em.
    """
    ket_qua, hs_da_dung = {}, set()
    if sims.size == 0:
        return ket_qua
    cap = np.dstack(np.unravel_index(np.argsort(-sims, axis=None), sims.shape))[0]
    for i, j in cap:
        s = float(sims[i, j])
        if s < nguong_duoi:
            break
        if i in ket_qua or j in hs_da_dung:
            continue
        ket_qua[int(i)] = (int(j), s)
        hs_da_dung.add(j)
    return ket_qua


class _Engine:
    ten = ""

    def phat_hien(self, img):
        """Trả về list (bbox[x1,y1,x2,y2], normed_embedding)."""
        raise NotImplementedError

    # --- đăng ký ---
    def embedding_dang_ky(self, anh_bytes):
        vecs, loi = [], []
        for k, data in enumerate(anh_bytes, 1):
            try:
                faces = self.phat_hien(doc_anh(data))
            except ValueError as e:
                loi.append(f"Ảnh {k}: {e}")
                continue
            if len(faces) != 1:
                loi.append(f"Ảnh {k}: có {len(faces)} khuôn mặt (cần đúng 1).")
                continue
            vecs.append(faces[0][1])
        if not vecs:
            return None, 0, loi
        m = np.mean(vecs, axis=0)
        return m / np.linalg.norm(m), len(vecs), loi

    # --- điểm danh ---
    def nhan_dien(self, img, ids, mat):
        """Trả về dict: faces (để vẽ), matches {ma_hs: điểm}, so_mat, so_mat_la, giay."""
        t0 = time.perf_counter()
        faces = self.phat_hien(img)
        emb = np.stack([f[1] for f in faces]) if faces else np.zeros((0, 512), np.float32)
        sims = emb @ mat.T if len(ids) else np.zeros((len(faces), 0))
        ghep = gan_mot_mot(sims, config.THRESH - config.MARGIN)
        out, matches = [], {}
        for i, (bbox, _) in enumerate(faces):
            if i in ghep:
                j, s = ghep[i]
                tt = "ok" if s >= config.THRESH + config.MARGIN else "kiem_tra"
                out.append({"bbox": bbox, "ma_hs": ids[j], "score": s, "tt": tt})
                matches[ids[j]] = s
            else:
                best = float(sims[i].max()) if sims.shape[1] else 0.0
                out.append({"bbox": bbox, "ma_hs": None, "score": best, "tt": "la"})
        return {"faces": out, "matches": matches, "so_mat": len(faces),
                "so_mat_la": sum(f["tt"] == "la" for f in out),
                "giay": time.perf_counter() - t0}


class InsightFaceEngine(_Engine):
    ten = "InsightFace buffalo_l (SCRFD + ArcFace)"

    def __init__(self):
        from insightface.app import FaceAnalysis
        # Khởi tạo MỘT lần khi chạy app (tải mô hình mỗi lần quét sẽ rất chậm).
        self.app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"],
                                allowed_modules=["detection", "recognition"])
        self.app.prepare(ctx_id=-1, det_size=(config.DET_SIZE, config.DET_SIZE))

    def phat_hien(self, img):
        return [(f.bbox.astype(int).tolist(), f.normed_embedding) for f in self.app.get(img)]


# ------------------------------------------------------------------------------------
# Chế độ demo: không có mô hình AI, khuôn mặt được "phát hiện" theo một lưới cố định và
# kết quả ghép là giả lập. Chỉ dùng để thử giao diện, KHÔNG dùng để lấy số liệu.
# ------------------------------------------------------------------------------------
def doc_meta_demo(data: bytes):
    """CHỈ chế độ demo: ảnh minh họa do tao_anh_demo.py tạo mang kèm vị trí khuôn mặt và đáp án."""
    try:
        from PIL import Image
        import io, json
        txt = Image.open(io.BytesIO(data)).text.get("diem_danh_demo")
        return json.loads(txt) if txt else None
    except Exception:
        return None


def demo_layout(w, h, n=40, cols=8):
    """Vị trí khuôn mặt giả lập: các dãy bàn, dãy cuối nhỏ và cao hơn (phối cảnh)."""
    rows = -(-n // cols)
    boxes = []
    for r in range(rows):
        t = r / max(rows - 1, 1)            # 0 = dãy cuối (xa), 1 = dãy đầu (gần)
        size = int(h * (0.075 + 0.05 * t))
        y = int(h * (0.20 + 0.62 * t))
        span = w * (0.62 + 0.30 * t)
        x0 = (w - span) / 2
        for c in range(cols):
            if len(boxes) == n:
                break
            cx = int(x0 + span * (c + 0.5) / cols)
            boxes.append([cx - size // 2, y - size // 2, cx + size // 2, y + size // 2])
    return boxes


class DemoEngine(_Engine):
    ten = "CHẾ ĐỘ DEMO (kết quả giả lập)"

    def phat_hien(self, img):
        h, w = img.shape[:2]
        return [(b, None) for b in demo_layout(w, h)]

    def embedding_dang_ky(self, anh_bytes):
        for data in anh_bytes:
            doc_anh(data)
        v = np.random.default_rng().normal(size=512).astype(np.float32)
        return v / np.linalg.norm(v), len(anh_bytes), []

    def nhan_dien_meta(self, img, ids, meta):
        """Ảnh minh họa có kèm đáp án: khung nằm đúng trên mặt từng em vẽ trong ảnh."""
        h, w = img.shape[:2]
        rng = np.random.default_rng(len(meta["faces"]) * 7 + w)
        faces, matches = [], {}
        for f in meta["faces"]:
            x1, y1, x2, y2 = f["bbox"]
            ma = f["ma_hs"] if f["ma_hs"] in ids else None
            tt = f["tt"] if ma else "la"
            faces.append({"bbox": [int(x1 * w), int(y1 * h), int(x2 * w), int(y2 * h)], "ma_hs": ma,
                          "score": f["score"] if ma else None, "tt": tt})
            if ma:
                matches[ma] = max(f["score"], matches.get(ma, 0))
        so_la = sum(1 for f in faces if f["tt"] == "la")
        return {"faces": faces, "matches": matches, "so_mat": len(faces), "so_mat_la": so_la,
                "giay": float(rng.uniform(0.7, 1.3))}

    def nhan_dien(self, img, ids, mat, goi_y=None):
        """goi_y: list mã HS dự kiến cho từng khung (từ sơ đồ + hiệu chỉnh) để demo trông hợp lý."""
        t0 = time.perf_counter()
        boxes = [b for b, _ in self.phat_hien(img)]
        seed = int(hashlib.md5(img.tobytes()[:100000]).hexdigest()[:8], 16)
        rng = np.random.default_rng(seed)
        hs = list(ids)
        if goi_y is None:  # không có sơ đồ: gán lần lượt
            vang = set(rng.choice(len(hs), size=min(2, len(hs)), replace=False)) if hs else set()
            goi_y = [m for k, m in enumerate(hs) if k not in vang]
            goi_y += [None] * (len(boxes) - len(goi_y))
        else:  # có sơ đồ: 2 em vắng (không có mặt), 1 cặp đổi chỗ, 1 em không nhận ra
            goi_y = list(goi_y)
            co = [k for k, m in enumerate(goi_y) if m]
            pick = list(rng.choice(co, size=min(5, len(co)), replace=False))
            for k in pick[:2]:
                goi_y[k] = "VANG"
            if len(pick) >= 4:
                a, b = pick[2], pick[3]
                goi_y[a], goi_y[b] = goi_y[b], goi_y[a]
            if len(pick) >= 5:
                goi_y[pick[4]] = None
        out, matches = [], {}
        for k, bbox in enumerate(boxes):
            ma = goi_y[k] if k < len(goi_y) else None
            if ma == "VANG":
                continue
            if ma:
                s = float(rng.uniform(0.46, 0.54)) if k % 13 == 3 else float(rng.uniform(0.58, 0.86))
                tt = "ok" if s >= config.THRESH + config.MARGIN else "kiem_tra"
                out.append({"bbox": bbox, "ma_hs": ma, "score": s, "tt": tt})
                matches[ma] = s
            else:
                out.append({"bbox": bbox, "ma_hs": None, "score": float(rng.uniform(.1, .3)), "tt": "la"})
        time.sleep(0.4)
        return {"faces": out, "matches": matches, "so_mat": len(out),
                "so_mat_la": sum(f["tt"] == "la" for f in out), "giay": time.perf_counter() - t0}


def tao_engine():
    if config.DEMO:
        return DemoEngine()
    try:
        return InsightFaceEngine()
    except ImportError:
        print("!! Chưa cài InsightFace -> chạy CHẾ ĐỘ DEMO. Cài: pip install insightface onnxruntime")
        return DemoEngine()


# --- Vẽ kết quả (chỉ trả về bytes JPEG trong RAM) ------------------------------------------------
def ma_hoa_jpeg(img, chat_luong=92):
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, chat_luong])[1].tobytes()


def ve_ket_qua(img, faces, diem_cho=None):
    """diem_cho: {"h,c": [x, y]} tỉ lệ 0..1 -> vẽ chấm nhỏ ở mỗi chỗ ngồi để kiểm tra hiệu chỉnh."""
    img = img.copy()
    th = max(2, img.shape[1] // 600)
    if diem_cho:
        hh, ww = img.shape[:2]
        for x, y in diem_cho.values():
            cv2.circle(img, (int(x * ww), int(y * hh)), max(3, ww // 300), (235, 235, 235), -1, cv2.LINE_AA)
            cv2.circle(img, (int(x * ww), int(y * hh)), max(3, ww // 300), (90, 90, 90), 1, cv2.LINE_AA)
    for f in faces:
        x1, y1, x2, y2 = f["bbox"]
        mau = {"ok": XANH, "kiem_tra": VANG_, "la": DO}[f["tt"]]
        cv2.rectangle(img, (x1, y1), (x2, y2), mau, th)
        nhan = f["ma_hs"] or "?"
        fs = max(0.45, (x2 - x1) / 140)
        (tw, tht), _ = cv2.getTextSize(nhan, cv2.FONT_HERSHEY_SIMPLEX, fs, th)
        cv2.rectangle(img, (x1, y2), (x1 + tw + 8, y2 + tht + 10), mau, -1)
        cv2.putText(img, nhan, (x1 + 4, y2 + tht + 4), cv2.FONT_HERSHEY_SIMPLEX, fs,
                    (255, 255, 255), th, cv2.LINE_AA)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()


def cat_mat(img, bbox, size=96):
    x1, y1, x2, y2 = bbox
    pad = int((x2 - x1) * 0.25)
    h, w = img.shape[:2]
    crop = img[max(0, y1 - pad):min(h, y2 + pad), max(0, x1 - pad):min(w, x2 + pad)]
    if crop.size == 0:
        return None
    crop = cv2.resize(crop, (size, size))
    return cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
