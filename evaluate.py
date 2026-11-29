"""Giai đoạn 5: tính Precision / Recall / thời gian từ các buổi ĐÃ XÁC NHẬN trong CSDL.

Đáp án chuẩn (ground truth) = trạng thái cuối cùng sau khi giáo viên duyệt (giáo viên phải
đối chiếu kỹ với điểm danh thủ công song song). Kết quả hệ thống = cột ket_qua_may, tức là
gợi ý của máy TRƯỚC khi giáo viên sửa.

Chạy: python evaluate.py            -> in bảng theo từng buổi và theo điều kiện
      python evaluate.py --csv kq.csv -> ghi thêm file CSV (đã ẩn danh: không có họ tên)
"""
import argparse
from datetime import datetime

import pandas as pd

import config
import db

CO_MAT_THAT = {config.CO_MAT, "ĐI MUỘN"}  # các trạng thái được tính là "có mặt" khi đánh giá


def danh_gia_buoi(sid, tinh_kiem_tra_la_co_mat=False):
    rows = db.ds_ban_ghi(sid)
    that = {r["ma_hs"] for r in rows if r["trang_thai"] in CO_MAT_THAT}
    may_nhan = {"CÓ MẶT"} | ({"CẦN KIỂM TRA"} if tinh_kiem_tra_la_co_mat else set())
    may = {r["ma_hs"] for r in rows if r["ket_qua_may"] in may_nhan}
    tp, fp, fn = len(that & may), len(may - that), len(that - may)
    b = db.lay_buoi(sid)
    sua = None
    if b["xac_nhan_luc"] and b["quet_xong_luc"]:
        sua = (datetime.fromisoformat(b["xac_nhan_luc"]) - datetime.fromisoformat(b["quet_xong_luc"])).total_seconds()
    with db.connect() as con:
        st = con.execute("SELECT * FROM seat_stats WHERE session_id=?", (sid,)).fetchone()
    return {"buoi": sid, "lop": b["lop"], "ngay": b["ngay"], "tiet": b["tiet"],
            "dieu_kien": b["dieu_kien"] or "(không ghi)", "co_mat_that": len(that),
            "TP": tp, "FP": fp, "FN": fn,
            "can_kiem_tra": sum(r["ket_qua_may"] == "CẦN KIỂM TRA" for r in rows),
            "quet_giay": round(b["giay_quet"], 1), "sua_giay": sua,
            # đối chiếu chỗ ngồi (bản 1.4): số chỗ phần mềm đánh dấu; độ đúng của các gợi ý "sai chỗ"
            # và "cần xác minh" do nhóm kiểm tra tại lớp và ghi vào phiếu thực nghiệm
            "dung_cho": st["dung_cho"] if st else None, "sai_cho": st["sai_cho"] if st else None,
            "can_xac_minh": st["can_xac_minh"] if st else None, "ngoai_so_do": st["ngoai_so_do"] if st else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv")
    ap.add_argument("--kiem-tra-la-co-mat", action="store_true",
                    help="Tính các ca 'cần kiểm tra' là hệ thống nhận có mặt (mặc định: không)")
    a = ap.parse_args()
    with db.connect() as con:
        sids = [r[0] for r in con.execute("SELECT id FROM sessions WHERE xac_nhan_luc IS NOT NULL ORDER BY id")]
    if not sids:
        print("Chưa có buổi nào đã xác nhận.")
        return
    df = pd.DataFrame([danh_gia_buoi(s, a.kiem_tra_la_co_mat) for s in sids])
    print(df.to_string(index=False))
    g = df.groupby("dieu_kien")[["TP", "FP", "FN", "co_mat_that", "quet_giay", "sua_giay"]].agg(
        {"TP": "sum", "FP": "sum", "FN": "sum", "co_mat_that": "sum", "quet_giay": "mean", "sua_giay": "mean"})
    g["Precision"] = (g.TP / (g.TP + g.FP)).map("{:.1%}".format)
    g["Recall"] = (g.TP / (g.TP + g.FN)).map("{:.1%}".format)
    print("\nTổng hợp theo điều kiện (quét/sửa = trung bình giây mỗi buổi):")
    print(g.round(1).to_string())
    if a.csv:
        df.to_csv(a.csv, index=False, encoding="utf-8-sig")
        print("Đã ghi", a.csv)


if __name__ == "__main__":
    main()
