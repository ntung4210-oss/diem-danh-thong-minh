// Điểm danh thông minh — tương tác phía trình duyệt (không cần thư viện ngoài)
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const store = {  // localStorage có thể bị chặn: luôn bọc try/catch
    get: (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} },
  };
  const el = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; };
  const tenGoi = (hoTen) => hoTen.trim().split(/\s+/).slice(-1)[0];

  // Vẽ sơ đồ: hàng 0 = gần bảng, cột 0 = bên trái khi nhìn lên bảng.
  // flip = true: nhìn từ bàn giáo viên (bảng ở dưới, trái phải đảo ngược).
  function veSoDo(box, layout, flip, cellFn) {
    box.innerHTML = "";
    const bang = el("div", "board", flip ? "Bảng · Bàn giáo viên (bạn đang đứng ở đây)" : "Bảng · Bàn giáo viên");
    const rows = [...Array(layout.so_hang).keys()];
    const cols = [...Array(layout.so_cot).keys()];
    if (flip) { rows.reverse(); cols.reverse(); }
    if (!flip) box.append(bang);
    const grid = el("div", "seat-rows");
    rows.forEach((h) => {
      const row = el("div", "seat-row");
      row.append(el("span", "row-no", "Hàng " + (h + 1)));
      let desk = null, banTruoc = -1;
      cols.forEach((c) => {  // bàn tính theo cột của sơ đồ, nên khi đảo chiều bàn 3 + bàn 2 vẫn đúng
        const b = Math.floor(c / layout.cho_moi_ban);
        if (b !== banTruoc) { desk = el("div", "desk"); row.append(desk); banTruoc = b; }
        desk.append(cellFn(h, c));
      });
      grid.append(row);
    });
    box.append(grid);
    if (flip) box.append(bang);
    box._layout = layout;
    vuaKhung(box);
  }

  // Co kích thước chỗ ngồi cho vừa bề ngang khung (không phải cuộn ngang)
  function vuaKhung(box) {
    const L = box._layout;
    if (!L || !box.clientWidth) return;
    const cols = L.so_cot, ban = Math.ceil(cols / L.cho_moi_ban);
    const edit = box.classList.contains("editing");
    const gapBan = edit ? 14 : 16, nhan = 52;
    const conLai = box.clientWidth - 8 - nhan - (cols - ban) * 6 - ban * 12 - Math.max(0, ban - 1) * gapBan;
    let w = Math.max(34, Math.min(edit ? 84 : 86, Math.floor(conLai / cols)));
    const dat = () => { box.style.setProperty("--seat-w", w + "px"); box.classList.toggle("nho", w < 66); };
    dat();
    while (box.scrollWidth > box.clientWidth + 1 && w > 34) { w -= 2; dat(); }  // còn tràn thì co tiếp
  }
  let _rz;
  window.addEventListener("resize", () => {
    clearTimeout(_rz);
    _rz = setTimeout(() => $$(".seatmap").forEach(vuaKhung), 120);
  });

  // ---------- Chọn ảnh: tải file, kéo thả, chụp webcam ----------
  $$(".picker").forEach((pk) => {
    const input = $(".picker-input", pk), list = $(".thumbs", pk), zone = $(".dropzone", pk);
    const cam = $(".cam", pk), video = $("video", pk), max = +pk.dataset.max || 6;
    let files = [], stream = null;

    const sync = () => {
      const dt = new DataTransfer();
      files.forEach((f) => dt.items.add(f));
      input.files = dt.files;
      list.innerHTML = "";
      files.forEach((f, i) => {
        const li = document.createElement("li");
        const img = document.createElement("img");
        img.src = URL.createObjectURL(f);
        const x = document.createElement("button");
        x.type = "button"; x.textContent = "×"; x.title = "Bỏ ảnh này";
        x.onclick = () => { files.splice(i, 1); sync(); };
        li.append(img, x); list.append(li);
      });
      pk.dispatchEvent(new CustomEvent("change-files", { bubbles: true, detail: files.length }));
    };
    const add = (fl) => {
      [...fl].filter((f) => f.type.startsWith("image/")).forEach((f) => { if (files.length < max) files.push(f); });
      sync();
    };

    $(".pick-btn", pk).onclick = () => input.click();
    input.addEventListener("change", () => add([...input.files]));  // thêm vào các ảnh đã có (kể cả ảnh webcam)
    zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("over"); });
    zone.addEventListener("dragleave", () => zone.classList.remove("over"));
    zone.addEventListener("drop", (e) => { e.preventDefault(); zone.classList.remove("over"); add(e.dataTransfer.files); });

    const stop = () => { if (stream) stream.getTracks().forEach((t) => t.stop()); stream = null; cam.classList.add("hidden"); };
    $(".cam-btn", pk).onclick = async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1920 }, height: { ideal: 1080 } } });
        video.srcObject = stream; cam.classList.remove("hidden");
      } catch (e) {
        alert("Không mở được webcam: " + e.message + "\nHãy kiểm tra quyền camera của trình duyệt.");
      }
    };
    $(".close-cam", pk).onclick = stop;
    $(".snap-btn", pk).onclick = () => {
      const c = document.createElement("canvas");
      c.width = video.videoWidth; c.height = video.videoHeight;
      c.getContext("2d").drawImage(video, 0, 0);
      c.toBlob((b) => add([new File([b], `webcam_${Date.now()}.jpg`, { type: "image/jpeg" })]), "image/jpeg", 0.92);
    };
    window.addEventListener("beforeunload", stop);
  });

  // Nút gửi: hiện trạng thái đang xử lý (nhận diện có thể mất vài giây)
  $$("form").forEach((f) => f.addEventListener("submit", (e) => {
    const b = e.submitter;
    if (b && b.dataset.busy) { b.classList.add("busy"); b.textContent = b.dataset.busy; }
  }));

  // ---------- Màn hình điểm danh: chuyển ảnh ----------
  $$(".tab[data-show]").forEach((t) => t.onclick = () => {
    $$(".tab").forEach((x) => x.classList.toggle("on", x === t));
    $$(".class-photo").forEach((im) => im.classList.toggle("hidden", im.id !== t.dataset.show));
  });

  // ---------- Sơ đồ chỉ xem (bản 2.0): điểm danh, quản lý sơ đồ, lịch sử buổi ----------
  // D: {layout, cho:{ma:[h,c]}, hs:{ma:{ten}}, tt?:{ma: trạng thái|null}, ds_tt?:[...], vi_tri?:{"h,c":{tt,ma_cho,ma_ngoi}}}
  function veLopChiXem(box, D, flip) {
    const viTri = {}; Object.entries(D.cho || {}).forEach(([m, [h, c]]) => (viTri[h + "," + c] = m));
    const coTT = D.tt && D.ds_tt;
    const oHS = (ma) => {
      const hs = D.hs[ma] || { ten: ma };
      const b = el("div", "seat view");
      if (coTT) {
        const t = D.tt[ma];
        b.classList.add(t == null ? (ma in D.tt ? "st-none" : "plain") : "st" + D.ds_tt.indexOf(t));
        b.title = `${hs.ten} (${ma})` + (t ? " · " + t : ma in D.tt ? " · chưa duyệt" : "");
      } else { b.classList.add("plain"); b.title = `${hs.ten} (${ma})`; }
      b.append(el("span", "ini", tenGoi(hs.ten)[0]), el("span", "nm", tenGoi(hs.ten)), el("span", "ma", ma));
      if (D.vi_tri) {
        const sai = Object.entries(D.vi_tri).find(([, v]) => v.tt === "sai_cho" && v.ma_ngoi === ma);
        const cua = D.cho[ma] && D.vi_tri[D.cho[ma].join(",")];
        if (sai) { const [hh, cc] = sai[0].split(",").map(Number); b.append(el("span", "badge late", `ngồi H${hh + 1}·C${cc + 1}`)); }
        else if (cua && cua.tt === "xac_minh") b.append(el("span", "badge orange", "người lạ ở chỗ"));
        else if (cua && cua.tt === "sai_cho" && cua.ma_ngoi) b.append(el("span", "badge late", tenGoi((D.hs[cua.ma_ngoi] || { ten: "?" }).ten) + " ngồi đây"));
      }
      return b;
    };
    veSoDo(box, D.layout, flip, (h, c) => { const m = viTri[h + "," + c]; return m && D.hs[m] ? oHS(m) : el("span", "seat empty"); });
    const u = box.parentElement.querySelector(".unseated");
    if (u) {
      const chua = Object.keys(D.hs).filter((m) => !(D.cho || {})[m]);
      u.classList.toggle("hidden", !chua.length);
      const s = $("span", u); s.innerHTML = ""; chua.forEach((m) => s.append(oHS(m)));
    }
  }
  function moTaCanXem(D, list) {
    list.innerHTML = "";
    const ten = (m) => (m && D.hs[m] ? D.hs[m].ten : "");
    const vt = (k) => { const [h, c] = k.split(",").map(Number); return `hàng ${h + 1}, chỗ ${c + 1}`; };
    const can = Object.entries(D.vi_tri || {}).filter(([, v]) => v.tt === "sai_cho" || v.tt === "xac_minh");
    if (!can.length) { list.append(el("p", "muted small", D.vi_tri ? "Không có ai ngồi sai chỗ." : "Không có dữ liệu.")); return; }
    can.forEach(([k, v]) => {
      const r = el("div", "rv " + v.tt);
      r.append(el("span", "ini", v.tt === "sai_cho" ? tenGoi(ten(v.ma_ngoi))[0] : "?"));
      const t = el("span");
      t.innerHTML = v.tt === "sai_cho"
        ? `<b>${ten(v.ma_ngoi)}</b> ngồi ở ${vt(k)}` + (v.ma_cho ? `, chỗ của <b>${ten(v.ma_cho)}</b>.` : " (chỗ trống).")
        : `Người không nhận ra ngồi ở ${vt(k)}` + (v.ma_cho ? `, chỗ của <b>${ten(v.ma_cho)}</b>.` : ".");
      r.append(t); list.append(r);
    });
  }
  const bindFlip = (cb, ve, macDinh) => {
    if (!cb) return;
    const v = store.get("so_do_flip");
    cb.checked = v === null ? macDinh : v !== "0";
    cb.addEventListener("change", () => { store.set("so_do_flip", cb.checked ? "1" : "0"); ve(); });
  };

  // Màn hình điểm danh: sơ đồ lớp hiện tại + 2 nút
  const ddMap = $("#ddMap");
  if (ddMap) {
    const sel = $("#lopSel"), flip = $("#flipView");
    let D = null;
    const ve = () => D && veLopChiXem(ddMap, D, flip.checked);
    async function tai() {
      ddMap.innerHTML = '<div class="empty-mini">Đang tải sơ đồ…</div>';
      try {
        const r = await fetch(`/api/so-do/${encodeURIComponent(sel.value)}`);
        D = await r.json();
      } catch (e) { ddMap.innerHTML = '<div class="empty-mini">Không tải được sơ đồ.</div>'; return; }
      $("#mapTitle").textContent = `Sơ đồ lớp ${sel.value}`;
      $("#mapMeta").textContent = `${Object.keys(D.hs).length} học sinh · ` +
        (D.da_luu ? `cập nhật ${D.phien_ban}` : "chưa có sơ đồ đã lưu, đang tự xếp theo mã học sinh");
      const coSoDo = D.co_so_do;
      $("#btnWebcam").disabled = $("#btnUpload").disabled = !coSoDo;
      if (!coSoDo) $("#imgPanel").classList.add("hidden");
      $("#noMap").classList.toggle("hidden", coSoDo);
      ddMap.classList.toggle("hidden", !coSoDo);
      $("#noMapMsg").textContent = D.sua_so_do ? "Hãy tạo sơ đồ trước khi điểm danh." : "Hãy nhờ giáo viên chủ nhiệm tạo sơ đồ lớp trước khi điểm danh.";
      $("#noMapBtn").classList.toggle("hidden", !D.sua_so_do);
      $("#noMapBtn").href = D.link_so_do;
      if (coSoDo) ve();
    }
    sel.addEventListener("change", () => { history.replaceState(null, "", "?lop=" + encodeURIComponent(sel.value)); tai(); });
    bindFlip(flip, ve, true);
    const panel = $("#imgPanel"), pk = $(".picker", panel);
    $("#btnWebcam").onclick = () => { panel.classList.remove("hidden"); $(".cam-btn", pk).click(); };
    $("#btnUpload").onclick = () => { panel.classList.remove("hidden"); $(".pick-btn", pk).click(); };
    pk.addEventListener("change-files", (e) => {
      $("#soAnh").textContent = `${e.detail}/${pk.dataset.max} ảnh`;
      $("#btnNhanDien").disabled = !e.detail;
      $("#btnNhanDien").textContent = e.detail ? `Nhận diện ${e.detail} ảnh` : "Nhận diện";
    });
    tai();
  }

  // Quản lý sơ đồ lớp: sơ đồ hiện tại + xem lại từng phiên bản
  const mgmt = $("#mgmtMap");
  if (mgmt) {
    const D = JSON.parse($("#mgmtData").textContent), flip = $("#flipView");
    let dang = { layout: D.layout, cho: D.cho };
    const ve = () => veLopChiXem(mgmt, { layout: dang.layout, cho: dang.cho, hs: D.hs }, flip.checked);
    bindFlip(flip, ve, false);
    const chon = (pid) => {
      $$(".timeline li").forEach((li) => li.classList.toggle("viewing", li.dataset.pid === String(pid)));
      const p = D.phien_ban.find((x) => x.id === pid);
      const laHienTai = !p || p.id === (D.phien_ban[0] || {}).id;
      dang = p ? { layout: p.layout, cho: p.cho } : { layout: D.layout, cho: D.cho };
      $("#viewTitle").textContent = laHienTai ? "Sơ đồ hiện tại" : `Phiên bản #${pid} (cũ, chỉ xem)`;
      $("#backCurrent").classList.toggle("hidden", laHienTai);
      mgmt.classList.toggle("old", !laHienTai);
      ve();
    };
    $$(".tl-main").forEach((b) => (b.onclick = () => chon(+b.dataset.view)));
    $("#backCurrent").onclick = () => chon((D.phien_ban[0] || {}).id);
    const bn = $("#btnNew"), menu = $("#newMenu");
    bn.onclick = (e) => { e.stopPropagation(); menu.classList.toggle("hidden"); bn.setAttribute("aria-expanded", String(!menu.classList.contains("hidden"))); };
    document.addEventListener("click", () => menu.classList.add("hidden"));
    ve();
  }

  // Xem lại một buổi trong lịch sử
  const hist = $("#histMap");
  if (hist) {
    const D = JSON.parse($("#histData").textContent), flip = $("#flipView");
    const ve = () => veLopChiXem(hist, D, flip.checked);
    bindFlip(flip, ve, true);
    moTaCanXem(D, $("#histReview"));
    ve();
  }

  // Trang chủ: bấm cả dòng để mở buổi
  $$("tr.clickable").forEach((tr) => tr.addEventListener("click", (e) => { if (!e.target.closest("a,button")) location.href = tr.dataset.href; }));
  const hello = $("#heroHello");
  if (hello) {
    const g = new Date().getHours();
    hello.textContent = g < 11 ? "Chào buổi sáng" : g < 14 ? "Chào buổi trưa" : g < 18 ? "Chào buổi chiều" : "Chào buổi tối";
    const s = new Date().toLocaleDateString("vi-VN", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
    $("#heroDate").textContent = s.charAt(0).toUpperCase() + s.slice(1);
  }

  // ---------- Sơ đồ chỗ ngồi sau khi quét ----------
  const scanMap = $("#scanMap");
  if (scanMap) {
    const S = JSON.parse($("#soDoData").textContent);
    const flip = $("#flipView");
    flip.checked = store.get("so_do_flip") !== "0";
    const vt = (k) => { const [h, c] = k.split(",").map(Number); return `hàng ${h + 1}, chỗ ${c + 1}`; };
    const ten = (m) => (m && S.hs[m] ? S.hs[m].ten : "");
    const anh = (m, key) => {
      const src = key ? S.mat_cho[key] : m && S.hs[m] && S.hs[m].mat;
      if (src) { const im = el("img"); im.src = src; im.alt = ""; return im; }
      return el("span", "ini", m ? tenGoi(ten(m))[0] : "?");
    };
    const NHAN = { dung_cho: "Đúng chỗ", kiem_tra: "Cần kiểm tra", sai_cho: "Sai chỗ", xac_minh: "Cần xác minh",
                   vang: "Vắng", trong: "Trống", co_mat: "Có mặt, ngoài khung" };
    function o(h, c) {
      const k = h + "," + c, v = S.vi_tri[k];
      const b = el("div", "seat mk-" + v.tt);
      const ai = v.tt === "sai_cho" ? v.ma_ngoi : v.ma_cho;
      if (v.tt === "trong" && !v.ma_cho) { b.classList.add("empty"); return b; }
      b.append(anh(ai, v.tt === "xac_minh" ? (S.mat_cho[k] ? k : null) : null));
      b.append(el("span", "nm", v.tt === "xac_minh" ? "Chưa rõ" : tenGoi(ten(ai))));
      let sub = NHAN[v.tt];
      if (v.tt === "sai_cho") sub = v.ma_cho ? "chỗ của " + tenGoi(ten(v.ma_cho)) : "ngồi chỗ trống";
      if (v.tt === "xac_minh" && v.ma_cho) sub = "chỗ của " + tenGoi(ten(v.ma_cho));
      if (v.tt === "trong" && v.dang_o) { const [hh, cc] = v.dang_o.split(",").map(Number); sub = `→ đang ở H${hh + 1}·C${cc + 1}`; }
      b.append(el("span", "ma", sub));
      b.title = `${vt(k)} · ${NHAN[v.tt]}` + (v.ma_cho ? ` · chỗ của ${ten(v.ma_cho)} (${v.ma_cho})` : "") +
        (v.ma_ngoi && v.ma_ngoi !== v.ma_cho ? ` · đang ngồi: ${ten(v.ma_ngoi)}` : "") + (v.score ? ` · độ tin cậy ${v.score.toFixed(2)}` : "");
      return b;
    }
    function ve() {
      veSoDo(scanMap, S.layout, flip.checked, o);
      const list = $("#reviewList"); list.innerHTML = "";
      const can = Object.entries(S.vi_tri).filter(([, v]) => v.tt === "sai_cho" || v.tt === "xac_minh");
      if (!can.length) { list.append(el("p", "muted small", "Không có chỗ nào cần giáo viên xem thêm.")); return; }
      list.append(el("h3", null, `Cần giáo viên xem (${can.length})`));
      can.forEach(([k, v]) => {
        const r = el("div", "rv " + v.tt);
        r.append(anh(v.tt === "sai_cho" ? v.ma_ngoi : null, v.tt === "xac_minh" && S.mat_cho[k] ? k : null));
        const t = el("span");
        t.innerHTML = v.tt === "sai_cho"
          ? `<b>${ten(v.ma_ngoi)}</b> (${v.ma_ngoi}) đang ngồi ở ${vt(k)}` + (v.ma_cho ? `, là chỗ của <b>${ten(v.ma_cho)}</b>.` : " (chỗ trống).")
          : `Có người ở ${vt(k)} nhưng <b>không nhận ra</b>` + (v.ma_cho ? `. Đây là chỗ của <b>${ten(v.ma_cho)}</b>; em được chuyển sang <b>cần kiểm tra</b> để giáo viên xác nhận.` : ".");
        r.append(t); list.append(r);
      });
    }
    flip.addEventListener("change", () => { store.set("so_do_flip", flip.checked ? "1" : "0"); ve(); });
    ve();
  }
  $$(".vs[data-pane]").forEach((b) => b.onclick = () => {
    $$(".vs[data-pane]").forEach((x) => x.classList.toggle("on", x === b));
    $$(".vs[data-pane]").forEach((x) => $("#" + x.dataset.pane).classList.toggle("hidden", x !== b));
  });

  // ---------- Danh sách xác nhận ----------
  const form = $("#confirmForm");
  if (form) {
    const rows = $$("tbody tr", form);
    const CO_MAT = rows.length ? $$("input", rows[0])[0].value : "";
    let filter = "all";
    const state = (tr) => { const c = $("input:checked", tr); return c ? c.value : null; };
    const refresh = () => {
      let check = 0, present = 0, absent = 0;
      rows.forEach((tr) => {
        const s = state(tr);
        if (!s) check++; else if (s === CO_MAT) present++; else absent++;
        tr.classList.toggle("flag", !s);
        $(".edited", tr).classList.toggle("hidden", !s || tr.dataset.flag === "1" || s === tr.dataset.goiY);
      });
      $("#nCheck").textContent = check; $("#nPresent").textContent = present; $("#nAbsent").textContent = absent;
      const r = $("#remain");
      r.className = check ? "warn" : "ok";
      r.innerHTML = check ? `Còn <b>${check}</b> em cần kiểm tra` : "Đã duyệt hết";
      $("#btnConfirm").disabled = check > 0;
      apply();
      veMap();
    };
    const apply = () => {
      const q = $("#q").value.trim().toLowerCase();
      rows.forEach((tr) => {
        const s = state(tr);
        const okF = filter === "all" || (filter === "check" && !s) || (filter === "present" && s === CO_MAT) ||
          (filter === "absent" && s && s !== CO_MAT);
        const okQ = !q || tr.dataset.ma.toLowerCase().includes(q) || tr.dataset.name.includes(q);
        tr.classList.toggle("hidden", !(okF && okQ));
        const seat = $(`.seat[data-ma="${tr.dataset.ma}"]`);
        if (seat) seat.classList.toggle("dim", !(okF && okQ));
      });
    };

    // ----- Sơ đồ lớp trên màn hình xác nhận -----
    const soDo = JSON.parse($("#soDoData").textContent);
    const rowOf = Object.fromEntries(rows.map((tr) => [tr.dataset.ma, tr]));
    const viTri = {};
    Object.entries(soDo.cho).forEach(([ma, [h, c]]) => { viTri[h + "," + c] = ma; });
    const flipBox = $("#flipView");
    flipBox.checked = store.get("so_do_flip") !== "0";
    const oCho = (ma) => {
      const tr = rowOf[ma], hs = soDo.hs[ma];
      const radios = $$("input", tr), idx = radios.findIndex((r) => r.checked);
      const b = el("button", "seat " + (idx < 0 ? "st-none" : "st" + idx));
      b.type = "button"; b.dataset.ma = ma;
      b.title = `${hs.ten} (${ma})` + (hs.diem != null ? ` · độ tin cậy ${hs.diem.toFixed(2)}` : "");
      if (hs.mat) { const im = el("img"); im.src = hs.mat; im.alt = ""; b.append(im); }
      else b.append(el("span", "ini", tenGoi(hs.ten)[0]));
      b.append(el("span", "nm", tenGoi(hs.ten)), el("span", "ma", ma));
      if (soDo.vi_tri) {  // nhãn từ đối chiếu chỗ ngồi
        const sai = Object.entries(soDo.vi_tri).find(([, v]) => v.tt === "sai_cho" && v.ma_ngoi === ma);
        const cua = soDo.cho[ma] && soDo.vi_tri[soDo.cho[ma].join(",")];
        if (sai) { const [hh, cc] = sai[0].split(",").map(Number); b.append(el("span", "badge late", `ngồi H${hh + 1}·C${cc + 1}`)); }
        else if (cua && cua.tt === "xac_minh") b.append(el("span", "badge orange", "người lạ ở chỗ"));
      }
      if (form.dataset.readonly === "1") { b.classList.add("view"); return b; }
      b.onclick = () => {  // Có mặt <-> Vắng
        (idx === 0 ? radios[1] : radios[0]).checked = true;
        refresh();
      };
      return b;
    };
    function veMap() {
      veSoDo($("#seatmap"), soDo.layout, flipBox.checked, (h, c) => {
        const ma = viTri[h + "," + c];
        return ma && rowOf[ma] ? oCho(ma) : el("span", "seat empty");
      });
      const chua = rows.map((tr) => tr.dataset.ma).filter((m) => !soDo.cho[m]);
      const u = $("#unseated");
      u.classList.toggle("hidden", !chua.length);
      const box = $("span", u); box.innerHTML = "";
      chua.forEach((m) => box.append(oCho(m)));
      apply_dim();
    }
    const apply_dim = () => rows.forEach((tr) => {
      const s = $(`.seat[data-ma="${tr.dataset.ma}"]`);
      if (s) s.classList.toggle("dim", tr.classList.contains("hidden"));
    });
    flipBox.addEventListener("change", () => { store.set("so_do_flip", flipBox.checked ? "1" : "0"); veMap(); });
    const setView = (v) => {
      $$(".vs").forEach((b) => b.classList.toggle("on", b.dataset.view === v));
      $("#listView").classList.toggle("hidden", v !== "list");
      $("#mapView").classList.toggle("hidden", v !== "map");
      store.set("xac_nhan_view", v);
    };
    $$(".vs").forEach((b) => b.onclick = () => setView(b.dataset.view));
    setView(store.get("xac_nhan_view") === "map" ? "map" : "list");
    form.addEventListener("change", refresh);
    $("#q").addEventListener("input", apply);
    $$(".filter").forEach((b) => b.onclick = () => {
      filter = b.dataset.f; $$(".filter").forEach((x) => x.classList.toggle("on", x === b)); apply();
    });
    // Phím tắt: C = có mặt, V = vắng cho hàng đang trỏ chuột
    let hover = null;
    rows.forEach((tr) => tr.addEventListener("mouseenter", () => (hover = tr)));
    document.addEventListener("keydown", (e) => {
      if (form.dataset.readonly === "1") return;
      if (!hover || e.target.matches("input[type=search]")) return;
      const k = { c: 0, v: 1 }[e.key.toLowerCase()];
      if (k === undefined) return;
      $$("input", hover)[k].checked = true; refresh();
    });
    refresh();
  }

  // ---------- Đăng ký: chỉ cho lưu khi đã tích đồng ý và đủ ảnh ----------
  const reg = $("#regForm");
  if (reg) {
    const pk = $(".picker", reg), consent = $("#consent"), save = $("#btnSave");
    let n = 0;
    const upd = () => { save.disabled = !(consent.checked && n >= 3); };
    pk.addEventListener("change-files", (e) => { n = e.detail; upd(); });
    consent.addEventListener("change", upd);
    upd();
  }

  // ---------- Trang xếp sơ đồ lớp (quản trị) ----------
  const sf = $("#seatForm");
  if (sf) {
    const data = JSON.parse($("#soDoData").textContent);
    let cho = { ...data.cho }, chon = null;
    const L = () => ({ so_hang: +$("#soHang").value || 1, so_cot: +$("#soCot").value || 1, cho_moi_ban: +$("#choBan").value || 1 });
    const dsMa = Object.keys(data.hs).sort();
    const ai = (h, c) => Object.keys(cho).find((m) => cho[m][0] === h && cho[m][1] === c);
    const chip = (ma) => {
      const d = el("div", "chip-hs" + (chon === ma ? " sel" : ""));
      d.draggable = true; d.dataset.ma = ma;
      d.append(el("b", null, tenGoi(data.hs[ma].ten)), el("small", null, ma));
      d.title = data.hs[ma].ten;
      d.addEventListener("dragstart", (e) => { e.dataTransfer.setData("text/plain", ma); d.classList.add("dragging"); });
      d.addEventListener("dragend", () => d.classList.remove("dragging"));
      d.onclick = (e) => { e.stopPropagation(); chon = chon === ma ? null : ma; ve(); };
      return d;
    };
    const datVao = (ma, h, c) => {
      const cu = ai(h, c), tu = cho[ma];
      cho[ma] = [h, c];
      if (cu && cu !== ma) { if (tu) cho[cu] = tu; else delete cho[cu]; }
    };
    const nhanTha = (node, onDrop) => {
      node.addEventListener("dragover", (e) => { e.preventDefault(); node.classList.add("over"); });
      node.addEventListener("dragleave", () => node.classList.remove("over"));
      node.addEventListener("drop", (e) => { e.preventDefault(); node.classList.remove("over"); onDrop(e.dataTransfer.getData("text/plain")); ve(); });
    };
    function ve() {
      const lay = L();
      veSoDo($("#seatmap"), lay, false, (h, c) => {
        const ma = ai(h, c);
        const o = el("div", "seat-slot" + (ma ? " full" : ""));
        if (ma) o.append(chip(ma)); else o.append(el("span", "plus", "+"));
        nhanTha(o, (m) => m && datVao(m, h, c));
        o.onclick = () => { if (chon) { datVao(chon, h, c); chon = null; ve(); } };
        return o;
      });
      const pool = $("#pool"); pool.innerHTML = "";
      const tu_do = dsMa.filter((m) => !cho[m]);
      tu_do.forEach((m) => pool.append(chip(m)));
      if (!tu_do.length) pool.append(el("span", "muted small", "Tất cả học sinh đã có chỗ."));
      $("#nFree").textContent = `(${tu_do.length}/${dsMa.length})`;
    }
    nhanTha($("#pool"), (m) => { delete cho[m]; });
    $("#pool").onclick = () => { if (chon) { delete cho[chon]; chon = null; ve(); } };
    ["#soHang", "#soCot", "#choBan"].forEach((s) => $(s).addEventListener("input", () => {
      const lay = L();
      Object.keys(cho).forEach((m) => { if (cho[m][0] >= lay.so_hang || cho[m][1] >= lay.so_cot) delete cho[m]; });
      ve();
    }));
    $("#autoFill").onclick = () => {
      const lay = L(); cho = {};
      dsMa.forEach((m, k) => { if (k < lay.so_hang * lay.so_cot) cho[m] = [Math.floor(k / lay.so_cot), k % lay.so_cot]; });
      ve();
    };
    $("#clearAll").onclick = () => { cho = {}; ve(); };
    sf.addEventListener("submit", () => { $("#choField").value = JSON.stringify(cho); });
    ve();
  }

  // ---------- Bản 3.0: đối chiếu chỗ ngồi — bấm 4 góc lớp trên từng ảnh ----------
  const canForm = $("#canForm");
  if (canForm) {
    const D = JSON.parse($("#canData").textContent), R = D.R, C = D.C;
    const img = $("#stageImg"), svg = $("#stageSvg"), NS = "http://www.w3.org/2000/svg";
    const ai = {}; Object.entries(D.cho).forEach(([m, [h, c]]) => (ai[h + "," + c] = m));
    const S = D.anh.map((a) => ({ goc: a.goc ? a.goc.map((p) => [...p]) : [], tu: a.tu, den: a.den, bo_qua: a.bo_qua, nguon: a.nguon }));
    let k = 0, keo = -1;
    // thứ tự 4 góc, theo hướng nhìn của ảnh (chụp từ bàn giáo viên): [hàng, "tu"|"den", mô tả]
    const GOC = [[0, "tu", "Hàng đầu · bên trái ảnh"], [0, "den", "Hàng đầu · bên phải ảnh"],
                 [R - 1, "den", "Hàng cuối · bên phải ảnh"], [R - 1, "tu", "Hàng cuối · bên trái ảnh"]];
    const choCuaGoc = (i, s) => { const t = s[GOC[i][1]]; return [GOC[i][0], C - 1 - t]; };  // cột ảnh t -> cột sơ đồ
    function homography(src, dst) {
      const A = [], b = [];
      src.forEach(([u, v], n) => { const [x, y] = dst[n];
        A.push([u, v, 1, 0, 0, 0, -u * x, -v * x]); b.push(x); A.push([0, 0, 0, u, v, 1, -u * y, -v * y]); b.push(y); });
      const M = A.map((r, i) => [...r, b[i]]);
      for (let i = 0; i < 8; i++) {
        let p = i; for (let r = i + 1; r < 8; r++) if (Math.abs(M[r][i]) > Math.abs(M[p][i])) p = r;
        [M[i], M[p]] = [M[p], M[i]];
        if (Math.abs(M[i][i]) < 1e-12) return null;
        for (let r = 0; r < 8; r++) if (r !== i) { const f = M[r][i] / M[i][i]; for (let c = i; c <= 8; c++) M[r][c] -= f * M[i][c]; }
      }
      const H = M.map((r, i) => r[8] / r[i]);
      return (u, v) => { const w = H[6] * u + H[7] * v + 1; return [(H[0] * u + H[1] * v + H[2]) / w, (H[3] * u + H[4] * v + H[5]) / w]; };
    }
    function loi(s) {  // 4 điểm phải là tứ giác lồi, đúng chiều bấm
      if (s.goc.length < 4) return true;
      const W = D.anh[k].w, Hh = D.anh[k].h, p = s.goc.map(([x, y]) => [x * W, y * Hh]);
      const cr = [0, 1, 2, 3].map((i) => { const a = p[i], b = p[(i + 1) % 4], c = p[(i + 2) % 4];
        return (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]); });
      return !(cr.every((v) => v > 0) || cr.every((v) => v < 0));
    }
    const ten = (h, c) => { const m = ai[h + "," + c]; return m ? D.hs[m] : null; };
    function veBen() {
      const s = S[k];
      $("#cornerList").innerHTML = "";
      GOC.forEach((g, i) => {
        const [h, c] = choCuaGoc(i, s), t = ten(h, c), li = el("li");
        li.className = i < s.goc.length ? "done" : i === s.goc.length ? "now" : "";
        li.innerHTML = `<b>${g[2]}</b><small>${t ? "Mặt em " + t : "Chỗ trống"} · hàng ${h + 1}, cột ${s[g[1]] + 1}</small>`;
        $("#cornerList").append(li);
      });
      const mg = $("#miniGrid"); mg.innerHTML = ""; mg.style.gridTemplateColumns = `repeat(${C}, 1fr)`;
      const dang = s.goc.length < 4 ? choCuaGoc(s.goc.length, s) : null;
      for (let r = R - 1; r >= 0; r--) for (let t = 0; t < C; t++) {  // hàng cuối ở trên, như trong ảnh
        const c = C - 1 - t, d = el("span");
        if (t >= s.tu && t <= s.den) d.className = "in";
        if (dang && dang[0] === r && dang[1] === c) d.className = "now";
        else if ([0, 1, 2, 3].some((i) => i < s.goc.length && choCuaGoc(i, s)[0] === r && choCuaGoc(i, s)[1] === c)) d.className = "done";
        mg.append(d);
      }
      const opt = (sel, v) => { sel.innerHTML = ""; for (let t = 0; t < C; t++) sel.append(new Option(`Cột ${t + 1}`, t)); sel.value = v; };
      opt($("#tuCot"), s.tu); opt($("#denCot"), s.den);
      $("#boQua").checked = s.bo_qua;
      const nn = $("#nguonNote");
      nn.classList.toggle("hidden", !(s.nguon === "lan_truoc" || s.nguon === "demo"));
      nn.textContent = s.nguon === "lan_truoc" ? "Đã điền 4 góc của lần trước. Kéo lại nếu máy đặt chỗ khác." : "4 góc gợi ý sẵn (chế độ demo).";
      $$("#anhTabs .tab").forEach((b, i) => { b.classList.toggle("on", i === k);
        b.classList.toggle("ok", S[i].bo_qua || (S[i].goc.length === 4 && !loi(S[i]))); });
      $("#btnDoiChieu").disabled = !S.some((x) => !x.bo_qua) || S.some((x) => !x.bo_qua && (x.goc.length < 4 || loi(x)));
    }
    function veDiem() {
      const s = S[k], W = img.clientWidth, H = img.clientHeight;
      svg.innerHTML = ""; svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.style.width = W + "px"; svg.style.height = H + "px";
      svg.classList.toggle("off", s.bo_qua);
      if (s.bo_qua || !W) return;
      const mk = (tag, at) => { const e = document.createElementNS(NS, tag); Object.entries(at).forEach(([a, v]) => e.setAttribute(a, v)); svg.append(e); return e; };
      if (s.goc.length === 4 && !loi(s)) {
        const src = GOC.map((g) => [D.u[s[g[1]]], g[0]]);  // cột tính cả lối đi giữa các bàn
        const f = homography(src, s.goc.map(([x, y]) => [x * W, y * H]));
        if (f) for (let h = 0; h < R; h++) for (let t = s.tu; t <= s.den; t++) {
          const [x, y] = f(D.u[t], h), c = C - 1 - t;
          const d = mk("circle", { cx: x, cy: y, r: 5, class: "seat-dot" + (ai[h + "," + c] ? "" : " empty") });
          const nm = ten(h, c); if (nm) { const ti = document.createElementNS(NS, "title"); ti.textContent = nm; d.append(ti); }
        }
      }
      if (s.goc.length > 1) mk("polygon", { points: s.goc.map(([x, y]) => `${x * W},${y * H}`).join(" "), class: "corner-poly" + (loi(s) && s.goc.length === 4 ? " bad" : "") });
      s.goc.forEach(([x, y], i) => {
        const g = document.createElementNS(NS, "g"); g.setAttribute("class", "corner-h"); g.dataset.i = i;
        const ci = document.createElementNS(NS, "circle"); ci.setAttribute("cx", x * W); ci.setAttribute("cy", y * H); ci.setAttribute("r", 13);
        const tx = document.createElementNS(NS, "text"); tx.setAttribute("x", x * W); tx.setAttribute("y", y * H + 4.5); tx.textContent = i + 1;
        g.append(ci, tx); svg.append(g);
      });
    }
    const ve = () => { veBen(); veDiem(); };
    const toaDo = (e) => { const r = img.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))]; };
    svg.addEventListener("pointerdown", (e) => {
      const s = S[k]; if (s.bo_qua) return;
      const g = e.target.closest("g.corner-h");
      if (g) { keo = +g.dataset.i; svg.setPointerCapture(e.pointerId); return; }
      if (s.goc.length < 4) { s.goc.push(toaDo(e)); s.nguon = null; ve(); }
    });
    svg.addEventListener("pointermove", (e) => { if (keo >= 0) { S[k].goc[keo] = toaDo(e); S[k].nguon = null; veDiem(); } });
    svg.addEventListener("pointerup", () => { if (keo >= 0) { keo = -1; ve(); } });
    function moAnh(i) { k = i; img.onload = ve; img.src = D.anh[i].src; if (img.complete) ve(); }
    $$("#anhTabs .tab").forEach((b) => (b.onclick = () => moAnh(+b.dataset.k)));
    $("#tuCot").onchange = (e) => { const s = S[k]; s.tu = +e.target.value; if (s.den <= s.tu) s.den = Math.min(C - 1, s.tu + 1); if (s.tu >= s.den) s.tu = s.den - 1; ve(); };
    $("#denCot").onchange = (e) => { const s = S[k]; s.den = +e.target.value; if (s.den <= s.tu) s.tu = Math.max(0, s.den - 1); if (s.tu >= s.den) s.den = s.tu + 1; ve(); };
    $("#boQua").onchange = (e) => { S[k].bo_qua = e.target.checked; ve(); };
    $("#bamLai").onclick = () => { S[k].goc = []; S[k].nguon = null; ve(); };
    window.addEventListener("resize", veDiem);
    canForm.addEventListener("submit", () => { $("#duLieu").value = JSON.stringify(S.map((s) => ({ goc: s.goc, tu: s.tu, den: s.den, bo_qua: s.bo_qua }))); });
    moAnh(0);
  }

  // ---------- Bản 2.1: chuyển lớp ----------
  const cf2 = $("#chuyenForm");
  if (cf2) {
    const boxes = $$("input[name=ma]", cf2), all = $("#chonTatCa");
    const upd = () => {
      const n = boxes.filter((b) => b.checked).length;
      $("#soChon").textContent = `${n} em được chọn`;
      $("#btnChuyen").disabled = !n;
      all.checked = n === boxes.length;
    };
    boxes.forEach((b) => b.addEventListener("change", upd));
    all.addEventListener("change", () => { boxes.forEach((b) => (b.checked = all.checked)); upd(); });
  }

  // ---------- Bản 2.1: danh sách 10 mục, bộ lọc, "Xem thêm" (lịch sử điểm danh và lịch sử chỉnh sửa) ----------
  function phanTrang(items, loc, nutThem, demEl, buoc = 10) {
    let gioiHan = buoc;
    const ve = () => {
      const hop = items.filter(loc);
      items.forEach((it) => it.classList.add("hidden"));
      hop.slice(0, gioiHan).forEach((it) => it.classList.remove("hidden"));
      nutThem.classList.toggle("hidden", hop.length <= gioiHan);
      nutThem.textContent = `Xem thêm ${Math.min(buoc, hop.length - gioiHan)} mục`;
      if (demEl) demEl.textContent = hop.length ? `Hiện ${Math.min(gioiHan, hop.length)}/${hop.length}` : "Không có mục nào khớp bộ lọc";
    };
    nutThem.onclick = () => { gioiHan += buoc; ve(); };
    return { ve, reset: () => { gioiHan = buoc; ve(); } };
  }
  const hb = $("#histBody");
  if (hb) {
    const rows = $$("tr.clickable", hb), fN = $("#fNguoi"), fT = $("#fTT"), fQ = $("#fQ");
    const p = phanTrang(rows, (r) =>
      (!fN.value || r.dataset.nguoi === fN.value) &&
      (!fT.value || r.dataset.xn === fT.value) &&
      (!fQ.value.trim() || r.dataset.vang.includes(fQ.value.trim().toLowerCase())), $("#histMore"), $("#histCount"));
    [fN, fT].forEach((s) => s.addEventListener("change", p.reset));
    fQ.addEventListener("input", p.reset);
    p.ve();
  }
  const tl = $("#tlList");
  if (tl) {
    const items = $$("li", tl), fN = $("#vNguoi"), fTu = $("#vTu"), fDen = $("#vDen");
    const p = phanTrang(items, (li) =>
      (!fN || !fN.value || li.dataset.nguoi === fN.value) &&
      (!fTu || !fTu.value || li.dataset.ngay >= fTu.value) && (!fDen || !fDen.value || li.dataset.ngay <= fDen.value), $("#tlMore"), $("#tlCount"));
    [fN, fTu, fDen].forEach((s) => s && s.addEventListener("change", p.reset));
    p.ve();
  }
  // Trang chủ: khoảng "Tùy chọn" từ ngày - đến ngày
  const kTC = $("#khoangTuyChon");
  if (kTC) kTC.onclick = (e) => { e.preventDefault(); $("#rangeForm").classList.toggle("hidden"); };

  // Nút xóa hai bước (bấm lần 2 mới xóa)
  $$("[data-confirm]").forEach((b) => b.onclick = () => {
    if (b.classList.contains("armed")) return b.closest("form").submit();
    b.classList.add("armed"); b.textContent = b.dataset.confirm;
    setTimeout(() => { b.classList.remove("armed"); b.textContent = b.dataset.label || "Rút khỏi nghiên cứu"; }, 4000);
  });
})();
