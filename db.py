"""Lớp truy cập SQLite. Embedding được mã hóa (Fernet/AES) trước khi ghi vào CSDL."""
import json
import os
import sqlite3
from datetime import datetime

import numpy as np
from cryptography.fernet import Fernet

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    username   TEXT PRIMARY KEY,
    ho_ten     TEXT NOT NULL,
    pw_hash    TEXT NOT NULL,
    vai_tro    TEXT NOT NULL DEFAULT 'giao_vien'   -- 'giao_vien' | 'quan_tri'
);

CREATE TABLE IF NOT EXISTS students (
    ma_hs        TEXT PRIMARY KEY,
    ho_ten       TEXT NOT NULL,
    lop          TEXT NOT NULL,
    embedding    BLOB NOT NULL,                -- vector 512 chiều float32, ĐÃ MÃ HÓA
    so_anh       INTEGER NOT NULL,             -- số ảnh hợp lệ dùng để tạo embedding
    da_dong_y    INTEGER NOT NULL CHECK (da_dong_y = 1),  -- chưa đồng ý thì không ghi được
    ngay_dang_ky TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    lop           TEXT NOT NULL,
    ngay          TEXT NOT NULL,               -- YYYY-MM-DD
    tiet          INTEGER NOT NULL,
    dieu_kien     TEXT,                        -- điều kiện thử nghiệm (GĐ5): Chuẩn / Thiếu sáng / ...
    nguoi_tao     TEXT NOT NULL,
    so_anh        INTEGER NOT NULL DEFAULT 0,
    so_mat        INTEGER NOT NULL DEFAULT 0,  -- số khuôn mặt phát hiện được
    so_mat_la     INTEGER NOT NULL DEFAULT 0,  -- số khuôn mặt không khớp ai
    giay_quet     REAL NOT NULL DEFAULT 0,     -- tổng thời gian nhận diện (giây)
    bat_dau       TEXT NOT NULL,               -- lúc tạo buổi (ISO)
    quet_xong_luc TEXT,                        -- lúc xong lượt quét cuối (để đo thời gian giáo viên sửa)
    xac_nhan_luc  TEXT,                        -- lúc giáo viên bấm xác nhận (ISO); NULL = chưa xác nhận
    UNIQUE (lop, ngay, tiet)
);

CREATE TABLE IF NOT EXISTS records (
    session_id  INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    ma_hs       TEXT NOT NULL REFERENCES students(ma_hs) ON DELETE CASCADE,
    ket_qua_may TEXT NOT NULL,      -- kết quả hệ thống: CÓ MẶT / CẦN KIỂM TRA / KHÔNG NHẬN RA (dùng để đánh giá)
    trang_thai  TEXT NOT NULL,      -- trạng thái cuối cùng sau khi giáo viên duyệt
    do_tin_cay  REAL,               -- cosine cao nhất; NULL nếu không nhận ra
    can_kiem_tra INTEGER NOT NULL DEFAULT 0,  -- 1 = sát ngưỡng, giáo viên phải chọn
    da_sua      INTEGER NOT NULL DEFAULT 0,   -- 1 = giáo viên đã đổi so với gợi ý
    PRIMARY KEY (session_id, ma_hs)
);

-- Sơ đồ lớp (thêm ở bản 1.1; bảng mới, không đụng tới dữ liệu cũ)
CREATE TABLE IF NOT EXISTS class_layout (
    lop          TEXT PRIMARY KEY,
    so_hang      INTEGER NOT NULL,   -- số hàng bàn (từ bàn đầu tới bàn cuối)
    so_cot       INTEGER NOT NULL,   -- số chỗ ngồi trên một hàng
    cho_moi_ban  INTEGER NOT NULL DEFAULT 2   -- số chỗ một bàn (để vẽ lối đi)
);
CREATE TABLE IF NOT EXISTS seats (
    lop    TEXT NOT NULL,
    hang   INTEGER NOT NULL,         -- 0 = hàng đầu (gần bảng)
    cot    INTEGER NOT NULL,         -- 0 = bên trái khi nhìn lên bảng
    ma_hs  TEXT NOT NULL UNIQUE REFERENCES students(ma_hs) ON DELETE CASCADE,
    PRIMARY KEY (lop, hang, cot)
);
-- Giáo viên chủ nhiệm (bản 1.2): mỗi lớp một GVCN, được sửa sơ đồ lớp mình
CREATE TABLE IF NOT EXISTS chu_nhiem (
    lop       TEXT PRIMARY KEY,
    username  TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE
);
-- Bản 3.0: 4 góc giáo viên bấm trên ảnh ở lần điểm danh gần nhất của lớp (để gợi ý lần sau).
-- Chỉ là tọa độ 4 điểm trên ảnh, không có ảnh và không gắn với học sinh.
CREATE TABLE IF NOT EXISTS goc_anh (
    lop       TEXT PRIMARY KEY,
    du_lieu   TEXT NOT NULL,     -- JSON [{"goc": [[x, y] x4], "tu", "den", "ti_le"}] theo thứ tự ảnh
    cap_nhat  TEXT NOT NULL
);
-- Bản 2.0: phiên bản sơ đồ lớp. Mỗi lần lưu sơ đồ tạo một phiên bản mới, bản cũ được giữ
-- để các buổi điểm danh cũ hiện đúng sơ đồ lúc đó.
CREATE TABLE IF NOT EXISTS so_do_phien_ban (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    lop          TEXT NOT NULL,
    so_hang      INTEGER NOT NULL,
    so_cot       INTEGER NOT NULL,
    cho_moi_ban  INTEGER NOT NULL,
    cho          TEXT NOT NULL,      -- JSON {ma_hs: [hang, cot]}
    nguoi_tao    TEXT,
    tao_luc      TEXT NOT NULL,
    ghi_chu      TEXT
);
CREATE TABLE IF NOT EXISTS buoi_so_do (
    session_id   INTEGER PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
    phien_ban_id INTEGER NOT NULL REFERENCES so_do_phien_ban(id)
);
-- Bản 2.0: kết quả đối chiếu chỗ ngồi của từng buổi (ai ngồi chỗ nào, sai chỗ, cần xác minh).
-- Xóa cùng buổi; xóa khi học sinh rút khỏi nghiên cứu; xóa toàn bộ khi kết thúc đề tài.
CREATE TABLE IF NOT EXISTS buoi_cho_ngoi (
    session_id  INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    hang        INTEGER NOT NULL,
    cot         INTEGER NOT NULL,
    tt          TEXT NOT NULL,       -- dung_cho / sai_cho / kiem_tra / xac_minh / vang / trong / co_mat
    ma_cho      TEXT,                -- em được xếp ở chỗ này
    ma_ngoi     TEXT,                -- em hệ thống thấy đang ngồi ở chỗ này
    PRIMARY KEY (session_id, hang, cot)
);
-- Bản 2.0: phân công giảng dạy (giáo viên bộ môn được điểm danh lớp mình dạy)
CREATE TABLE IF NOT EXISTS phan_cong (
    username  TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
    lop       TEXT NOT NULL,
    PRIMARY KEY (username, lop)
);
-- Bản 2.1: danh sách lớp học (quản trị thêm, sửa, đổi tên, xóa)
CREATE TABLE IF NOT EXISTS lop_hoc (
    ten       TEXT PRIMARY KEY,
    khoi      TEXT,
    nam_hoc   TEXT,
    tao_luc   TEXT NOT NULL
);
-- Số liệu tổng hợp đối chiếu chỗ ngồi mỗi buổi (để đánh giá ở GĐ5; không lưu vị trí từng em)
CREATE TABLE IF NOT EXISTS seat_stats (
    session_id    INTEGER PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
    dung_cho      INTEGER NOT NULL DEFAULT 0,
    sai_cho       INTEGER NOT NULL DEFAULT 0,
    can_xac_minh  INTEGER NOT NULL DEFAULT 0,
    ngoai_so_do   INTEGER NOT NULL DEFAULT 0
);
"""

MAY_CO_MAT, MAY_KIEM_TRA, MAY_KHONG = "CÓ MẶT", "CẦN KIỂM TRA", "KHÔNG NHẬN RA"


# --- Kết nối và mã hóa ----------------------------------------------------------------
def _fernet():
    if not os.path.exists(config.KEY_PATH):
        with open(config.KEY_PATH, "wb") as f:
            f.write(Fernet.generate_key())
        try:
            os.chmod(config.KEY_PATH, 0o600)
        except OSError:
            pass
    with open(config.KEY_PATH, "rb") as f:
        return Fernet(f.read())


_F = None


def fernet():
    global _F
    if _F is None:
        _F = _fernet()
    return _F


def ma_hoa(vec):
    return fernet().encrypt(np.asarray(vec, np.float32).tobytes())


def giai_ma(blob):
    return np.frombuffer(fernet().decrypt(blob), np.float32)


def connect():
    con = sqlite3.connect(config.DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db():
    with connect() as con:
        con.executescript(SCHEMA)
        # Nâng cấp lên 2.0: lớp đã có sơ đồ nhưng chưa có phiên bản -> tạo phiên bản ban đầu
        for lay in con.execute("SELECT * FROM class_layout WHERE lop NOT IN (SELECT lop FROM so_do_phien_ban)").fetchall():
            cho = {r["ma_hs"]: [r["hang"], r["cot"]]
                   for r in con.execute("SELECT * FROM seats WHERE lop=?", (lay["lop"],))}
            con.execute("INSERT INTO so_do_phien_ban (lop, so_hang, so_cot, cho_moi_ban, cho, nguoi_tao, tao_luc, ghi_chu) "
                        "VALUES (?,?,?,?,?,?,?,?)",
                        (lay["lop"], lay["so_hang"], lay["so_cot"], lay["cho_moi_ban"], json.dumps(cho), None,
                         now(), "Sơ đồ ban đầu"))
        # Bản 2.2: thông tin thêm của tài khoản (email, số điện thoại, môn dạy, khóa)
        cot = {r[1] for r in con.execute("PRAGMA table_info(users)")}
        for ten, kieu in (("email", "TEXT"), ("sdt", "TEXT"), ("mon_day", "TEXT"),
                          ("khoa", "INTEGER NOT NULL DEFAULT 0"), ("tao_luc", "TEXT")):
            if ten not in cot:
                con.execute(f"ALTER TABLE users ADD COLUMN {ten} {kieu}")
        # Bản 3.0: bỏ camera cố định / camera IP -> xóa địa chỉ camera (đã mã hóa) và vị trí tự học
        con.execute("DROP TABLE IF EXISTS camera_nguon")
        con.execute("DROP TABLE IF EXISTS camera_calib")
        # Bản 2.1: tên phiên bản tự tạo ngắn gọn hơn
        con.execute("UPDATE so_do_phien_ban SET ghi_chu='Sơ đồ ban đầu' "
                    "WHERE ghi_chu LIKE 'Phiên bản ban đầu (tạo tự động%'")
        # Bản 2.1: đưa các lớp đã có (từ học sinh, sơ đồ, buổi điểm danh) vào danh sách lớp
        for (lop,) in con.execute("SELECT lop FROM students UNION SELECT lop FROM class_layout "
                                  "UNION SELECT lop FROM sessions").fetchall():
            con.execute("INSERT OR IGNORE INTO lop_hoc (ten, khoi, tao_luc) VALUES (?,?,?)",
                        (lop, _doan_khoi(lop), now()))


def now():
    return datetime.now().isoformat(timespec="seconds")


# --- Tài khoản ---------------------------------------------------------------------------
def tao_user(username, ho_ten, pw_hash, vai_tro="giao_vien", email=None, sdt=None, mon_day=None):
    """Tạo mới; nếu tên đăng nhập đã có thì cập nhật (dùng cho lệnh tao-tai-khoan)."""
    with connect() as con:
        con.execute("INSERT INTO users (username, ho_ten, pw_hash, vai_tro, email, sdt, mon_day, tao_luc) "
                    "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(username) DO UPDATE SET "
                    "ho_ten=excluded.ho_ten, pw_hash=excluded.pw_hash, vai_tro=excluded.vai_tro",
                    (username, ho_ten, pw_hash, vai_tro, email, sdt, mon_day, now()))


def them_user(username, ho_ten, pw_hash, vai_tro, email=None, sdt=None, mon_day=None):
    """Bản 2.2: thêm tài khoản từ trang Tài khoản; báo lỗi nếu tên đăng nhập đã có."""
    if lay_user(username):
        raise ValueError(f"Tên đăng nhập {username} đã có.")
    tao_user(username, ho_ten, pw_hash, vai_tro, email, sdt, mon_day)


def _so_quan_tri_hoat_dong(con, tru=None):
    return con.execute("SELECT COUNT(*) FROM users WHERE vai_tro='quan_tri' AND khoa=0 AND username!=?",
                       (tru or "",)).fetchone()[0]


def sua_user(username, ho_ten, vai_tro, email, sdt, mon_day):
    with connect() as con:
        if vai_tro != "quan_tri" and _so_quan_tri_hoat_dong(con, username) == 0:
            raise ValueError("Phải còn ít nhất một tài khoản quản trị đang hoạt động.")
        con.execute("UPDATE users SET ho_ten=?, vai_tro=?, email=?, sdt=?, mon_day=? WHERE username=?",
                    (ho_ten, vai_tro, email, sdt, mon_day, username))


def doi_mat_khau(username, pw_hash):
    with connect() as con:
        con.execute("UPDATE users SET pw_hash=? WHERE username=?", (pw_hash, username))


def khoa_user(username, khoa=True):
    with connect() as con:
        if khoa and _so_quan_tri_hoat_dong(con, username) == 0:
            raise ValueError("Phải còn ít nhất một tài khoản quản trị đang hoạt động.")
        con.execute("UPDATE users SET khoa=? WHERE username=?", (1 if khoa else 0, username))


def da_co_du_lieu(username):
    """Tài khoản đã điểm danh hoặc đã sửa sơ đồ thì chỉ được khóa, không xóa (để lịch sử ghi đúng người)."""
    with connect() as con:
        return (con.execute("SELECT COUNT(*) FROM sessions WHERE nguoi_tao=?", (username,)).fetchone()[0]
                + con.execute("SELECT COUNT(*) FROM so_do_phien_ban WHERE nguoi_tao=?", (username,)).fetchone()[0]) > 0


def xoa_user(username):
    if da_co_du_lieu(username):
        raise ValueError("Tài khoản này đã có dữ liệu điểm danh hoặc sơ đồ, chỉ có thể khóa.")
    with connect() as con:
        if _so_quan_tri_hoat_dong(con, username) == 0:
            raise ValueError("Phải còn ít nhất một tài khoản quản trị đang hoạt động.")
        con.execute("DELETE FROM chu_nhiem WHERE username=?", (username,))
        con.execute("DELETE FROM phan_cong WHERE username=?", (username,))
        con.execute("DELETE FROM users WHERE username=?", (username,))


def ds_tai_khoan():
    with connect() as con:
        ds = [dict(r) for r in con.execute("SELECT * FROM users ORDER BY vai_tro DESC, khoa, ho_ten")]
        for u in ds:
            u["lop_cn"] = [r[0] for r in con.execute("SELECT lop FROM chu_nhiem WHERE username=? ORDER BY lop",
                                                      (u["username"],))]
            u["lop_day"] = [r[0] for r in con.execute("SELECT lop FROM phan_cong WHERE username=? ORDER BY lop",
                                                       (u["username"],))]
            u["so_buoi"] = con.execute("SELECT COUNT(*) FROM sessions WHERE nguoi_tao=?",
                                       (u["username"],)).fetchone()[0]
        return ds


def gan_lop_giao_vien(username, lop_cn, lop_day):
    """Đặt lại lớp chủ nhiệm và lớp dạy của một giáo viên. Lớp đã có GVCN khác thì chuyển sang giáo viên này."""
    with connect() as con:
        con.execute("DELETE FROM chu_nhiem WHERE username=?", (username,))
        con.executemany("INSERT OR REPLACE INTO chu_nhiem VALUES (?,?)", [(l, username) for l in lop_cn])
        con.execute("DELETE FROM phan_cong WHERE username=?", (username,))
        con.executemany("INSERT OR IGNORE INTO phan_cong VALUES (?,?)", [(username, l) for l in lop_day])


def lay_user(username):
    with connect() as con:
        return con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()


# --- Học sinh ---------------------------------------------------------------------------
def _doan_khoi(lop):
    import re
    m = re.match(r"\d+", lop or "")
    return m.group(0) if m else None


def luu_hoc_sinh(ma_hs, ho_ten, lop, embedding, so_anh, da_dong_y):
    if not da_dong_y:
        raise ValueError("Chưa có giấy đồng ý, không được lưu.")
    with connect() as con:
        con.execute("INSERT OR IGNORE INTO lop_hoc (ten, khoi, tao_luc) VALUES (?,?,?)", (lop, _doan_khoi(lop), now()))
        con.execute(
            "INSERT OR REPLACE INTO students VALUES (?,?,?,?,?,?,?)",
            (ma_hs, ho_ten, lop, ma_hoa(embedding), so_anh, 1, now()),
        )


def xoa_hoc_sinh(ma_hs):
    """Học sinh rút khỏi nghiên cứu: xóa embedding và mọi bản ghi điểm danh của em."""
    with connect() as con:
        con.execute("DELETE FROM records WHERE ma_hs=?", (ma_hs,))
        con.execute("DELETE FROM seats WHERE ma_hs=?", (ma_hs,))
        con.execute("UPDATE buoi_cho_ngoi SET ma_cho=NULL WHERE ma_cho=?", (ma_hs,))
        con.execute("UPDATE buoi_cho_ngoi SET ma_ngoi=NULL WHERE ma_ngoi=?", (ma_hs,))
        for r in con.execute("SELECT id, cho FROM so_do_phien_ban WHERE cho LIKE ?", (f'%"{ma_hs}"%',)).fetchall():
            cho = json.loads(r["cho"])
            cho.pop(ma_hs, None)
            con.execute("UPDATE so_do_phien_ban SET cho=? WHERE id=?", (json.dumps(cho), r["id"]))
        con.execute("DELETE FROM students WHERE ma_hs=?", (ma_hs,))


def ds_hoc_sinh(lop=None):
    sql = "SELECT ma_hs, ho_ten, lop, so_anh, ngay_dang_ky FROM students"
    args = ()
    if lop:
        sql += " WHERE lop=?"
        args = (lop,)
    with connect() as con:
        return con.execute(sql + " ORDER BY lop, ma_hs", args).fetchall()


def ds_lop():
    with connect() as con:
        return [r[0] for r in con.execute("SELECT ten FROM lop_hoc ORDER BY ten")]


# --- Bản 2.1: quản lý lớp học ------------------------------------------------------------------
BANG_CO_LOP = ["students", "sessions", "class_layout", "seats", "so_do_phien_ban", "chu_nhiem",
               "phan_cong", "goc_anh"]


def ds_lop_chi_tiet():
    with connect() as con:
        return con.execute(
            "SELECT l.*, (SELECT COUNT(*) FROM students s WHERE s.lop=l.ten) AS si_so, "
            "(SELECT u.ho_ten FROM chu_nhiem c JOIN users u ON u.username=c.username WHERE c.lop=l.ten) AS gvcn, "
            "(SELECT COUNT(*) FROM so_do_phien_ban p WHERE p.lop=l.ten) AS so_phien_ban, "
            "(SELECT COUNT(*) FROM sessions b WHERE b.lop=l.ten) AS so_buoi "
            "FROM lop_hoc l ORDER BY l.ten").fetchall()


def tao_lop(ten, khoi=None, nam_hoc=None):
    with connect() as con:
        if con.execute("SELECT 1 FROM lop_hoc WHERE ten=?", (ten,)).fetchone():
            raise ValueError(f"Lớp {ten} đã có.")
        con.execute("INSERT INTO lop_hoc VALUES (?,?,?,?)", (ten, khoi, nam_hoc, now()))


def sua_lop(ten_cu, ten_moi, khoi, nam_hoc):
    """Sửa thông tin lớp; đổi tên thì cập nhật theo ở mọi bảng (học sinh, buổi, sơ đồ, GVCN...)."""
    with connect() as con:
        if ten_moi != ten_cu:
            if con.execute("SELECT 1 FROM lop_hoc WHERE ten=?", (ten_moi,)).fetchone():
                raise ValueError(f"Đã có lớp tên {ten_moi}.")
            con.execute("INSERT INTO lop_hoc SELECT ?, khoi, nam_hoc, tao_luc FROM lop_hoc WHERE ten=?", (ten_moi, ten_cu))
            for bang in BANG_CO_LOP:
                con.execute(f"UPDATE {bang} SET lop=? WHERE lop=?", (ten_moi, ten_cu))
            con.execute("DELETE FROM lop_hoc WHERE ten=?", (ten_cu,))
        con.execute("UPDATE lop_hoc SET khoi=?, nam_hoc=? WHERE ten=?", (khoi, nam_hoc, ten_moi))


def xoa_lop(ten):
    """Chỉ xóa được lớp không còn học sinh. Xóa kèm sơ đồ, phân công; buổi cũ vẫn giữ trong lịch sử."""
    with connect() as con:
        if con.execute("SELECT 1 FROM students WHERE lop=?", (ten,)).fetchone():
            raise ValueError(f"Lớp {ten} còn học sinh, hãy chuyển học sinh sang lớp khác trước.")
        for bang in ("class_layout", "seats", "chu_nhiem", "phan_cong", "goc_anh"):
            con.execute(f"DELETE FROM {bang} WHERE lop=?", (ten,))
        con.execute("DELETE FROM lop_hoc WHERE ten=?", (ten,))


def chuyen_lop(ds_ma, lop_moi):
    """Chuyển học sinh sang lớp khác. Em bị bỏ khỏi sơ đồ hiện tại của lớp cũ; lịch sử điểm danh cũ giữ nguyên."""
    with connect() as con:
        if not con.execute("SELECT 1 FROM lop_hoc WHERE ten=?", (lop_moi,)).fetchone():
            raise ValueError(f"Không có lớp {lop_moi}.")
        n = 0
        for ma in ds_ma:
            r = con.execute("SELECT lop FROM students WHERE ma_hs=?", (ma,)).fetchone()
            if not r or r["lop"] == lop_moi:
                continue
            con.execute("DELETE FROM seats WHERE ma_hs=?", (ma,))
            con.execute("UPDATE students SET lop=? WHERE ma_hs=?", (lop_moi, ma))
            n += 1
        return n


def embeddings_cua_lop(lop):
    """Trả về (danh sách mã HS, ma trận embedding (N, 512)). Chỉ giải mã trong RAM."""
    with connect() as con:
        rows = con.execute("SELECT ma_hs, embedding FROM students WHERE lop=? ORDER BY ma_hs",
                           (lop,)).fetchall()
    if not rows:
        return [], np.zeros((0, 512), np.float32)
    return [r["ma_hs"] for r in rows], np.stack([giai_ma(r["embedding"]) for r in rows])


# --- Buổi điểm danh ---------------------------------------------------------------------
def tao_hoac_lay_buoi(lop, ngay, tiet, nguoi_tao, dieu_kien=None):
    """Tạo buổi mới (mọi học sinh của lớp mặc định VẮNG). Nếu buổi đã có thì trả về id cũ."""
    with connect() as con:
        r = con.execute("SELECT id FROM sessions WHERE lop=? AND ngay=? AND tiet=?",
                        (lop, ngay, tiet)).fetchone()
        if r:
            return r["id"]
        cur = con.execute(
            "INSERT INTO sessions (lop, ngay, tiet, dieu_kien, nguoi_tao, bat_dau) VALUES (?,?,?,?,?,?)",
            (lop, ngay, tiet, dieu_kien, nguoi_tao, now()))
        sid = cur.lastrowid
        pb = con.execute("SELECT MAX(id) FROM so_do_phien_ban WHERE lop=?", (lop,)).fetchone()[0]
        if pb:
            con.execute("INSERT INTO buoi_so_do VALUES (?,?)", (sid, pb))
        con.executemany(
            "INSERT INTO records (session_id, ma_hs, ket_qua_may, trang_thai) VALUES (?,?,?,?)",
            [(sid, r["ma_hs"], MAY_KHONG, config.VANG)
             for r in con.execute("SELECT ma_hs FROM students WHERE lop=?", (lop,))])
        return sid


def cap_nhat_ket_qua(sid, matches, so_anh, so_mat, so_mat_la, giay):
    """Ghi kết quả nhận diện của một lượt quét. Nếu quét nhiều ảnh, giữ điểm cao nhất mỗi em."""
    with connect() as con:
        for ma_hs, score in matches.items():
            old = con.execute("SELECT do_tin_cay FROM records WHERE session_id=? AND ma_hs=?",
                              (sid, ma_hs)).fetchone()
            if old is None or (old["do_tin_cay"] is not None and old["do_tin_cay"] >= score):
                continue
            if score >= config.THRESH + config.MARGIN:
                may, tt, ck = MAY_CO_MAT, config.CO_MAT, 0
            else:
                may, tt, ck = MAY_KIEM_TRA, config.VANG, 1
            con.execute(
                "UPDATE records SET ket_qua_may=?, trang_thai=?, do_tin_cay=?, can_kiem_tra=?, da_sua=0 "
                "WHERE session_id=? AND ma_hs=?", (may, tt, score, ck, sid, ma_hs))
        con.execute(
            "UPDATE sessions SET so_anh=so_anh+?, so_mat=so_mat+?, so_mat_la=so_mat_la+?, "
            "giay_quet=giay_quet+?, quet_xong_luc=?, xac_nhan_luc=NULL WHERE id=?",
            (so_anh, so_mat, so_mat_la, giay, now(), sid))


def lay_buoi(sid):
    with connect() as con:
        return con.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()


def ds_buoi_gan_day(n=8):
    with connect() as con:
        return con.execute(
            "SELECT s.*, (SELECT COUNT(*) FROM records r WHERE r.session_id=s.id AND r.trang_thai=?) AS co_mat, "
            "(SELECT COUNT(*) FROM records r WHERE r.session_id=s.id) AS si_so "
            "FROM sessions s ORDER BY s.id DESC LIMIT ?", (config.CO_MAT, n)).fetchall()


def ds_ban_ghi(sid):
    with connect() as con:
        return con.execute(
            "SELECT r.*, s.ho_ten FROM records r JOIN students s ON s.ma_hs=r.ma_hs "
            "WHERE r.session_id=? ORDER BY r.ma_hs", (sid,)).fetchall()


def thong_ke(sid):
    rows = ds_ban_ghi(sid)
    tk = {"si_so": len(rows),
          "co_mat": sum(r["trang_thai"] == config.CO_MAT and not r["can_kiem_tra"] for r in rows),
          "kiem_tra": sum(bool(r["can_kiem_tra"]) for r in rows)}
    tk["vang"] = tk["si_so"] - tk["co_mat"] - tk["kiem_tra"]
    return tk


def luu_duyet(sid, trang_thai_moi, xac_nhan):
    """trang_thai_moi: {ma_hs: trạng thái}. Hàng được chọn thì hết 'cần kiểm tra'."""
    with connect() as con:
        for r in con.execute("SELECT ma_hs, ket_qua_may FROM records WHERE session_id=?", (sid,)).fetchall():
            tt = trang_thai_moi.get(r["ma_hs"])
            if tt is None or tt not in config.TRANG_THAI:
                continue
            goi_y = config.CO_MAT if r["ket_qua_may"] == MAY_CO_MAT else config.VANG
            con.execute(
                "UPDATE records SET trang_thai=?, can_kiem_tra=0, da_sua=? WHERE session_id=? AND ma_hs=?",
                (tt, int(tt != goi_y), sid, r["ma_hs"]))
        if xac_nhan:
            con.execute("UPDATE sessions SET xac_nhan_luc=? WHERE id=?", (now(), sid))


# --- Sơ đồ lớp ---------------------------------------------------------------------------
def lay_so_do(lop):
    """Trả về (layout dict, {ma_hs: [hang, cot]}, da_luu). Chưa lưu thì tự xếp theo mã HS."""
    hs = [r["ma_hs"] for r in ds_hoc_sinh(lop)]
    with connect() as con:
        lay = con.execute("SELECT * FROM class_layout WHERE lop=?", (lop,)).fetchone()
        rows = con.execute("SELECT ma_hs, hang, cot FROM seats WHERE lop=?", (lop,)).fetchall()
    if lay:
        layout = {"so_hang": lay["so_hang"], "so_cot": lay["so_cot"], "cho_moi_ban": lay["cho_moi_ban"]}
        cho = {r["ma_hs"]: [r["hang"], r["cot"]] for r in rows if r["ma_hs"] in hs}
        return layout, cho, True
    so_cot = 8
    layout = {"so_hang": max(5, -(-len(hs) // so_cot)), "so_cot": so_cot, "cho_moi_ban": 2}
    return layout, {m: [k // so_cot, k % so_cot] for k, m in enumerate(hs)}, False


def luu_so_do(lop, so_hang, so_cot, cho_moi_ban, cho, nguoi_tao=None, ghi_chu="Chỉnh sửa sơ đồ"):
    """cho: {ma_hs: (hang, cot)}. Bỏ qua chỗ ngoài khung và chỗ trùng. Mỗi lần lưu tạo một phiên bản mới."""
    hop_le = {r["ma_hs"] for r in ds_hoc_sinh(lop)}
    da_dung, ghi = set(), []
    for ma, (h, c) in cho.items():
        if ma in hop_le and 0 <= h < so_hang and 0 <= c < so_cot and (h, c) not in da_dung:
            da_dung.add((h, c))
            ghi.append((lop, h, c, ma))
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO class_layout VALUES (?,?,?,?)", (lop, so_hang, so_cot, cho_moi_ban))
        con.execute("DELETE FROM seats WHERE lop=?", (lop,))
        con.executemany("INSERT INTO seats VALUES (?,?,?,?)", ghi)
        con.execute("INSERT INTO so_do_phien_ban (lop, so_hang, so_cot, cho_moi_ban, cho, nguoi_tao, tao_luc, ghi_chu) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (lop, so_hang, so_cot, cho_moi_ban, json.dumps({m: [h, c] for _, h, c, m in ghi}),
                     nguoi_tao, now(), ghi_chu))
    return len(ghi)


# --- Giáo viên chủ nhiệm ---------------------------------------------------------------
def gan_chu_nhiem(lop, username):
    """username rỗng/None = bỏ GVCN của lớp."""
    with connect() as con:
        if username:
            con.execute("INSERT OR REPLACE INTO chu_nhiem VALUES (?,?)", (lop, username))
        else:
            con.execute("DELETE FROM chu_nhiem WHERE lop=?", (lop,))


def lay_chu_nhiem(lop):
    with connect() as con:
        return con.execute("SELECT u.username, u.ho_ten FROM chu_nhiem c JOIN users u ON u.username=c.username "
                           "WHERE c.lop=?", (lop,)).fetchone()


def lop_chu_nhiem(username):
    with connect() as con:
        return [r[0] for r in con.execute("SELECT lop FROM chu_nhiem WHERE username=? ORDER BY lop", (username,))]


def ds_giao_vien():
    with connect() as con:
        return con.execute("SELECT username, ho_ten FROM users WHERE vai_tro='giao_vien' AND khoa=0 "
                           "ORDER BY ho_ten").fetchall()


def co_quan_tri():
    with connect() as con:
        return con.execute("SELECT COUNT(*) FROM users WHERE vai_tro='quan_tri'").fetchone()[0] > 0


# --- Đối chiếu chỗ ngồi (bản 3.0: 4 góc bấm trên từng ảnh) ------------------------------------
def luu_goc_anh(lop, ds):
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO goc_anh VALUES (?,?,?)", (lop, json.dumps(ds), now()))


def lay_goc_anh(lop):
    with connect() as con:
        r = con.execute("SELECT du_lieu FROM goc_anh WHERE lop=?", (lop,)).fetchone()
    return json.loads(r[0]) if r else []


def bo_danh_dau_xac_minh(sid):
    """Trước khi đối chiếu lại: bỏ các đánh dấu "cần kiểm tra" do lần đối chiếu trước đặt ra."""
    with connect() as con:
        con.execute("UPDATE records SET can_kiem_tra=0 WHERE session_id=? AND ket_qua_may=? AND da_sua=0",
                    (sid, MAY_KHONG))


def danh_dau_xac_minh(sid, ds_ma):
    """Có người lạ ngồi ở chỗ của em mà máy chưa nhận ra em: buộc giáo viên kiểm tra."""
    with connect() as con:
        con.executemany("UPDATE records SET can_kiem_tra=1 WHERE session_id=? AND ma_hs=? "
                        "AND ket_qua_may=? AND da_sua=0", [(sid, m, MAY_KHONG) for m in ds_ma])


def luu_thong_ke_cho(sid, tong):
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO seat_stats VALUES (?,?,?,?,?)",
                    (sid, tong["dung_cho"] + tong["kiem_tra"], tong["sai_cho"], tong["xac_minh"], tong["ngoai_so_do"]))


def _pb(r):
    return {"id": r["id"], "lop": r["lop"], "tao_luc": r["tao_luc"], "nguoi_tao": r["nguoi_tao"],
            "ghi_chu": r["ghi_chu"], "cho": json.loads(r["cho"]),
            "layout": {"so_hang": r["so_hang"], "so_cot": r["so_cot"], "cho_moi_ban": r["cho_moi_ban"]}}


def ds_phien_ban(lop):
    with connect() as con:
        rows = con.execute("SELECT p.*, u.ho_ten AS ten_nguoi_tao, "
                           "(SELECT COUNT(*) FROM buoi_so_do b WHERE b.phien_ban_id=p.id) AS so_buoi "
                           "FROM so_do_phien_ban p LEFT JOIN users u ON u.username=p.nguoi_tao "
                           "WHERE p.lop=? ORDER BY p.id DESC", (lop,)).fetchall()
        # Buổi trước bản 2.0 chưa gắn phiên bản: đếm theo phiên bản được dùng thay (giống so_do_cua_buoi)
        cu = con.execute("SELECT bat_dau FROM sessions WHERE lop=? AND id NOT IN (SELECT session_id FROM buoi_so_do)",
                         (lop,)).fetchall()
    tang = {}
    if rows and cu:
        tang_dan = sorted(rows, key=lambda r: r["id"])
        for b in cu:
            truoc = [r for r in tang_dan if r["tao_luc"] <= b["bat_dau"]]
            pid = (truoc[-1] if truoc else tang_dan[0])["id"]
            tang[pid] = tang.get(pid, 0) + 1
    out = []
    for r in rows:
        d = _pb(r)
        d.update(ten_nguoi_tao=r["ten_nguoi_tao"], so_buoi=r["so_buoi"] + tang.get(r["id"], 0), so_hs=len(d["cho"]))
        out.append(d)
    return out


def lay_phien_ban(pid):
    with connect() as con:
        r = con.execute("SELECT * FROM so_do_phien_ban WHERE id=?", (pid,)).fetchone()
    return _pb(r) if r else None


def so_do_cua_buoi(sid):
    """(phiên bản sơ đồ dùng trong buổi, gắn_tạm). Buổi cũ chưa gắn thì lấy phiên bản gần nhất trước buổi đó."""
    with connect() as con:
        r = con.execute("SELECT phien_ban_id FROM buoi_so_do WHERE session_id=?", (sid,)).fetchone()
        if r:
            return lay_phien_ban(r[0]), False
        b = con.execute("SELECT lop, bat_dau FROM sessions WHERE id=?", (sid,)).fetchone()
        if not b:
            return None, False
        r = con.execute("SELECT id FROM so_do_phien_ban WHERE lop=? AND tao_luc<=? ORDER BY id DESC LIMIT 1",
                        (b["lop"], b["bat_dau"])).fetchone() or \
            con.execute("SELECT id FROM so_do_phien_ban WHERE lop=? ORDER BY id LIMIT 1", (b["lop"],)).fetchone()
    return (lay_phien_ban(r[0]), True) if r else (None, False)


# --- Bản 2.0: chỗ ngồi thực tế theo buổi -------------------------------------------------------
def luu_cho_ngoi_buoi(sid, cho_pt):
    """cho_pt: kết quả seat_engine.phan_tich()["cho"]."""
    with connect() as con:
        con.execute("DELETE FROM buoi_cho_ngoi WHERE session_id=?", (sid,))
        con.executemany("INSERT INTO buoi_cho_ngoi VALUES (?,?,?,?,?,?)",
                        [(sid, *map(int, k.split(",")), v["tt"], v.get("ma_cho"), v.get("ma_ngoi"))
                         for k, v in cho_pt.items()])


def xoa_cho_ngoi_buoi(sid):
    """Giáo viên bỏ qua đối chiếu chỗ ngồi: xóa kết quả chỗ ngồi đã lưu của buổi."""
    with connect() as con:
        con.execute("DELETE FROM buoi_cho_ngoi WHERE session_id=?", (sid,))
        con.execute("DELETE FROM seat_stats WHERE session_id=?", (sid,))


def lay_cho_ngoi_buoi(sid):
    with connect() as con:
        rows = con.execute("SELECT * FROM buoi_cho_ngoi WHERE session_id=?", (sid,)).fetchall()
    return {f"{r['hang']},{r['cot']}": {"tt": r["tt"], "ma_cho": r["ma_cho"], "ma_ngoi": r["ma_ngoi"]} for r in rows}


# --- Bản 2.0: phân công giảng dạy ------------------------------------------------------------------
def gan_phan_cong(lop, usernames):
    with connect() as con:
        con.execute("DELETE FROM phan_cong WHERE lop=?", (lop,))
        con.executemany("INSERT INTO phan_cong VALUES (?,?)", [(u, lop) for u in usernames])


def lop_duoc_day(username):
    with connect() as con:
        return [r[0] for r in con.execute("SELECT lop FROM phan_cong WHERE username=? ORDER BY lop", (username,))]


def giao_vien_day(lop):
    with connect() as con:
        return [r[0] for r in con.execute("SELECT username FROM phan_cong WHERE lop=?", (lop,))]


def ten_nguoi_dung():
    with connect() as con:
        return {r["username"]: r["ho_ten"] for r in con.execute("SELECT username, ho_ten FROM users")}


# --- Bản 2.0: dữ liệu cho trang chủ ---------------------------------------------------------
def ds_buoi_loc(ds_lop=None, tu=None, den=None, nguoi_tao=None):
    """Buổi điểm danh theo bộ lọc. ds_lop=None: mọi lớp. nguoi_tao: thêm điều kiện HOẶC do người này tạo."""
    dk, args = [], []
    if ds_lop is not None:
        dk_lop = f"lop IN ({','.join('?' * len(ds_lop))})" if ds_lop else "0"
        if nguoi_tao:
            dk.append(f"({dk_lop} OR nguoi_tao=?)")
            args += list(ds_lop) + [nguoi_tao]
        else:
            dk.append(dk_lop)
            args += list(ds_lop)
    if tu:
        dk.append("ngay>=?"); args.append(tu)
    if den:
        dk.append("ngay<=?"); args.append(den)
    sql = "SELECT * FROM sessions" + (" WHERE " + " AND ".join(dk) if dk else "") + " ORDER BY ngay DESC, tiet DESC"
    with connect() as con:
        buoi = con.execute(sql, args).fetchall()
        recs = {}
        if buoi:
            ids = [b["id"] for b in buoi]
            for r in con.execute(f"SELECT r.session_id, r.ma_hs, r.trang_thai, r.can_kiem_tra, s.ho_ten FROM records r "
                                 f"JOIN students s ON s.ma_hs=r.ma_hs WHERE r.session_id IN ({','.join('?' * len(ids))})",
                                 ids):
                recs.setdefault(r["session_id"], []).append(r)
        sai = {r[0]: r[1] for r in con.execute(
            "SELECT session_id, COUNT(*) FROM buoi_cho_ngoi WHERE tt='sai_cho' GROUP BY session_id")}
    return buoi, recs, sai
