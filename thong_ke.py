"""Thống kê cho trang chủ (bản 2.0). Chỉ các buổi ĐÃ XÁC NHẬN được tính vào thống kê."""
from datetime import date, timedelta

import config


def khoang_thoi_gian(khoang, hom_nay=None):
    """Trả về (từ ngày, đến ngày, nhãn) dạng YYYY-MM-DD; None = không giới hạn."""
    d = hom_nay or date.today()
    if khoang == "tuan":
        bd = d - timedelta(days=d.weekday())
        return bd.isoformat(), d.isoformat(), "Tuần này"
    if khoang == "thang":
        return d.replace(day=1).isoformat(), d.isoformat(), f"Tháng {d.month}/{d.year}"
    if khoang == "hk":
        for ten, bd, kt in config.HOC_KY:
            if bd <= d.isoformat() <= kt:
                return bd, kt, ten
        return None, None, "Tất cả (ngoài các học kỳ đã khai báo)"
    return None, None, "Tất cả"


def tong_hop(buoi, recs, sai, ten_nguoi):
    co_mat_tt = set(config.TRANG_THAI_CO_MAT)
    co_phep_tt = set(config.TRANG_THAI_CO_PHEP)
    dong, hs = [], {}
    tong_rec = tong_co_mat = 0
    for b in buoi:
        rs = recs.get(b["id"], [])
        da_xn = bool(b["xac_nhan_luc"])
        co = [r for r in rs if r["trang_thai"] in co_mat_tt and not r["can_kiem_tra"]]
        vang = [r for r in rs if r["trang_thai"] not in co_mat_tt]
        dong.append({
            "id": b["id"], "ngay": b["ngay"], "tiet": b["tiet"], "lop": b["lop"], "da_xac_nhan": da_xn,
            "nguoi": ten_nguoi.get(b["nguoi_tao"], b["nguoi_tao"]), "nguoi_tao": b["nguoi_tao"],
            "si_so": len(rs), "co_mat": len(co), "ti_le": len(co) / len(rs) if rs else 0,
            "vang": [{"ten": r["ho_ten"], "ma": r["ma_hs"], "co_phep": r["trang_thai"] in co_phep_tt} for r in vang],
            "sai_cho": sai.get(b["id"], 0)})
        if not da_xn:
            continue
        tong_rec += len(rs)
        tong_co_mat += len(co)
        for r in rs:
            h = hs.setdefault(r["ma_hs"], {"ma": r["ma_hs"], "ten": r["ho_ten"], "lop": b["lop"],
                                           "buoi": 0, "vang": 0, "co_phep": 0, "lan_vang": []})
            h["buoi"] += 1
            if r["trang_thai"] not in co_mat_tt:
                h["vang"] += 1
                h["co_phep"] += r["trang_thai"] in co_phep_tt
                h["lan_vang"].append(f"{b['ngay'][8:10]}/{b['ngay'][5:7]} T{b['tiet']}")
    for h in hs.values():
        h["ti_le_vang"] = h["vang"] / h["buoi"]
        h["du_buoi"] = h["buoi"] >= config.SO_BUOI_TOI_THIEU
    thuong_xuyen_vang = sorted([h for h in hs.values() if h["vang"] and h["ti_le_vang"] >= config.NGUONG_THUONG_XUYEN_VANG],
                               key=lambda h: (-h["ti_le_vang"], -h["vang"], h["ma"]))
    co_mat_deu = [h for h in hs.values() if 1 - h["ti_le_vang"] >= config.NGUONG_THUONG_XUYEN_CO_MAT]
    da_xn = [d for d in dong if d["da_xac_nhan"]]
    return {
        "dong": dong,
        "so_buoi": len(dong), "so_buoi_xn": len(da_xn), "chua_xn": len(dong) - len(da_xn),
        "ti_le_tb": tong_co_mat / tong_rec if tong_rec else None,
        "so_hs": len(hs), "so_hs_co_mat_deu": len(co_mat_deu),
        "ti_le_hs_co_mat_deu": len(co_mat_deu) / len(hs) if hs else None,
        "thuong_xuyen_vang": thuong_xuyen_vang,
        "bieu_do": [{"nhan": f"{d['ngay'][8:10]}/{d['ngay'][5:7]} T{d['tiet']}", "lop": d["lop"], "ti_le": d["ti_le"],
                     "id": d["id"]} for d in reversed(da_xn[:30])],
    }
