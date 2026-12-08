(function () {
  'use strict';
  const { shop: SHOP, cats: CATS, colors: COLORS, products: PRODUCTS } = window.CATALOG;
  const $ = (s, r) => (r || document).querySelector(s);
  const app = $('#app');
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fold = s => s.toLowerCase().replace(/đ/g, 'd').normalize('NFD').replace(/[̀-ͯ]/g, '');
  const byId = id => PRODUCTS.find(p => p.id === id);
  const cat = id => CATS.find(c => c.id === id);
  const onColor = hex => { const n = parseInt(hex.slice(1), 16); return (0.299 * (n >> 16) + 0.587 * (n >> 8 & 255) + 0.114 * (n & 255)) / 255 > 0.6 ? '#14171A' : '#fff'; };
  const MAX_TEXT = 12, PAGE = 24;

  /* ── Lưu trữ ── */
  const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem(k)) || d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* chế độ riêng tư */ } }
  };

  /* ── Ngôn ngữ ──
     Khách đã chọn tay thì giữ lựa chọn đó. Chưa chọn: tiếng Việt nếu trình duyệt đặt tiếng Việt
     hoặc máy đang ở múi giờ Việt Nam, còn lại tiếng Anh. */
  function detectLang() {
    const langs = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || ''];
    if (langs.some(l => /^vi\b/i.test(l))) return 'vi';
    let tz = ''; try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) { /* bỏ qua */ }
    return /^Asia\/(Ho_Chi_Minh|Saigon)$/.test(tz) ? 'vi' : 'en';
  }
  const savedLang = store.get('tmt_lang', '');
  let LANG = savedLang === 'vi' || savedLang === 'en' ? savedLang : detectLang();
  const L = (o, k) => (LANG === 'en' && o[k + '_en']) || o[k];
  const fmt = n => n.toLocaleString(LANG === 'vi' ? 'vi-VN' : 'en-US') + '₫';
  const colName = i => L(COLORS[i], 'name');

  const TEXT = {
    vi: {
      title: 'Đồ trang trí, đồ chơi & mô hình in 3D cá nhân hóa',
      metaDesc: 'Xưởng in 3D theo yêu cầu: đồ trang trí, đồ chơi khớp cử động, quà khắc tên và mô hình trưng bày. In theo đơn, giao toàn quốc.',
      skip: 'Bỏ qua điều hướng', logoLabel: 'trang chủ', navLabel: 'Danh mục', searchPh: 'Tìm rồng khớp, móc khóa tên…', searchLabel: 'Tìm sản phẩm', cart: 'Giỏ hàng', langLabel: 'Switch to English',
      promo: f => `Miễn phí giao hàng cho đơn từ <b>${f}</b> · Khắc tên không tính thêm phí`,
      all: 'Tất cả', hot: 'Thịnh hành', new: 'Mới', pzChip: 'Khắc tên', qtyDown: 'Giảm số lượng', qtyUp: 'Tăng số lượng',
      heroH: 'Món đồ nhỏ,<br>in riêng <em>cho bạn.</em>', heroP: 'Đồ trang trí, đồ chơi khớp cử động, quà khắc tên và mô hình trưng bày. Mỗi món được in 3D theo đơn, đúng màu và đúng tên bạn chọn.',
      heroCta: n => `Xem ${n} sản phẩm`, heroCta2: 'Làm quà khắc tên', fact1: 'mẫu sẵn sàng in', fact2: 'màu nhựa', fact3b: '1–3 ngày', fact3: 'in theo đơn', heroTag: 'Khắc tên miễn phí',
      byCat: 'Mua theo danh mục', allProducts: 'Tất cả sản phẩm', nProducts: n => `${n} sản phẩm`, trending: 'Đang thịnh hành', trendingP: 'Những mẫu được đặt in nhiều nhất tuần này.', more: 'Xem thêm →',
      stepsH: 'Từ ý tưởng đến tay bạn trong ba bước', stepsP: 'Không có hàng tồn kho. Máy chỉ bắt đầu in khi bạn chốt đơn.',
      s1: 'Chọn mẫu và màu', s1p: n => `Mỗi mẫu có ${n} màu nhựa PLA để chọn.`, s2: 'Nhập tên cần khắc', s2p: n => `Với mẫu cá nhân hóa, tên dài tối đa ${n} ký tự.`, s3: 'In và giao hàng', s3p: 'In trong 1–3 ngày, giao toàn quốc, kiểm tra hàng khi nhận.',
      bandEyebrow: 'Quà cá nhân hóa', bandH: 'Một cái tên biến món đồ thành món quà', bandP: n => `Móc khóa, bảng tên, đèn ngủ, chậu cây — ${n} mẫu nhận khắc tên hoặc lời nhắn, không tính thêm phí.`, bandCta: 'Chọn mẫu khắc tên', fresh: 'Mới về xưởng',
      prices: ['Mọi mức giá', 'Dưới 100.000₫', '100.000₫ – 200.000₫', '200.000₫ – 300.000₫', 'Trên 300.000₫'], sorts: ['Thịnh hành', 'Mới nhất', 'Giá thấp đến cao', 'Giá cao đến thấp'],
      home: 'Trang chủ', shop: 'Cửa hàng', resultsFor: q => `Kết quả cho “${q}”`, shopP: 'Chọn mẫu, chọn màu, máy in bắt đầu khi bạn đặt hàng.',
      moreN: n => `Xem thêm ${n} sản phẩm`, emptyH: 'Chưa có mẫu nào khớp', emptyP: 'Thử bỏ bớt bộ lọc hoặc tìm bằng từ khóa khác.', reset: 'Xóa bộ lọc',
      filters: 'Bộ lọc', category: 'Danh mục', price: 'Giá', priceRange: 'Khoảng giá', pzOnly: 'Chỉ mẫu khắc tên được', sort: 'Sắp xếp',
      color: 'Màu nhựa', photoNote: c => `Ảnh chụp ở màu ${c.toLowerCase()}. Màu bạn chọn sẽ được dùng khi in.`,
      engrave: 'Nội dung khắc', charsLeft: 'ký tự còn lại', engravePh: 'Ví dụ: Minh Anh', engraveErr: 'Nhập tên hoặc nội dung cần khắc trước khi thêm vào giỏ.', preview: 'Xem trước', yourName: 'Tên bạn',
      add: 'Thêm vào giỏ', size: 'Kích thước', material: 'Chất liệu', materialV: g => `Nhựa PLA, khoảng ${g} g`, printTime: 'Thời gian máy in', printTimeV: h => `Khoảng ${String(h).replace('.', ',')} giờ`,
      ready: 'Hoàn thành', readyV: '1–3 ngày sau khi chốt đơn', shipping: 'Giao hàng', shippingV: (a, b) => `${a}, miễn phí cho đơn từ ${b}`, related: 'Có thể bạn cũng thích',
      added: (n, name) => `Đã thêm ${n} × ${name}`, viewCart: 'Xem giỏ',
      lineMeta: (c, t) => `Màu ${c.toLowerCase()}${t ? ` · Khắc “${t}”` : ''}`, summary: 'Tóm tắt đơn hàng', subtotal: 'Tạm tính', shipFee: 'Phí giao hàng', free: 'Miễn phí', shipHint: f => `Mua thêm ${f} để được miễn phí giao hàng.`, total: 'Tổng cộng',
      cartEmptyH: 'Giỏ hàng đang trống', cartEmptyP: 'Chọn một mẫu và máy in sẽ bắt đầu làm việc cho bạn.', viewProducts: 'Xem sản phẩm', remove: 'Xóa', checkout: 'Đặt hàng', backToCart: '← Quay lại giỏ hàng',
      delivery: 'Thông tin nhận hàng', fName: 'Họ và tên', fPhone: 'Số điện thoại', phonePh: '09xx xxx xxx', fAddress: 'Địa chỉ giao hàng', addressPh: 'Số nhà, đường, phường/xã, quận/huyện, tỉnh/thành',
      fNote: 'Ghi chú cho xưởng (không bắt buộc)', notePh: 'Ví dụ: cần nhận trước ngày 24/12', payment: 'Thanh toán',
      cod: 'Thanh toán khi nhận hàng', codP: 'Kiểm tra hàng rồi trả tiền cho người giao.', bank: 'Chuyển khoản ngân hàng', bankP: 'Shop gửi thông tin tài khoản sau khi xác nhận đơn.', bankV: 'Chuyển khoản', placeOrder: 'Tạo đơn hàng',
      eName: 'Nhập họ và tên người nhận.', ePhone: 'Số điện thoại gồm 10 chữ số, ví dụ 0912 345 678.', eAddress: 'Nhập địa chỉ đầy đủ để shop giao hàng.',
      oTitle: c => `ĐƠN HÀNG ${c}`, oLine: (c, t) => `màu ${c.toLowerCase()}${t ? `, khắc "${t}"` : ''}`, oShip: 'Giao hàng', oTotal: 'TỔNG CỘNG', oTo: 'Người nhận', oPhone: 'Điện thoại', oAddress: 'Địa chỉ', oPay: 'Thanh toán', oNote: 'Ghi chú',
      order: c => `Đơn ${c}`, doneH: 'Còn một bước: gửi đơn cho shop', doneP: 'Đơn của bạn đã được soạn xong. Gửi nội dung bên dưới qua Zalo hoặc email để shop xác nhận và bắt đầu in.',
      sentH: 'Shop đã nhận đơn của bạn', sentP: 'Shop sẽ gọi hoặc nhắn Zalo để xác nhận trong giờ làm việc rồi bắt đầu in. Lưu lại mã đơn để tra cứu khi cần.', sending: 'Đang gửi đơn…',
      copy: 'Sao chép đơn hàng', zalo: 'Mở Zalo của shop', mail: 'Gửi qua email', mailSubject: c => `Đơn hàng ${c}`, help: p => `Cần hỗ trợ? Gọi ${p}.`, copied: 'Đã sao chép đơn hàng', copyManual: 'Nhấn Ctrl+C để sao chép',
      policyT: 'Hướng dẫn & chính sách',
      policy: (ship, free) => [['in', 'In theo đơn', '<p>Mỗi sản phẩm được in sau khi bạn chốt đơn, thường mất 1–3 ngày tùy kích thước. Bề mặt có các đường lớp mảnh, đó là đặc trưng của in 3D chứ không phải lỗi.</p>'],
        ['giao', 'Giao hàng', `<p>Giao toàn quốc với phí ${ship}, miễn phí cho đơn từ ${free}. Bạn được kiểm tra hàng trước khi thanh toán.</p>`],
        ['doi', 'Đổi trả', '<ul><li>Hàng lỗi in hoặc vỡ khi vận chuyển: in lại miễn phí, báo trong 7 ngày kèm ảnh chụp.</li><li>Hàng khắc tên được làm riêng nên không nhận đổi vì đổi ý. Hãy kiểm tra kỹ chính tả trước khi đặt.</li></ul>'],
        ['baoquan', 'Bảo quản', '<p>Nhựa PLA bền ở nhiệt độ phòng. Tránh để trong xe nóng hoặc dưới nắng gắt trên 50°C, lau bằng khăn ẩm.</p>']],
      contact: 'Liên hệ', phoneZalo: 'Điện thoại / Zalo',
      nfT: 'Không tìm thấy', nfH: 'Trang này không tồn tại', nfP: 'Có thể sản phẩm đã đổi tên hoặc ngừng in.', toShop: 'Về cửa hàng',
      sloganLabel: 'Khẩu hiệu', slogan1: 'In từng lớp.', slogan2: 'Riêng từng người.',
      footP: 'Đồ trang trí, đồ chơi, quà khắc tên và mô hình, in từng chiếc theo đơn.', support: 'Hỗ trợ', care: 'Bảo quản', returns: 'Đổi trả',
      fine: 'Ảnh sản phẩm là ảnh minh họa; sản phẩm thực tế có thể khác nhẹ về chi tiết và sắc độ màu.'
    },
    en: {
      title: 'Personalized 3D-printed decor, toys & models',
      metaDesc: 'Made-to-order 3D print studio in Vietnam: home decor, articulated toys, name gifts and display models, printed one at a time.',
      skip: 'Skip navigation', logoLabel: 'home', navLabel: 'Categories', searchPh: 'Search dragons, name keychains…', searchLabel: 'Search products', cart: 'Cart', langLabel: 'Chuyển sang tiếng Việt',
      promo: f => `Free shipping in Vietnam on orders from <b>${f}</b> · Name engraving at no extra cost`,
      all: 'All', hot: 'Trending', new: 'New', pzChip: 'Add a name', qtyDown: 'Decrease quantity', qtyUp: 'Increase quantity',
      heroH: 'Small things,<br>printed <em>just for you.</em>', heroP: 'Home decor, articulated toys, name gifts and display models. Each piece is 3D printed to order, in the colour and with the name you choose.',
      heroCta: n => `Browse ${n} products`, heroCta2: 'Make a name gift', fact1: 'designs ready to print', fact2: 'filament colours', fact3b: '1–3 days', fact3: 'made to order', heroTag: 'Free name engraving',
      byCat: 'Shop by category', allProducts: 'All products', nProducts: n => `${n} product${n === 1 ? '' : 's'}`, trending: 'Trending now', trendingP: 'The designs ordered most this week.', more: 'See more →',
      stepsH: 'From idea to your hands in three steps', stepsP: 'No stock on shelves. The printer only starts once you confirm your order.',
      s1: 'Pick a design and colour', s1p: n => `Every design comes in ${n} PLA colours.`, s2: 'Type the name to engrave', s2p: n => `For personalized designs, up to ${n} characters.`, s3: 'We print and ship', s3p: 'Printed in 1–3 days and shipped across Vietnam; inspect before you pay.',
      bandEyebrow: 'Personalized gifts', bandH: 'A name turns an object into a gift', bandP: n => `Keychains, name plates, night lamps, planters — ${n} designs take a name or a short message at no extra cost.`, bandCta: 'Choose a name gift', fresh: 'New in the studio',
      prices: ['Any price', 'Under 100,000₫', '100,000₫ – 200,000₫', '200,000₫ – 300,000₫', 'Over 300,000₫'], sorts: ['Trending', 'Newest', 'Price: low to high', 'Price: high to low'],
      home: 'Home', shop: 'Shop', resultsFor: q => `Results for “${q}”`, shopP: 'Pick a design and a colour; printing starts when you order.',
      moreN: n => `Show ${n} more`, emptyH: 'No designs match', emptyP: 'Try removing a filter or searching for something else.', reset: 'Clear filters',
      filters: 'Filters', category: 'Category', price: 'Price', priceRange: 'Price range', pzOnly: 'Only designs that take a name', sort: 'Sort',
      color: 'Filament colour', photoNote: c => `Photographed in ${c.toLowerCase()}. Your piece is printed in the colour you choose.`,
      engrave: 'Engraving text', charsLeft: 'characters left', engravePh: 'e.g. Emma', engraveErr: 'Enter the name or text to engrave before adding to cart.', preview: 'Preview', yourName: 'Your name',
      add: 'Add to cart', size: 'Size', material: 'Material', materialV: g => `PLA plastic, about ${g} g`, printTime: 'Print time', printTimeV: h => `About ${h} hour${h === 1 ? '' : 's'}`,
      ready: 'Ready in', readyV: '1–3 days after you confirm', shipping: 'Shipping', shippingV: (a, b) => `${a} within Vietnam, free on orders from ${b}`, related: 'You might also like',
      added: (n, name) => `Added ${n} × ${name}`, viewCart: 'View cart',
      lineMeta: (c, t) => `${c}${t ? ` · Engraved “${t}”` : ''}`, summary: 'Order summary', subtotal: 'Subtotal', shipFee: 'Shipping', free: 'Free', shipHint: f => `Add ${f} more for free shipping.`, total: 'Total',
      cartEmptyH: 'Your cart is empty', cartEmptyP: 'Pick a design and the printer gets to work for you.', viewProducts: 'Browse products', remove: 'Remove', checkout: 'Checkout', backToCart: '← Back to cart',
      delivery: 'Delivery details', fName: 'Full name', fPhone: 'Phone number', phonePh: '+84 912 345 678', fAddress: 'Delivery address', addressPh: 'Street, ward, district, city, country',
      fNote: 'Note for the studio (optional)', notePh: 'e.g. needed before 24 December', payment: 'Payment',
      cod: 'Cash on delivery (Vietnam only)', codP: 'Inspect your order, then pay the courier.', bank: 'Bank transfer', bankP: 'We send account details after confirming your order.', bankV: 'Bank transfer', placeOrder: 'Create order',
      eName: 'Enter the recipient’s full name.', ePhone: 'Enter a phone number with country code, e.g. +84 912 345 678.', eAddress: 'Enter a full address so we can deliver.',
      oTitle: c => `ORDER ${c}`, oLine: (c, t) => `${c.toLowerCase()}${t ? `, engraved "${t}"` : ''}`, oShip: 'Shipping', oTotal: 'TOTAL', oTo: 'Recipient', oPhone: 'Phone', oAddress: 'Address', oPay: 'Payment', oNote: 'Note',
      order: c => `Order ${c}`, doneH: 'One more step: send us your order', doneP: 'Your order is ready. Send the text below by Zalo or email so we can confirm it and start printing.',
      sentH: 'We have received your order', sentP: 'We will call or message you to confirm during business hours, then start printing. Keep your order code for reference.', sending: 'Sending order…',
      copy: 'Copy order', zalo: 'Open our Zalo', mail: 'Send by email', mailSubject: c => `Order ${c}`, help: p => `Need help? Call ${p}.`, copied: 'Order copied', copyManual: 'Press Ctrl+C to copy',
      policyT: 'Guide & policies',
      policy: (ship, free) => [['in', 'Made to order', '<p>Each product is printed after you confirm your order, usually within 1–3 days depending on size. Fine layer lines on the surface are a normal feature of 3D printing, not a defect.</p>'],
        ['giao', 'Shipping', `<p>Shipping within Vietnam costs ${ship} and is free on orders from ${free}. You can inspect your order before paying. Ordering from another country? Contact us first for a shipping quote.</p>`],
        ['doi', 'Returns', '<ul><li>Print defects or damage in transit: we reprint for free. Tell us within 7 days and include a photo.</li><li>Personalized items are made just for you, so we can’t exchange them for a change of mind. Please check the spelling before ordering.</li></ul>'],
        ['baoquan', 'Care', '<p>PLA is durable at room temperature. Keep it out of hot cars and direct sun above 50°C, and wipe it with a damp cloth.</p>']],
      contact: 'Contact', phoneZalo: 'Phone / Zalo',
      nfT: 'Not found', nfH: 'This page doesn’t exist', nfP: 'The product may have been renamed or retired.', toShop: 'Back to the shop',
      sloganLabel: 'Slogan', slogan1: 'Printed layer by layer.', slogan2: 'Made for one person.',
      footP: 'Decor, toys, name gifts and models, printed one at a time to order.', support: 'Support', care: 'Care', returns: 'Returns',
      fine: 'Product photos are illustrations; the real item may differ slightly in detail and shade.'
    }
  };
  let T = TEXT[LANG];

  let cart = store.get('tmt_cart', []).filter(l => byId(l.id));
  const saveCart = () => { store.set('tmt_cart', cart); const n = cart.reduce((s, l) => s + l.qty, 0), b = $('#cart-count'); b.textContent = n; b.hidden = !n; };
  const totals = () => { const sub = cart.reduce((s, l) => s + byId(l.id).price * l.qty, 0); const ship = !sub || sub >= SHOP.freeShipFrom ? 0 : SHOP.shipFee; return { sub, ship, total: sub + ship }; };

  let toastT;
  function toast(html) { const t = $('#toast'); t.innerHTML = html; t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), 3200); }

  /* ── Thành phần ── */
  const name = p => L(p, 'name');
  const card = p => `<a class="card" href="#/p/${p.slug}">
    <div class="card-img"><img src="${p.img}" alt="${esc(name(p))}" loading="lazy" width="800" height="800">${p.badge ? `<span class="badge ${p.badge}">${T[p.badge]}</span>` : ''}</div>
    <div class="card-body"><h3>${esc(name(p))}</h3><div class="card-meta"><span class="price">${fmt(p.price)}</span>${p.pz ? `<span class="chip">${T.pzChip}</span>` : ''}</div></div></a>`;
  const grid = list => `<div class="grid">${list.map(card).join('')}</div>`;
  const qtyBox = (n, cls) => `<div class="qty ${cls || ''}"><button type="button" data-q="-1" aria-label="${T.qtyDown}">−</button><output aria-live="polite">${n}</output><button type="button" data-q="1" aria-label="${T.qtyUp}">+</button></div>`;

  /* ── Trang chủ ── */
  function home() {
    const hot = PRODUCTS.filter(p => p.badge === 'hot'), fresh = PRODUCTS.filter(p => p.badge === 'new');
    const pick = s => PRODUCTS.find(p => p.slug === s) || PRODUCTS[0];
    const heroP = [pick('rong-khop-tinh-the'), pick('moc-khoa-ten-noi-hai-mau'), pick('den-ngu-nam-mochi')];
    const band = pick('bang-ten-de-ban-chu-noi');
    document.title = `${SHOP.name} — ${T.title}`;
    app.innerHTML = `
    <section class="hero"><div class="wrap hero-grid">
      <div>
        <span class="eyebrow">${esc(L(SHOP, 'tagline'))}</span>
        <h1>${T.heroH}</h1>
        <p class="lead">${T.heroP}</p>
        <div class="hero-cta"><a class="btn" href="#/shop">${T.heroCta(PRODUCTS.length)}</a><a class="btn ghost" href="#/shop?cat=cn">${T.heroCta2}</a></div>
        <div class="hero-facts"><div><b>${PRODUCTS.length}</b>${T.fact1}</div><div><b>${COLORS.length}</b>${T.fact2}</div><div><b>${T.fact3b}</b>${T.fact3}</div></div>
      </div>
      <div class="hero-art">${heroP.map(p => `<a href="#/p/${p.slug}"><img src="${p.img}" alt="${esc(name(p))}" width="800" height="800"></a>`).join('')}<span class="tag">${T.heroTag}</span></div>
    </div></section>
    <section class="section"><div class="wrap">
      <div class="section-head"><div><h2>${T.byCat}</h2></div><a class="link" href="#/shop">${T.allProducts} →</a></div>
      <div class="cats">${CATS.map(c => { const ps = PRODUCTS.filter(p => p.cat === c.id), p = ps.find(x => x.badge === 'hot') || ps[0]; return `<a class="cat" href="#/shop?cat=${c.id}"><img src="${p.img}" alt="" loading="lazy" width="800" height="800"><div><h3>${L(c, 'long')}</h3><span>${T.nProducts(ps.length)}</span></div></a>`; }).join('')}</div>
    </div></section>
    <section class="section"><div class="wrap">
      <div class="section-head"><div><h2>${T.trending}</h2><p>${T.trendingP}</p></div><a class="link" href="#/shop?sort=hot">${T.more}</a></div>
      ${grid(hot.slice(0, 8))}
    </div></section>
    <section class="section"><div class="wrap"><div class="steps">
      <div><div class="layers"></div><h2>${T.stepsH}</h2><p>${T.stepsP}</p></div>
      <ol>
        <li><h3>${T.s1}</h3><p>${T.s1p(COLORS.length)}</p></li>
        <li><h3>${T.s2}</h3><p>${T.s2p(MAX_TEXT)}</p></li>
        <li><h3>${T.s3}</h3><p>${T.s3p}</p></li>
      </ol>
    </div></div></section>
    <section class="section"><div class="wrap"><div class="custom-band">
      <img src="${band.img}" alt="${esc(name(band))}" loading="lazy" width="800" height="800">
      <div><span class="eyebrow">${T.bandEyebrow}</span><h2>${T.bandH}</h2><p>${T.bandP(PRODUCTS.filter(p => p.pz).length)}</p><a class="btn dark" href="#/shop?cat=cn">${T.bandCta}</a></div>
    </div></div></section>
    <section class="section"><div class="wrap">
      <div class="section-head"><div><h2>${T.fresh}</h2></div><a class="link" href="#/shop?sort=new">${T.more}</a></div>
      ${grid(fresh.slice(0, 8))}
    </div></section>`;
  }

  /* ── Cửa hàng ── */
  const PRICE_KEYS = ['', '0-100', '100-200', '200-300', '300-'], SORT_KEYS = ['hot', 'new', 'asc', 'desc'];
  let S = {}, shown = PAGE;

  function filtered() {
    let list = PRODUCTS.slice();
    if (S.cat) list = list.filter(p => p.cat === S.cat);
    if (S.pz) list = list.filter(p => p.pz);
    if (S.price) { const [a, b] = S.price.split('-').map(x => x === '' ? null : x * 1000); list = list.filter(p => p.price >= (a || 0) && (b == null || p.price < b)); }
    if (S.q) { const words = fold(S.q).split(/\s+/).filter(Boolean); list = list.filter(p => { const c = cat(p.cat), h = fold([p.name, p.desc, c.long, p.name_en, p.desc_en, c.long_en].join(' ')); return words.every(w => h.includes(w)); }); }
    const rank = b => p => (p.badge === b ? 0 : 1);
    if (S.sort === 'asc') list.sort((a, b) => a.price - b.price);
    else if (S.sort === 'desc') list.sort((a, b) => b.price - a.price);
    else if (S.sort === 'new') list.sort((a, b) => rank('new')(a) - rank('new')(b) || b.id - a.id);
    else list.sort((a, b) => rank('hot')(a) - rank('hot')(b) || a.id - b.id);
    return list;
  }
  function syncHash() {
    const q = new URLSearchParams(); ['cat', 'q', 'price', 'sort'].forEach(k => S[k] && q.set(k, S[k])); if (S.pz) q.set('pz', '1');
    const s = q.toString(); history.replaceState(null, '', '#/shop' + (s ? '?' + s : '')); markNav();
  }
  function shopHead() {
    const c = S.cat && cat(S.cat);
    $('#shop-head').innerHTML = `<div class="crumbs"><a href="#/">${T.home}</a> / ${c ? `<a href="#/shop">${T.shop}</a> / ${L(c, 'long')}` : T.shop}</div><h1>${S.q ? T.resultsFor(esc(S.q)) : c ? L(c, 'long') : T.allProducts}</h1><p>${c && !S.q ? L(c, 'blurb') : T.shopP}</p>`;
    document.title = `${c ? L(c, 'long') : T.shop} — ${SHOP.name}`;
  }
  function shopGrid() {
    const list = filtered();
    document.querySelectorAll('[data-cat]').forEach(b => b.setAttribute('aria-pressed', String((b.dataset.cat || '') === (S.cat || ''))));
    $('#count').textContent = T.nProducts(list.length);
    $('#results').innerHTML = list.length ? grid(list.slice(0, shown)) + (list.length > shown ? `<div class="more"><button class="btn ghost" id="more">${T.moreN(Math.min(PAGE, list.length - shown))}</button></div>` : '')
      : `<div class="empty"><h2>${T.emptyH}</h2><p>${T.emptyP}</p><button class="btn" id="reset">${T.reset}</button></div>`;
  }
  function shopPage(params) {
    S = { cat: params.get('cat') || '', q: params.get('q') || '', price: params.get('price') || '', sort: params.get('sort') || 'hot', pz: params.get('pz') === '1' };
    if (S.cat && !cat(S.cat)) S.cat = '';
    shown = PAGE;
    if ($('#q').value !== S.q && document.activeElement !== $('#q')) $('#q').value = S.q;
    app.innerHTML = `<div class="wrap"><div class="page-head" id="shop-head"></div><div class="shop">
      <aside class="filters" aria-label="${T.filters}">
        <div><h2>${T.category}</h2><ul><li><button class="f" data-cat="">${T.all} <span>${PRODUCTS.length}</span></button></li>${CATS.map(c => `<li><button class="f" data-cat="${c.id}">${L(c, 'long')} <span>${PRODUCTS.filter(p => p.cat === c.id).length}</span></button></li>`).join('')}</ul></div>
        <div><h2>${T.price}</h2><select id="f-price" aria-label="${T.priceRange}">${PRICE_KEYS.map((v, i) => `<option value="${v}"${v === S.price ? ' selected' : ''}>${T.prices[i]}</option>`).join('')}</select></div>
        <div><label class="check"><input type="checkbox" id="f-pz"${S.pz ? ' checked' : ''}> ${T.pzOnly}</label></div>
      </aside>
      <div><div class="toolbar"><p id="count" aria-live="polite"></p><select id="f-sort" aria-label="${T.sort}">${SORT_KEYS.map((v, i) => `<option value="${v}"${v === S.sort ? ' selected' : ''}>${T.sorts[i]}</option>`).join('')}</select></div><div id="results"></div></div>
    </div></div>`;
    shopHead(); shopGrid();
  }
  const refreshShop = () => { shown = PAGE; syncHash(); shopHead(); shopGrid(); };

  /* ── Chi tiết sản phẩm ── */
  let D = null;
  function productPage(slug, keep) {
    const p = PRODUCTS.find(x => x.slug === slug);
    if (!p) return notFound();
    D = keep && keep.p === p ? keep : { p, col: p.col, text: '', qty: 1 };
    const c = cat(p.cat), rel = PRODUCTS.filter(x => x.cat === p.cat && x.id !== p.id).sort((a, b) => Math.abs(a.id - p.id) - Math.abs(b.id - p.id)).slice(0, 4);
    document.title = `${name(p)} — ${SHOP.name}`;
    app.innerHTML = `<div class="wrap">
      <div class="pd">
        <div class="pd-img"><img src="${p.img}" alt="${esc(name(p))}" width="800" height="800"></div>
        <div>
          <div class="crumbs"><a href="#/">${T.home}</a> / <a href="#/shop?cat=${c.id}">${L(c, 'long')}</a></div>
          <h1>${esc(name(p))}</h1>
          <span class="price">${fmt(p.price)}</span>
          <p class="desc">${esc(L(p, 'desc'))}</p>
          <div class="opt"><div class="lbl">${T.color} <span id="col-name"></span></div>
            <div class="swatches">${COLORS.map((x, i) => `<button type="button" class="sw" style="--c:${x.hex}" data-col="${i}" aria-label="${colName(i)}" title="${colName(i)}"></button>`).join('')}</div>
            <p class="note">${T.photoNote(colName(p.col))}</p></div>
          ${p.pz ? `<div class="opt"><label for="pz-text">${T.engrave} <span><span id="pz-left">${MAX_TEXT}</span> ${T.charsLeft}</span></label>
            <input class="input" id="pz-text" maxlength="${MAX_TEXT}" placeholder="${T.engravePh}" value="${esc(D.text)}" autocomplete="off" aria-describedby="pz-err">
            <div class="err" id="pz-err" hidden>${T.engraveErr}</div>
            <div class="preview"><small>${T.preview}</small><div class="plate" id="plate"></div></div></div>` : ''}
          <div class="buy">${qtyBox(1)}<button class="btn" id="add">${T.add} · <span id="add-total">${fmt(p.price)}</span></button></div>
          <dl class="specs">
            <div><dt>${T.size}</dt><dd>${esc(L(p, 'size'))}</dd></div>
            <div><dt>${T.material}</dt><dd>${T.materialV(p.grams)}</dd></div>
            <div><dt>${T.printTime}</dt><dd>${T.printTimeV(p.hours)}</dd></div>
            <div><dt>${T.ready}</dt><dd>${T.readyV}</dd></div>
            <div><dt>${T.shipping}</dt><dd>${T.shippingV(fmt(SHOP.shipFee), fmt(SHOP.freeShipFrom))}</dd></div>
          </dl>
        </div>
      </div>
      ${rel.length ? `<section class="section"><div class="section-head"><h2>${T.related}</h2></div>${grid(rel)}</section>` : ''}
    </div>`;
    paintDetail();
  }
  function paintDetail() {
    document.querySelectorAll('.sw').forEach(b => b.setAttribute('aria-pressed', String(+b.dataset.col === D.col)));
    $('#col-name').textContent = colName(D.col);
    $('.qty output', app).textContent = D.qty;
    $('#add-total').textContent = fmt(D.p.price * D.qty);
    const plate = $('#plate'), hex = COLORS[D.col].hex;
    if (plate) { plate.style.setProperty('--c', hex); plate.style.setProperty('--on', onColor(hex)); plate.textContent = D.text.trim() || T.yourName; $('#pz-left').textContent = MAX_TEXT - D.text.length; }
  }
  function addToCart() {
    const text = D.text.trim();
    if (D.p.pz && !text) { const i = $('#pz-text'); i.setAttribute('aria-invalid', 'true'); $('#pz-err').hidden = false; i.focus(); return; }
    const hit = cart.find(l => l.id === D.p.id && l.col === D.col && l.text === text);
    if (hit) hit.qty += D.qty; else cart.push({ id: D.p.id, col: D.col, text, qty: D.qty });
    saveCart();
    toast(`${T.added(D.qty, esc(name(D.p)))} <a href="#/cart">${T.viewCart}</a>`);
  }

  /* ── Giỏ hàng ── */
  function summary(cta) {
    const t = totals(), left = SHOP.freeShipFrom - t.sub;
    return `<aside class="summary"><h2>${T.summary}</h2>
      <div class="row"><span>${T.subtotal}</span><span>${fmt(t.sub)}</span></div>
      <div class="row"><span>${T.shipFee}</span><span>${t.ship ? fmt(t.ship) : T.free}</span></div>
      ${left > 0 ? `<div class="ship-hint">${T.shipHint(fmt(left))}</div>` : ''}
      <div class="row total"><span>${T.total}</span><span>${fmt(t.total)}</span></div>${cta}</aside>`;
  }
  function cartPage() {
    document.title = `${T.cart} — ${SHOP.name}`;
    if (!cart.length) { app.innerHTML = `<div class="wrap"><div class="page-head"><h1>${T.cart}</h1></div><div class="empty" style="margin-bottom:60px"><h2>${T.cartEmptyH}</h2><p>${T.cartEmptyP}</p><a class="btn" href="#/shop">${T.viewProducts}</a></div></div>`; return; }
    app.innerHTML = `<div class="wrap"><div class="page-head"><h1>${T.cart}</h1></div><div class="two"><div>
      ${cart.map((l, i) => { const p = byId(l.id); return `<div class="line" data-i="${i}"><a href="#/p/${p.slug}"><img src="${p.img}" alt="" width="92" height="92"></a>
        <div><h3><a href="#/p/${p.slug}">${esc(name(p))}</a></h3><div class="meta">${T.lineMeta(colName(l.col), esc(l.text))}</div>${qtyBox(l.qty, 'sm')}</div>
        <div class="right"><span class="price">${fmt(p.price * l.qty)}</span><button class="rm" data-rm>${T.remove}</button></div></div>`; }).join('')}
      </div>${summary(`<a class="btn block" href="#/checkout">${T.checkout}</a>`)}</div></div>`;
  }

  /* ── Thanh toán ── */
  function checkoutPage() {
    if (!cart.length) return cartPage();
    document.title = `${T.checkout} — ${SHOP.name}`;
    const f = (id, label, attrs) => `<div class="field"><label for="${id}">${label}</label><input class="input" id="${id}" name="${id}" ${attrs || ''} aria-describedby="${id}-e"><div class="err" id="${id}-e" hidden></div></div>`;
    app.innerHTML = `<div class="wrap"><div class="page-head"><div class="crumbs"><a href="#/cart">${T.backToCart}</a></div><h1>${T.checkout}</h1></div><div class="two">
      <form class="form" id="order" novalidate>
        <h2>${T.delivery}</h2>
        <div class="field-row">${f('name', T.fName, 'autocomplete="name"')}${f('phone', T.fPhone, `type="tel" inputmode="tel" autocomplete="tel" placeholder="${T.phonePh}"`)}</div>
        ${f('address', T.fAddress, `autocomplete="street-address" placeholder="${T.addressPh}"`)}
        <div class="field"><label for="note">${T.fNote}</label><textarea class="input" id="note" name="note" placeholder="${T.notePh}"></textarea></div>
        <h2>${T.payment}</h2>
        <label class="radio"><input type="radio" name="pay" value="${T.cod}" checked><span><b>${T.cod}</b><small>${T.codP}</small></span></label>
        <label class="radio"><input type="radio" name="pay" value="${T.bankV}"><span><b>${T.bank}</b><small>${T.bankP}</small></span></label>
        <button class="btn block" type="submit">${T.placeOrder}</button>
      </form>
      ${summary(`<div style="margin-top:14px">${cart.map(l => `<div class="row mini"><span>${l.qty} × ${esc(name(byId(l.id)))}</span><span>${fmt(byId(l.id).price * l.qty)}</span></div>`).join('')}</div>`)}
    </div></div>`;
  }
  function submitOrder(form) {
    const v = k => form.elements[k].value.trim(), phone = v('phone').replace(/[\s.\-()]/g, '');
    const phoneOk = LANG === 'vi' ? /^(0|\+84)\d{9}$/.test(phone) : /^\+?\d{8,15}$/.test(phone);
    const rules = { name: [v('name').length >= 2, T.eName], phone: [phoneOk, T.ePhone], address: [v('address').length >= 10, T.eAddress] };
    let first;
    Object.keys(rules).forEach(k => { const [ok, msg] = rules[k], i = form.elements[k], e = $('#' + k + '-e'); i.setAttribute('aria-invalid', String(!ok)); e.hidden = ok; e.textContent = msg; if (!ok && !first) first = i; });
    if (first) { first.focus(); return; }
    const btn = form.querySelector('[type=submit]'); if (btn.disabled) return;
    btn.disabled = true; btn.textContent = T.sending;
    const pay = form.querySelector('[name=pay]:checked').value === T.bankV ? 'bank' : 'cod';
    /* Gửi đơn về hệ thống (giá tính lại ở server). Lỗi mạng/không có API → soạn đơn để khách tự gửi qua Zalo/email như cũ. */
    fetch('/api/public/orders', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
      customer: { name: v('name'), phone, address: v('address') }, note: v('note'), payment: pay, lang: LANG,
      items: cart.map(l => ({ sku: byId(l.id).slug, qty: l.qty, color: l.col, text: l.text || '' })) }) })
      .then(r => r.ok ? r.json() : Promise.reject(r)).then(d => finishOrder(form, d.code, true), () => finishOrder(form, null, false));
  }
  function finishOrder(form, serverCode, sent) {
    const v = k => form.elements[k].value.trim();
    const t = totals(), code = serverCode || 'TMT' + Date.now().toString(36).toUpperCase().slice(-6);
    /* Tên sản phẩm luôn kèm tên tiếng Việt để xưởng đọc đơn nhanh. */
    const text = [`${T.oTitle(code)} — ${SHOP.name}`, '', ...cart.map(l => { const p = byId(l.id); return `• ${l.qty} × ${name(p)}${LANG === 'en' ? ` [${p.name}]` : ''} (${T.oLine(colName(l.col), l.text)}) — ${fmt(p.price * l.qty)}`; }), '',
      `${T.subtotal}: ${fmt(t.sub)}`, `${T.oShip}: ${t.ship ? fmt(t.ship) : T.free}`, `${T.oTotal}: ${fmt(t.total)}`, '', `${T.oTo}: ${v('name')}`, `${T.oPhone}: ${v('phone')}`, `${T.oAddress}: ${v('address')}`, `${T.oPay}: ${form.elements.pay.value}`, ...(v('note') ? [`${T.oNote}: ${v('note')}`] : [])].join('\n');
    const orders = store.get('tmt_orders', []); orders.push({ code, at: new Date().toISOString(), text }); store.set('tmt_orders', orders);
    cart = []; saveCart();
    document.title = `${T.order(code)} — ${SHOP.name}`;
    app.innerHTML = `<div class="wrap"><div class="done"><span class="eyebrow">${T.order(esc(code))}</span><h1 style="margin-top:14px">${sent ? T.sentH : T.doneH}</h1>
      <p>${sent ? T.sentP : T.doneP}</p>
      <pre id="order-text">${esc(text)}</pre>
      <div class="actions"><button class="btn" id="copy">${T.copy}</button><a class="btn dark" href="https://zalo.me/${SHOP.zalo}" target="_blank" rel="noopener">${T.zalo}</a><a class="btn ghost" href="mailto:${SHOP.email}?subject=${encodeURIComponent(T.mailSubject(code))}&body=${encodeURIComponent(text)}">${T.mail}</a></div>
      <p class="note" style="margin-top:22px">${T.help(esc(SHOP.phone))}</p></div></div>`;
    window.scrollTo(0, 0);
  }

  /* ── Trang phụ ── */
  function policyPage() {
    document.title = `${T.policyT} — ${SHOP.name}`;
    app.innerHTML = `<div class="wrap"><div class="page-head"><h1>${T.policyT}</h1></div><div class="prose">
      ${T.policy(fmt(SHOP.shipFee), fmt(SHOP.freeShipFrom)).map(([id, h, body]) => `<h2 id="${id}">${h}</h2>${body}`).join('')}
      <h2 id="lienhe">${T.contact}</h2><p>${T.phoneZalo}: ${esc(SHOP.phone)} · Email: ${esc(SHOP.email)}</p>
    </div></div>`;
  }
  function notFound() { document.title = `${T.nfT} — ${SHOP.name}`; app.innerHTML = `<div class="wrap"><div class="empty" style="margin:60px 0"><h2>${T.nfH}</h2><p>${T.nfP}</p><a class="btn" href="#/shop">${T.toShop}</a></div></div>`; }

  /* ── Điều hướng ── */
  function markNav() {
    const h = location.hash;
    document.querySelectorAll('#nav a').forEach(a => { const on = a.getAttribute('href') === h || (a.dataset.cat && h.startsWith('#/shop') && new URLSearchParams(h.split('?')[1] || '').get('cat') === a.dataset.cat); on ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'); });
  }
  function route(keepScroll) {
    const [path, query] = location.hash.replace(/^#\/?/, '').split('?'), params = new URLSearchParams(query || ''), seg = path.split('/');
    const keep = keepScroll === true ? D : null;
    D = null;
    if (!path) home(); else if (seg[0] === 'shop') shopPage(params); else if (seg[0] === 'p') productPage(decodeURIComponent(seg[1] || ''), keep);
    else if (seg[0] === 'cart') cartPage(); else if (seg[0] === 'checkout') checkoutPage(); else if (seg[0] === 'policy') policyPage(); else notFound();
    if (seg[0] !== 'shop') $('#q').value = '';
    markNav(); if (keepScroll !== true) window.scrollTo(0, 0);
  }

  /* ── Sự kiện ── */
  app.addEventListener('click', e => {
    const t = e.target, b = t.closest('button');
    if (!b) return;
    if (b.dataset.cat !== undefined) { S.cat = b.dataset.cat; refreshShop(); }
    else if (b.id === 'more') { shown += PAGE; shopGrid(); }
    else if (b.id === 'reset') { S = { cat: '', q: '', price: '', sort: 'hot', pz: false }; $('#q').value = ''; $('#f-price').value = ''; $('#f-pz').checked = false; refreshShop(); }
    else if (b.dataset.col !== undefined) { D.col = +b.dataset.col; paintDetail(); }
    else if (b.dataset.q && D) { D.qty = Math.max(1, Math.min(20, D.qty + +b.dataset.q)); paintDetail(); }
    else if (b.dataset.q) { const l = cart[+b.closest('.line').dataset.i]; l.qty = Math.max(1, Math.min(20, l.qty + +b.dataset.q)); saveCart(); cartPage(); }
    else if (b.dataset.rm !== undefined) { cart.splice(+b.closest('.line').dataset.i, 1); saveCart(); cartPage(); }
    else if (b.id === 'add') addToCart();
    else if (b.id === 'copy') { const txt = $('#order-text').textContent; (navigator.clipboard ? navigator.clipboard.writeText(txt) : Promise.reject()).then(() => toast(T.copied), () => { const r = document.createRange(); r.selectNodeContents($('#order-text')); const s = getSelection(); s.removeAllRanges(); s.addRange(r); toast(T.copyManual); }); }
  });
  app.addEventListener('input', e => {
    if (e.target.id === 'pz-text') { D.text = e.target.value; e.target.removeAttribute('aria-invalid'); $('#pz-err').hidden = true; paintDetail(); }
  });
  app.addEventListener('change', e => {
    const id = e.target.id;
    if (id === 'f-price') { S.price = e.target.value; refreshShop(); } else if (id === 'f-sort') { S.sort = e.target.value; refreshShop(); } else if (id === 'f-pz') { S.pz = e.target.checked; refreshShop(); }
  });
  app.addEventListener('submit', e => { if (e.target.id === 'order') { e.preventDefault(); submitOrder(e.target); } });
  $('#search').addEventListener('submit', e => e.preventDefault());
  $('#q').addEventListener('input', e => {
    const q = e.target.value.trim();
    if (location.hash.startsWith('#/shop') && $('#results')) { S.q = q; refreshShop(); }
    else if (q) location.hash = '#/shop?q=' + encodeURIComponent(q);
  });
  $('#lang').addEventListener('click', () => {
    LANG = LANG === 'vi' ? 'en' : 'vi'; T = TEXT[LANG]; store.set('tmt_lang', LANG);
    /* Trang xác nhận đơn không dựng lại được (giỏ đã trống), nên giữ nguyên nội dung đơn. */
    const onDone = !!$('#order-text');
    frame(); if (!onDone) route(true);
  });

  /* ── Khung trang ── */
  function frame() {
    document.documentElement.lang = LANG;
    $('meta[name="description"]').setAttribute('content', T.metaDesc);
    $('.skip').textContent = T.skip;
    $('.header .logo').setAttribute('aria-label', `${SHOP.name} — ${T.logoLabel}`);
    $('#nav').setAttribute('aria-label', T.navLabel);
    $('#q').placeholder = T.searchPh; $('#q').setAttribute('aria-label', T.searchLabel);
    $('.cart-btn').setAttribute('aria-label', T.cart); $('.cart-btn span').textContent = T.cart;
    const lb = $('#lang'); lb.setAttribute('aria-label', T.langLabel); lb.title = T.langLabel;
    lb.innerHTML = `<span${LANG === 'vi' ? ' class="on"' : ''}>VI</span><span${LANG === 'en' ? ' class="on"' : ''}>EN</span>`;
    $('#promo').innerHTML = T.promo(fmt(SHOP.freeShipFrom));
    $('#nav').innerHTML = `<a href="#/shop">${T.all}</a>` + CATS.map(c => `<a href="#/shop?cat=${c.id}" data-cat="${c.id}">${L(c, 'name')}</a>`).join('');
    const sl = $('#slogan'); sl.setAttribute('aria-label', T.sloganLabel); sl.innerHTML = `<div class="wrap"><p>${T.slogan1}<br><span>${T.slogan2}</span></p></div><i></i>`;
    $('#footer').innerHTML = `<div class="wrap"><div class="footer-grid">
      <div><a class="logo" href="#/"><span>TMT<b>Craft</b></span></a><p>${esc(L(SHOP, 'tagline'))}. ${T.footP}</p></div>
      <div><h2>${T.category}</h2><ul>${CATS.map(c => `<li><a href="#/shop?cat=${c.id}">${L(c, 'long')}</a></li>`).join('')}</ul></div>
      <div><h2>${T.support}</h2><ul>${T.policy('', '').map(([, h]) => `<li><a href="#/policy">${h}</a></li>`).join('')}<li><a href="privacy.html">${LANG === 'en' ? 'Privacy policy' : 'Chính sách quyền riêng tư'}</a></li></ul></div>
      <div><h2>${T.contact}</h2><ul><li>${T.phoneZalo}: ${esc(SHOP.phone)}</li><li>${esc(SHOP.email)}</li><li>${esc(L(SHOP, 'address'))}</li></ul></div>
    </div><div class="fine">© ${new Date().getFullYear()} ${esc(SHOP.name)}. ${T.fine}</div></div>`;
    markNav();
  }
  frame();
  saveCart();
  window.addEventListener('hashchange', route);
  route();
})();
