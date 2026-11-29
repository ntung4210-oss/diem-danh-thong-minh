"""GĐ2: nhận diện một ảnh lớp trên dòng lệnh. Chạy: python recognize.py anh_lop/lop_hoc.jpg"""
import sys, time, cv2, numpy as np
from insightface.app import FaceAnalysis

THRESH, MARGIN = 0.50, 0.05     # ngưỡng, vùng "cần kiểm tra" (chọn bằng thực nghiệm)
app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
app.prepare(ctx_id=-1, det_size=(1280, 1280))
db = np.load("embeddings.npy", allow_pickle=True).item()
ids = list(db.keys())
mat = np.stack([db[i] for i in ids])                 # (số HS, 512)

t0 = time.time()
faces = app.get(cv2.imread(sys.argv[1]))
print("Phát hiện", len(faces), "khuôn mặt")
if not faces: sys.exit()
sims = np.stack([f.normed_embedding for f in faces]) @ mat.T   # cosine (số mặt, số HS)

# Ghép một-một: xét các cặp (mặt, HS) từ điểm cao xuống thấp;
# mỗi khuôn mặt và mỗi học sinh chỉ được dùng một lần.
ghep, da_dung = {}, set()
for i, j in zip(*np.unravel_index(np.argsort(-sims, axis=None), sims.shape)):
    if sims[i, j] < THRESH - MARGIN: break
    if i in ghep or j in da_dung: continue
    ghep[i] = j; da_dung.add(j)

for i, j in sorted(ghep.items(), key=lambda x: ids[x[1]]):
    s = sims[i, j]
    print(ids[j], "cosine=%.2f" % s, "CÓ MẶT" if s >= THRESH + MARGIN else "CẦN KIỂM TRA")
for i in range(len(faces)):
    if i not in ghep:
        print("Khuôn mặt #%d  điểm cao nhất=%.2f  KHÔNG NHẬN" % (i + 1, sims[i].max()))
print("Chưa thấy:", [ids[j] for j in range(len(ids)) if j not in da_dung], "(xếp vào VẮNG)")
print("Thời gian xử lý: %.1f giây" % (time.time() - t0))
