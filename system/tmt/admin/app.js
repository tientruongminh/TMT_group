"use strict";
const $ = (s, el = document) => el.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const vnd = n => (Number(n) || 0).toLocaleString("vi-VN") + "₫";
const when = t => t ? new Date(t).toLocaleString("vi-VN", {dateStyle: "short", timeStyle: "short"}) : "";
const tag = (s, label) => `<span class="tag st-${esc(s)}">${esc(label || s)}</span>`;
const ST = {new:"Mới",confirmed:"Đã xác nhận",printing:"Đang in",shipping:"Đang giao",delivered:"Đã giao",cancelled:"Đã hủy",returned:"Hoàn trả"};
const CH = {web:"Website",facebook:"Facebook",instagram:"Instagram",zalo:"Zalo",tiktok:"TikTok Shop",shopee:"Shopee",manual:"Thủ công"};
let token = sessionStorage.getItem("tmt_token");

function toast(msg, bad) {
  const t = $("#toast"); t.textContent = msg; t.className = "toast" + (bad ? " bad" : ""); t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => t.hidden = true, 4000);
}
async function api(path, opt = {}) {
  const r = await fetch(path, {method: opt.method || "GET", headers: {"Content-Type": "application/json", ...(token ? {Authorization: "Bearer " + token} : {})},
    body: opt.body ? JSON.stringify(opt.body) : undefined});
  const d = await r.json().catch(() => ({}));
  if (r.status === 401 && !path.includes("/auth/login")) { logout(); throw new Error("Hết phiên"); }
  if (!r.ok) throw new Error(d.error || (typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail)) || r.statusText);
  return d;
}
const qs = o => { const p = new URLSearchParams(); for (const [k, v] of Object.entries(o)) if (v !== "" && v != null) p.set(k, v); const s = p.toString(); return s ? "?" + s : ""; };
function formData(f) { return Object.fromEntries(new FormData(f).entries()); }
async function guard(fn, okMsg) { try { const r = await fn(); if (okMsg) toast(okMsg); return r; } catch (e) { toast(e.message, true); } }

/* ---------- auth ---------- */
function logout() { sessionStorage.removeItem("tmt_token"); token = null; $("#app").hidden = true; $("#login").hidden = false; }
$("#loginForm").onsubmit = async e => {
  e.preventDefault(); $("#loginErr").textContent = "";
  try { const d = await api("/api/auth/login", {method: "POST", body: formData(e.target)}); token = d.token; sessionStorage.setItem("tmt_token", token); boot(); }
  catch (err) { $("#loginErr").textContent = err.message; }
};
$("#logout").onclick = async () => { await api("/api/auth/logout", {method: "POST"}).catch(() => {}); logout(); };

async function boot() {
  if (!token) return logout();
  try { const me = await api("/api/me"); $("#meName").textContent = me.user ? me.user.username : "api"; } catch { return; }
  $("#login").hidden = true; $("#app").hidden = false; route(); pollUnread();
}
async function pollUnread() {
  if (!token) return;
  try { const s = await api("/api/stats?days=1"); const u = $("#unread"); u.textContent = s.unread_conversations; u.hidden = !s.unread_conversations; } catch {}
  clearTimeout(pollUnread.t); pollUnread.t = setTimeout(pollUnread, 30000);
}

/* ---------- router ---------- */
const views = {};
function route() {
  const [, name = "", arg] = location.hash.replace(/^#/, "").split("/");
  document.querySelectorAll("#nav a").forEach(a => a.classList.toggle("on", a.getAttribute("href") === "#/" + name));
  const v = $("#view"); v.innerHTML = '<p class="muted">Đang tải…</p>';
  (views[name] || views[""])(v, arg ? decodeURIComponent(arg) : null).catch(e => v.innerHTML = `<p class="err">${esc(e.message)}</p>`);
}
window.onhashchange = route;

/* ---------- dashboard ---------- */
views[""] = async v => {
  const s = await api("/api/stats?days=30");
  const max = Math.max(1, ...s.daily.map(d => d.revenue));
  v.innerHTML = `<h1>Tổng quan 30 ngày</h1>
  <div class="kpis">
    <div class="kpi"><span>Doanh thu</span><b>${vnd(s.revenue)}</b></div>
    <div class="kpi"><span>Đơn hàng</span><b>${s.orders}</b></div>
    <div class="kpi"><span>Giá trị TB</span><b>${vnd(s.avg_order)}</b></div>
    <div class="kpi"><span>Đơn cần xử lý</span><b><a href="#/orders">${s.to_process}</a></b></div>
    <div class="kpi"><span>Tin chưa đọc</span><b><a href="#/inbox">${s.unread_conversations}</a></b></div>
    <div class="kpi"><span>Khách hàng (+mới)</span><b>${s.customers} <small class="muted">+${s.new_customers}</small></b></div>
  </div>
  <h2>Doanh thu theo ngày</h2>
  <div class="chart">${s.daily.map(d => `<i title="${esc(d.day)}: ${vnd(d.revenue)} · ${d.orders} đơn" style="height:${Math.round(d.revenue / max * 100)}%"></i>`).join("") || '<span class="muted">Chưa có đơn</span>'}</div>
  <div class="grid2"><div><h2>Theo kênh</h2>${tbl(s.by_source, [["Kênh", r => esc(CH[r.source] || r.source)], ["Đơn", r => r.orders, "num"], ["Doanh thu", r => vnd(r.revenue), "num"]])}</div>
  <div><h2>Bán chạy</h2>${tbl(s.top_products, [["Sản phẩm", r => esc(r.name)], ["SL", r => r.qty, "num"], ["Doanh thu", r => vnd(r.revenue), "num"]])}</div></div>`;
};

function tbl(rows, cols, onclick) {
  if (!rows.length) return '<p class="muted">Không có dữ liệu.</p>';
  return `<table><thead><tr>${cols.map(c => `<th class="${c[2] || ""}">${c[0]}</th>`).join("")}</tr></thead><tbody>${rows.map((r, i) =>
    `<tr ${onclick ? `class="click" data-i="${i}"` : ""}>${cols.map(c => `<td class="${c[2] || ""}">${c[1](r)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
function bindRows(v, rows, fn) { v.querySelectorAll("tr.click").forEach(tr => tr.onclick = () => fn(rows[tr.dataset.i])); }

/* ---------- inbox ---------- */
views.inbox = async (v, id) => {
  v.innerHTML = `<h1>Hộp thư</h1><div class="bar"><select id="fch"><option value="">Tất cả kênh</option>${["web","facebook","instagram","zalo"].map(c => `<option value="${c}">${CH[c]}</option>`).join("")}</select>
    <select id="fst"><option value="open">Đang mở</option><option value="closed">Đã đóng</option><option value="all">Tất cả</option></select></div>
    <div class="split"><div class="list" id="convs"></div><div class="chat" id="chat"><p class="muted" style="padding:16px">Chọn một hội thoại.</p></div></div>`;
  const load = async () => {
    const rows = await api("/api/conversations" + qs({channel: $("#fch").value, status: $("#fst").value}));
    $("#convs").innerHTML = rows.map(c => `<div class="it ${String(c.id) === id ? "on" : ""}" data-id="${c.id}"><b>${esc(c.customer_name || c.thread_id)}</b>
      ${c.unread ? `<span class="pill">${c.unread}</span>` : ""}<br><small>${esc(CH[c.channel] || c.channel)} · ${when(c.last_message_at)}</small><br><small>${esc(c.preview)}</small></div>`).join("") || '<p class="muted" style="padding:12px">Chưa có tin.</p>';
    $("#convs").querySelectorAll(".it").forEach(el => el.onclick = () => location.hash = "#/inbox/" + el.dataset.id);
  };
  $("#fch").onchange = $("#fst").onchange = load;
  await load();
  if (id) await openChat(id);
};
async function openChat(id) {
  const c = await api(`/api/conversations/${id}`);
  const box = $("#chat");
  box.innerHTML = `<div class="bar" style="padding:12px;border-bottom:1px solid var(--line);margin:0"><b class="grow">${esc(c.customer_name || c.thread_id)} · ${esc(CH[c.channel] || c.channel)}</b>
    ${c.customer_id ? `<a href="#/customers/${c.customer_id}">Hồ sơ khách</a>` : ""}<button class="btn" id="cst">${c.status === "open" ? "Đóng" : "Mở lại"}</button></div>
    <div class="msgs">${c.messages.map(m => `<div class="msg ${m.direction} ${m.status === "failed" ? "failed" : ""}">${esc(m.text)}<small>${when(m.at)}${m.author ? " · " + esc(m.author) : ""}${m.status === "failed" ? " · Lỗi: " + esc(m.error) : ""}</small></div>`).join("")}</div>
    <form class="compose" id="rf"><textarea name="text" placeholder="${c.channel === "web" ? "Khách web: tin này chỉ lưu làm ghi chú — hãy gọi/Zalo cho khách" : "Trả lời khách…"}" required></textarea><button class="btn primary">Gửi</button></form>`;
  const ms = $(".msgs", box); ms.scrollTop = ms.scrollHeight;
  $("#rf").onsubmit = async e => { e.preventDefault(); const t = e.target.text.value.trim(); if (!t) return;
    const m = await guard(() => api(`/api/conversations/${id}/reply`, {method: "POST", body: {text: t}}));
    if (m) { if (m.status !== "sent") toast(m.error, true); openChat(id); } };
  $("#cst").onclick = async () => { await guard(() => api(`/api/conversations/${id}/status`, {method: "POST", body: {status: c.status === "open" ? "closed" : "open"}})); route(); };
}

/* ---------- orders ---------- */
views.orders = async (v, ref) => {
  if (ref) return orderDetail(v, ref);
  v.innerHTML = `<h1>Đơn hàng</h1><div class="bar"><input id="oq" placeholder="Mã, SĐT, tên…" class="grow">
    <select id="ost"><option value="">Mọi trạng thái</option><option value="new,confirmed,printing">Cần xử lý</option>${Object.entries(ST).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select>
    <select id="osrc"><option value="">Mọi kênh</option>${Object.entries(CH).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select>
    <button class="btn primary" id="onew">+ Tạo đơn</button></div><div id="otbl"></div>`;
  const load = async () => {
    const rows = await api("/api/orders" + qs({q: $("#oq").value, status: $("#ost").value, source: $("#osrc").value, limit: 200}));
    $("#otbl").innerHTML = tbl(rows, [["Mã", r => `<b>${esc(r.code)}</b>`], ["Kênh", r => esc(CH[r.source] || r.source)], ["Khách", r => esc(r.ship_name || r.customer_name)],
      ["SĐT", r => esc(r.ship_phone)], ["Trạng thái", r => tag(r.status, ST[r.status])], ["Thanh toán", r => esc(r.payment_method + " · " + r.payment_status)],
      ["Tổng", r => vnd(r.total), "num"], ["Ngày", r => when(r.created_at)]], true);
    bindRows(v, rows, r => location.hash = "#/orders/" + r.code);
  };
  $("#oq").oninput = () => { clearTimeout(load.t); load.t = setTimeout(load, 300); };
  $("#ost").onchange = $("#osrc").onchange = load;
  $("#onew").onclick = () => newOrder(v);
  await load();
};
async function orderDetail(v, ref) {
  const o = await api(`/api/orders/${encodeURIComponent(ref)}`);
  v.innerHTML = `<p><a href="#/orders">← Đơn hàng</a></p><h1>${esc(o.code)} ${tag(o.status, ST[o.status])}</h1>
  <div class="grid2"><div class="card"><dl>
    <dt>Kênh</dt><dd>${esc(CH[o.source] || o.source)}${o.external_id ? " · " + esc(o.external_id) : ""}</dd>
    <dt>Khách</dt><dd>${o.customer ? `<a href="#/customers/${o.customer.id}">${esc(o.customer.name || "#" + o.customer.id)}</a>` : "—"}</dd>
    <dt>Giao tới</dt><dd>${esc(o.ship_name)} · ${esc(o.ship_phone)}<br>${esc(o.ship_address)}</dd>
    <dt>Thanh toán</dt><dd>${esc(o.payment_method)} · ${esc(o.payment_status)}</dd>
    <dt>Vận đơn</dt><dd>${esc(o.carrier || "")} ${esc(o.tracking_code || "—")}</dd>
    <dt>Ghi chú</dt><dd>${esc(o.note || "—")}</dd></dl></div>
  <div class="card"><h2 style="margin-top:0">Chuyển trạng thái</h2><div class="bar">${o.next_statuses.map(s => `<button class="btn ${s === "cancelled" || s === "returned" ? "danger" : "primary"}" data-s="${s}">${ST[s]}</button>`).join("") || '<span class="muted">Đơn đã kết thúc.</span>'}</div>
    <form id="ou" class="form"><div class="row"><input name="carrier" placeholder="Hãng vận chuyển" value="${esc(o.carrier || "")}"><input name="tracking_code" placeholder="Mã vận đơn" value="${esc(o.tracking_code || "")}"></div>
    <div class="row"><select name="payment_status">${["unpaid","paid","refunded"].map(p => `<option ${p === o.payment_status ? "selected" : ""}>${p}</option>`).join("")}</select><input name="discount" type="number" placeholder="Giảm giá" value="${o.discount}"></div>
    <button class="btn">Lưu</button></form></div></div>
  <h2>Sản phẩm</h2>${tbl(o.items, [["SL", r => r.qty, "num"], ["Sản phẩm", r => esc(r.name) + (r.sku ? ` <small class="muted">${esc(r.sku)}</small>` : "")], ["Màu", r => esc(r.color)], ["In chữ", r => esc(r.personalization)], ["Đơn giá", r => vnd(r.unit_price), "num"], ["Thành tiền", r => vnd(r.qty * r.unit_price), "num"]])}
  <p style="text-align:right">Tạm tính ${vnd(o.subtotal)} · Ship ${vnd(o.shipping_fee)} · Giảm ${vnd(o.discount)} · <b>Tổng ${vnd(o.total)}</b></p>
  <h2>Lịch sử</h2>${tbl(o.events, [["Lúc", r => when(r.at)], ["Trạng thái", r => r.status ? tag(r.status, ST[r.status]) : ""], ["Ghi chú", r => esc(r.note)], ["Bởi", r => esc(r.actor)]])}`;
  v.querySelectorAll("[data-s]").forEach(b => b.onclick = async () => {
    const note = b.dataset.s === "cancelled" ? prompt("Lý do hủy?") : null;
    if (await guard(() => api(`/api/orders/${o.code}/status`, {method: "POST", body: {status: b.dataset.s, note}}), "Đã cập nhật")) orderDetail(v, o.code);
  });
  $("#ou").onsubmit = async e => { e.preventDefault(); const d = formData(e.target); d.discount = Number(d.discount || 0);
    if (await guard(() => api(`/api/orders/${o.code}`, {method: "PATCH", body: d}), "Đã lưu")) orderDetail(v, o.code); };
}
async function newOrder(v) {
  const prods = await api("/api/products?limit=1000");
  v.innerHTML = `<p><a href="#/orders">← Đơn hàng</a></p><h1>Tạo đơn thủ công</h1><form id="nf" class="card form" style="max-width:720px">
  <div class="row"><input name="name" placeholder="Họ tên" required><input name="phone" placeholder="Số điện thoại" required></div>
  <input name="address" placeholder="Địa chỉ giao hàng" required>
  <div id="lines"></div><button type="button" class="btn" id="addl">+ Thêm sản phẩm</button>
  <div class="row"><select name="source">${["manual","facebook","instagram","zalo","web"].map(s => `<option value="${s}">${CH[s]}</option>`).join("")}</select>
  <select name="payment_method"><option value="cod">COD</option><option value="bank">Chuyển khoản</option><option value="cash">Tiền mặt</option></select></div>
  <textarea name="note" placeholder="Ghi chú"></textarea><button class="btn primary">Tạo đơn</button></form>`;
  const opts = prods.map(p => `<option value="${esc(p.sku)}">${esc(p.name)} — ${vnd(p.price)}</option>`).join("");
  const add = () => $("#lines").insertAdjacentHTML("beforeend", `<div class="row line" style="margin-bottom:8px"><select name="sku" style="flex:3">${opts}</select><input name="qty" type="number" min="1" value="1"><input name="color" placeholder="Màu"><input name="text" placeholder="In chữ"></div>`);
  add(); $("#addl").onclick = add;
  $("#nf").onsubmit = async e => {
    e.preventDefault(); const d = formData(e.target);
    const items = [...v.querySelectorAll(".line")].map(l => ({sku: $("[name=sku]", l).value, qty: Number($("[name=qty]", l).value), color: $("[name=color]", l).value, text: $("[name=text]", l).value}));
    const o = await guard(() => api("/api/orders", {method: "POST", body: {customer: {name: d.name, phone: d.phone, address: d.address}, items, source: d.source, payment_method: d.payment_method, note: d.note}}), "Đã tạo đơn");
    if (o) location.hash = "#/orders/" + o.code;
  };
}

/* ---------- customers ---------- */
views.customers = async (v, id) => {
  if (id) return customerDetail(v, id);
  v.innerHTML = `<h1>Khách hàng</h1><div class="bar"><input id="cq" class="grow" placeholder="Tên, SĐT, email…"><select id="cs"><option value="">Mọi nhóm</option>${["lead","customer","vip","lost"].map(s => `<option>${s}</option>`).join("")}</select></div><div id="ctbl"></div>`;
  const load = async () => {
    const rows = await api("/api/customers" + qs({q: $("#cq").value, stage: $("#cs").value, limit: 200}));
    $("#ctbl").innerHTML = tbl(rows, [["Tên", r => `<b>${esc(r.name || "(chưa tên)")}</b>`], ["SĐT", r => esc(r.phone)], ["Nhóm", r => tag(r.stage)], ["Tags", r => (r.tags || []).map(t => tag("", t)).join(" ")],
      ["Đơn", r => r.orders_count, "num"], ["Chi tiêu", r => vnd(r.total_spent), "num"], ["Nguồn", r => esc(CH[r.source] || r.source)], ["Liên hệ cuối", r => when(r.last_contact_at)]], true);
    bindRows(v, rows, r => location.hash = "#/customers/" + r.id);
  };
  $("#cq").oninput = () => { clearTimeout(load.t); load.t = setTimeout(load, 300); };
  $("#cs").onchange = load; await load();
};
async function customerDetail(v, id) {
  const c = await api(`/api/customers/${id}`);
  v.innerHTML = `<p><a href="#/customers">← Khách hàng</a></p><h1>${esc(c.name || "(chưa tên)")} ${tag(c.stage)}</h1>
  <div class="grid2"><form id="cf" class="card form">
    <div class="row"><label>Tên<input name="name" value="${esc(c.name || "")}"></label><label>SĐT<input name="phone" value="${esc(c.phone || "")}"></label></div>
    <div class="row"><label>Email<input name="email" value="${esc(c.email || "")}"></label><label>Nhóm<select name="stage">${["lead","customer","vip","lost"].map(s => `<option ${s === c.stage ? "selected" : ""}>${s}</option>`).join("")}</select></label></div>
    <label>Địa chỉ<input name="address" value="${esc(c.address || "")}"></label>
    <label>Tags (cách nhau dấu phẩy)<input name="tags" value="${esc((c.tags || []).join(", "))}"></label>
    <label>Ghi chú cố định<textarea name="notes">${esc(c.notes || "")}</textarea></label><button class="btn primary">Lưu</button></form>
  <div class="card"><dl><dt>Đơn</dt><dd>${c.orders_count} · ${vnd(c.total_spent)}</dd><dt>Nguồn</dt><dd>${esc(CH[c.source] || c.source || "—")}</dd>
    <dt>Kênh</dt><dd>${c.identities.map(i => esc(`${CH[i.channel] || i.channel}: ${i.display_name || i.external_id}`)).join("<br>") || "—"}</dd>
    <dt>Hội thoại</dt><dd>${c.conversations.map(x => `<a href="#/inbox/${x.id}">${esc(CH[x.channel] || x.channel)}</a>`).join(", ") || "—"}</dd></dl>
    <h2>Thêm ghi chú</h2><form id="nf" class="form"><textarea name="text" required></textarea><button class="btn">Ghi chú</button></form></div></div>
  <h2>Đơn hàng</h2>${tbl(c.orders, [["Mã", r => `<a href="#/orders/${esc(r.code)}">${esc(r.code)}</a>`], ["Trạng thái", r => tag(r.status, ST[r.status])], ["Tổng", r => vnd(r.total), "num"], ["Ngày", r => when(r.created_at)]])}
  <h2>Hoạt động</h2>${tbl(c.activities, [["Lúc", r => when(r.at)], ["Loại", r => esc(r.kind)], ["Nội dung", r => esc(r.text)], ["Bởi", r => esc(r.author)]])}`;
  $("#cf").onsubmit = async e => { e.preventDefault(); if (await guard(() => api(`/api/customers/${id}`, {method: "PATCH", body: formData(e.target)}), "Đã lưu")) customerDetail(v, id); };
  $("#nf").onsubmit = async e => { e.preventDefault(); if (await guard(() => api(`/api/customers/${id}/notes`, {method: "POST", body: formData(e.target)}), "Đã ghi chú")) customerDetail(v, id); };
}

/* ---------- products ---------- */
views.products = async v => {
  v.innerHTML = `<h1>Sản phẩm</h1><div class="bar"><input id="pq" class="grow" placeholder="Tìm sản phẩm…"><label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="pall" style="width:auto">Gồm ngừng bán</label></div><div id="ptbl"></div>`;
  const load = async () => {
    const rows = await api("/api/products" + qs({q: $("#pq").value, active: $("#pall").checked ? "" : true, limit: 1000}));
    $("#ptbl").innerHTML = tbl(rows, [["", r => r.image ? `<img src="${esc(r.image)}" alt="" width="40" height="40" style="border-radius:6px;object-fit:cover">` : ""], ["Tên", r => `<b>${esc(r.name)}</b><br><small class="muted">${esc(r.sku)}</small>`],
      ["Nhóm", r => esc(r.category)], ["Giá", r => `<input type="number" data-sku="${esc(r.sku)}" data-k="price" value="${r.price}" style="width:110px">`, "num"],
      ["Giá vốn", r => `<input type="number" data-sku="${esc(r.sku)}" data-k="cost" value="${r.cost ?? ""}" style="width:110px">`, "num"],
      ["Bán", r => `<input type="checkbox" data-sku="${esc(r.sku)}" data-k="active" ${r.active ? "checked" : ""} style="width:auto">`]]);
    v.querySelectorAll("[data-sku]").forEach(el => el.onchange = () => guard(() => api(`/api/products/${encodeURIComponent(el.dataset.sku)}`, {method: "PATCH",
      body: {[el.dataset.k]: el.type === "checkbox" ? (el.checked ? 1 : 0) : Number(el.value)}}), "Đã lưu"));
  };
  $("#pq").oninput = () => { clearTimeout(load.t); load.t = setTimeout(load, 300); };
  $("#pall").onchange = load; await load();
};

/* ---------- posts ---------- */
views.posts = async v => {
  const [rows, prods] = await Promise.all([api("/api/posts"), api("/api/products?limit=1000")]);
  v.innerHTML = `<h1>Đăng bài đa kênh</h1><div class="grid2"><form id="pf" class="card form">
    <div class="bar" style="margin:0">${["facebook","instagram","pinterest"].map(c => `<label style="display:flex;gap:6px;align-items:center"><input type="checkbox" name="ch" value="${c}" style="width:auto" ${c === "facebook" ? "checked" : ""}>${c}</label>`).join("")}</div>
    <select name="product_sku"><option value="">— Gắn sản phẩm (tự lấy ảnh, link) —</option>${prods.map(p => `<option value="${esc(p.sku)}">${esc(p.name)}</option>`).join("")}</select>
    <textarea name="body" placeholder="Nội dung (để trống = tự viết từ sản phẩm)"></textarea>
    <input name="image_url" placeholder="URL ảnh (tùy chọn)"><input name="link" placeholder="Link (tùy chọn)">
    <label>Hẹn giờ (giờ VN, để trống = nháp)<input name="scheduled_at" type="datetime-local"></label>
    <div class="row"><button class="btn" name="mode" value="save">Lưu / hẹn giờ</button><button class="btn primary" name="mode" value="now">Đăng ngay</button></div></form>
    <div id="plist"></div></div>`;
  const render = rs => { $("#plist").innerHTML = tbl(rs, [["#", r => r.id], ["Nội dung", r => esc((r.title || r.body).slice(0, 60))], ["Kênh", r => r.channels.map(c => {
      const x = r.results[c]; return x ? (x.ok ? `<a href="${esc(x.url || "#")}" target="_blank" rel="noopener">${c} ✓</a>` : `<span title="${esc(x.error)}">${c} ✗</span>`) : c; }).join(" ")],
    ["TT", r => tag(r.status)], ["Lịch", r => when(r.scheduled_at)], ["", r => ["draft","failed","partial"].includes(r.status) ? `<button class="btn" data-pub="${r.id}">Đăng</button>` : ""]]);
    v.querySelectorAll("[data-pub]").forEach(b => b.onclick = async () => { b.disabled = true; const p = await guard(() => api(`/api/posts/${b.dataset.pub}/publish`, {method: "POST"})); if (p) { toast("Kết quả: " + p.status, p.status !== "published"); views.posts(v); } }); };
  render(rows);
  $("#pf").onsubmit = async e => {
    e.preventDefault(); const f = e.target, d = formData(f), now = e.submitter && e.submitter.value === "now";
    const body = {channels: [...f.querySelectorAll("[name=ch]:checked")].map(x => x.value), product_sku: d.product_sku || null, body: d.body || null,
      image_url: d.image_url || null, link: d.link || null, scheduled_at: !now && d.scheduled_at ? d.scheduled_at : null, publish_now: now};
    if (now && !confirm("Đăng công khai ngay lên " + body.channels.join(", ") + "?")) return;
    const p = await guard(() => api("/api/posts", {method: "POST", body}));
    if (p) { toast(`Bài #${p.id}: ${p.status}`, p.status === "failed" || p.status === "partial"); views.posts(v); }
  };
};

/* ---------- tasks ---------- */
views.tasks = async v => {
  const rows = await api("/api/tasks");
  v.innerHTML = `<h1>Việc cần làm</h1><form id="tf" class="bar"><input name="title" class="grow" placeholder="Việc mới…" required><input name="due_at" type="datetime-local"><button class="btn primary">Thêm</button></form>
  ${tbl(rows, [["", r => `<input type="checkbox" data-t="${r.id}" style="width:auto">`], ["Việc", r => esc(r.title)], ["Hạn", r => when(r.due_at)],
    ["Khách", r => r.customer_id ? `<a href="#/customers/${r.customer_id}">${esc(r.customer_name)}</a>` : ""], ["Đơn", r => r.order_code ? `<a href="#/orders/${esc(r.order_code)}">${esc(r.order_code)}</a>` : ""]])}`;
  $("#tf").onsubmit = async e => { e.preventDefault(); const d = formData(e.target); if (await guard(() => api("/api/tasks", {method: "POST", body: {title: d.title, due_at: d.due_at || null}}))) views.tasks(v); };
  v.querySelectorAll("[data-t]").forEach(c => c.onchange = async () => { await guard(() => api(`/api/tasks/${c.dataset.t}`, {method: "PATCH", body: {done: true}}), "Xong"); views.tasks(v); });
};

/* ---------- channels ---------- */
views.channels = async v => {
  const chs = await api("/api/channels");
  v.innerHTML = `<h1>Kênh kết nối</h1><p class="muted">Khóa bí mật chỉ ghi, không hiển thị lại. Để trống một ô = giữ nguyên giá trị cũ.</p>` + chs.map(c => `
  <div class="card" style="margin-bottom:14px"><div class="bar"><h2 class="grow" style="margin:0">${esc(c.label)}</h2>${c.configured ? tag("delivered", "Đã kết nối") : tag("new", "Chưa cấu hình")}
    ${c.name !== "web" ? `<button class="btn" data-test="${c.name}">Kiểm tra</button>` : ""}</div>
    <p class="muted">${esc(c.note)}</p>
    ${c.name === "web" ? "" : `<form class="form" data-ch="${c.name}"><div class="grid2">${Object.entries(c.config).map(([k, val]) =>
      `<label>${esc(k)}${c.missing.includes(k) ? " *" : ""}<input name="${esc(k)}" placeholder="${esc(val || "")}" autocomplete="off"></label>`).join("")}</div><button class="btn primary">Lưu</button></form>`}</div>`).join("");
  v.querySelectorAll("form[data-ch]").forEach(f => f.onsubmit = async e => { e.preventDefault();
    const d = Object.fromEntries(Object.entries(formData(f)).filter(([, x]) => x.trim()));
    if (!Object.keys(d).length) return toast("Chưa nhập gì");
    if (await guard(() => api(`/api/channels/${f.dataset.ch}`, {method: "PUT", body: d}), "Đã lưu")) views.channels(v); });
  v.querySelectorAll("[data-test]").forEach(b => b.onclick = () => guard(async () => { const r = await api(`/api/channels/${b.dataset.test}/test`, {method: "POST"}); toast("OK: " + JSON.stringify(r)); }));
};

/* ---------- settings ---------- */
views.settings = async v => {
  const toks = await api("/api/tokens");
  v.innerHTML = `<h1>Cài đặt</h1><h2>API token (cho CLI <code>tmt</code> và MCP <code>tmt-mcp</code>)</h2>
  <form id="tk" class="bar"><input name="name" placeholder="Tên token, vd: laptop-claude" required><button class="btn primary">Tạo token</button></form><div id="newtok"></div>
  ${tbl(toks, [["#", r => r.id], ["Tên", r => esc(r.name)], ["Mở đầu", r => esc(r.prefix) + "…"], ["Tạo", r => when(r.created_at)], ["Dùng lần cuối", r => when(r.last_used_at)], ["", r => `<button class="btn danger" data-rv="${r.id}">Thu hồi</button>`]])}
  <h2>Nhật ký webhook</h2><div id="wl"></div>`;
  $("#tk").onsubmit = async e => { e.preventDefault(); const t = await guard(() => api("/api/tokens", {method: "POST", body: formData(e.target)}));
    if (t) $("#newtok").innerHTML = `<div class="card"><b>Token chỉ hiện một lần:</b><br><code style="word-break:break-all">${esc(t.token)}</code><br><span class="muted">Dùng: <code>tmt login --url ${esc(location.origin)} --token &lt;token&gt;</code></span></div>`; };
  v.querySelectorAll("[data-rv]").forEach(b => b.onclick = async () => { if (confirm("Thu hồi token?") && await guard(() => api(`/api/tokens/${b.dataset.rv}`, {method: "DELETE"}), "Đã thu hồi")) views.settings(v); });
  const wl = await api("/api/webhook-log?limit=30");
  $("#wl").innerHTML = tbl(wl, [["Lúc", r => when(r.at)], ["Kênh", r => esc(r.channel)], ["OK", r => r.ok ? "✓" : "✗"], ["Ghi chú", r => esc(r.note)]]);
};

boot();
