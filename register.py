"""GĐ2: đăng ký học sinh trên dòng lệnh (thử nghiệm). Mỗi thư mục dang_ky/HSxxx/ chứa 3–5 ảnh.
Kết quả embeddings.npy CHƯA mã hóa: chỉ dùng ở GĐ2 rồi xóa; từ GĐ3 đăng ký qua web."""
import os, glob, cv2, numpy as np
from insightface.app import FaceAnalysis

app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
app.prepare(ctx_id=-1, det_size=(640, 640))          # ctx_id=-1: chạy bằng CPU

def embed_student(folder):
    vecs = []
    for path in sorted(glob.glob(os.path.join(folder, "*"))):
        img = cv2.imread(path)                      # đọc được .jpg, .jpeg, .png
        if img is None: continue                    # bỏ qua file không phải ảnh
        faces = app.get(img)
        if len(faces) == 1:                         # chỉ nhận ảnh có đúng 1 mặt
            vecs.append(faces[0].normed_embedding)
        else:
            print("  Bỏ qua", path, "-", len(faces), "khuôn mặt")
    if not vecs:
        return None
    mean = np.mean(vecs, axis=0)
    return mean / np.linalg.norm(mean)              # chuẩn hóa lại

db = {}
for folder in sorted(glob.glob("dang_ky/*")):      # mỗi thư mục là một mã HS
    emb = embed_student(folder)
    if emb is not None:
        db[os.path.basename(folder)] = emb
np.save("embeddings.npy", db, allow_pickle=True)   # CHƯA mã hóa: chỉ dùng ở GĐ2
print("Đã đăng ký", len(db), "học sinh")
