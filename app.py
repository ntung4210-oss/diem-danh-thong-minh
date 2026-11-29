"""Web điểm danh thông minh (Flask). Chạy: python app.py rồi mở http://127.0.0.1:5000"""
import os
import secrets
import threading
import time
from datetime import date, timedelta
from functools import wraps

import json
import re

import click
from flask import (Flask, Response, abort, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import config
import db
import export
import face_engine
import seat_engine

app = Flask(__name__)


def _secret_key():
    if not os.path.exists(config.SECRET_KEY_PATH):
        with open(config.SECRET_KEY_PATH, "w") as f:
            f.write(secrets.token_hex(32))
    return open(config.SECRET_KEY_PATH).read().strip()


app.config.update(
    SECRET_KEY=_secret_key(),
    PERMANENT_SESSION_LIFETIME=timedelta(days=config.NGAY_GHI_NHO_DANG_NHAP),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=60 * 1024 * 1024,
)
db.init_db()
ENGINE = face_engine.tao_engine()  # tải mô hình MỘT lần

# Ảnh lớp đã vẽ khung + ảnh cắt khuôn mặt cần kiểm tra: CHỈ giữ trong RAM, không ghi ra đĩa.
# Bị xóa khi giáo viên xác nhận hoặc sau config.PHUT_GIU_ANH_XEM_TRUOC phút.
PREVIEW = {}  # sid -> {"anh": [jpeg bytes], "mat": {ma_hs: jpeg bytes}, "faces": [...], "t": time}
_khoa = threading.Lock()


def _don_preview():
    han = time.time() - config.PHUT_GIU_ANH_XEM_TRUOC * 60
    with _khoa:
        for sid in [s for s, v in PREVIEW.items() if v["t"] < han]:
            del PREVIEW[sid]


# --- Đăng nhập, phân quyền, chống CSRF ------------------------------------------------------
def can_dang_nhap(vai_tro=None):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if "user" not in session:
                return redirect(url_for("login", next=request.path))
            if vai_tro and session.get("vai_tro") != vai_tro:
                abort(403)
            return fn(*a, **kw)
        return wrapper
    return deco


@app.before_request
def kiem_tra_csrf():
    # Không tích "Ghi nhớ đăng nhập": tự đăng xuất sau PHUT_HET_PHIEN phút không thao tác hoặc khi đóng trình duyệt.
    if "user" in session and not session.permanent and request.endpoint != "static":
        if time.time() - session.get("hoat_dong", 0) > config.PHUT_HET_PHIEN * 60:
            session.clear()
            flash("Phiên đăng nhập đã hết hạn, hãy đăng nhập lại.", "loi")
        else:
            session["hoat_dong"] = time.time()
    # Bản 2.2: tài khoản bị khóa hoặc xóa thì đăng xuất ngay; cập nhật họ tên, vai trò nếu quản trị vừa sửa
    if "user" in session and request.endpoint != "static":
        u = db.lay_user(session["user"])
        if not u or u["khoa"]:
            session.clear()
            flash("Tài khoản đã bị khóa hoặc không còn tồn tại.", "loi")
        else:
            session.update(ho_ten=u["ho_ten"], vai_tro=u["vai_tro"])
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400, "Phiên làm việc hết hạn, hãy tải lại trang.")


def _logo():
    for ten in config.LOGO_FILES:
        if os.path.exists(os.path.join(app.static_folder, ten)):
            return ten
    return None


@app.context_processor
def bien_chung():
    return {"csrf": session.get("csrf"), "engine": ENGINE, "demo": isinstance(ENGINE, face_engine.DemoEngine),
            "user": session.get("ho_ten"), "vai_tro": session.get("vai_tro"), "cfg": config, "logo": _logo(),
            "lop_cn": db.lop_chu_nhiem(session["user"]) if "user" in session else [],
            "username": session.get("user")}


# --- Phân quyền theo lớp (bản 2.0) ----------------------------------------------------------
def la_quan_tri():
    return session.get("vai_tro") == "quan_tri"


def lop_cua_toi():
    """Lớp được điểm danh: quản trị mọi lớp; giáo viên: lớp chủ nhiệm + lớp được phân công dạy."""
    if la_quan_tri():
        return db.ds_lop()
    u = session.get("user")
    return sorted(set(db.lop_chu_nhiem(u)) | set(db.lop_duoc_day(u)))


def xem_duoc_buoi(b):
    """Quản trị; người điểm danh buổi đó; GVCN của lớp (xem buổi của mọi giáo viên trong lớp mình)."""
    return bool(b) and (la_quan_tri() or b["nguoi_tao"] == session.get("user")
                        or b["lop"] in db.lop_chu_nhiem(session.get("user")))


def sua_duoc_buoi(b):
    """Chỉ quản trị và người điểm danh buổi đó được sửa. GVCN xem buổi của giáo viên khác: chỉ xem."""
    return bool(b) and (la_quan_tri() or b["nguoi_tao"] == session.get("user"))


def lay_buoi_xem(sid):
    b = db.lay_buoi(sid)
    if not b:
        abort(404)
    if not xem_duoc_buoi(b):
        abort(403)
    return b


def duoc_sua_so_do(lop):
    """Quản trị: mọi lớp. Giáo viên: chỉ lớp mình chủ nhiệm. Giáo viên bộ môn: không."""
    if session.get("vai_tro") == "quan_tri":
        return True
    cn = db.lay_chu_nhiem(lop)
    return bool(cn and cn["username"] == session.get("user"))


@app.after_request
def khong_luu_cache(resp):
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db.lay_user(request.form.get("username", "").strip())
        if u and check_password_hash(u["pw_hash"], request.form.get("password", "")) and u["khoa"]:
            flash("Tài khoản này đã bị khóa. Hãy liên hệ quản trị.", "loi")
            return render_template("login.html")
        if u and check_password_hash(u["pw_hash"], request.form.get("password", "")):
            csrf = session.get("csrf")
            session.clear()
            session.update(user=u["username"], ho_ten=u["ho_ten"], vai_tro=u["vai_tro"], csrf=csrf,
                           hoat_dong=time.time())
            session.permanent = request.form.get("ghi_nho") == "1"  # giữ đăng nhập NGAY_GHI_NHO_DANG_NHAP ngày
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("home"))
        time.sleep(1)
        flash("Sai tên đăng nhập hoặc mật khẩu.", "loi")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# --- Trang chủ (bản 2.0) -------------------------------------------------------------------------
@app.route("/")
@can_dang_nhap()
def home():
    import thong_ke
    ds_lop = db.ds_lop() if la_quan_tri() else sorted(set(lop_cua_toi()) | set(db.lop_chu_nhiem(session["user"])))
    lop = request.args.get("lop") or ""
    if lop and lop not in ds_lop:
        abort(403)
    khoang = request.args.get("khoang", "hk")
    if khoang == "tuy_chon" and request.args.get("tu") and request.args.get("den"):
        tu, den = sorted([request.args["tu"][:10], request.args["den"][:10]])
        nhan_khoang = "Tùy chọn"
    else:
        if khoang == "tuy_chon":
            khoang = "hk"
        tu, den, nhan_khoang = thong_ke.khoang_thoi_gian(khoang)
    if la_quan_tri():
        buoi, recs, sai = db.ds_buoi_loc([lop] if lop else None, tu, den)
    else:
        # GVCN: mọi buổi của lớp chủ nhiệm (của tất cả giáo viên); giáo viên: các buổi mình điểm danh
        lop_cn = db.lop_chu_nhiem(session["user"])
        buoi, recs, sai = db.ds_buoi_loc([l for l in lop_cn if not lop or l == lop], tu, den,
                                         nguoi_tao=session["user"])
        if lop:
            buoi = [b for b in buoi if b["lop"] == lop]
    tk = thong_ke.tong_hop(buoi, recs, sai, db.ten_nguoi_dung())
    return render_template("home.html", tk=tk, ds_lop=ds_lop, lop=lop, khoang=khoang, nhan_khoang=nhan_khoang,
                           tu=tu, den=den, lop_diem_danh=lop_cua_toi())


# --- Màn hình điểm danh ----------------------------------------------------------------------------
@app.route("/diem-danh")
@can_dang_nhap()
def diem_danh():
    _don_preview()
    sid = request.args.get("sid", type=int)
    buoi = lay_buoi_xem(sid) if sid else None
    ds_lop = lop_cua_toi()
    ctx = {"ds_lop": ds_lop, "hom_nay": date.today().isoformat(), "buoi": buoi,
           "lop_chon": request.args.get("lop") if request.args.get("lop") in ds_lop else (ds_lop or [None])[0],
           "sua_buoi": sua_duoc_buoi(buoi) if buoi else True}
    if buoi:
        ctx["tk"] = db.thong_ke(sid)
        ctx["pv"] = PREVIEW.get(sid)
        ctx["so_do"] = _du_lieu_so_do(sid, buoi["lop"], db.ds_ban_ghi(sid), ctx["pv"])
        ctx["can_lai"] = bool(ctx["pv"] and ctx["pv"].get("ds_anh"))
        ctx["sua_so_do"] = duoc_sua_so_do(buoi["lop"])
    return render_template("scan.html", **ctx)


@app.route("/api/so-do/<lop>")
@can_dang_nhap()
def api_so_do(lop):
    """Sơ đồ hiện tại của lớp (cho màn hình điểm danh)."""
    if lop not in lop_cua_toi() and lop not in db.lop_chu_nhiem(session["user"]):
        abort(403)
    layout, cho, da_luu = db.lay_so_do(lop)
    pb = db.ds_phien_ban(lop)
    return {"layout": layout, "cho": cho, "da_luu": da_luu,
            "hs": {r["ma_hs"]: {"ten": r["ho_ten"]} for r in db.ds_hoc_sinh(lop)},
            "phien_ban": pb[0]["tao_luc"][:16].replace("T", " ") if pb else None,
            "co_so_do": bool(pb),
            "sua_so_do": duoc_sua_so_do(lop), "link_so_do": url_for("seating_edit", lop=lop, tu="hien_tai")}


@app.route("/scan", methods=["POST"])
@can_dang_nhap()
def scan():
    """Nhận diện 1–3 ảnh lớp (chụp webcam hoặc tải lên). Ảnh chỉ xử lý trong RAM."""
    files = [f for f in request.files.getlist("anh") if f and f.filename]
    sid = request.form.get("sid", type=int)
    if sid:
        buoi = db.lay_buoi(sid) or abort(404)
        if not sua_duoc_buoi(buoi):
            abort(403)
        lop = buoi["lop"]
    else:
        lop = request.form.get("lop", "").strip()
        ngay = request.form.get("ngay") or date.today().isoformat()
        tiet = request.form.get("tiet", type=int)
        if not lop or not tiet:
            flash("Hãy chọn lớp và tiết.", "loi")
            return redirect(url_for("diem_danh"))
        if lop not in lop_cua_toi():
            abort(403)
        if not db.ds_phien_ban(lop):  # bản 2.1: điểm danh phải gắn với sơ đồ của lớp
            flash(f"Lớp {lop} chưa có sơ đồ lớp. Cần tạo sơ đồ trước khi điểm danh.", "loi")
            return redirect(url_for("diem_danh", lop=lop))
        with db.connect() as con:  # buổi này đã có người khác điểm danh?
            cu = con.execute("SELECT id, nguoi_tao FROM sessions WHERE lop=? AND ngay=? AND tiet=?",
                             (lop, ngay, tiet)).fetchone()
        if cu and cu["nguoi_tao"] != session["user"] and not la_quan_tri():
            ten = db.ten_nguoi_dung().get(cu["nguoi_tao"], cu["nguoi_tao"])
            flash(f"Lớp {lop} tiết {tiet} ngày {ngay} đã được {ten} điểm danh. Hãy kiểm tra lại tiết.", "loi")
            return redirect(url_for("diem_danh", lop=lop))
    if not files:
        flash("Chưa có ảnh lớp học. Hãy chụp bằng webcam hoặc tải ảnh lên.", "loi")
        return redirect(url_for("diem_danh", sid=sid) if sid else url_for("diem_danh", lop=lop))
    da_co = (len(PREVIEW[sid]["ds_anh"]) if sid in PREVIEW and "ds_anh" in PREVIEW[sid] else buoi["so_anh"]) if sid else 0
    con_cho = config.SO_ANH_TOI_DA - da_co
    if con_cho <= 0:
        flash(f"Mỗi lần điểm danh dùng tối đa {config.SO_ANH_TOI_DA} ảnh.", "loi")
        return redirect(url_for("diem_danh", sid=sid))
    if len(files) > con_cho:
        flash(f"Chỉ dùng {con_cho} ảnh đầu (tối đa {config.SO_ANH_TOI_DA} ảnh mỗi lần điểm danh).", "loi")
        files = files[:con_cho]

    ids, mat = db.embeddings_cua_lop(lop)
    if not ids:
        flash(f"Lớp {lop} chưa có học sinh nào được đăng ký.", "loi")
        return redirect(url_for("diem_danh", lop=lop))
    if not sid:
        sid = db.tao_hoac_lay_buoi(lop, ngay, tiet, session["user"], request.form.get("dieu_kien") or None)

    with _khoa:
        pv = PREVIEW.setdefault(sid, {"t": time.time()})
        for k, v in (("anh", []), ("mat", {}), ("faces", []), ("ds_anh", []), ("mat_la", {}), ("mat_cho", {})):
            pv.setdefault(k, v)
    tong = {"matches": {}, "so_mat": 0, "so_mat_la": 0, "giay": 0.0}
    moi = 0
    for f in files:
        data = f.read()
        try:
            img = face_engine.doc_anh(data)
        except ValueError:
            flash(f"Bỏ qua {f.filename}: không đọc được ảnh.", "loi")
            continue
        hh, ww = img.shape[:2]
        meta = None
        if isinstance(ENGINE, face_engine.DemoEngine):
            meta = face_engine.doc_meta_demo(data)  # ảnh minh họa của tao_anh_demo.py
            kq = ENGINE.nhan_dien_meta(img, ids, meta) if meta else ENGINE.nhan_dien(img, ids, mat, _goi_y_demo(ww, hh, lop))
        else:
            kq = ENGINE.nhan_dien(img, ids, mat)
        del data
        for ma, s in kq["matches"].items():
            tong["matches"][ma] = max(s, tong["matches"].get(ma, 0))
        for k in ("so_mat", "so_mat_la", "giay"):
            tong[k] += kq[k]
        with _khoa:
            k_anh = len(pv["ds_anh"])
            pv["anh"].append(face_engine.ve_ket_qua(img, kq["faces"]))
            pv["faces"].extend(kq["faces"])
            pv["ds_anh"].append({"w": ww, "h": hh, "faces": kq["faces"], "diem": None, "goc": None,
                                 "tu": None, "den": None, "bo_qua": False, "da_can": False,
                                 "goi_y_demo": meta and {"goc": meta["goc"], "tu": meta["tu"], "den": meta["den"]}})
            for i, fc in enumerate(kq["faces"]):
                if fc["tt"] == "la":  # khuôn mặt chưa nhận ra: giữ ảnh cắt để giáo viên xác minh trên sơ đồ
                    crop = face_engine.cat_mat(img, fc["bbox"])
                    if crop:
                        pv["mat_la"][f"{k_anh}_{i}"] = crop
                elif fc["ma_hs"] not in pv["mat"] or fc["tt"] == "kiem_tra":
                    crop = face_engine.cat_mat(img, fc["bbox"])
                    if crop:
                        pv["mat"][fc["ma_hs"]] = crop
            pv["t"] = time.time()
        moi += 1
        del img  # ảnh gốc không được lưu
    if not moi:
        return redirect(url_for("diem_danh", sid=sid))
    db.cap_nhat_ket_qua(sid, tong["matches"], moi, tong["so_mat"], tong["so_mat_la"], tong["giay"])
    return redirect(url_for("can_so_do", sid=sid))


def _goi_y_demo(w, h, lop):
    """Chỉ cho CHẾ ĐỘ DEMO: ảnh minh họa có 5 dãy × 8 chỗ, chụp từ phía bàn giáo viên
    (dãy trên cùng của ảnh là hàng cuối, bên trái ảnh là bên phải học sinh)."""
    layout, cho, da_luu = db.lay_so_do(lop)
    if not da_luu:
        return None
    ai = {(hh, cc): m for m, (hh, cc) in cho.items()}
    out = []
    for i in range(len(face_engine.demo_layout(w, h))):
        r_anh, c_anh = divmod(i, 8)
        out.append(ai.get((layout["so_hang"] - 1 - r_anh, layout["so_cot"] - 1 - c_anh)))
    return out


def _chia_cot(k, n, so_cot):
    """Gợi ý cột của ảnh thứ k trong n ảnh: chia đều lớp từ trái sang phải (theo hướng nhìn của ảnh)."""
    tu = round(k * so_cot / n)
    den = max(tu + 1, round((k + 1) * so_cot / n) - 1)
    return min(tu, so_cot - 2), min(den, so_cot - 1)


def _goc_goi_y(lop, k, n, a, layout):
    """4 góc gợi ý cho ảnh thứ k: lần điểm danh trước của lớp (nếu cùng tỉ lệ khung), hoặc chế độ demo."""
    R, C = layout["so_hang"], layout["so_cot"]
    g = a.get("goi_y_demo")
    if g and isinstance(ENGINE, face_engine.DemoEngine) and 0 <= g["tu"] < g["den"] < C:
        return g["goc"], g["tu"], g["den"], "demo"
    cu = db.lay_goc_anh(lop)
    if k < len(cu) and cu[k] and abs((a["w"] / a["h"]) / cu[k]["ti_le"] - 1) <= seat_engine.LECH_TI_LE_ANH \
            and 0 <= cu[k]["tu"] < cu[k]["den"] < C:
        return cu[k]["goc"], cu[k]["tu"], cu[k]["den"], "lan_truoc"
    tu, den = (0, C - 1) if n == 1 else _chia_cot(k, n, C)
    if isinstance(ENGINE, face_engine.DemoEngine) and (R, C) == (5, 8):
        bx = face_engine.demo_layout(a["w"], a["h"])
        tam = lambda i: [(bx[i][0] + bx[i][2]) / 2 / a["w"], (bx[i][1] + bx[i][3]) / 2 / a["h"]]
        return [tam(32 + tu), tam(32 + den), tam(den), tam(tu)], tu, den, "demo"
    return None, tu, den, None


@app.route("/can-so-do/<int:sid>", methods=["GET", "POST"])
@can_dang_nhap()
def can_so_do(sid):
    """Bản 3.0: sau khi nhận diện, giáo viên bấm 4 góc lớp trên từng ảnh để đối chiếu chỗ ngồi."""
    buoi = lay_buoi_xem(sid)
    if not sua_duoc_buoi(buoi):
        abort(403)
    pv = PREVIEW.get(sid)
    pb, _ = db.so_do_cua_buoi(sid)
    if not pv or not pv.get("ds_anh") or not pb:
        flash("Ảnh lớp học không còn trong bộ nhớ nên không đối chiếu chỗ ngồi được.", "loi")
        return redirect(url_for("diem_danh", sid=sid))
    layout = pb["layout"]
    R, C = layout["so_hang"], layout["so_cot"]
    ds = pv["ds_anh"]
    if request.method == "POST":
        try:
            gui = json.loads(request.form.get("du_lieu", "[]"))
            assert isinstance(gui, list) and len(gui) == len(ds)
        except (ValueError, AssertionError):
            abort(400, "Dữ liệu không hợp lệ.")
        luu, loi = [], []
        for k, (a, g) in enumerate(zip(ds, gui)):
            a["da_can"] = True
            a["bo_qua"] = bool(g.get("bo_qua")) or request.form.get("hanh_dong") == "bo_qua"
            diem = None
            if not a["bo_qua"]:
                try:
                    goc = [[min(1.0, max(0.0, float(x))), min(1.0, max(0.0, float(y)))] for x, y in g["goc"]]
                    tu, den = int(g["tu"]), int(g["den"])
                    diem = seat_engine.diem_tu_4_goc([[x * a["w"], y * a["h"]] for x, y in goc], R, C, tu, den,
                                                     layout.get("cho_moi_ban"))
                except (KeyError, TypeError, ValueError):
                    diem = None
                if diem is None:
                    loi.append(k + 1)
                    a["bo_qua"] = True
                else:
                    a.update(goc=goc, tu=tu, den=den)
            a["diem"] = {key: [x / a["w"], y / a["h"]] for key, (x, y) in diem.items()} if diem else None
            luu.append({"goc": a["goc"], "tu": a["tu"], "den": a["den"], "ti_le": a["w"] / a["h"]} if diem else None)
        if any(luu):
            db.luu_goc_anh(buoi["lop"], luu)
        if loi:
            flash(f"Ảnh {', '.join(map(str, loi))}: 4 góc chưa hợp lệ (bấm thiếu, thẳng hàng hoặc sai thứ tự) "
                  "nên chưa đối chiếu ảnh này.", "loi")
        _luu_doi_chieu(sid, buoi["lop"])
        return redirect(url_for("diem_danh", sid=sid))
    anh = []
    for k, a in enumerate(ds):
        if a["goc"]:
            goc, tu, den, nguon = a["goc"], a["tu"], a["den"], "da_can"
        else:
            goc, tu, den, nguon = _goc_goi_y(buoi["lop"], k, len(ds), a, layout)
        anh.append({"src": url_for("preview", sid=sid, k=k), "w": a["w"], "h": a["h"], "goc": goc,
                    "tu": tu, "den": den, "nguon": nguon, "bo_qua": a["bo_qua"] and a["da_can"]})
    hs = {r["ma_hs"]: r["ho_ten"] for r in db.ds_hoc_sinh(buoi["lop"])}
    return render_template("can_so_do.html", buoi=buoi,
                           data={"anh": anh, "R": R, "C": C, "cho": pb["cho"], "hs": hs,
                                 "u": seat_engine.toa_do_cot(C, layout.get("cho_moi_ban"))})


def _luu_doi_chieu(sid, lop):
    pt = _phan_tich_buoi(sid, lop)
    db.bo_danh_dau_xac_minh(sid)
    if pt:
        db.danh_dau_xac_minh(sid, pt["can_xac_minh"])
        db.luu_thong_ke_cho(sid, pt["tong"])
        db.luu_cho_ngoi_buoi(sid, pt["cho"])  # bản 2.0: lưu chỗ ngồi thực tế của buổi để xem lại lịch sử
    else:
        db.xoa_cho_ngoi_buoi(sid)


def _phan_tich_buoi(sid, lop):
    """Đối chiếu chỗ ngồi từ các ảnh đã căn 4 góc (trong RAM). None nếu không có ảnh nào được căn."""
    pv = PREVIEW.get(sid)
    pb, _ = db.so_do_cua_buoi(sid)
    if not pv or not pb:
        return None
    quan_sat, mat_cho = [], {}
    for k, a in enumerate(pv.get("ds_anh", [])):
        if not a.get("diem"):
            continue
        qs = seat_engine.quan_sat_tu_anh(a["faces"], a["w"], a["h"], a["diem"])
        quan_sat += qs
        for q in qs:  # ảnh cắt khuôn mặt lạ ở từng chỗ, để giáo viên xác minh
            if q["cho"] and q["tt"] == "la" and f"{k}_{q['i']}" in pv["mat_la"]:
                mat_cho[q["cho"]] = pv["mat_la"][f"{k}_{q['i']}"]
    pv["mat_cho"] = mat_cho
    if not any(a.get("diem") for a in pv.get("ds_anh", [])):
        return None
    co_mat = {r["ma_hs"] for r in db.ds_ban_ghi(sid) if r["ket_qua_may"] in (db.MAY_CO_MAT, db.MAY_KIEM_TRA)}
    return seat_engine.phan_tich(quan_sat, pb["cho"], co_mat, pb["layout"])


def _du_lieu_so_do(sid, lop, rows, pv):
    """Sơ đồ của buổi: phiên bản sơ đồ lúc điểm danh + chỗ ngồi thực tế (RAM, hoặc đã lưu trong CSDL)."""
    pb, gan_tam = db.so_do_cua_buoi(sid)
    if pb:
        layout, cho, da_luu = pb["layout"], pb["cho"], True
    else:
        layout, cho, da_luu = db.lay_so_do(lop)
    pt = _phan_tich_buoi(sid, lop)
    if pt is None:
        luu = db.lay_cho_ngoi_buoi(sid)
        if luu:
            pt = {"cho": luu, "tong": None}
    return {"layout": layout, "cho": cho, "da_luu": da_luu, "gan_tam": gan_tam,
            "phien_ban": pb and {"id": pb["id"], "tao_luc": pb["tao_luc"][:16].replace("T", " "), "ghi_chu": pb["ghi_chu"]},
            "tt": {r["ma_hs"]: r["trang_thai"] if not r["can_kiem_tra"] else None for r in rows},
            "ds_tt": config.TRANG_THAI,
            "hs": {r["ma_hs"]: {"ten": r["ho_ten"],
                                "mat": url_for("mat", sid=sid, ma_hs=r["ma_hs"]) if pv and r["ma_hs"] in pv["mat"] else None,
                                "diem": r["do_tin_cay"]} for r in rows},
            "vi_tri": pt and pt["cho"], "tong_cho": pt and pt["tong"],
            "mat_cho": {k: url_for("mat_cho", sid=sid, cho=k.replace(",", "_")) for k in (pv or {}).get("mat_cho", {})}}


@app.route("/preview/<int:sid>/<int:k>.jpg")
@can_dang_nhap()
def preview(sid, k):
    lay_buoi_xem(sid)
    pv = PREVIEW.get(sid)
    if not pv or k >= len(pv["anh"]):
        abort(404)
    return Response(pv["anh"][k], mimetype="image/jpeg")


@app.route("/mat/<int:sid>/<ma_hs>.jpg")
@can_dang_nhap()
def mat(sid, ma_hs):
    lay_buoi_xem(sid)
    pv = PREVIEW.get(sid)
    if not pv or ma_hs not in pv["mat"]:
        abort(404)
    return Response(pv["mat"][ma_hs], mimetype="image/jpeg")


@app.route("/mat-cho/<int:sid>/<cho>.jpg")
@can_dang_nhap()
def mat_cho(sid, cho):
    lay_buoi_xem(sid)
    pv = PREVIEW.get(sid)
    k = cho.replace("_", ",")
    if not pv or k not in pv.get("mat_cho", {}):
        abort(404)
    return Response(pv["mat_cho"][k], mimetype="image/jpeg")


# --- Màn hình 2: danh sách xác nhận ------------------------------------------------------------
@app.route("/confirm/<int:sid>", methods=["GET", "POST"])
@can_dang_nhap()
def confirm(sid):
    buoi = lay_buoi_xem(sid)
    if request.method == "POST":
        if not sua_duoc_buoi(buoi):
            abort(403)
        moi = {k[3:]: v for k, v in request.form.items() if k.startswith("tt_") and v}
        xac_nhan = request.form.get("hanh_dong") == "xac_nhan"
        db.luu_duyet(sid, moi, False)
        con_lai = db.thong_ke(sid)["kiem_tra"]
        if xac_nhan and con_lai:
            flash(f"Còn {con_lai} học sinh cần kiểm tra. Hãy chọn trạng thái cho các em trước khi xác nhận.", "loi")
        elif xac_nhan:
            db.luu_duyet(sid, {}, True)
            with _khoa:
                PREVIEW.pop(sid, None)  # xóa ảnh lớp ngay khi xác nhận
            flash("Đã xác nhận điểm danh. Ảnh lớp học đã được xóa khỏi bộ nhớ.", "ok")
        else:
            flash("Đã lưu thay đổi.", "ok")
        return redirect(url_for("confirm", sid=sid))
    rows = db.ds_ban_ghi(sid)
    pv = PREVIEW.get(sid)
    so_do = _du_lieu_so_do(sid, buoi["lop"], rows, pv)
    return render_template("confirm.html", buoi=buoi, rows=rows, tk=db.thong_ke(sid), pv=pv, so_do=so_do,
                           sua_so_do=duoc_sua_so_do(buoi["lop"]), sua_buoi=sua_duoc_buoi(buoi),
                           nguoi_diem_danh=db.ten_nguoi_dung().get(buoi["nguoi_tao"], buoi["nguoi_tao"]))


@app.route("/export/<int:sid>.<fmt>")
@can_dang_nhap()
def xuat_file(sid, fmt):
    buoi = lay_buoi_xem(sid)
    if fmt not in ("csv", "xlsx"):
        abort(404)
    if not buoi["xac_nhan_luc"]:
        flash("Phải xác nhận điểm danh trước khi xuất file.", "loi")
        return redirect(url_for("confirm", sid=sid))
    data, ten, mime = export.xuat(sid, fmt)
    return Response(data, mimetype=mime, headers={"Content-Disposition": f"attachment; filename={ten}"})


# --- Màn hình 3: đăng ký học sinh ----------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
@can_dang_nhap("quan_tri")
def register():
    if request.method == "POST":
        ma = request.form.get("ma_hs", "").strip().upper()
        ten = " ".join(request.form.get("ho_ten", "").split())
        lop = request.form.get("lop", "").strip()
        dong_y = request.form.get("da_dong_y") == "1"
        files = [f.read() for f in request.files.getlist("anh") if f and f.filename]
        lo, hi = config.SO_ANH_DANG_KY
        loi = []
        if not (ma and ten and lop):
            loi.append("Nhập đủ mã học sinh, họ tên và lớp.")
        elif lop not in db.ds_lop():
            loi.append(f"Không có lớp {lop}. Hãy thêm lớp ở mục Lớp học trước.")
        if not dong_y:
            loi.append("Chưa tích “Đã có giấy đồng ý”: không được lưu học sinh.")
        if not lo <= len(files) <= hi:
            loi.append(f"Cần {lo}–{hi} ảnh đăng ký (hiện có {len(files)}).")
        if not loi:
            vec, n_ok, loi_anh = ENGINE.embedding_dang_ky(files)
            del files  # ảnh đăng ký không được lưu
            if n_ok < lo:
                loi += loi_anh + [f"Chỉ có {n_ok} ảnh hợp lệ, cần ít nhất {lo}. Hãy chụp lại."]
            else:
                db.luu_hoc_sinh(ma, ten, lop, vec, n_ok, dong_y)
                flash(f"Đã lưu {ma} – {ten} ({n_ok} ảnh hợp lệ). Ảnh gốc đã được xóa, chỉ giữ embedding.", "ok")
                return redirect(url_for("register", lop=lop))
        for m in loi:
            flash(m, "loi")
        return render_template("register.html", form=request.form, ds=db.ds_hoc_sinh(lop or None),
                               ds_lop=db.ds_lop(), lop_chon=lop)
    lop = request.args.get("lop") or (db.ds_lop() or [None])[0]
    return render_template("register.html", form={"lop": lop or ""}, ds=db.ds_hoc_sinh(lop),
                           ds_lop=db.ds_lop(), lop_chon=lop)


@app.route("/students/<ma_hs>/delete", methods=["POST"])
@can_dang_nhap("quan_tri")
def xoa_hs(ma_hs):
    db.xoa_hoc_sinh(ma_hs)
    flash(f"Đã xóa toàn bộ dữ liệu của {ma_hs} (rút khỏi nghiên cứu).", "ok")
    return redirect(url_for("register", lop=request.form.get("lop")))


# --- Sơ đồ lớp (quản trị xếp chỗ) -----------------------------------------------------------------
def _lop_quan_ly():
    """Lớp mà người dùng quản lý sơ đồ: quản trị mọi lớp; GVCN lớp mình chủ nhiệm."""
    return db.ds_lop() if la_quan_tri() else db.lop_chu_nhiem(session["user"])


@app.route("/seating")
@can_dang_nhap()
def seating():
    """Màn hình quản lý sơ đồ lớp: tên lớp, sơ đồ hiện tại, lịch sử chỉnh sửa, tạo sơ đồ mới."""
    ds_lop = _lop_quan_ly()
    if not ds_lop and not la_quan_tri():
        abort(403)  # giáo viên bộ môn: chỉ xem sơ đồ ở màn hình điểm danh / xác nhận
    lop = request.args.get("lop") or (ds_lop or [None])[0]
    if lop and not duoc_sua_so_do(lop):
        abort(403)
    if not lop:
        return render_template("seating.html", ds_lop=[], lop=None)
    ten = db.ten_nguoi_dung()
    layout, cho, da_luu = db.lay_so_do(lop)
    phien_ban = db.ds_phien_ban(lop)
    for p in phien_ban:
        p["ten_nguoi_tao"] = p["ten_nguoi_tao"] or "Tạo tự động"
    return render_template(
        "seating.html", ds_lop=ds_lop, lop=lop, quan_tri=la_quan_tri(), gvcn=db.lay_chu_nhiem(lop),
        ds_gv=db.ds_giao_vien() if la_quan_tri() else [], gv_day=db.giao_vien_day(lop),
        si_so=len(db.ds_hoc_sinh(lop)), phien_ban=phien_ban,
        so_do={"layout": layout, "cho": cho, "da_luu": da_luu,
               "hs": {r["ma_hs"]: {"ten": r["ho_ten"]} for r in db.ds_hoc_sinh(lop)},
               "phien_ban": [{"id": p["id"], "layout": p["layout"], "cho": p["cho"]} for p in phien_ban]})


@app.route("/seating/edit", methods=["GET", "POST"])
@can_dang_nhap()
def seating_edit():
    """Tạo sơ đồ lớp mới (từ đầu hoặc chép từ sơ đồ hiện tại). Mỗi lần lưu là một phiên bản mới."""
    lop = request.values.get("lop", "")
    if lop not in db.ds_lop():
        abort(404)
    if not duoc_sua_so_do(lop):
        abort(403)
    if request.method == "POST":
        try:
            so_hang = max(1, min(20, int(request.form["so_hang"])))
            so_cot = max(1, min(16, int(request.form["so_cot"])))
            cho_moi_ban = max(1, min(4, int(request.form["cho_moi_ban"])))
            cho = {k: tuple(map(int, v)) for k, v in json.loads(request.form["cho"]).items()}
        except (KeyError, ValueError, TypeError):
            abort(400, "Dữ liệu sơ đồ không hợp lệ.")
        ghi_chu = " ".join(request.form.get("ghi_chu", "").split())[:120] or "Sơ đồ mới"
        n = db.luu_so_do(lop, so_hang, so_cot, cho_moi_ban, cho, session["user"], ghi_chu)
        flash(f"Đã lưu phiên bản sơ đồ mới cho lớp {lop}: {n} học sinh đã có chỗ. "
              "Các buổi điểm danh cũ vẫn giữ sơ đồ của lúc đó.", "ok")
        return redirect(url_for("seating", lop=lop))
    tu = request.args.get("tu", "hien_tai")
    layout, cho, da_luu = db.lay_so_do(lop)
    if tu == "trong":
        cho = {}
    hs = {r["ma_hs"]: {"ten": r["ho_ten"]} for r in db.ds_hoc_sinh(lop)}
    return render_template("seating_edit.html", lop=lop, tu=tu,
                           so_do={"layout": layout, "cho": cho, "da_luu": da_luu and tu != "trong", "hs": hs})


@app.route("/seating/khoi-phuc/<int:pid>", methods=["POST"])
@can_dang_nhap()
def seating_khoi_phuc(pid):
    pb = db.lay_phien_ban(pid) or abort(404)
    if not duoc_sua_so_do(pb["lop"]):
        abort(403)
    L = pb["layout"]
    db.luu_so_do(pb["lop"], L["so_hang"], L["so_cot"], L["cho_moi_ban"], {m: tuple(v) for m, v in pb["cho"].items()},
                 session["user"], f"Khôi phục phiên bản #{pid}")
    flash(f"Đã khôi phục sơ đồ phiên bản #{pid} thành sơ đồ hiện tại.", "ok")
    return redirect(url_for("seating", lop=pb["lop"]))


@app.route("/seating/phan-cong", methods=["POST"])
@can_dang_nhap("quan_tri")
def seating_phan_cong():
    lop = request.form.get("lop", "")
    if lop not in db.ds_lop():
        abort(404)
    hop_le = {g["username"] for g in db.ds_giao_vien()}
    db.gan_phan_cong(lop, [u for u in request.form.getlist("gv") if u in hop_le])
    flash(f"Đã cập nhật phân công giảng dạy lớp {lop}.", "ok")
    return redirect(url_for("seating", lop=lop))


# --- Bản 2.1: quản lý lớp học (quản trị) -------------------------------------------------------
@app.route("/lop")
@can_dang_nhap("quan_tri")
def lop_hoc():
    ds = db.ds_lop_chi_tiet()
    chon = request.args.get("lop")
    hs = db.ds_hoc_sinh(chon) if chon and chon in [l["ten"] for l in ds] else None
    return render_template("lop.html", ds=ds, chon=chon if hs is not None else None, hs=hs,
                           ds_gv=db.ds_giao_vien(), nam_hoc=config.NAM_HOC_MAC_DINH)


def _chuan_ten_lop(s):
    return "".join((s or "").split()).upper()


@app.route("/lop/them", methods=["POST"])
@can_dang_nhap("quan_tri")
def lop_them():
    ten = _chuan_ten_lop(request.form.get("ten"))
    if not ten or len(ten) > 20:
        flash("Tên lớp không hợp lệ.", "loi")
        return redirect(url_for("lop_hoc"))
    try:
        db.tao_lop(ten, request.form.get("khoi", "").strip() or db._doan_khoi(ten),
                   request.form.get("nam_hoc", "").strip() or None)
    except ValueError as e:
        flash(str(e), "loi")
        return redirect(url_for("lop_hoc"))
    if request.form.get("gvcn"):
        db.gan_chu_nhiem(ten, request.form["gvcn"])
    flash(f"Đã thêm lớp {ten}. Bước tiếp theo: đăng ký học sinh rồi tạo sơ đồ lớp.", "ok")
    return redirect(url_for("lop_hoc", lop=ten))


@app.route("/lop/sua", methods=["POST"])
@can_dang_nhap("quan_tri")
def lop_sua():
    cu = request.form.get("ten_cu", "")
    moi = _chuan_ten_lop(request.form.get("ten")) or cu
    if cu not in db.ds_lop():
        abort(404)
    try:
        db.sua_lop(cu, moi, request.form.get("khoi", "").strip() or None, request.form.get("nam_hoc", "").strip() or None)
    except ValueError as e:
        flash(str(e), "loi")
        return redirect(url_for("lop_hoc", lop=cu))
    db.gan_chu_nhiem(moi, request.form.get("gvcn") or None)
    flash(f"Đã cập nhật lớp {moi}" + (f" (đổi tên từ {cu}; học sinh, sơ đồ và lịch sử đi theo)" if moi != cu else "") + ".", "ok")
    return redirect(url_for("lop_hoc", lop=moi))


@app.route("/lop/xoa", methods=["POST"])
@can_dang_nhap("quan_tri")
def lop_xoa():
    ten = request.form.get("ten", "")
    try:
        db.xoa_lop(ten)
        flash(f"Đã xóa lớp {ten}. Các buổi điểm danh cũ của lớp vẫn còn trong lịch sử.", "ok")
    except ValueError as e:
        flash(str(e), "loi")
    return redirect(url_for("lop_hoc"))


@app.route("/lop/chuyen", methods=["POST"])
@can_dang_nhap("quan_tri")
def lop_chuyen():
    tu, den = request.form.get("tu", ""), request.form.get("den", "")
    ds_ma = request.form.getlist("ma")
    if not ds_ma or not den or den == tu:
        flash("Hãy chọn học sinh và lớp mới.", "loi")
        return redirect(url_for("lop_hoc", lop=tu))
    try:
        n = db.chuyen_lop(ds_ma, den)
    except ValueError as e:
        flash(str(e), "loi")
        return redirect(url_for("lop_hoc", lop=tu))
    flash(f"Đã chuyển {n} học sinh từ {tu} sang {den}. GVCN lớp {den} cần xếp chỗ cho các em trong sơ đồ.", "ok")
    return redirect(url_for("lop_hoc", lop=tu))


# --- Bản 2.2: quản lý tài khoản (quản trị) và tự đổi mật khẩu -----------------------------------
MK_TOI_THIEU = 6


def _thong_tin_tk(f):
    """Đọc và kiểm tra họ tên, email, số điện thoại, môn dạy từ form. Trả (dict, lỗi)."""
    ho_ten = " ".join(f.get("ho_ten", "").split())
    email = f.get("email", "").strip() or None
    sdt = re.sub(r"[\s.\-]", "", f.get("sdt", "")) or None
    mon = " ".join(f.get("mon_day", "").split()) or None
    if not ho_ten:
        return None, "Hãy nhập họ tên."
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return None, "Email không hợp lệ."
    if sdt and not re.fullmatch(r"\+?\d{9,12}", sdt):
        return None, "Số điện thoại không hợp lệ."
    return {"ho_ten": ho_ten, "email": email, "sdt": sdt, "mon_day": mon}, None


def _kiem_mat_khau(mk, nhap_lai):
    if len(mk) < MK_TOI_THIEU:
        return f"Mật khẩu cần ít nhất {MK_TOI_THIEU} ký tự."
    if mk != nhap_lai:
        return "Hai lần nhập mật khẩu không khớp."
    return None


@app.route("/tai-khoan")
@can_dang_nhap("quan_tri")
def tai_khoan():
    ds = db.ds_tai_khoan()
    chon = next((u for u in ds if u["username"] == request.args.get("u")), None)
    return render_template("tai_khoan.html", ds=ds, chon=chon, ds_lop=db.ds_lop(), mk_min=MK_TOI_THIEU,
                           da_co_du_lieu=db.da_co_du_lieu(chon["username"]) if chon else False)


@app.route("/tai-khoan/them", methods=["POST"])
@can_dang_nhap("quan_tri")
def tai_khoan_them():
    f = request.form
    tt, loi = _thong_tin_tk(f)
    un = f.get("username", "").strip().lower()
    if not loi and not re.fullmatch(r"[a-z0-9._]{3,30}", un):
        loi = "Tên đăng nhập 3–30 ký tự, chỉ gồm chữ không dấu, số, dấu chấm hoặc gạch dưới."
    loi = loi or _kiem_mat_khau(f.get("mat_khau", ""), f.get("nhap_lai", ""))
    if not loi:
        try:
            db.them_user(un, tt["ho_ten"], generate_password_hash(f["mat_khau"]),
                         "quan_tri" if f.get("vai_tro") == "quan_tri" else "giao_vien",
                         tt["email"], tt["sdt"], tt["mon_day"])
        except ValueError as e:
            loi = str(e)
    if loi:
        flash(loi, "loi")
        return redirect(url_for("tai_khoan"))
    flash(f"Đã tạo tài khoản {un}.", "ok")
    return redirect(url_for("tai_khoan", u=un))


def _tk_duoc_chon():
    un = request.form.get("username", "")
    if not db.lay_user(un):
        abort(404)
    return un


@app.route("/tai-khoan/sua", methods=["POST"])
@can_dang_nhap("quan_tri")
def tai_khoan_sua():
    un = _tk_duoc_chon()
    tt, loi = _thong_tin_tk(request.form)
    if not loi:
        try:
            db.sua_user(un, tt["ho_ten"], "quan_tri" if request.form.get("vai_tro") == "quan_tri" else "giao_vien",
                        tt["email"], tt["sdt"], tt["mon_day"])
        except ValueError as e:
            loi = str(e)
    flash(loi or "Đã lưu thông tin tài khoản.", "loi" if loi else "ok")
    return redirect(url_for("tai_khoan", u=un))


@app.route("/tai-khoan/lop", methods=["POST"])
@can_dang_nhap("quan_tri")
def tai_khoan_lop():
    un = _tk_duoc_chon()
    co = set(db.ds_lop())
    db.gan_lop_giao_vien(un, [l for l in request.form.getlist("cn") if l in co],
                         [l for l in request.form.getlist("day") if l in co])
    flash("Đã cập nhật lớp chủ nhiệm và lớp dạy.", "ok")
    return redirect(url_for("tai_khoan", u=un))


@app.route("/tai-khoan/dat-lai-mat-khau", methods=["POST"])
@can_dang_nhap("quan_tri")
def tai_khoan_dat_lai():
    un = _tk_duoc_chon()
    loi = _kiem_mat_khau(request.form.get("mat_khau", ""), request.form.get("nhap_lai", ""))
    if not loi:
        db.doi_mat_khau(un, generate_password_hash(request.form["mat_khau"]))
    flash(loi or f"Đã đặt lại mật khẩu cho {un}. Hãy báo mật khẩu mới cho giáo viên.", "loi" if loi else "ok")
    return redirect(url_for("tai_khoan", u=un))


@app.route("/tai-khoan/khoa", methods=["POST"])
@can_dang_nhap("quan_tri")
def tai_khoan_khoa():
    un = _tk_duoc_chon()
    khoa = request.form.get("khoa") == "1"
    if khoa and un == session["user"]:
        flash("Không thể tự khóa tài khoản đang dùng.", "loi")
        return redirect(url_for("tai_khoan", u=un))
    try:
        db.khoa_user(un, khoa)
        flash(f"Đã {'khóa' if khoa else 'mở khóa'} tài khoản {un}.", "ok")
    except ValueError as e:
        flash(str(e), "loi")
    return redirect(url_for("tai_khoan", u=un))


@app.route("/tai-khoan/xoa", methods=["POST"])
@can_dang_nhap("quan_tri")
def tai_khoan_xoa():
    un = _tk_duoc_chon()
    if un == session["user"]:
        flash("Không thể xóa tài khoản đang dùng.", "loi")
        return redirect(url_for("tai_khoan", u=un))
    try:
        db.xoa_user(un)
    except ValueError as e:
        flash(str(e), "loi")
        return redirect(url_for("tai_khoan", u=un))
    flash(f"Đã xóa tài khoản {un}.", "ok")
    return redirect(url_for("tai_khoan"))


@app.route("/doi-mat-khau", methods=["GET", "POST"])
@can_dang_nhap()
def doi_mat_khau():
    if request.method == "POST":
        u = db.lay_user(session["user"])
        if not check_password_hash(u["pw_hash"], request.form.get("mat_khau_cu", "")):
            time.sleep(1)
            flash("Mật khẩu hiện tại không đúng.", "loi")
        else:
            moi = request.form.get("mat_khau", "")
            loi = _kiem_mat_khau(moi, request.form.get("nhap_lai", ""))
            if not loi and moi == request.form.get("mat_khau_cu"):
                loi = "Mật khẩu mới phải khác mật khẩu cũ."
            if loi:
                flash(loi, "loi")
            else:
                db.doi_mat_khau(u["username"], generate_password_hash(moi))
                flash("Đã đổi mật khẩu.", "ok")
                return redirect(url_for("home"))
    return render_template("doi_mat_khau.html", u=db.lay_user(session["user"]), mk_min=MK_TOI_THIEU)


@app.route("/buoi/<int:sid>")
@can_dang_nhap()
def xem_buoi(sid):
    """Xem lại một buổi trong lịch sử: sơ đồ lớp lúc đó, trạng thái từng em, ai ngồi sai chỗ."""
    buoi = lay_buoi_xem(sid)
    rows = db.ds_ban_ghi(sid)
    return render_template("buoi.html", buoi=buoi, tk=db.thong_ke(sid), rows=rows,
                           so_do=_du_lieu_so_do(sid, buoi["lop"], rows, PREVIEW.get(sid)),
                           sua_buoi=sua_duoc_buoi(buoi),
                           nguoi_diem_danh=db.ten_nguoi_dung().get(buoi["nguoi_tao"], buoi["nguoi_tao"]))


@app.route("/seating/chu-nhiem", methods=["POST"])
@can_dang_nhap("quan_tri")
def gan_gvcn():
    lop = request.form.get("lop", "")
    if lop not in db.ds_lop():
        abort(404)
    u = request.form.get("username") or None
    if u and not db.lay_user(u):
        abort(400)
    db.gan_chu_nhiem(lop, u)
    flash(f"Đã cập nhật giáo viên chủ nhiệm lớp {lop}.", "ok")
    return redirect(url_for("seating", lop=lop))


@app.errorhandler(403)
def cam(e):
    return render_template("loi.html", ma=403, msg="Tài khoản của bạn không có quyền vào trang này."), 403


@app.errorhandler(404)
def khong_thay(e):
    return render_template("loi.html", ma=404, msg="Không tìm thấy trang hoặc dữ liệu đã bị xóa."), 404


# --- Lệnh quản trị: flask --app app tao-tai-khoan ------------------------------------------------
@app.cli.command("gan-chu-nhiem")
@click.argument("username")
@click.argument("lop")
def gan_chu_nhiem_cli(username, lop):
    """Gán giáo viên chủ nhiệm: flask --app app gan-chu-nhiem coha 10A1"""
    if not db.lay_user(username):
        raise click.ClickException(f"Không có tài khoản {username}.")
    db.gan_chu_nhiem(lop.upper(), username)
    click.echo(f"{username} là giáo viên chủ nhiệm lớp {lop.upper()}.")


@app.cli.command("tao-tai-khoan")
@click.argument("username")
@click.argument("ho_ten")
@click.option("--quan-tri", is_flag=True, help="Cho phép đăng ký/xóa học sinh")
@click.password_option()
def tao_tai_khoan(username, ho_ten, quan_tri, password):
    db.tao_user(username, ho_ten, generate_password_hash(password), "quan_tri" if quan_tri else "giao_vien")
    click.echo(f"Đã tạo tài khoản {username}.")


def _cong_dang_dung(port):
    import socket
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


if __name__ == "__main__":
    import webbrowser
    URL = "http://127.0.0.1:5000"
    if _cong_dang_dung(5000):
        print("Phần mềm đang chạy rồi -> mở trình duyệt.")
        webbrowser.open(URL)
        raise SystemExit
    print("Bộ nhận diện:", ENGINE.ten)
    print("Đang chạy tại", URL, "- ĐÓNG CỬA SỔ NÀY để tắt phần mềm.")
    if os.environ.get("KHONG_MO_TRINH_DUYET") != "1":
        threading.Timer(1.5, webbrowser.open, args=[URL]).start()
    # Chỉ mở trên chính máy giáo viên (127.0.0.1), không cho máy khác trong mạng truy cập.
    app.run(host="127.0.0.1", port=5000, debug=False)
