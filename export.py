"""Xuất kết quả điểm danh theo đúng định dạng file mẫu của ứng dụng trường (cấu hình trong config.py)."""
import io
from datetime import datetime

import pandas as pd

import config
import db


def bang_xuat(sid):
    buoi = db.lay_buoi(sid)
    ngay = datetime.strptime(buoi["ngay"], "%Y-%m-%d").strftime(config.DINH_DANG_NGAY)
    rows = [{"ma_hs": r["ma_hs"], "ho_ten": r["ho_ten"], "lop": buoi["lop"], "ngay": ngay,
             "tiet": buoi["tiet"], "trang_thai": r["trang_thai"]} for r in db.ds_ban_ghi(sid)]
    df = pd.DataFrame(rows, columns=list(config.COT_XUAT))
    return df.rename(columns=config.COT_XUAT), buoi


def xuat(sid, dinh_dang):
    """Trả về (bytes, tên file, mimetype). dinh_dang: 'csv' hoặc 'xlsx'."""
    df, buoi = bang_xuat(sid)
    ten = f"diem_danh_{buoi['lop']}_{buoi['ngay']}_tiet{buoi['tiet']}"
    if dinh_dang == "csv":
        # utf-8-sig để Excel hiển thị đúng tiếng Việt
        return df.to_csv(index=False).encode("utf-8-sig"), ten + ".csv", "text/csv"
    buf = io.BytesIO()
    df.to_excel(buf, index=False)  # cần openpyxl
    return (buf.getvalue(), ten + ".xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
