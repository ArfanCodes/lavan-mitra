/* SaltSense portal. All text from the server is inserted with textContent (never innerHTML) to prevent XSS. */
(function () {
  "use strict";

  // ------------------------------------------------------------------ helpers
  const $ = (s, el) => (el || document).querySelector(s);
  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    if (props) {
      for (const [k, v] of Object.entries(props)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") el.className = v;
        else if (k === "text") el.textContent = v;
        else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
        else if (k === "style") el.style.cssText = v; // CSSOM, allowed by the strict CSP
        else el.setAttribute(k, v === true ? "" : String(v));
      }
    }
    for (const kid of kids.flat()) {
      if (kid === null || kid === undefined || kid === false) continue;
      el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    return el;
  }
  const svgNS = "http://www.w3.org/2000/svg";
  function s(tag, attrs, ...kids) {
    const el = document.createElementNS(svgNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, String(v));
    for (const kid of kids.flat()) if (kid) el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    return el;
  }
  const ICON = {
    wave: '<line class="wb" x1="4" y1="10" x2="4" y2="14"/><line class="wb" x1="8" y1="7" x2="8" y2="17"/><line class="wb" x1="12" y1="4" x2="12" y2="20"/><line class="wb" x1="16" y1="7" x2="16" y2="17"/><line class="wb" x1="20" y1="10" x2="20" y2="14"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    chat: '<path d="M4 5h16v11H8l-4 4z"/>',
    bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/>',
    speaker: '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M16 9a4 4 0 0 1 0 6"/>',
    stop: '<rect x="7" y="7" width="10" height="10" rx="1"/>',
    camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
    home: '<path d="M4 11l8-7 8 7v9H4z"/><path d="M10 20v-6h4v6"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    leaf: '<path d="M5 19c0-8 5-13 14-14 0 9-5 14-13 14z"/><path d="M5 19l7-7"/>',
    doc: '<path d="M7 3h7l4 4v14H7z"/><path d="M10 12h5M10 16h5"/>',
    flask: '<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3"/><path d="M7.5 15h9"/>',
  };
  function icon(name, color, size) {
    const el = document.createElementNS(svgNS, "svg");
    el.setAttribute("width", size || 24); el.setAttribute("height", size || 24); el.setAttribute("viewBox", "0 0 24 24");
    el.setAttribute("fill", "none"); el.setAttribute("stroke", color || "currentColor"); el.setAttribute("stroke-width", "1.9");
    el.setAttribute("stroke-linecap", "round"); el.setAttribute("stroke-linejoin", "round"); el.setAttribute("aria-hidden", "true");
    // ICON strings are constants defined above, never user data
    el.innerHTML = ICON[name];
    return el;
  }
  const inr = (v) => (v === null || v === undefined) ? "–" : (v < 0 ? "−" : "") + "₹" + Math.abs(Math.round(v)).toLocaleString("en-IN");
  const inrK = (v) => (v < 0 ? "−" : "") + "₹" + Math.abs(Math.round(v / 1000)) + "k";
  const fmtDate = (ts) => new Date(ts * 1000).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
  function toast(msg) {
    const t = $("#toast"); t.textContent = msg; t.hidden = false;
    clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), 4200);
  }

  // ------------------------------------------------------------------ state and i18n
  const LANG_NAMES = { te: "తెలుగు", ta: "தமிழ்", bn: "বাংলা", gu: "ગુજરાતી", hi: "हिन्दी", mr: "मराठी", kn: "ಕನ್ನಡ", ml: "മലയാളം", pa: "ਪੰਜਾਬੀ", od: "ଓଡ଼ିଆ", en: "English" };
  const S = {
    lang: "en", meta: null, user: null, csrf: null,
    f: { step: 1, district: null, crop: null, season: null, salt: null, heard: null, advice: null, showMore: false, audioCache: {} },
  };
  try { const l = localStorage.getItem("ss_lang"); if (l && LANG_NAMES[l]) S.lang = l; } catch (e) { /* storage blocked */ }
  function t(key, vars) {
    const dict = (window.I18N && (window.I18N[S.lang] || window.I18N.en)) || {};
    let str = dict[key] || (window.I18N && window.I18N.en[key]) || key;
    if (vars) for (const [k, v] of Object.entries(vars)) str = str.split("{" + k + "}").join(String(v));
    return str;
  }
  function setLang(l) {
    S.lang = l;
    try { localStorage.setItem("ss_lang", l); } catch (e) { /* ignore */ }
    document.documentElement.lang = l;
    $("#lang-select").value = l;
    document.querySelectorAll("[data-i18n]").forEach((el) => (el.textContent = t(el.getAttribute("data-i18n"))));
  }
  const cropName = (id) => t("crop_" + id);
  // An element whose text is a translation key: setLang() updates it when the language changes (for example by voice).
  const Lt = (tag, key, props) => h(tag, Object.assign({}, props || {}, { "data-i18n": key, text: t(key) }));
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  function haversine(a1, o1, a2, o2) {
    const r = Math.PI / 180, dA = (a2 - a1) * r, dO = (o2 - o1) * r;
    const x = Math.sin(dA / 2) ** 2 + Math.cos(a1 * r) * Math.cos(a2 * r) * Math.sin(dO / 2) ** 2;
    return 12742 * Math.asin(Math.sqrt(x));
  }
  const districtById = (id) => S.meta.districts.find((d) => d.id === id);
  // Show the local-script name only to people reading that language; everyone else sees the English name.
  const dName = (d) => (S.lang === d.language ? d.local_name + " · " + d.name : d.name);

  // ------------------------------------------------------------------ api
  async function api(path, opts) {
    opts = opts || {};
    const init = { method: opts.method || "GET", headers: {}, credentials: "same-origin" };
    if (opts.body !== undefined) { init.headers["Content-Type"] = "application/json"; init.body = JSON.stringify(opts.body); }
    if (opts.form) init.body = opts.form;
    if (init.method !== "GET" && S.csrf) init.headers["X-CSRF-Token"] = S.csrf;
    let res;
    try { res = await fetch(path, init); } catch (e) { throw new Error(t("error_generic")); }
    if (opts.raw) { if (!res.ok) throw new Error(t("error_generic")); return res; }
    let data = null;
    try { data = await res.json(); } catch (e) { /* empty */ }
    if (!res.ok) {
      if (res.status === 401 && S.user) { S.user = null; S.csrf = null; renderChrome(); }
      throw new Error((data && data.detail) || t("error_generic"));
    }
    return data;
  }

  // ------------------------------------------------------------------ voice
  const Voice = {
    rec: null, chunks: [], stream: null, timer: null,
    supported() { return !!(navigator.mediaDevices && window.MediaRecorder); },
    async start(onStop, opts) {
      if (this.rec && this.rec.state === "recording") return;
      stopAudio();   // the mic never records over notice or advice audio
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      this.heard = false;
      if (opts && opts.auto) this.watchSilence();
      const type = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported(m)) || "";
      this.rec = new MediaRecorder(this.stream, type ? { mimeType: type, audioBitsPerSecond: 32000 } : undefined);
      this.chunks = [];
      this.rec.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
      this.rec.onstop = () => {
        this.stream.getTracks().forEach((tr) => tr.stop());
        clearTimeout(this.timer); clearInterval(this.vad);
        if (this.ctx) { this.ctx.close().catch(() => {}); this.ctx = null; }
        // Long enough recordings always go to speech recognition; the level meter only decides when to stop.
        const ms = Date.now() - (this.started || Date.now());
        onStop(new Blob(this.chunks, { type: (this.rec.mimeType || "audio/webm").split(";")[0] }), this.heard || ms > 1500);
      };
      this.started = Date.now();
      this.rec.start();
      this.timer = setTimeout(() => this.stop(), 30000);
    },
    // Stops by itself after the farmer has spoken and then stayed quiet for 2.2 s, or after 12 s with no speech.
    // The quiet level of the room is measured in the first half second, so soft voices and noisy rooms both work.
    watchSilence() {
      try {
        const AC = window.AudioContext || window.webkitAudioContext;
        this.ctx = new AC();
        const an = this.ctx.createAnalyser(); an.fftSize = 2048;
        this.ctx.createMediaStreamSource(this.stream).connect(an);
        const buf = new Float32Array(an.fftSize);
        const begun = Date.now(); let floor = 0, n = 0, quietSince = Date.now(), loudRun = 0;
        this.vad = setInterval(() => {
          an.getFloatTimeDomainData(buf);
          let sum = 0; for (const x of buf) sum += x * x;
          const rms = Math.sqrt(sum / buf.length);
          if (this.onLevel) this.onLevel(rms);
          const now = Date.now();
          if (now - begun < 500) { floor = (floor * n + rms) / (n + 1); n++; return; }
          const loud = rms > Math.max(0.004, floor * 2.2);
          loudRun = loud ? loudRun + 1 : 0;
          if (loudRun >= 2) this.heard = true;           // 0.2 s of sound counts as speech, not a click
          if (loud) quietSince = now;
          else if (!this.heard) floor = floor * 0.97 + rms * 0.03;
          if (this.heard && now - quietSince > 2200) this.stop();
          if (!this.heard && now - begun > 12000) this.stop();
        }, 100);
      } catch (e) { this.heard = true; /* no analyser: tap to stop */ }
    },
    stop() { if (this.rec && this.rec.state === "recording") this.rec.stop(); },
    async transcribe(blob, lang) {
      const fd = new FormData();
      const ext = blob.type.includes("mp4") ? "m4a" : blob.type.includes("ogg") ? "ogg" : "webm";
      fd.append("audio", blob, "speech." + ext);
      fd.append("language", lang || S.lang);
      return api("/api/voice/stt", { method: "POST", form: fd });
    },
  };
  let currentAudio = null;
  function stopAudio() {
    S.playToken = (S.playToken || 0) + 1;
    if (currentAudio) { currentAudio.pause(); try { currentAudio.currentTime = 0; } catch (e) { /* ignore */ } currentAudio = null; }
    document.querySelectorAll(".btn.playing").forEach((b) => resetPlayBtn(b));
  }
  function resetPlayBtn(b) { b.classList.remove("playing"); b.replaceChildren(icon("speaker", "#fff", 18), t("listen")); b.setAttribute("aria-label", t("listen")); }
  // Listen button that turns into Stop while playing; pressing Stop cancels a pending fetch as well.
  async function speak(englishText, btn) {
    if (btn && btn.classList.contains("playing")) { stopAudio(); return; }
    stopAudio();
    const token = S.playToken;
    const key = S.lang + "|" + englishText;
    if (btn) { btn.classList.add("playing"); btn.replaceChildren(icon("stop", "#fff", 18), t("stop_audio")); btn.setAttribute("aria-label", t("stop_audio")); }
    try {
      let url = S.f.audioCache[key];
      if (!url) url = S.f.audioCache[key] = await prepareAudio(englishText);
      if (token !== S.playToken) return;
      const a = currentAudio = new Audio(url);
      a.onended = () => { if (btn) resetPlayBtn(btn); if (currentAudio === a) currentAudio = null; };
      await a.play();
    } catch (e) {
      if (token === S.playToken) { toast(t("voice_off")); if (btn) resetPlayBtn(btn); }
    }
  }
  async function speakLocal(localText, btn) {
    try {
      if (currentAudio) { currentAudio.pause(); currentAudio = null; }
      if (btn) btn.disabled = true;
      const key = "L|" + S.lang + "|" + localText;
      let url = S.f.audioCache[key];
      if (!url) url = S.f.audioCache[key] = await prepareAudio(localText, true);
      currentAudio = new Audio(url);
      await currentAudio.play();
    } catch (e) { if (btn) toast(t("voice_off")); } finally { if (btn) btn.disabled = false; }
  }
  async function sayAndWait(localText) {
    try {
      if (currentAudio) { currentAudio.pause(); currentAudio = null; }
      const key = "L|" + S.lang + "|" + localText;
      let url = S.f.audioCache[key];
      if (!url) url = S.f.audioCache[key] = await prepareAudio(localText, true);
      const a = currentAudio = new Audio(url);
      await new Promise((res) => { a.onended = res; a.onerror = res; a.onpause = res; a.play().catch(res); });
    } catch (e) { /* the question is on screen */ }
  }
  async function prepareAudio(englishText, alreadyLocal) {
    let text = englishText;
    if (S.lang !== "en" && !alreadyLocal) {
      const tr = await api("/api/voice/translate", { method: "POST", body: { texts: [englishText], language: S.lang } });
      text = tr.texts[0];
    }
    const res = await api("/api/voice/tts", { method: "POST", body: { text: text.slice(0, 600), language: S.lang }, raw: true });
    return URL.createObjectURL(await res.blob());
  }
  async function translateList(texts) {
    if (S.lang === "en" || !texts.length) return texts;
    try { return (await api("/api/voice/translate", { method: "POST", body: { texts: texts.slice(0, 20), language: S.lang } })).texts; }
    catch (e) { return texts; }
  }

  // Keyword matching on what the farmer said (any of the six languages or English place names).
  const DISTRICT_WORDS = {
    krishna: ["krishna", "machilipatnam", "bandar", "కృష్ణ", "మచిలీపట్నం", "బందరు", "కృష్ణా", "कृष्णा", "मछलीपट्टनम"],
    wgodavari: ["godavari", "bhimavaram", "గోదావరి", "భీమవరం", "पश्चिम गोदावरी", "भीमावरम"],
    ramnad: ["ramanathapuram", "ramnad", "rameswaram", "ராமநாதபுரம்", "இராமநாதபுரம்", "ராம்நாட்", "ராமேஸ்வரம்", "रामनाथपुरम"],
    s24pgs: ["sundarban", "parganas", "gosaba", "সুন্দরবন", "পরগনা", "গোসাবা", "সুন্দরবনে", "सुंदरबन", "परगना"],
    kachchh: ["kutch", "kachchh", "bhuj", "કચ્છ", "ભુજ", "कच्छ", "भुज"],
    egodavari: ["east godavari", "kakinada", "తూర్పు గోదావరి", "కాకినాడ", "काकीनाडा"],
    visakhapatnam: ["visakhapatnam", "vizag", "vishakhapatnam", "విశాఖపట్నం", "విశాఖ", "विशाखापट्टनम", "विशाखापत्तनम"],
    bapatla: ["bapatla", "guntur", "బాపట్ల", "గుంటూరు", "बापटला", "गुंटूर"],
    prakasam: ["prakasam", "ongole", "ప్రకాశం", "ఒంగోలు", "ओंगोल"],
    nellore: ["nellore", "నెల్లూరు", "नेल्लोर", "நெல்லூர்"],
    nagapattinam: ["nagapattinam", "nagai", "நாகப்பட்டினம்", "நாகை", "नागपट्टिनम"],
    thoothukudi: ["thoothukudi", "tuticorin", "தூத்துக்குடி", "तूतीकोरिन", "थूथुकुडी"],
    cuddalore: ["cuddalore", "கடலூர்", "कडलूर"],
    n24pgs: ["north 24", "hingalganj", "sandeshkhali", "basirhat", "উত্তর ২৪", "হিঙ্গলগঞ্জ", "সন্দেশখালি", "বসিরহাট"],
    pmedinipur: ["medinipur", "midnapore", "contai", "kanthi", "মেদিনীপুর", "কাঁথি", "मेदिनीपुर"],
    bharuch: ["bharuch", "broach", "ભરૂચ", "भरूच"],
    bhal: ["bhal", "dholera", "ahmedabad", "ભાલ", "ધોલેરા", "અમદાવાદ", "अहमदाबाद"],
    jamnagar: ["jamnagar", "જામનગર", "जामनगर"],
    bhavnagar: ["bhavnagar", "ભાવનગર", "भावनगर"],
  };
  const CROP_WORDS = {
    rice: ["rice", "paddy", "వరి", "బియ్యం", "நெல்", "அரிசி", "ধান", "চাল", "ડાંગર", "ચોખા", "धान", "चावल"],
    cotton: ["cotton", "పత్తి", "பருத்தி", "তুলা", "কাপাস", "કપાસ", "कपास"],
    jowar: ["jowar", "sorghum", "జొన్న", "சோளம்", "জোয়ার", "જુવાર", "ज्वार"],
    wheat: ["wheat", "గోధుమ", "கோதுமை", "গম", "ઘઉં", "गेहूं", "गेहूँ"],
    mustard: ["mustard", "ఆవాలు", "கடுகு", "সরিষা", "রাই", "રાઈ", "સરસવ", "सरसों"],
  };
  function matchLand(text) {
    const low = (text || "").toLowerCase();
    const find = (dict) => {
      let hit = null, len = 0;
      for (const k of Object.keys(dict)) for (const w of dict[k]) if (low.includes(w.toLowerCase()) && w.length > len) { hit = k; len = w.length; }
      return hit;
    };
    const SEASON_WORDS = { kharif: ["kharif", "monsoon", "ఖరీఫ్", "వానాకాలం", "கரீப்", "খরিফ", "ખરીફ", "खरीफ"], rabi: ["rabi", "winter", "రబీ", "யாசங்கம்", "ரபி", "রবি", "રવિ", "रबी"] };
    return { district: find(DISTRICT_WORDS), crop: find(CROP_WORDS), season: find(SEASON_WORDS), salt: saltSigns(low) };
  }
  // "No salt" phrases are checked before salt words, since they contain them.
  const SALT_NO = ["no salt", "not salty", "no white", "without salt", "ఉప్పు లేదు", "చౌడు లేదు", "உப்பு இல்லை", "লবণ নেই", "নোনা নয়", "મીઠું નથી", "ખારાશ નથી", "नमक नहीं", "खारा नहीं", "खारापन नहीं"];
  const SALT_YES = ["salt", "saline", "white crust", "white layer", "ఉప్పు", "చౌడు", "உப்பு", "লবণ", "নোনা", "મીઠું", "ખારી", "ખારું", "ખારાશ", "नमक", "खारा", "खारी", "लवण"];
  function saltSigns(low) {
    if (SALT_NO.some((w) => low.includes(w.toLowerCase()))) return "no";
    if (SALT_YES.some((w) => low.includes(w.toLowerCase()))) return "yes";
    return null;
  }

  // ------------------------------------------------------------------ chrome: menu, who, ticker
  const ROUTES = {};
  function navItems() {
    const farmer = [["home", "nav_home"], ["advice", "nav_advice"], ["support", "nav_support"], ["ask", "nav_ask"], ["notices", "nav_notices"], ["status", "nav_status"]];
    if (!S.user) return farmer.concat([["report", "nav_report"], ["login", "nav_login"]]);
    const r = S.user.role;
    const staff = [["regions", "Regions"], ["desk", "Analysis"]];
    if (r === "officer" || r === "admin") staff.unshift(["inbox", "Questions"], ["fieldwork", "Soil tests"]), staff.push(["tools", "Field work"]);
    if (r === "planner" || r === "admin") staff.push(["planner", "Planner"]);
    if (r === "nutrition" || r === "planner" || r === "admin") staff.push(["nutrition", "Nutrition"]);
    if (r === "admin") staff.push(["admin", "Admin"]);
    return [["home", "nav_home"]].concat(staff);
  }
  function renderChrome() {
    const menu = $("#menu"); menu.replaceChildren();
    const cur = (location.hash || "#home").slice(1).split("-")[0] || "home";
    for (const [id, key] of navItems()) menu.append(h("a", { href: "#" + id, class: cur === id ? "on" : null, "aria-current": cur === id ? "page" : null }, navLabel(key)));
    const who = $("#who"); who.replaceChildren();
    if (!S.user) who.append(Lt("a", "sign_in", { class: "btn btn-p btn-s top-login", href: "#login" }));
    if (S.user) {
      const ROLE = { officer: "KVK officer", planner: "Planner", nutrition: "Nutrition", admin: "Administrator" };
      const initials = S.user.display_name.split(/[\s,]+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
      const where = S.user.district_id ? districtById(S.user.district_id).name.split(" (")[0] : "All districts";
      who.append(h("div", { class: "userchip" },
        h("span", { class: "avatar", "aria-hidden": "true", text: initials }),
        h("span", { class: "uc-text" }, h("b", { text: S.user.display_name }), h("span", { class: "uc-meta" }, h("span", { class: "role-badge", text: ROLE[S.user.role] || S.user.role }), " " + where)),
        h("button", { class: "btn btn-o btn-s", type: "button", onclick: logout }, "Sign out")));
    }
    let dock = $("#dock");
    if (!S.user) {
      if (!dock) { dock = h("nav", { id: "dock", class: "dock", "aria-label": t("nav_home") }); document.body.append(dock); }
      const item = (id, ic, key) => h("a", { href: "#" + id, class: "dk" + (cur === id ? " on" : ""), "aria-current": cur === id ? "page" : null }, icon(ic, cur === id ? "#146C3B" : "#4A5560", 24), h("span", { text: t(key) }));
      const talk = h("button", { type: "button", class: "dk talk", "aria-label": t("tap_to_talk"), onclick: () => {
        if ($(".orb2") && S.startTalk) { S.startTalk(); return; }
        S.autoListen = true; location.hash = "#home";
      } }, h("span", { class: "talk-orb" }, icon("wave", "#fff", 24)), h("span", { text: t("talk") }));
      dock.replaceChildren(item("home", "home", "nav_home"), item("advice", "leaf", "nav_advice"), talk, item("ask", "chat", "nav_ask"), item("status", "doc", "nav_status"));
      if (!$("#dock-hint")) document.body.append(h("div", { id: "dock-hint", class: "dock-hint", "aria-hidden": "true" }, h("span")));
    } else if (dock) dock.remove();
    document.body.classList.toggle("farmer", !S.user);
    const fl = $("#footer-links"); fl.replaceChildren();
    for (const [id, key] of navItems()) fl.append(h("a", { href: "#" + id }, navLabel(key)));
    document.body.classList.toggle("signed-in", !!S.user);
  }
  const navLabel = (key) => (key.startsWith("nav_") ? t(key) : key);
  const ALL_LABELS = { home: "nav_home", advice: "nav_advice", support: "nav_support", ask: "nav_ask", notices: "nav_notices", status: "nav_status", report: "nav_report", login: "nav_login",
    inbox: "Farmer questions", fieldwork: "Field visits and soil tests", regions: "Regional overview", desk: "Analysis desk", tools: "Notices, visits and feedback", planner: "District planner", nutrition: "Nutrition", admin: "Admin" };
  function setupDock() {
    const hover = matchMedia("(hover: hover) and (pointer: fine)").matches;
    let hideT = 0, lastY = scrollY;
    const show = () => { clearTimeout(hideT); document.body.classList.remove("dock-hidden"); };
    const hide = () => {
      const d = $("#dock");
      if (d && (d.matches(":hover") || d.contains(document.activeElement))) return;
      document.body.classList.add("dock-hidden");
    };
    if (hover) {
      hide();
      addEventListener("mousemove", (e) => {
        if (e.clientY > innerHeight - 120) show();
        else { clearTimeout(hideT); hideT = setTimeout(hide, 450); }
      }, { passive: true });
    } else {
      addEventListener("scroll", () => {
        const y = scrollY;
        if (y < 60 || y < lastY - 6) show(); else if (y > lastY + 6) hide();
        lastY = y;
      }, { passive: true });
    }
    document.addEventListener("focusin", (e) => { if (e.target.closest && e.target.closest("#dock")) show(); });
    // The footer has every link, so the bar steps aside whenever the footer is on screen.
    const foot = document.querySelector("footer");
    if (foot && window.IntersectionObserver) new IntersectionObserver((es) => document.body.classList.toggle("footer-in", es[0].isIntersecting)).observe(foot);
  }
  function setupNavToggle() {
    const btn = $("#navtoggle"), nav = $("#mainnav");
    btn.addEventListener("click", () => { const open = !nav.classList.contains("open"); nav.classList.toggle("open", open); btn.setAttribute("aria-expanded", String(open)); });
    nav.addEventListener("click", (e) => { if (e.target.closest("a")) { nav.classList.remove("open"); btn.setAttribute("aria-expanded", "false"); } });
    // Tap the notice bar to pause or resume it (hover pauses it on desktop).
    $("#tick").addEventListener("click", () => $("#tick").classList.toggle("paused"));
  }
  async function loadTicker() {
    const d = S.f.district || S.noticeDistrict || (S.user && S.user.district_id) || "krishna";
    try {
      const rows = await api("/api/advisories?district_id=" + encodeURIComponent(d));
      if (rows.length) {
        const copy = (hidden) => h("span", { class: "tick-copy", "aria-hidden": hidden ? "true" : null },
          rows.map((r) => h("span", { class: "tick-item" }, h("b", { text: r.title }), " " + r.body)));
        const track = h("span", { class: "tick-track" }, copy(false), copy(true));
        const view = $("#tick-view");
        view.replaceChildren(track);
        $("#tick").hidden = false;
        // Constant reading speed (about 60 px a second) whatever the notice length.
        requestAnimationFrame(() => {
          const w = track.firstChild.getBoundingClientRect().width;
          track.style.animationDuration = Math.max(20, w / 60).toFixed(1) + "s";
          track.classList.add("run");
        });
      } else $("#tick").hidden = true;
    } catch (e) { $("#tick").hidden = true; }
  }
  async function logout() {
    try { await api("/api/auth/logout", { method: "POST" }); } catch (e) { /* ignore */ }
    S.user = null; S.csrf = null; renderChrome(); location.hash = "#home";
  }

  // ------------------------------------------------------------------ router
  async function route() {
    let hash = (location.hash || "#home").slice(1) || "home";
    if (hash === "home-soil" || hash === "home-talk") {
      if (hash === "home-soil") { S.f.task = "soil"; S.f.asked = null; }
      S.autoListen = true; history.replaceState(null, "", "#home"); hash = "home";
    }
    const name = ROUTES[hash] ? hash : "home";
    const view = $("#view");
    if (Voice.rec && Voice.rec.state === "recording") Voice.stop();
    S.voiceGen = (S.voiceGen || 0) + 1;
    stopAudio();
    if (S.stopCarousel) { S.stopCarousel(); S.stopCarousel = null; }
    view.replaceChildren();
    view.classList.remove("enter"); void view.offsetWidth; view.classList.add("enter");
    renderChrome();
    $("#crumb").replaceChildren(name === "home" ? "" : h("span", null, h("a", { href: "#home", text: t("nav_home") }), " › " + navLabel(ALL_LABELS[name] || name)));
    $("#crumb").hidden = name === "home";
    try { await ROUTES[name](view); } catch (e) { view.append(h("div", { class: "disc", text: e.message })); }
    view.focus({ preventScroll: true });
    if (route.last !== name) window.scrollTo(0, 0);
    route.last = name;
  }

  // ================================================================== FARMER VIEWS
  // Outward-curving carousel: the centre card is nearest and slightly larger; cards to either side turn and fall back,
  // like the outside of a cylinder. Drag to turn, hover to pause. Only transform and opacity change, so it stays smooth.
  function carousel(cards) {
    const stage = h("div", { class: "cyl", role: "region", "aria-label": t("services") });
    const track = h("div", { class: "cyl-track" });
    const els = cards.map((c) => h("a", { class: "cyl-card", href: c.href, draggable: "false", "aria-label": t(c.key) },
      h("img", { src: c.img, alt: c.alt || "", loading: "eager", decoding: "async", draggable: "false" }),
      Lt("span", c.key, { class: "cyl-t" })));
    track.append(...els); stage.append(track);
    const n = els.length;
    let pos = 0, paused = false, drag = null, moved = 0, last = performance.now(), raf = 0, W = 0, cw = 260;
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    function size() {
      W = stage.clientWidth;
      cw = W < 600 ? 178 : W < 1100 ? 240 : 290;
      stage.style.setProperty("--cw", cw + "px");
    }
    function frame(now) {
      const dt = Math.min(64, now - last) / 1000; last = now;
      if (!paused && !drag && !reduce) pos += 0.09 * dt;
      els.forEach((el, i) => {
        let d = ((i - pos) % n + n) % n; if (d > n / 2) d -= n;
        const ad = Math.abs(d), lim = Math.min(ad, 3.2);
        const x = d * cw * 1.02;
        const z = 110 - lim * 90;
        const ry = Math.max(-58, Math.min(58, d * 20));
        const y = lim * lim * 12;
        const sc = Math.max(0.72, 1.05 - lim * 0.08);
        const show = Math.abs(x) < W / 2 + cw && ad < n / 2 - 0.4;
        el.style.transform = "translate3d(" + x.toFixed(1) + "px," + y.toFixed(1) + "px," + z.toFixed(1) + "px) rotateY(" + ry.toFixed(1) + "deg) scale(" + sc.toFixed(3) + ")";
        el.style.zIndex = String(100 - Math.round(ad * 10));
        el.style.opacity = show ? String(Math.max(0, Math.min(1, 1.6 - ad * 0.3))) : "0";
        el.style.visibility = show ? "visible" : "hidden";
        el.tabIndex = show ? 0 : -1;
      });
      raf = requestAnimationFrame(frame);
    }
    stage.addEventListener("pointerenter", () => { paused = true; });
    stage.addEventListener("pointerleave", () => { paused = false; drag = null; });
    stage.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, p: pos }; moved = 0; });
    stage.addEventListener("pointermove", (e) => { if (!drag) return; const dx = e.clientX - drag.x; moved = Math.max(moved, Math.abs(dx)); pos = drag.p - dx / (cw * 1.02); });
    addEventListener("pointerup", () => { drag = null; });
    stage.addEventListener("click", (e) => { if (moved > 6) { e.preventDefault(); moved = 0; } }, true);
    stage.addEventListener("focusin", (e) => { const i = els.indexOf(e.target.closest(".cyl-card")); if (i >= 0) { paused = true; pos = i; } });
    const ro = new ResizeObserver(size); ro.observe(stage);
    size(); raf = requestAnimationFrame(frame);
    S.stopCarousel = () => { cancelAnimationFrame(raf); ro.disconnect(); };
    return stage;
  }

  // Districts covered: plain names grouped by state, and a small map that flies to the chosen state.
  function coverageSection() {
    const byState = new Map();
    for (const d of S.meta.districts) { if (!byState.has(d.state_code)) byState.set(d.state_code, { name: d.state, ds: [] }); byState.get(d.state_code).ds.push(d); }
    let sel = "all", map = null, focused = null;
    const marks = {};
    const tabs = h("div", { class: "cov-tabs", role: "tablist", "aria-label": t("coverage") });
    const list = h("div", { class: "cov-list" });
    const mapEl = h("div", { class: "cov-map", role: "region", "aria-label": t("coverage") });
    function drawTabs() {
      tabs.replaceChildren(...[["all", t("all_india")]].concat([...byState].map(([code, v]) => [code, v.name])).map(([code, name]) =>
        h("button", { type: "button", role: "tab", "aria-selected": String(sel === code), onclick: () => { sel = code; drawTabs(); drawList(); fly(); } }, name)));
    }
    function drawList() {
      list.replaceChildren(...[...byState].filter(([code]) => sel === "all" || sel === code).map(([code, v]) => h("div", { class: "cov-group" },
        h("h3", { text: v.name }),
        h("ul", null, v.ds.map((d) => h("li", null, h("button", { type: "button", class: "cov-name" + (focused === d.id ? " on" : ""), "data-id": d.id, onclick: () => focus(d.id, true) }, dName(d).split(" (")[0])))))));
    }
    function focus(id, pan) {
      focused = id;
      list.querySelectorAll(".cov-name").forEach((b) => b.classList.toggle("on", b.dataset.id === id));
      for (const [k, m] of Object.entries(marks)) m.setStyle({ fillColor: k === id ? "#F08A24" : "#146C3B", radius: k === id ? 10 : 7 });
      if (map && pan && marks[id] && mapLive()) { map.flyTo(marks[id].getLatLng(), Math.max(map.getZoom(), 8), { duration: 0.7 }); marks[id].openTooltip(); }
    }
    const mapLive = () => document.body.contains(mapEl) && mapEl.clientWidth > 0 && mapEl.clientHeight > 0;
    function fly() {
      if (!map || !mapLive()) return;   // left the page before the map loaded: a zero-size map gives NaN zoom
      const pts = S.meta.districts.filter((d) => sel === "all" || d.state_code === sel).map((d) => [d.lat, d.lon]);
      map.flyToBounds(L.latLngBounds(pts).pad(sel === "all" ? 0.15 : 0.6), { duration: 0.8, maxZoom: 8 });
    }
    (async () => {
      try {
        await loadLeaflet();
        if (!document.body.contains(mapEl)) return;
        map = L.map(mapEl, { scrollWheelZoom: false, zoomSnap: 0.25, attributionControl: true }).setView([18, 80], 4.5);
        map.attributionControl.setPrefix(false);
        L.tileLayer(SAT_URL, { maxNativeZoom: 14, maxZoom: 14, attribution: SAT_ATTR }).addTo(map);
        for (const d of S.meta.districts) {
          marks[d.id] = L.circleMarker([d.lat, d.lon], { radius: 7, color: "#fff", weight: 2, fillColor: "#146C3B", fillOpacity: 1 })
            .addTo(map).bindTooltip(dName(d).split(" (")[0]).on("click", () => { if (sel !== "all" && d.state_code !== sel) { sel = d.state_code; drawTabs(); drawList(); } focus(d.id, false); });
        }
        setTimeout(() => { if (!mapLive()) return; map.invalidateSize(); fly(); }, 80);
      } catch (e) { mapEl.replaceChildren(h("div", { class: "note", text: t("error_generic") })); }
    })();
    drawTabs(); drawList();
    return h("section", { class: "home-sec cov-sec" }, Lt("h2", "coverage"), tabs, h("div", { class: "cov-split" }, list, mapEl));
  }

  ROUTES.home = async (v) => {
    const cards = [
      { img: "/static/img/hero-1.jpg", key: "nav_advice", href: "#advice", alt: "A farmer harvesting rice" },
      { img: "/static/img/c-soil.jpg", key: "act_soil", href: "#home-soil", alt: "A ploughed field ready for sowing, Nandyal, Andhra Pradesh" },
      { img: "/tiles/sat/12/2970/1861.jpg", key: "see_satellite", href: "#advice", alt: "Satellite image of the Krishna delta" },
      { img: "/static/img/c-officer.jpg", key: "nav_ask", href: "#ask", alt: "Farmers meeting under trees in West Bengal" },
      { img: "/static/img/hero-2.jpg", key: "nav_report", href: "#report", alt: "A farmer drying paddy" },
      { img: "/static/img/c-card.jpg", key: "upload_card", href: "#advice", alt: "A farmer ploughing with bullocks, Nandyal, Andhra Pradesh" },
      { img: "/static/img/c-notices.jpg", key: "nav_notices", href: "#notices", alt: "A women farmers' group meeting, Maharashtra" },
      { img: "/static/img/c-langs.jpg", key: "langs_card", href: "#home-talk", alt: "A jute farmer in flooded fields, West Bengal" },
    ];
    const talk = h("button", { class: "btn btn-p btn-lg hero-talk", type: "button", onclick: () => { if (S.startTalk) S.startTalk(); } }, icon("mic", "#fff", 22), Lt("span", "talk_to_mitra"));
    v.append(h("section", { class: "hero3" },
      Lt("h1", "home_title"), h("div", null, talk), carousel(cards),
      h("p", { class: "hero-credit" }, "Photos via Wikimedia Commons: Nanditha Gogate, WELL Labs; Lok Sangharsh Morcha Jalgaon; Shafi fotumcatcher (",
        h("a", { href: "https://creativecommons.org/licenses/by-sa/4.0/", target: "_blank", rel: "noopener noreferrer", text: "CC BY-SA 4.0" }), "); P. Jeganathan (",
        h("a", { href: "https://creativecommons.org/licenses/by-sa/3.0/", target: "_blank", rel: "noopener noreferrer", text: "CC BY-SA 3.0" }), "); BigZone Sonu (",
        h("a", { href: "https://creativecommons.org/publicdomain/zero/1.0/", target: "_blank", rel: "noopener noreferrer", text: "CC0" }), "). Satellite: Sentinel-2 cloudless 2021 by EOX.")));
    // v33: one full-width column: Districts covered + map first, then the voice assistant.
    const main = h("div", { class: "home-main home-stack" });
    v.append(main);
    main.append(coverageSection());
    assistant(main, "home");
  };

  function stepper() {
    const onAdvice = S.f.step === 4;
    return h("div", { class: "steps two", "aria-label": "Progress" },
      onAdvice ? Lt("button", "step_land", { type: "button", class: "done", onclick: () => { S.f.step = 1; S.f.advice = null; route(); } })
        : Lt("div", "step_land", { class: "on", "aria-current": "step" }),
      Lt("div", "step_advice", { class: onAdvice ? "on" : null, "aria-current": onAdvice ? "step" : null }));
  }
  function backBar() {
    const f = S.f;
    return h("div", { class: "backbar" }, h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => {
      if (f.step <= 1) { location.hash = "#home"; return; }
      f.step = 1; f.advice = null; route();
    } }, "← ", Lt("span", "back")));
  }

  ROUTES.advice = async (v) => {
    const f = S.f;
    if (f.step === 3) f.step = 4;
    if (f.step === 4 && !(f.district && f.crop && f.season && f.salt)) f.step = 1;
    v.append(backBar(), h("div", { class: "secHead" }, Lt("h1", "nav_advice")), stepper());
    if (f.step === 2) return adviceStep2(v);
    if (f.step === 4) return adviceStep4(v);
    return assistant(v, "advice");
  };

  // ---------------------------------------------------------------- soil test helpers
  const SOIL_FIELDS = [["ec", "EC", "dS/m"], ["ph", "pH", ""], ["oc", "OC", "%"], ["n", "N", "kg/ha"], ["p", "P", "kg/ha"], ["k", "K", "kg/ha"],
    ["s", "S", "ppm"], ["zn", "Zn", "ppm"], ["b", "B", "ppm"], ["fe", "Fe", "ppm"], ["esp", "ESP", "%"], ["sar", "SAR", ""],
    ["water_ec", "Water EC", "dS/m"], ["water_sar", "Water SAR", ""]];
  const eceOf = (v) => (v && v.ec != null ? (v.ec_method === "paste" ? v.ec : Math.round(v.ec * 2.2 * 100) / 100) : null);
  // The engine takes Soil Health Card EC (1:2 extract); a saturated paste value is converted back.
  const ec12Of = (v) => (v.ec_method === "paste" ? Math.round(v.ec / 2.2 * 100) / 100 : v.ec);
  function pickFile(onFile) {
    const inp = h("input", { type: "file", accept: "image/jpeg,image/png,application/pdf", hidden: true });
    inp.addEventListener("change", () => { if (inp.files && inp.files[0]) onFile(inp.files[0]); inp.remove(); });
    document.body.append(inp); inp.click();
  }
  async function readCard(file, url) {
    const fd = new FormData(); fd.append("card", file, file.name || "card.jpg"); fd.append("language", S.lang);
    return api(url || "/api/soil/read-card", { method: "POST", form: fd });
  }
  function soilTable(values) {
    const rows = SOIL_FIELDS.filter(([k]) => values[k] != null);
    return h("dl", { class: "soilvals" }, rows.flatMap(([k, label, unit]) => [h("dt", { text: label }), h("dd", { class: "num", text: values[k] + (unit ? " " + unit : "") })]));
  }

  // Voice conversation: the farmer talks, the details fill in, the app asks for anything missing, then shows advice.
  const NEEDS = ["district", "crop", "season", "salt"];
  function missingField(f) {
    for (const k of NEEDS) if (!f[k]) return k;
    if (f.salt === "card" && f.soil_ec == null) return "soil";
    return null;
  }
  function keywordFields(native, english) {
    const a = matchLand(native), b = matchLand(english || "");
    const out = {};
    for (const k of ["district", "crop", "season", "salt"]) if (a[k] || b[k]) out[k] = a[k] || b[k];
    const num = ((english || "") + " " + native).match(/(\d+(?:\.\d+)?)/);
    if (num && (S.f.asked === "soil" || /card|ec\b|test/i.test(english || native))) { out.soil_ec = Number(num[1]); out.salt = "card"; }
    return out;
  }
  // What the assistant still needs for the task in hand.
  function nextNeed(f) {
    if (!f.task) return "intent";
    if (f.task === "advice") {
      for (const k of NEEDS) if (!f[k]) return k;
      if (f.salt === "card" && f.soil_ec == null) return "soil";
      if (f.salt === "unsure" && f.offered == null) return "offer_soil";
      return null;
    }
    if (!f.district) return "district";
    if (f.task === "soil" && !f.place) return "village";
    if (f.task === "ask" && !f.question) return "question";
    if (!f.phone) return "phone";
    if (!f.phoneOk) return "confirm_phone";
    if (!f.consent) return "consent";
    return null;
  }
  function resetTalk(f) {
    Object.assign(f, { task: null, district: null, crop: null, season: null, salt: null, soil_ec: null, card: null, place: null, phone: null, brackish: false, water_ec: null,
      phoneOk: false, consent: false, question: null, offered: null, returnTo: null, asked: null, chat: null, langSet: false, advice: null });
  }
  // The voice assistant: the farmer says what they need; it fills the details, asks out loud for anything missing,
  // and then shows advice, books a soil test, sends a question to the officer, or opens the right page.
  function assistant(v, where) {
    const f = S.f;
    S.startTalk = () => { orb.scrollIntoView({ behavior: "smooth", block: "center" }); orb.click(); };   // same as tapping the orb
    if (where === "advice" && !f.task) f.task = "advice";
    const gen = S.voiceGen = (S.voiceGen || 0) + 1;
    const hash = location.hash || "#home";
    const alive = () => gen === S.voiceGen && (location.hash || "#home") === hash;
    f.chat = f.chat || [{ who: "app", key: f.task === "advice" ? "ask_start_advice" : "ask_start" }];
    // Every tap starts a new "session"; anything still running from an older session stops quietly.
    let fails = 0, mode = "idle", fresh = [], session = 0, manualStop = false, noHear = 0;
    const live = (sid) => sid === session && alive();
    const chat = h("div", { class: "chat", role: "log", "aria-live": "polite" });
    const status = h("div", { class: "vstatus", role: "status" });
    const orb = h("button", { class: "orb2", type: "button" }, h("span", { class: "orb-core" }), h("span", { class: "orb-gloss" }),
      h("span", { class: "orb-ic" }, icon("wave", "#fff", 34)));
    const reflect = h("div", { class: "orb-reflect", "aria-hidden": "true" });
    const said = h("div", { class: "orb-said", "aria-live": "polite" });
    const closeBtn = h("button", { type: "button", class: "orb-btn", onclick: () => { halt(); } }, icon("close", "#33404A", 22));
    const micBtn = h("button", { type: "button", class: "orb-btn", onclick: () => { if (mode === "live") { manualStop = true; Voice.stop(); return; } halt(); fails = 0; noHear = 0; listen(session); } }, icon("mic", "#33404A", 22));
    smoothLevel(orb, () => mode === "live");
    const panel = h("div", { class: "lb-form" });

    function row(k, label, val) { return h("div", { class: "vd" }, h("div", { class: "vd-l", text: label }), h("div", { class: "vd-v" + (val ? "" : " miss") + (fresh.includes(k) ? " filled" : ""), text: val || "…" })); }
    function actionChips() {
      const chip = (ic, key, fn) => h("button", { type: "button", class: "act", onclick: fn }, icon(ic, "#1B6B34", 26), h("span", { text: t(key) }));
      const start = (task) => () => { halt(); f.task = task; fails = 0; noHear = 0; proceed(null, null, session); };
      return h("div", { class: "acts" },
        chip("leaf", "nav_advice", start("advice")), chip("flask", "act_soil", start("soil")), chip("chat", "nav_ask", start("ask")),
        chip("doc", "nav_status", () => { location.hash = "#status"; }), chip("bell", "nav_notices", () => { location.hash = "#notices"; }));
    }
    function paint() {
      orb.setAttribute("aria-label", t("tap_to_talk"));
      chat.replaceChildren(...f.chat.map((m) => h("div", { class: "msg " + m.who + (m.ref ? " refmsg" : ""), lang: m.who === "me" ? m.lang || null : null }, m.key ? t(m.key) : m.text)));
      chat.scrollTop = chat.scrollHeight;
      const d = f.district ? districtById(f.district) : null;
      const where = d ? dName(d) + " · " + d.state : "";
      const kids = [];
      const restart = h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => { stopAll(); resetTalk(f); route(); } }, t("start_again"));
      if (!f.task) {
        kids.push(h("div", { class: "lb-head" }, h("h2", { text: t("how_help") }), f.chat.length > 1 ? restart : null), actionChips());
      } else if (f.task === "advice") {
        const saltTxt = f.salt ? t("salt_" + f.salt) : "";
        const go = h("button", { class: "btn btn-p btn-lg", type: "button", disabled: !!missingField(f), onclick: () => showAdvice() }, t("show_advice"));
        const cardBtn = h("button", { class: "btn btn-o card-up", type: "button", onclick: () => pickFile(onCard) }, icon("camera", "#1B6B34", 20), t("upload_card"));
        const byHand = h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => { stopAll(); f.step = 2; if (location.hash === "#advice") route(); else location.hash = "#advice"; } }, t("choose_by_hand"));
        kids.push(h("div", { class: "lb-head" }, h("h2", { text: t("your_details") }), restart),
          h("div", { class: "vdetails" }, row("district", t("district"), where), row("crop", t("grows_now"), f.crop ? cropName(f.crop) : ""),
            row("season", t("season"), f.season ? t(f.season) : ""), row("salt", t("salt_q_short"), saltTxt),
            f.brackish ? row("water", t("brackish_q"), t("salt_yes").split(",")[0] + (f.water_ec != null ? " · EC " + f.water_ec + " dS/m" : "")) : null,
            f.salt === "card" && f.soil_ec != null ? row("soil", t("soil_card_value"), "EC " + f.soil_ec + " dS/m") : null),
          f.card ? soilTable(f.card) : null, strategyPicker(f, "vf"), h("div", { class: "vb-acts" }, go, cardBtn, byHand));
      } else {
        const cancel = h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => { stopAll(); f.task = f.returnTo || null; f.returnTo = null; f.asked = null; route(); } }, t("back"));
        kids.push(h("div", { class: "lb-head" }, h("h2", { text: t(f.task === "soil" ? "req_title" : "ask_title") }), cancel),
          h("div", { class: "vdetails" }, row("district", t("district"), where),
            f.task === "soil" ? row("place", t("village"), f.place || "") : row("question", t("your_question"), f.question ? (f.question.length > 90 ? f.question.slice(0, 90) + "…" : f.question) : ""),
            row("phone", t("phone"), f.phone ? f.phone.replace(/(\d{5})(\d{5})/, "$1 $2") + (f.phoneOk ? " ✓" : "") : ""),
            row("consent", t("consent_short"), f.consent ? t("agreed") : "")));
      }
      panel.replaceChildren(...kids.filter(Boolean));   // never print "null" for an empty slot
      fresh = [];
      setMode(mode);
    }
    function setMode(m) {
      mode = m;
      orb.classList.toggle("live", m === "live"); orb.classList.toggle("busy", m === "busy"); orb.classList.toggle("speaking", m === "speaking");
      if (m !== "live") orb.style.setProperty("--lvl", "0");
      status.textContent = t(m === "live" ? "listening" : m === "busy" ? "thinking" : m === "speaking" ? "speaking_tap" : "tap_to_talk");
      orb.classList.toggle("orb-idle", m === "idle"); orb.classList.toggle("orb-listening", m === "live");
      orb.classList.toggle("orb-thinking", m === "busy"); orb.classList.toggle("orb-speaking", m === "speaking");
      closeBtn.setAttribute("aria-label", t("stop_audio")); micBtn.setAttribute("aria-label", m === "live" ? t("done_talking") : t("tap_to_talk"));
      micBtn.classList.toggle("on", m === "live");
      const lastMsg = f.chat[f.chat.length - 1];
      said.textContent = m === "live" ? t("listening") : m === "busy" ? t("thinking") : lastMsg ? (lastMsg.key ? t(lastMsg.key) : lastMsg.text) : "";
    }
    // Stop listening and speaking now, and cancel whatever the assistant was about to do next.
    function halt() {
      session++; manualStop = false;
      if (Voice.rec && Voice.rec.state === "recording") Voice.stop();
      if (currentAudio) { currentAudio.pause(); currentAudio = null; }
      setMode("idle");
    }
    function stopAll() { halt(); S.voiceGen++; }
    function showAdvice() { stopAll(); f.step = 4; f.showMore = false; f.advice = null; if (location.hash === "#advice") route(); else location.hash = "#advice"; }
    async function listen(sid) {
      if (!live(sid)) return;
      if (Voice.rec && Voice.rec.state === "recording") return;   // never two recordings at once
      if (!Voice.supported()) { toast(t("voice_off")); setMode("idle"); return; }
      manualStop = false;
      try {
        await Voice.start((blob, heard) => onAudio(blob, heard, sid), { auto: true });
        if (!live(sid)) { Voice.stop(); return; }
        setMode("live");
      } catch (e) { toast(t("mic_blocked")); setMode("idle"); }
    }
    async function say(key, sid) {
      const last = f.chat[f.chat.length - 1];
      if (!(last && last.who === "app" && last.key === key)) f.chat.push({ who: "app", key });
      paint();
      if (!live(sid)) return;
      setMode("speaking"); await sayAndWait(t(key));
    }
    async function sayText(text, spoken, sid) {
      f.chat.push({ who: "app", text }); paint();
      if (!live(sid)) return;
      setMode("speaking"); await sayAndWait(spoken || text);
    }
    async function onAudio(blob, heard, sid) {
      const manual = manualStop; manualStop = false;
      if (!live(sid)) return;
      setMode("busy");
      let r = null, err = null;
      if (heard) { try { r = await Voice.transcribe(blob, f.langSet ? S.lang : "unknown"); } catch (e) { err = e; } }
      if (!live(sid)) return;
      if (err) { await sayText(err.message || t("voice_off"), null, sid); if (live(sid)) setMode("idle"); return; }
      if (!r || !r.transcript || !r.transcript.trim()) {
        if (manual) { setMode("idle"); return; }            // the farmer tapped to stop without speaking: just stop
        noHear++;
        await say("did_not_hear", sid);
        await wait(350);
        if (live(sid) && noHear < 2) listen(sid); else if (live(sid)) setMode("idle");
        return;
      }
      noHear = 0;
      if (!f.langSet && r.language && LANG_NAMES[r.language]) {
        f.langSet = true;
        if (r.language !== S.lang) { setLang(r.language); renderChrome(); }
      }
      await handle(r.transcript.trim(), sid);
    }
    async function handle(text, sid) {
      f.chat.push({ who: "me", text, lang: S.lang }); paint();
      const asked = f.asked || null;
      let fl = {};
      if (asked !== "question") {
        try {
          const u = await api("/api/voice/understand", { method: "POST", body: { transcript: text, language: S.lang, asked } });
          fl = u.by === "keywords" ? keywordFields(text, u.english) : u.fields;
        } catch (e) { fl = keywordFields(text, ""); }
      }
      if (!live(sid)) return;
      let note = null;
      if (!f.task || asked === "intent") {
        const land = fl.district || fl.crop || fl.season || fl.salt;
        const it = fl.intent || (land ? "advice" : null);
        if (it === "status" || it === "notices" || it === "report") {
          await say("go_" + it, sid);
          if (live(sid)) location.hash = "#" + it;
          return;
        }
        if (it === "soil_test") f.task = "soil"; else if (it === "ask_officer") f.task = "ask"; else if (it === "advice") f.task = "advice";
      }
      if (asked === "question") { f.question = text; fresh.push("question"); }
      if (asked === "offer_soil" && fl.yes_no) { f.offered = fl.yes_no === "yes"; if (f.offered) { f.returnTo = "advice"; f.task = "soil"; } }
      if (asked === "confirm_phone") {
        if (fl.phone && fl.phone !== f.phone) { f.phone = fl.phone; f.phoneOk = false; fresh.push("phone"); }
        else if (fl.yes_no === "yes") { f.phoneOk = true; fresh.push("phone"); }
        else if (fl.yes_no === "no") f.phone = null;
      }
      if (asked === "consent" && fl.yes_no) {
        if (fl.yes_no === "yes") { f.consent = true; fresh.push("consent"); }
        else { note = t("consent_no"); f.task = f.returnTo || null; f.returnTo = null; f.phone = null; f.phoneOk = false; }
      }
      for (const k of NEEDS) if (fl[k]) { f[k] = fl[k]; fresh.push(k); }
      if (fl.soil_ec != null) { f.soil_ec = fl.soil_ec; f.salt = "card"; fresh.push("salt"); }
      if (fl.place_heard && (asked === "village" || !f.place)) { f.place = fl.place_heard; fresh.push("place"); }
      if (fl.brackish) { f.brackish = true; fresh.push("water"); }
      if (fl.water_ec != null) { f.water_ec = fl.water_ec; f.brackish = true; }
      if (fl.phone && asked !== "confirm_phone") { f.phone = fl.phone; f.phoneOk = false; fresh.push("phone"); }
      f.advice = null;
      await proceed(fl.place_heard && !fl.district ? fl.place_heard : null, note, sid);
    }
    async function onCard(file) {
      halt();
      const sid = session;
      f.chat.push({ who: "app", key: "reading_card" }); paint(); setMode("busy");
      try {
        const r = await readCard(file);
        if (!live(sid)) return;
        f.card = r.values; f.soil_ec = ec12Of(r.values); f.salt = "card"; fresh.push("salt");
        if (r.values.village && !f.place) f.place = r.values.village;
        await sayText(t("card_read") + " EC " + r.values.ec + " dS/m" + (r.values.ph != null ? ", pH " + r.values.ph : "") + ".", null, sid);
        await proceed(null, null, sid);
      } catch (e) { if (live(sid)) { f.chat.push({ who: "app", text: e.message }); paint(); setMode("idle"); } }
    }
    async function proceed(placeMissing, note, sid) {
      if (!live(sid)) return;
      const need = nextNeed(f);
      fails = need && need === f.asked && !fresh.length ? fails + 1 : 0;
      f.asked = need;
      paint();
      if (note) await sayText(note, null, sid);
      if (!live(sid)) return;
      if (need === null) return finish(sid);
      if (need === "district" && placeMissing) await sayText(placeMissing + ": " + t("not_covered"), null, sid);
      else if (need === "confirm_phone") {
        const spaced = f.phone.split("").join(" ");
        await sayText(t("ask_confirm_phone") + " " + f.phone.replace(/(\d{5})(\d{5})/, "$1 $2") + ". " + t("is_this_right"), t("ask_confirm_phone") + " " + spaced + ". " + t("is_this_right"), sid);
      } else await say(need === "intent" ? "ask_intent" : "ask_" + need, sid);
      if (!live(sid)) return;
      await wait(350);   // let the speaker fall silent before the mic opens
      if (fails < 3) listen(sid); else setMode("idle");
    }
    async function finish(sid) {
      if (f.task === "advice") { await say("all_set", sid); if (live(sid)) showAdvice(); return; }
      setMode("busy");
      try {
        const task = f.task;
        const ref = task === "soil"
          ? (await api("/api/soil/request", { method: "POST", body: { district_id: f.district, phone: f.phone, language: S.lang, village: f.place || null,
              crop: f.crop || null, season: f.season || null, salt_signs: f.salt || null, consent: true } })).ref_code
          : (await api("/api/questions", { method: "POST", body: { district_id: f.district, phone: f.phone, language: S.lang, question: f.question,
              from_voice: true, consent: true, context_crop: f.crop || null, context_season: f.season || null } })).ref_code;
        try { localStorage.setItem(task === "soil" ? "ss_soil_ref" : "ss_q_ref", ref); } catch (e) { /* ignore */ }
        const back = f.returnTo;
        Object.assign(f, { task: back || null, returnTo: null, phone: null, phoneOk: false, consent: false, question: null, asked: null });
        const head = t(task === "soil" ? "req_sent" : "sent_title") + ". " + t("your_ref") + ": ";
        f.chat.push({ who: "app", text: head + ref + ". " + t("keep_ref"), ref }); paint();
        if (!live(sid)) return;
        setMode("speaking"); await sayAndWait(head + ref.split("").join(" ") + ". " + t("keep_ref"));
        if (back === "advice" && live(sid)) { await say("all_set", sid); if (live(sid)) showAdvice(); return; }
        if (live(sid)) setMode("idle");
      } catch (e) {
        await sayText(e.message, null, sid);
        const back = f.returnTo;
        Object.assign(f, { task: back || null, returnTo: null, phone: null, phoneOk: false, consent: false, asked: null });
        if (back === "advice" && live(sid)) { await say("all_set", sid); if (live(sid)) showAdvice(); return; }
        if (live(sid)) { paint(); setMode("idle"); }
      }
    }
    // One tap, one clear action: idle starts listening; while listening it means "I am done";
    // while the assistant is thinking or speaking it stops everything.
    orb.addEventListener("click", () => {
      if (mode === "live") { manualStop = true; Voice.stop(); return; }
      if (mode === "busy" || mode === "speaking") { halt(); return; }
      halt(); fails = 0; noHear = 0;
      listen(session);
    });
    v.append(h("div", { class: "card land-box vbox" + (where === "home" ? " solo" : "") },
      h("div", { class: "lb-voice" }, chat, h("div", { class: "orb-stage" }, orb, reflect, said, status, h("div", { class: "orb-ctrls" }, closeBtn, micBtn))), panel));
    paint();
    if (S.autoListen) { S.autoListen = false; setTimeout(() => { if (alive()) { if (f.task) proceed(null, null, session); else listen(session); } }, 250); }
  }

  function adviceStep2(v) {
    const f = S.f;
    const state = h("div", { class: "note" });
    const heardBox = h("div");
    const mic = h("button", { class: "mic", type: "button", "aria-label": t("tap_speak") }, icon("mic", "#fff", 48));
    let recording = false;
    mic.addEventListener("click", async () => {
      if (!Voice.supported()) { toast(t("voice_off")); return; }
      if (recording) { Voice.stop(); return; }
      try {
        await Voice.start(async (blob) => {
          recording = false; mic.classList.remove("live"); mic.classList.add("busy");
          state.replaceChildren(t("thinking"));
          try {
            const r = await Voice.transcribe(blob);
            const m = matchLand(r.transcript);
            heardBox.replaceChildren();
            const chips = h("div", { class: "chips" });
            if (m.district) { f.district = m.district; chips.append(h("span", { class: "chip", text: t("district") + ": " + dName(districtById(m.district)) })); }
            if (m.crop) { f.crop = m.crop; chips.append(h("span", { class: "chip", text: t("grows_now") + " " + cropName(m.crop) })); }
            const sayBtn = h("button", { class: "btn btn-n btn-s", type: "button" }, icon("speaker", "#fff", 18), t("listen"));
            if (m.season) f.season = m.season;
            if (m.salt) f.salt = m.salt;
            f.advice = null;
            syncManual();
            const filled = [];
            if (m.district) { const dd = districtById(m.district); filled.push(t("state") + ": " + dd.state, t("district") + ": " + dName(dd)); flash(stSel); flash(dSel); }
            if (m.crop) { filled.push(t("grows_now") + " " + cropName(m.crop)); flash(cropsBox); }
            if (m.season) { filled.push(t("season") + ": " + t(m.season)); flash(sSel); }
            if (m.salt) { filled.push(t("salt_q_short") + ": " + t("salt_" + m.salt)); flash(saltBox); }
            const fillMsg = filled.length ? t("filled_in") + " " + filled.join(". ") + ". " + t("check_and_next") : t("say_again");
            heardBox.append(h("div", { class: "heard" }, h("div", { class: "note", text: t("we_heard") }), h("div", { class: "t", text: "“" + (r.transcript || "…") + "”" }), chips,
              h("p", { class: filled.length ? "ok-line" : "err", text: fillMsg }),
              h("div", { class: "rowacts" }, sayBtn)));
            if (r.transcript) speakLocal(r.transcript);
            sayBtn.addEventListener("click", () => speakLocal(r.transcript || "", sayBtn));
            state.replaceChildren(t("understood"));
          } catch (e) { state.replaceChildren(t("voice_off")); }
          mic.classList.remove("busy");
        });
        recording = true; mic.classList.add("live");
        state.replaceChildren(h("div", { class: "bars", "aria-hidden": "true" }, h("i"), h("i"), h("i"), h("i"), h("i")), t("listening"));
      } catch (e) { toast(t("mic_blocked")); }
    });

    const states = [...new Map(S.meta.districts.map((d) => [d.state_code, d.state])).entries()];
    const stSel = h("select", { id: "f-state" }, h("option", { value: "" }, t("choose_state")), states.map(([code, name]) => h("option", { value: code }, name)));
    const dSel = h("select", { id: "f-district" });
    function fillDistricts() {
      dSel.replaceChildren(h("option", { value: "" }, t("choose_district")), ...S.meta.districts.filter((d) => d.state_code === stSel.value).map((d) => h("option", { value: d.id }, dName(d))));
      if (!S.meta.districts.some((d) => d.id === f.district && d.state_code === stSel.value)) f.district = null;
      dSel.value = f.district || "";
      dSel.disabled = !stSel.value;
    }
    stSel.value = f.district ? districtById(f.district).state_code : "";
    fillDistricts();
    stSel.addEventListener("change", () => { fillDistricts(); f.advice = null; });
    dSel.addEventListener("change", () => { f.district = dSel.value || null; f.advice = null; });
    const locNote = h("div", { class: "note", role: "status" });
    const locBtn = h("button", { class: "btn btn-o btn-s", type: "button" }, t("use_location"));
    locBtn.addEventListener("click", () => {
      if (!navigator.geolocation) { locNote.textContent = t("location_off"); return; }
      locNote.textContent = t("locating");
      navigator.geolocation.getCurrentPosition((pos) => {
        const { latitude: la, longitude: lo } = pos.coords;
        let best = null, bestKm = 1e9;
        for (const d of S.meta.districts) {
          const km = haversine(la, lo, d.lat, d.lon);
          if (km < bestKm) { bestKm = km; best = d; }
        }
        f.district = best.id; f.advice = null; stSel.value = best.state_code; fillDistricts();
        locNote.textContent = bestKm > 60 ? t("nearest_is") + " " + dName(best) + " (" + Math.round(bestKm) + " km). " + t("may_not_fit") : t("district") + ": " + dName(best);
      }, () => { locNote.textContent = t("location_off"); }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 600000 });
    });
    const soil = h("input", { id: "f-soil", type: "number", min: "0", max: "40", step: "0.1", inputmode: "decimal", value: f.soil_ec ?? "", placeholder: "0.0" });
    soil.addEventListener("input", () => { f.soil_ec = soil.value === "" ? null : Number(soil.value); f.advice = null; });
    const upNote = h("div", { class: "note", role: "status" });
    const upBtn = h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => pickFile(async (file) => {
      upNote.textContent = t("reading_card");
      try { const r = await readCard(file); f.card = r.values; f.soil_ec = ec12Of(r.values); soil.value = f.soil_ec; f.advice = null; flash(soil); upNote.textContent = t("card_read") + " EC " + r.values.ec; }
      catch (e) { upNote.textContent = e.message; }
    }) }, icon("camera", "#1B6B34", 18), t("upload_card"));
    const bw = h("input", { type: "checkbox", id: "f-brackish" }); bw.checked = !!f.brackish;
    const wec = h("input", { id: "f-wec", type: "number", min: "0", max: "60", step: "0.1", inputmode: "decimal", value: f.water_ec ?? "", placeholder: "0.0" });
    const wecWrap = h("div", { hidden: !f.brackish }, Lt("label", "water_ec_label", { for: "f-wec" }), wec);
    bw.addEventListener("change", () => { f.brackish = bw.checked; wecWrap.hidden = !bw.checked; f.advice = null; });
    wec.addEventListener("input", () => { f.water_ec = wec.value === "" ? null : Number(wec.value); f.advice = null; });
    const brackishWrap = h("div", { class: "span2 stack", style: "gap:8px" }, h("label", { class: "check", for: "f-brackish" }, bw, Lt("span", "brackish_q")), wecWrap);
    const soilWrap = h("div", { class: "span2", hidden: f.salt !== "card" }, h("label", { for: "f-soil", text: t("soil_card_value") }),
      h("div", { class: "row" }, soil, upBtn), upNote);
    const SALT_OPTS = ["card", "yes", "no", "unsure"];
    const saltBox = h("div", { class: "crops salt-opts", role: "group", "aria-labelledby": "salt-q" });
    const saltBtns = SALT_OPTS.map((id) => h("button", { type: "button", class: "cropb", "aria-pressed": String(f.salt === id), onclick: () => {
      f.salt = id; f.advice = null; syncSalt();
      if (id === "card") setTimeout(() => soil.focus(), 30);
    } }, t("salt_" + id)));
    saltBtns.forEach((b, i) => (b.dataset.id = SALT_OPTS[i]));
    saltBox.append(...saltBtns);
    function syncSalt() { saltBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.id === f.salt))); soilWrap.hidden = f.salt !== "card"; }
    const sSel = h("select", { id: "f-season" }, h("option", { value: "" }, t("choose_season")), h("option", { value: "kharif" }, t("kharif")), h("option", { value: "rabi" }, t("rabi")));
    sSel.value = f.season || ""; sSel.addEventListener("change", () => { f.season = sSel.value || null; f.advice = null; });
    const cropsBox = h("div", { class: "crops", role: "group", "aria-label": t("grows_now") });
    const NOW = ["rice", "cotton", "jowar", "wheat", "mustard"];
    const cropBtns = NOW.map((id) => h("button", { type: "button", class: "cropb", "aria-pressed": String(f.crop === id), onclick: () => { f.crop = id; f.advice = null; cropBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.id === id))); } }, cropName(id)));
    cropBtns.forEach((b, i) => (b.dataset.id = NOW[i]));
    cropsBox.append(...cropBtns);
    function syncManual() { if (f.district) stSel.value = districtById(f.district).state_code; fillDistricts(); sSel.value = f.season || ""; cropBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.id === f.crop))); syncSalt(); }

    const formErr = h("div", { class: "err", role: "alert" });
    function flash(el) { el.classList.remove("filled"); void el.offsetWidth; el.classList.add("filled"); }
    v.append(h("div", { class: "card land-box" },
      h("div", { class: "lb-voice" }, h("h2", { text: t("tap_speak") }), mic, state, heardBox),
      h("div", { class: "lb-form" }, h("div", { class: "lb-head" }, h("h2", { text: t("your_land") }), locBtn), locNote, h("div", { class: "form two" },
        h("div", null, h("label", { for: "f-state", text: t("state") }), stSel),
        h("div", null, h("label", { for: "f-district", text: t("district") }), dSel),
        h("div", null, h("label", { for: "f-season", text: t("season") }), sSel),
        h("div", { class: "span2" }, h("label", { text: t("grows_now") }), cropsBox),
        h("div", { class: "span2" }, h("label", { id: "salt-q", text: t("salt_q") }), saltBox),
        soilWrap, brackishWrap, strategyPicker(f, "hf")),
        formErr,
        h("div", { class: "rowacts" },
          h("button", { class: "btn btn-o", type: "button", onclick: () => { f.step = 1; route(); } }, t("back")),
          h("button", { class: "btn btn-p", type: "button", onclick: () => {
            formErr.textContent = "";
            if (!f.district) { formErr.textContent = t("need_district"); (stSel.value ? dSel : stSel).focus(); return; }
            if (!f.season) { formErr.textContent = t("need_season"); sSel.focus(); return; }
            if (!f.crop) { formErr.textContent = t("need_crop"); cropBtns[0].focus(); return; }
            if (!f.salt) { formErr.textContent = t("need_salt"); saltBtns[0].focus(); return; }
            if (f.salt === "card" && f.soil_ec == null) { formErr.textContent = t("need_soil"); soil.focus(); return; }
            f.step = 4; f.showMore = false; f.advice = null; route();
          } }, t("next"))))));
  }

  // Soil salinity classes by ECe (dS/m): 0-2, 2-4, 4-8, 8-16, over 16 (FAO / USDA standard classes).
  const SALT_BANDS = [2, 4, 8, 16];
  const saltClass = (ece) => { const i = SALT_BANDS.findIndex((m) => ece < m); return i === -1 ? 4 : i; };
  const SCALE_MAX = 20;
  function saltMeter(ece) {
    const pos = Math.min(ece, SCALE_MAX) / SCALE_MAX * 100;
    const edges = [0, 2, 4, 8, 16, SCALE_MAX];
    return h("div", { class: "meter", role: "img", "aria-label": t("salt_in_soil") + ": " + ece.toFixed(1) + " dS/m, " + t("sal_c" + saltClass(ece)) },
      h("div", { class: "meter-bar" }, edges.slice(0, -1).map((a, i) => h("span", { class: "seg s" + i, style: "width:" + ((edges[i + 1] - a) / SCALE_MAX * 100) + "%" })),
        h("span", { class: "meter-pin", style: "left:" + pos + "%" })),
      h("div", { class: "meter-ticks" }, [2, 4, 8, 16].map((x) => h("span", { style: "left:" + (x / SCALE_MAX * 100) + "%", text: String(x) }))));
  }

  // Results: one crop vs tested crop mixes side by side, the optional Kharif-to-Rabi rotation, and oil quality facts.
  function plansCard(plansP, f) {
    const card = h("section", { class: "card plancard", "aria-labelledby": "plan-h" }, Lt("h2", "plan_title", { id: "plan-h" }), h("div", { class: "skel", role: "status", "aria-label": t("thinking") }));
    const partsTxt = (pl) => pl.parts.map((p) => cropName(p.crop) + (pl.parts.length > 1 ? " " + Math.round(p.share * 100) + "%" : "")).join(" + ");
    const moneyTxt = (m, missing) => (m ? inr(m.p10) + " " + t("to") + " " + inr(m.p90) : missing && missing.length ? t("no_price_for") + " " + missing.map(cropName).join(", ") : t("no_profit_data"));
    const foodTxt = (n) => ["protein", "iron", "zinc"].map((k) => t("nut_" + k) + " " + (n[k] == null ? "–" : n[k])).join(" · ");
    const mkt = (s) => t(s >= 0.9 ? "mkt_sure" : s >= 0.5 ? "mkt_some" : "mkt_few");
    plansP.then((P) => {
      const cols = [];
      if (P.single) cols.push({ key: "single", head: t("strat_single"), pl: P.single });
      P.multi.options.slice(0, 2).forEach((m) => cols.push({ key: "multi", head: t("strat_multi"), pl: m }));
      const chosen = P.strategy;
      const kids = [];
      if (chosen === "multi" && !P.multi.available) kids.push(Lt("p", "multi_none", { class: "disc" }));
      if (chosen === "multi" && P.multi.available && P.single && P.multi.options.every((m) => m.vs_single != null && m.vs_single < 0)) kids.push(Lt("p", "multi_less", { class: "note" }));
      const row = (label, fn) => h("tr", null, h("th", { scope: "row", text: label }), cols.map((c) => h("td", { class: c.key === chosen ? "pick" : null }, fn(c.pl))));
      kids.push(h("div", { class: "ptable-wrap" }, h("table", { class: "ptable" },
        h("thead", null, h("tr", null, h("td"), cols.map((c) => h("th", { scope: "col", class: c.key === chosen ? "pick" : null }, h("div", { text: c.head }), h("b", { text: partsTxt(c.pl) }))))),
        h("tbody", null,
          row(t("likely_profit"), (pl) => h("div", null, h("div", { class: "num", text: moneyTxt(pl.money, pl.missing_money) }), pl.money ? h("span", { class: "lbl " + pl.money.label, text: t(pl.money.label) }) : null)),
          row(t("harvest"), (pl) => h("span", { class: "num", text: pl.parts.map((p) => (p.harvest_kg_acre / 100).toFixed(1)).join(" + ") + " " + t("q_acre") })),
          row(t("nut_title"), (pl) => h("span", { class: "num", text: foodTxt(pl.nutrition) })),
          row(t("oil_title"), (pl) => (pl.oil.length ? Lt("span", "oil_see") : h("span", { text: "–" }))),
          row(t("soil_health"), () => Lt("span", "not_measured", { class: "note" })),
          row(t("fw_need"), (pl) => h("span", { class: "num", text: pl.freshwater_mm + " mm" })),
          row(t("market"), (pl) => h("span", { text: mkt(pl.market) }))))));
      kids.push(Lt("p", "nut_note", { class: "note" }));
      for (const m of P.multi.options.slice(0, 2)) {
        const fl = h("p", { class: "dn", text: m.finding });
        translateList([m.layout, m.finding]).then((tr) => { lay.textContent = tr[0]; fl.textContent = tr[1]; });
        const lay = h("b", { text: m.layout });
        kids.push(h("div", { class: "mixinfo" }, lay, fl,
          m.ler ? h("p", { class: "dn" }, Lt("span", "ler_is"), h("b", { class: "num", text: " " + m.ler })) : null,
          m.trial_land === "normal" ? Lt("p", "trial_normal", { class: "note" }) : null,
          h("a", { href: m.source.url, target: "_blank", rel: "noopener", class: "src", text: m.source.title + " (" + m.source.year + ")" })));
      }
      if (P.rotation) {
        const R = P.rotation;
        const step = (s) => { const x = R.seasons[s]; return h("li", null, h("b", { text: t(s) }), x ? h("span", { text: partsTxt(x) + " · " + moneyTxt(x.money, x.missing_money) }) : Lt("span", "no_profit_data")); };
        const rn = h("p", { class: "note", text: R.note }); translateList([R.note]).then((tr) => (rn.textContent = tr[0]));
        kids.push(h("div", { class: "rotbox" }, Lt("h3", "rot_title"), h("ol", { class: "rot-steps" }, R.order.map(step)),
          R.year_money ? h("p", null, Lt("span", "rot_year"), h("b", { class: "num", text: " " + inr(R.year_money.p10) + " " + t("to") + " " + inr(R.year_money.p90) + " " }), h("span", { class: "lbl " + R.year_money.label, text: t(R.year_money.label) })) : null,
          h("p", { class: "dn" }, Lt("span", "fw_need"), h("span", { class: "num", text: ": " + R.freshwater_mm + " mm" })), rn));
      }
      const oils = [];
      const seen = new Set();
      [P.single].concat(P.multi.options).filter(Boolean).forEach((pl) => pl.oil.forEach((o) => { if (!seen.has(o.crop)) { seen.add(o.crop); oils.push(o); } }));
      if (P.rotation) Object.values(P.rotation.seasons).filter(Boolean).forEach((pl) => pl.oil.forEach((o) => { if (!seen.has(o.crop)) { seen.add(o.crop); oils.push(o); } }));
      for (const o of oils) {
        const ul = h("ul", { class: "oil-facts" }, o.facts.map((x) => h("li", null, h("span", { text: x.text }), " ", h("a", { href: x.url, target: "_blank", rel: "noopener", class: "src", text: "[source]" }))));
        const gap = h("p", { class: "note", text: o.gap });
        translateList(o.facts.map((x) => x.text).concat([o.gap])).then((tr) => { ul.querySelectorAll("li > span").forEach((s, i) => (s.textContent = tr[i])); gap.textContent = tr[tr.length - 1]; });
        kids.push(h("div", { class: "oilbox" }, h("h3", null, Lt("span", "oil_title"), h("span", { text: ": " + cropName(o.crop) })), ul, gap));
      }
      card.replaceChildren($("h2", card), ...kids.filter(Boolean));
    }).catch(() => card.replaceChildren($("h2", card), h("p", { class: "note", text: t("error_generic") })));
    return card;
  }

  // Cropping strategy (what grows inside one season) and the optional rotation (the order across seasons).
  function strategyPicker(f, idp) {
    if (!f.strategy) f.strategy = "single";
    const box = h("div", { class: "crops strat-opts", role: "group", "aria-labelledby": idp + "-strat" });
    const btns = ["single", "multi"].map((id) => h("button", { type: "button", class: "cropb", "data-id": id, "aria-pressed": String(f.strategy === id), onclick: () => {
      f.strategy = id; f.plans = null; btns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.id === id)));
    } }, Lt("span", "strat_" + id)));
    box.append(...btns);
    const rot = h("input", { type: "checkbox", id: idp + "-rot" }); rot.checked = !!f.rotation;
    rot.addEventListener("change", () => { f.rotation = rot.checked; f.plans = null; });
    return h("div", { class: "span2 stack strat-pick", style: "gap:8px" }, Lt("label", "strat_q", { id: idp + "-strat" }), box,
      h("label", { class: "check", for: idp + "-rot" }, rot, Lt("span", "rot_q")));
  }

  const useCard = (f) => f.salt === "card" && f.soil_ec != null;
  const basisText = (b) => t(b === "test" ? "soil_from_test" : b === "yes" ? "basis_yes" : b === "unsure" ? "basis_unsure" : b === "no" ? "basis_no" : "district_estimate");
  const formBasis = (f) => (useCard(f) ? "test" : f.salt || "district");
  function adviceStep3(v) {
    const f = S.f; const d = districtById(f.district);
    const ece = useCard(f) ? f.soil_ec * 2.2 : f.salt === "no" ? 1.0 : d.salinity.ece;
    const level = t("sal_c" + saltClass(ece));
    v.append(h("div", { class: "card" }, h("h2", { text: t("is_this_right") }),
      h("dl", { class: "kv", style: "font-size:18px" },
        h("dt", { text: t("land") }), h("dd", { text: dName(d) + " · " + d.state }),
        h("dt", { text: t("grows_now") }), h("dd", { text: cropName(f.crop) }),
        h("dt", { text: t("season") }), h("dd", { text: t(f.season) }),
        h("dt", { text: t("salt_level") }), h("dd", { text: level + " · " + basisText(formBasis(f)) })),
      h("div", { class: "rowacts" },
        h("button", { class: "btn btn-p", type: "button", onclick: () => { f.step = 4; f.showMore = false; f.advice = null; route(); } }, t("yes_show")),
        h("button", { class: "btn btn-o", type: "button", onclick: () => { f.step = 2; route(); } }, t("change")))));
    const satEl = h("div", { class: "satmap", hidden: true, role: "region", "aria-label": t("see_satellite") });
    const satBtn = h("button", { class: "btn btn-o", type: "button" }, t("see_satellite"));
    satBtn.addEventListener("click", async () => {
      satEl.hidden = !satEl.hidden;
      if (!satEl.hidden && !satEl.dataset.done) { satEl.dataset.done = "1"; try { await satMap(satEl, d.lat, d.lon, 11, { marker: true }); } catch (e) { satEl.replaceChildren(h("div", { class: "note", text: t("error_generic") })); } }
    });
    v.append(h("div", { class: "card stack", style: "margin-top:14px" }, h("div", null, satBtn), satEl));
  }

  const saltOk = (sal, cur) => sal.ece <= cur.salt_limit;
  function adviceSentence(best, cur, sal) {
    const p = best.profit_acre;
    let sentence = `Salt in your soil is about ${sal.ece.toFixed(1)} dS/m. That is ${window.I18N.en["sal_c" + saltClass(sal.ece)].toLowerCase()}. `;
    if (saltOk(sal, cur)) sentence += `Salt is not a problem for your ${cropEn(cur.id).toLowerCase()} on this land. If you want to try another crop, ${cropEn(best.id)} is a good choice.`;
    else {
      sentence += cur.yield_kept_pct >= 100 ? `${cropEn(cur.id)} can take this much salt. ` : `${cropEn(cur.id)} keeps only about ${cur.yield_kept_pct} percent of its normal harvest at this salt. `;
      sentence += `The best crop for your land is ${cropEn(best.id)}.`;
    }
    if (p.p50 !== null) sentence += ` You can expect about ${Math.round(p.p10 / 1000)} to ${Math.round(p.p90 / 1000)} thousand rupees profit per acre. This is a ${best.label.toLowerCase()} choice.`;
    if (p.better_than_now !== null) sentence += ` It does better than your ${cropEn(cur.id).toLowerCase()} in ${p.better_than_now} out of 10 seasons.`;
    sentence += ` Seed: ${best.seed.label}.`;
    return sentence;
  }
  const cropEn = (id) => (window.I18N.en["crop_" + id] || id);

  function soilRequestCard(f, d) {
    const box = h("div", { class: "stack", hidden: true });
    const village = h("input", { id: "st-village", type: "text", maxlength: "80", value: f.place || "", autocomplete: "off" });
    const phone = h("input", { id: "st-phone", type: "tel", inputmode: "numeric", autocomplete: "tel", maxlength: "13", placeholder: "98XXXXXX10" });
    const consent = h("input", { type: "checkbox", id: "st-consent" });
    const err = h("div", { class: "err", role: "alert" });
    const send = h("button", { class: "btn btn-p", type: "button" }, t("req_btn"));
    const open = h("button", { class: "btn btn-p", type: "button", onclick: () => { box.hidden = false; open.hidden = true; (village.value ? phone : village).focus(); } }, icon("flask", "#fff", 20), t("req_btn"));
    send.addEventListener("click", async () => {
      err.textContent = "";
      if (!/^(\+?91)?[6-9]\d{9}$/.test(phone.value.replace(/[\s-]/g, ""))) { err.textContent = t("phone"); phone.focus(); return; }
      if (!consent.checked) { err.textContent = t("req_consent"); return; }
      send.disabled = true;
      try {
        const r = await api("/api/soil/request", { method: "POST", body: { district_id: f.district, phone: phone.value, language: S.lang, village: village.value || null,
          crop: f.crop, season: f.season, salt_signs: f.salt, consent: true } });
        try { localStorage.setItem("ss_soil_ref", r.ref_code); } catch (e) { /* ignore */ }
        box.replaceChildren(h("div", { class: "ok-box stack" }, h("b", { text: t("req_sent") }), h("div", { text: t("your_ref") }), h("div", { class: "ref", text: r.ref_code }),
          h("div", { text: t("keep_ref") }), h("div", null, h("a", { class: "btn btn-p", href: "#status" }, t("nav_status")))));
        sayAndWait(t("req_sent") + ". " + t("your_ref") + " " + r.ref_code.split("").join(" "));
      } catch (ex) { err.textContent = ex.message; send.disabled = false; }
    });
    box.append(h("div", { class: "form two" },
      h("div", null, h("label", { for: "st-village", text: t("village") }), village),
      h("div", null, h("label", { for: "st-phone", text: t("phone") }), phone)),
      h("label", { class: "check", for: "st-consent" }, consent, h("span", { text: t("req_consent") })), err, h("div", null, send));
    return h("section", { class: "card reqcard", style: "margin-top:14px", "aria-labelledby": "req-h" },
      h("h2", { id: "req-h", text: t("req_title") }), h("div", null, open), box);
  }

  // ---------------------------------------------------------------- one-page advice PDF
  // The page is drawn on a canvas (so every Indian script is shaped by the browser exactly as on screen), saved as JPEG and
  // wrapped in a minimal one-page A4 PDF written here. No outside library, nothing leaves the phone.
  function pdfFromJpeg(jpeg, w, hgt) {
    const enc = new TextEncoder(), parts = [], off = []; let len = 0;
    const push = (x) => { const b = typeof x === "string" ? enc.encode(x) : x; parts.push(b); len += b.length; };
    const obj = (n, body) => { off[n] = len; push(n + " 0 obj\n" + body + "\nendobj\n"); };
    push("%PDF-1.4\n%\u00e2\u00e3\u00cf\u00d3\n");
    obj(1, "<< /Type /Catalog /Pages 2 0 R >>");
    obj(2, "<< /Type /Pages /Kids [3 0 R] /Count 1 >>");
    obj(3, "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>");
    off[4] = len;
    push("4 0 obj\n<< /Type /XObject /Subtype /Image /Width " + w + " /Height " + hgt + " /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length " + jpeg.length + " >>\nstream\n");
    push(jpeg); push("\nendstream\nendobj\n");
    const content = "q 595.28 0 0 841.89 0 0 cm /Im0 Do Q";
    obj(5, "<< /Length " + content.length + " >>\nstream\n" + content + "\nendstream");
    const xref = len;
    push("xref\n0 6\n0000000000 65535 f \n");
    for (let i = 1; i <= 5; i++) push(String(off[i]).padStart(10, "0") + " 00000 n \n");
    push("trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" + xref + "\n%%EOF\n");
    return new Blob(parts, { type: "application/pdf" });
  }
  async function advicePdf(d) {
    const W = 1240, H = 1754, M = 80;   // A4 at 150 dpi
    const c = document.createElement("canvas"); c.width = W; c.height = H;
    const x = c.getContext("2d");
    const FONT = "'Public Sans', 'Nirmala UI', 'Noto Sans', 'Noto Sans Telugu', 'Noto Sans Devanagari', 'Noto Sans Tamil', 'Noto Sans Bengali', 'Noto Sans Gujarati', sans-serif";
    const font = (sz, wt) => { x.font = (wt || 400) + " " + sz + "px " + FONT; };
    const wrap = (text, px, py, maxW, lh) => {
      const words = String(text).split(/\s+/); let lineTxt = "", yy = py;
      for (const wd of words) {
        const test = lineTxt ? lineTxt + " " + wd : wd;
        if (x.measureText(test).width > maxW && lineTxt) { x.fillText(lineTxt, px, yy); lineTxt = wd; yy += lh; } else lineTxt = test;
      }
      if (lineTxt) { x.fillText(lineTxt, px, yy); yy += lh; }
      return yy;
    };
    const pill = (text, px, py, bg, fg, right) => { font(26, 700); const tw = x.measureText(text).width + 36; if (right) px -= tw; x.fillStyle = bg; x.beginPath(); x.roundRect(px, py - 30, tw, 44, 22); x.fill(); x.fillStyle = fg; x.fillText(text, px + 18, py); return tw; };
    const clean = (str) => String(str).replace(/[.।|]+\s*$/, "");
    const LBL = { SAFE: ["#146C3B", "#fff"], OKAY: ["#B7791F", "#fff"], RISKY: ["#B3261E", "#fff"], NO_DATA: ["#5B6770", "#fff"] };
    x.fillStyle = "#fff"; x.fillRect(0, 0, W, H);
    x.fillStyle = "#0B2545"; x.fillRect(0, 0, W, 150);
    x.fillStyle = "#146C3B"; x.fillRect(0, 150, W, 8);
    x.fillStyle = "#fff"; font(46, 700); x.fillText("Lavan Mitra · लवण मित्र", M, 78);
    font(26, 400); x.fillStyle = "#C5D3E2"; x.fillText(d.date + "  ·  " + d.langName, M, 122);
    let y = 220;
    x.fillStyle = "#0B2545"; font(34, 700); y = wrap(d.place, M, y, W - 2 * M, 44);
    y += 10;
    // salt
    // salt: measure the text first so the box fits it
    font(24, 400);
    const saltLines = Math.ceil(x.measureText(d.basis + "  ·  " + d.T.crop_at_salt + ": " + d.curName + " " + d.curKept + "%").width / (W - 2 * M - 56)) + 0.4;
    const saltH = 130 + saltLines * 32;
    x.fillStyle = "#F4F7F5"; x.beginPath(); x.roundRect(M, y, W - 2 * M, saltH, 18); x.fill();
    x.fillStyle = "#5B6770"; font(26, 600); x.fillText(d.T.salt_in_soil, M + 28, y + 46);
    x.fillStyle = "#0B2545"; font(56, 700); x.fillText(d.ece + " dS/m", M + 28, y + 112);
    font(56, 700); const ew = x.measureText(d.ece + " dS/m").width;
    pill(d.saltClass, M + 50 + ew, y + 100, d.saltBad ? "#B3261E" : "#146C3B", "#fff");
    x.fillStyle = "#33404A"; font(24, 400); wrap(clean(d.basis) + "  ·  " + d.T.crop_at_salt + ": " + d.curName + " " + d.curKept + "%", M + 28, y + 156, W - 2 * M - 56, 32);
    y += saltH + 26;
    if (d.banner) { x.fillStyle = d.banner.bg; x.beginPath(); x.roundRect(M, y, W - 2 * M, 84, 14); x.fill(); x.fillStyle = d.banner.fg; font(26, 700); y = wrap(d.banner.text, M + 24, y + 36, W - 2 * M - 48, 32) + 24; }
    // best crop
    const boxTop = y;
    x.fillStyle = "#146C3B"; x.beginPath(); x.roundRect(M, y, W - 2 * M, 58, [18, 18, 0, 0]); x.fill();
    x.fillStyle = "#fff"; font(26, 700); x.fillText(d.bestHead, M + 24, y + 39);
    x.fillStyle = "#0B2545"; font(48, 700); x.fillText(d.bestName, M + 24, y + 122);
    font(48, 700); const bw = x.measureText(d.bestName).width;
    const lb = LBL[d.bestLabel] || LBL.NO_DATA; pill(d.bestLabelText, M + 44 + bw, y + 112, lb[0], lb[1]);
    x.fillStyle = "#146C3B"; font(40, 700); x.fillText(d.profit, M + 24, y + 182);
    x.fillStyle = "#33404A"; font(24, 400); x.fillText(d.T.likely_profit, M + 24, y + 216);
    let yy = y + 256;
    if (d.better) { font(24, 600); x.fillStyle = "#0B2545"; x.fillText(d.better, M + 24, yy); yy += 34; }
    font(24, 400); x.fillStyle = "#33404A";
    yy = wrap(d.T.seed + ": " + d.seed + "   ·   " + d.T.buyer + ": " + d.buyer, M + 24, yy, W - 2 * M - 48, 32);
    x.strokeStyle = "#9CCFAE"; x.lineWidth = 3; x.beginPath(); x.roundRect(M, boxTop, W - 2 * M, yy - boxTop + 6, 18); x.stroke();
    y = yy + 46;
    if (d.harvest) { x.fillStyle = "#0B2545"; font(26, 600); y = wrap(d.harvest, M, y, W - 2 * M, 34) + 8; }
    if (d.fresh) { x.fillStyle = "#1E5B8C"; font(24, 600); y = wrap(d.fresh, M, y, W - 2 * M, 32) + 8; }
    // other options
    y += 14; x.fillStyle = "#0B2545"; font(30, 700); x.fillText(clean(d.T.other_options), M, y + 10); y += 30;
    for (const o of d.others) {
      x.strokeStyle = "#DDE3E7"; x.lineWidth = 2; x.beginPath(); x.moveTo(M, y + 12); x.lineTo(W - M, y + 12); x.stroke();
      x.fillStyle = "#0B2545"; font(28, 600); x.fillText(o.name, M, y + 54);
      x.fillStyle = "#33404A"; font(26, 400); x.fillText(o.profit, M + 430, y + 54);
      const ol = LBL[o.label] || LBL.NO_DATA; pill(o.labelText, W - M, y + 54, ol[0], ol[1], true);
      y += 70;
    }
    y += 64;
    // next steps
    x.fillStyle = "#0B2545"; font(30, 700); x.fillText(clean(d.T.next_steps), M, y); y += 48;
    font(25, 400); x.fillStyle = "#33404A";
    for (const st of d.steps) y = wrap("•  " + st, M, y, W - 2 * M, 34) + 6;
    // footer
    x.fillStyle = "#F4F7F5"; x.fillRect(0, H - 130, W, 130);
    x.fillStyle = "#5B6770"; font(22, 400); wrap(d.T.pdf_disclaimer + " " + d.T.footer_note, M, H - 82, W - 2 * M, 30);
    const jpegBlob = await new Promise((res) => c.toBlob(res, "image/jpeg", 0.9));
    return pdfFromJpeg(new Uint8Array(await jpegBlob.arrayBuffer()), W, H);
  }
  function pdfData(res, best, cur, list, f, seedTxt, buyerTxt) {
    const d = districtById(f.district), sal = res.salinity, ok = saltOk(sal, cur), p = best.profit_acre;
    const T = new Proxy({}, { get: (_, k) => t(k) });
    const range = (pp) => (pp.p50 === null ? t("no_profit_data") : inr(pp.p10) + " " + t("to") + " " + inr(pp.p90));
    const allRisky = best.label === "RISKY" || (p.p50 !== null && p.p50 < 0);
    return {
      T, date: new Date().toLocaleDateString(S.lang === "en" ? "en-IN" : S.lang + "-IN", { day: "numeric", month: "long", year: "numeric" }),
      langName: LANG_NAMES[S.lang], place: (f.place ? f.place + ", " : "") + dName(d) + ", " + d.state + "  ·  " + cropName(cur.id) + ", " + t(f.season),
      ece: sal.ece.toFixed(1), saltClass: t("sal_c" + saltClass(sal.ece)), saltBad: saltClass(sal.ece) >= 2, basis: basisText(sal.basis),
      curName: cropName(cur.id), curKept: cur.yield_kept_pct,
      banner: ok ? { text: t("salt_no_problem"), bg: "#E3F1E7", fg: "#0F5130" } : allRisky ? { text: t("all_risky"), bg: "#FBE4E1", fg: "#8A1C14" } : null,
      bestHead: (ok ? t("other_choice") : t("best_crop")), bestName: cropName(best.id), bestLabel: best.label, bestLabelText: t(best.label),
      profit: range(p) + " " + t("per_acre"), better: p.better_than_now !== null ? t("better_than_now", { n: p.better_than_now }) : "",
      seed: seedTxt, buyer: buyerTxt,
      fresh: res.freshwater ? t("fw_title") + ": " + res.freshwater.split.saved_pct + "% · " + res.freshwater.split.saved_lakh_l_acre + " " + t("fw_per_acre") + " (" + t("fw_split") + ")" : "",
      harvest: cur.yield && cur.yield.source === "model" ? t("model_forecast") + ": " + cur.yield.q_acre_no_salt.toFixed(1) + " " + t("q_acre") + " (" + t("normal_land") + "), " +
        (cur.yield.q_acre_no_salt * cur.yield_kept_pct / 100).toFixed(1) + " " + t("q_acre") + " (" + t("at_your_salt") + ")" : "",
      others: list.slice(1, 4).concat(list.slice(1, 4).some((c) => c.id === cur.id) ? [] : [cur]).slice(0, 4).map((c) => ({ name: cropName(c.id) + (c.is_current ? " (" + t("now") + ")" : ""), profit: range(c.profit_acre), label: c.label, labelText: t(c.label) })),
      steps: [t("req_title").replace(/[.।]+$/, "") + ": Lavan Mitra", t("ask_about").replace(/[.।]+$/, "") + ": Lavan Mitra", "Soil Health Card: soilhealth.dac.gov.in", "PMFBY crop insurance: pmfby.gov.in", "PMKSY micro-irrigation: pmksy.gov.in"],
    };
  }

  async function adviceStep4(v) {
    const f = S.f;
    const holder = h("div", { class: "skel", role: "status", "aria-label": t("thinking") }); v.append(holder);
    const body = { district_id: f.district, current_crop: f.crop, season: f.season, ...(useCard(f) ? { soil_ec: f.soil_ec, soil_test_type: "ec12" } : f.salt && f.salt !== "card" ? { salt_signs: f.salt } : {}), ...(f.brackish ? { brackish: true } : {}), ...(f.brackish && f.water_ec != null ? { water_ec: f.water_ec } : {}) };
    if (!f.advice) f.advice = await api("/api/advice", { method: "POST", body });
    const pBody = { ...body, strategy: f.strategy || "single", rotation: !!f.rotation }, pKey = JSON.stringify(pBody);
    const plansP = f.plans && f.plansKey === pKey ? Promise.resolve(f.plans) : api("/api/advice/plans", { method: "POST", body: pBody }).then((p) => { f.plans = p; f.plansKey = pKey; return p; });
    const res = f.advice; holder.remove();
    const base = v.children.length;
    const list = res.crops.filter((c) => c.in_season && !c.is_current && ["SAFE", "OKAY", "RISKY"].includes(c.label));
    const best = list[0]; const cur = res.crops.find((c) => c.is_current);
    const d = districtById(f.district);
    if (!best) { v.append(h("div", { class: "disc", text: t("no_profit_data") })); return; }
    const p = best.profit_acre;
    const sentence = adviceSentence(best, cur, res.salinity);
    const wa = (txt) => "https://wa.me/?text=" + encodeURIComponent("Lavan Mitra: " + txt);
    let pdfCache = null;
    const seedDd = h("dd", { text: best.seed.label }), buyerDd = h("dd", { text: best.buyer.label });
    translateList([best.seed.label, best.buyer.label]).then((tr) => { seedDd.textContent = tr[0]; buyerDd.textContent = tr[1]; });
    const makePdf = async () => (pdfCache = pdfCache || await advicePdf(pdfData(res, best, cur, list, f, seedDd.textContent, buyerDd.textContent)));
    const saveBlob = (blob) => { const u = URL.createObjectURL(blob); const a = h("a", { href: u, download: "lavan-mitra-advice.pdf" }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 4000); };
    const topPdf = h("button", { class: "btn btn-o btn-s top-pdf", type: "button" }, icon("doc", "#1B6B34", 18), Lt("span", "download_pdf"));
    topPdf.addEventListener("click", async () => { topPdf.disabled = true; try { saveBlob(await makePdf()); } catch (e) { toast(t("error_generic")); } topPdf.disabled = false; });
    const head = v.querySelector(".secHead"); if (head) head.append(topPdf);

    // 1. Salt in your soil
    const sal = res.salinity, cls = saltClass(sal.ece), fromTest = sal.source === "soil test", ok = saltOk(sal, cur);
    const causeDd = h("dd", { text: res.district.cause || "" });
    if (res.district.cause) translateList([res.district.cause]).then((tr) => { causeDd.textContent = tr[0]; });
    const confCap = sal.confidence.charAt(0).toUpperCase() + sal.confidence.slice(1);
    v.append(h("section", { class: "card saltcard", "aria-labelledby": "salt-h" },
      h("h2", { id: "salt-h", text: t("salt_in_soil") }),
      h("div", { class: "salt-top" }, h("span", { class: "salt-num num", text: sal.ece.toFixed(1) }), h("span", { class: "salt-unit", text: "dS/m" }),
        h("span", { class: "salt-cls c" + cls, text: t("sal_c" + cls) })),
      saltMeter(sal.ece),
      ok ? h("p", { class: "salt-ok", text: t("salt_no_problem") }) : null,
      h("dl", { class: "kv" },
        h("dt", { text: t("crop_at_salt") }), h("dd", { class: "salt-hit" + (cur.yield_kept_pct < 70 ? " bad" : "") }, h("b", { text: cropName(cur.id) + ": " }), h("span", { class: "num", text: cur.yield_kept_pct + "% " }), t("of_normal_harvest")),
        h("dt", { text: t("based_on") }), h("dd", { text: basisText(sal.basis) }),
        h("dt", { text: t("how_sure") }), h("dd", null, h("span", { class: "conf " + confCap, text: t("conf_" + sal.confidence) })),
        res.district.cause && sal.basis !== "no" ? [h("dt", { text: t("why_salty") }), causeDd] : [],
        res.cyclone ? [Lt("dt", "cyclone_prone"), h("dd", { text: res.cyclone.category + " · IMD" })] : []),
      fromTest ? null : h("div", null, h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => { f.step = 2; f.salt = "card"; f.advice = null; route(); setTimeout(() => { const el = $("#f-soil"); if (el) el.focus(); }, 50); } }, t("add_soil_test")))));

    // 2. Crops for your land: one card per crop, highest typical profit first. The salt slider re-runs the engine and re-sorts.
    if (best.label === "RISKY" || (p.p50 !== null && p.p50 < 0)) v.append(h("div", { class: "disc", role: "alert", text: t("all_risky") }));
    const PRICE_KIND = (src) => (!src ? null : src.startsWith("msp") ? "price_msp" : src.startsWith("paddy_mandi") ? "price_mandi" : src === "assumption" ? "price_est" : "price_market");
    const cardCrops = (crops) => crops.filter((c) => c.in_season || c.is_current).slice().sort((a, b) => (b.profit_acre.p50 ?? -1e12) - (a.profit_acre.p50 ?? -1e12));
    const crCur = (crops) => crops.find((c) => c.is_current);
    const grid = h("div", { class: "cc-grid" });
    const gridNote = h("p", { class: "note", "aria-live": "polite" });
    function cropCard(c, rank, now) {
      const pp = c.profit_acre, conf = (c.confidence || "").toLowerCase();
      const lines = c.reasons.concat(c.cautions).slice(0, 6);
      const whyList = h("ul", null, lines.map((x) => h("li", { text: x })));
      const why = h("div", { class: "why", hidden: true }, Lt("b", "why_title"), whyList);
      const say = cropEn(c.id) + ". " + (pp.p50 === null ? "No market price data." : `About ${Math.round(pp.p10 / 1000)} to ${Math.round(pp.p90 / 1000)} thousand rupees profit per acre. This is a ${c.label.toLowerCase()} choice. `) + lines.slice(0, 2).join(" ");
      const listen = h("button", { class: "btn btn-n btn-s", type: "button" }, icon("speaker", "#fff", 18), t("listen"));
      listen.addEventListener("click", () => speak(say, listen));
      const whyBtn = h("button", { class: "btn btn-o btn-s", type: "button", "aria-expanded": "false" }, t("why"));
      whyBtn.addEventListener("click", async () => {
        why.hidden = !why.hidden; whyBtn.setAttribute("aria-expanded", String(!why.hidden));
        if (!why.hidden && !why.dataset.done) { const tr = await translateList(lines); whyList.replaceChildren(...tr.map((x) => h("li", { text: x }))); why.dataset.done = "1"; }
      });
      const share = h("a", { class: "btn btn-o btn-s", href: wa(say), target: "_blank", rel: "noopener" }, t("share"));
      const seed = h("dd", { text: c.seed.label }), buyer = h("dd", { text: c.buyer.label });
      translateList([c.seed.label, c.buyer.label]).then((tr) => { seed.textContent = tr[0]; buyer.textContent = tr[1]; });
      const kind = PRICE_KIND(c.price_source);
      return h("article", { class: "cc" + (rank === 1 ? " top" : "") + (c.is_current ? " cur" : ""), "data-id": c.id },
        h("div", { class: "cc-img" }, h("img", { src: "/static/img/crop-" + c.id + ".jpg", alt: cropEn(c.id), loading: "lazy", width: "800", height: "450" }),
          h("div", { class: "cc-tl" }, h("span", { class: "lbl " + c.label, text: t(c.label) }), h("span", { class: "cc-rank", text: "#" + rank + (rank === 1 && pp.p50 !== null ? " · " + t("top_profit") : "") })),
          conf ? h("span", { class: "cc-tr conf " + c.confidence, text: t("conf_" + conf) }) : null),
        h("div", { class: "cc-body" },
          h("h3", null, cropName(c.id), c.is_current ? h("span", { class: "sb-tag", text: t("cur_crop") }) : null),
          h("div", { class: "cc-money num" + (pp.p50 === null ? " none" : ""), text: pp.p50 === null ? t("no_profit_data") : inr(pp.p10) + " " + t("to") + " " + inr(pp.p90) }),
          pp.p50 === null ? null : h("div", { class: "note", text: t("likely_profit") }),
          h("p", { class: "cc-line" },
            c.price_q ? h("span", { class: "num", text: "₹" + c.price_q.toLocaleString("en-IN") + "/q " + t(kind) }) : Lt("span", "no_price_short"),
            h("span", { class: "num", text: " · " + c.yield_kept_pct + "% " + t("of_normal_harvest") }),
            pp.better_than_now !== null && !c.is_current ? h("span", { text: " · " + t("better_than_now", { n: pp.better_than_now }) }) : null),
          h("dl", { class: "kv cc-kv" }, Lt("dt", "seed"), seed, Lt("dt", "buyer"), buyer,
            c.is_current ? [] : [Lt("dt", "now"), h("dd", { class: "num", text: cropName(now.id) + ": " + inr(now.profit_acre.p50) + " " + t("typical") })]),
          why,
          h("div", { class: "cc-acts" }, listen, whyBtn, share)));
    }
    function drawCards(crops, ece) {
      const now = crCur(crops);
      grid.replaceChildren(...cardCrops(crops).map((c, i) => cropCard(c, i + 1, now)));
      gridNote.textContent = Math.abs(ece - sal.ece) < 0.01 ? "" : t("whatif_at", { n: ece.toFixed(1) });
    }
    drawCards(res.crops, sal.ece);

    // Salt slider (one control): zone ladder, harvest bars and the re-sorted crop cards.
    const vsSalt = res.crops.filter((c) => c.in_season || c.is_current).sort((a, b) => b.yield_kept_pct - a.yield_kept_pct || b.salt_half - a.salt_half);
    const keptAt = (c, ece) => Math.round(Math.max(0, Math.min(100, 100 - c.yield.slope * Math.max(0, ece - c.yield.salt_limit))));
    const rowEls = vsSalt.map((c) => {
      const fill = h("span", { class: "sb-fill " + (c.yield_kept_pct >= 80 ? "g" : c.yield_kept_pct >= 50 ? "a" : "r"), style: "width:" + Math.max(2, c.yield_kept_pct) + "%" });
      const val = h("div", { class: "sb-val num", text: c.yield_kept_pct + "%" });
      const harv = h("span", { class: "num", text: (c.yield.q_acre_no_salt * c.yield_kept_pct / 100).toFixed(1) + " " + t("q_acre") });
      const li = h("li", { class: c.is_current ? "now" : null },
        h("div", { class: "sb-btn" },
          h("div", { class: "sb-name" }, h("b", { text: cropName(c.id) }), c.is_current ? h("span", { class: "sb-tag", text: t("now") }) : null),
          h("div", { class: "sb-track" }, fill), val,
          h("div", { class: "sb-lim" }, harv, " · " + t("half_lost_at") + ": " + c.salt_half + " dS/m")));
      return { c, li, fill, val, harv };
    });
    const sliderVal = h("output", { class: "num", for: "salt-try", text: sal.ece.toFixed(1) + " dS/m" });
    const slider = h("input", { id: "salt-try", type: "range", min: "0", max: "20", step: "0.5", value: String(Math.min(20, Math.round(sal.ece * 2) / 2)) });
    const ZONES3 = [["green", "0–4"], ["salt_smart", "4–8"], ["blue_green", "8+"]];
    const zoneOf = (e) => (e < 4 ? "green" : e < 8 ? "salt_smart" : "blue_green");
    const ladder = h("div", { class: "ladder", role: "list" }, ZONES3.map(([z, range]) => h("div", { class: "lz lz-" + z, role: "listitem", "data-z": z },
      Lt("b", "zone_" + z), h("span", { class: "num", text: range + " dS/m" }))));
    const zoneLine = h("p", { class: "zone-line", "aria-live": "polite" });
    const setZone = (e) => { const z = zoneOf(e); ladder.querySelectorAll(".lz").forEach((el) => el.classList.toggle("on", el.dataset.z === z)); zoneLine.textContent = t("zone_" + z + "_line"); };
    setZone(sal.ece);
    let whatIfT = 0, whatIfN = 0;
    const startVal = Math.min(20, Math.round(sal.ece * 2) / 2);
    slider.addEventListener("input", () => {
      const e = Number(slider.value);
      setZone(e);
      sliderVal.textContent = e.toFixed(1) + " dS/m · " + t("sal_c" + saltClass(e));
      for (const r of rowEls) {
        const k = keptAt(r.c, e);
        r.fill.style.width = Math.max(2, k) + "%";
        r.fill.className = "sb-fill " + (k >= 80 ? "g" : k >= 50 ? "a" : "r");
        r.val.textContent = k + "%";
        r.harv.textContent = (r.c.yield.q_acre_no_salt * k / 100).toFixed(1) + " " + t("q_acre");
      }
      clearTimeout(whatIfT);
      whatIfT = setTimeout(async () => {
        const n = ++whatIfN;
        if (Math.abs(e - startVal) < 0.01) { drawCards(res.crops, sal.ece); return; }
        gridNote.textContent = t("thinking");
        const wBody = { ...body, soil_ec: e, soil_test_type: "ece" }; delete wBody.salt_signs;
        try {
          const r2 = await api("/api/advice", { method: "POST", body: wBody });
          if (n === whatIfN && document.body.contains(grid)) drawCards(r2.crops, e);
        } catch (err) { if (n === whatIfN) gridNote.textContent = t("error_generic"); }
      }, 350);
    });
    v.append(h("section", { class: "card cropsec", "aria-labelledby": "cc-h" },
      h("h2", { id: "cc-h", text: t("crops_for_land") + " · " + dName(d) }),
      ladder, zoneLine,
      h("div", { class: "salt-try" }, h("label", { for: "salt-try", text: t("try_salt") }), sliderVal, slider),
      gridNote, grid,
      h("p", { class: "hero-credit" }, "Crop photos via Wikimedia Commons: iMahesh, Pratishkhedekar, Melsj, Mamichaelraj, Michael Hermann, Txllxt TxllxT, Md. Simul Bhuyan (",
        h("a", { href: "https://creativecommons.org/licenses/by-sa/4.0/", target: "_blank", rel: "noopener noreferrer", text: "CC BY-SA 4.0" }), "); ABHIJEET, Nitin Das (",
        h("a", { href: "https://creativecommons.org/licenses/by-sa/3.0/", target: "_blank", rel: "noopener noreferrer", text: "CC BY-SA 3.0" }), "); Aman Rania (",
        h("a", { href: "https://creativecommons.org/publicdomain/zero/1.0/", target: "_blank", rel: "noopener noreferrer", text: "CC0" }), ").")));

    // 3. Supporting cards
    v.append(plansCard(plansP, f));
    v.append(h("section", { class: "card", "aria-labelledby": "vs-h" }, h("h2", { id: "vs-h", text: t("crops_vs_salt") }),
      h("ul", { class: "saltbars" }, rowEls.map((r) => r.li))));
    const ym = res.yield_model || {}, cy = cur.yield || {};
    if (cy.source === "model") {
      const pctVs = Math.round((cy.factor - 1) * 100);
      const cropErr = (ym.by_crop || {})[cur.id === "csr_rice" ? "rice" : cur.id];
      v.append(h("section", { class: "card mlcard", "aria-labelledby": "ml-h" },
        h("h2", { id: "ml-h", text: t("model_forecast") }),
        h("div", { class: "ml-row" },
          h("div", { class: "ml-stat" }, h("span", { class: "num ml-big", text: cy.q_acre_no_salt.toFixed(1) }), h("span", { text: t("q_acre") }), h("small", { text: t("normal_land") })),
          h("div", { class: "ml-stat" }, h("span", { class: "num ml-big" + (cur.yield_kept_pct < 70 ? " bad" : ""), text: (cy.q_acre_no_salt * cur.yield_kept_pct / 100).toFixed(1) }), h("span", { text: t("q_acre") }), h("small", { text: t("at_your_salt") }))),
        h("dl", { class: "kv" },
          h("dt", { text: t("vs_state") }), h("dd", { class: "num", text: (pctVs >= 0 ? "+" : "−") + Math.abs(pctVs) + "%" }),
          cropErr ? [h("dt", { text: t("model_error") }), h("dd", { class: "num", text: "±" + Math.round(cropErr.median_err_pct) + "%" })] : [],
          ym.rows_train ? [h("dt", { text: t("model_data") }), h("dd", { class: "num", text: (ym.rows_train + ym.rows_test).toLocaleString("en-IN") })] : [])));
    }
    const fw = res.freshwater;
    if (fw && fw.split) {
      const bestFw = fw.per_crop[best.id];
      v.append(h("section", { class: "card fwcard", "aria-labelledby": "fw-h" },
        Lt("h2", "fw_title", { id: "fw-h" }),
        h("div", { class: "fw-row" },
          h("div", { class: "fw-big" }, h("span", { class: "num", text: fw.split.saved_pct + "%" }), Lt("small", "fw_less")),
          h("div", { class: "fw-big" }, h("span", { class: "num", text: fw.split.saved_lakh_l_acre }), Lt("small", "fw_per_acre"))),
        Lt("p", "fw_split", { class: "dn" }),
        bestFw && best.id !== "rice" && bestFw.saved_mm !== 0 ? h("p", { class: "dn" }, h("b", { text: cropName(best.id) + ": " }), (bestFw.saved_mm >= 0 ? "−" : "+") + Math.abs(bestFw.saved_mm) + " mm · " + bestFw.saved_pct + "%") : null,
        Lt("p", "fw_note", { class: "note" })));
    }
    if (res.pond_option) {
      const facts = h("ul", { class: "pond-facts" }, res.pond_option.facts.map((x) => h("li", { text: x })));
      translateList(res.pond_option.facts).then((tr) => facts.replaceChildren(...tr.map((x) => h("li", { text: x }))));
      v.append(h("section", { class: "card pondcard cc-pond", "aria-labelledby": "pond-h" },
        h("div", { class: "cc-img" }, h("img", { src: "/static/img/crop-seaweed.jpg", alt: "Kappaphycus seaweed", loading: "lazy", width: "800", height: "450" }),
          h("div", { class: "cc-tl" }, Lt("span", "no_price_short", { class: "lbl NO_DATA" }))),
        h("div", { class: "cc-body" }, Lt("h2", "pond_title", { id: "pond-h" }), facts,
          h("p", { class: "note", text: "ICAR-CIBA · NACA" }), h("div", null, Lt("a", "ask_about", { class: "btn btn-o btn-s", href: "#ask" })))));
    }
    v.append(h("div", { class: "rowacts" },
      h("a", { class: "btn btn-p", href: "#ask" }, t("ask_about")),
      h("button", { class: "btn btn-o", type: "button", onclick: () => { Object.assign(f, { step: 1, district: null, crop: null, season: null, salt: null, soil_ec: null, card: null, place: null, asked: null, chat: null, langSet: false, advice: null }); route(); } }, t("start_again"))));
    Array.from(v.children).slice(base).forEach((el, i) => { el.style.marginTop = i === 0 ? "0" : "22px"; });
    // Prepare the spoken version in the background so "Listen" plays at once.
    const key = S.lang + "|" + sentence;
    if (!S.f.audioCache[key]) setTimeout(() => { if (!S.f.audioCache[key]) prepareAudio(sentence).then((u) => (S.f.audioCache[key] = u)).catch(() => {}); }, 1200);
  }

  // Voice form filler shared by Ask an Officer and Report Harvest: the farmer talks, the fields fill in, anything missing
  // is asked out loud, the details are read back, and on "yes" the form is sent. Typing and the Send button still work.
  function voiceFormBar(cfg) {
    let session = 0, mode = "idle", manualStop = false, noHear = 0, fails = 0, asked = null, langSet = false;
    const orb = h("button", { class: "orb2 orb-s", type: "button" }, h("span", { class: "orb-core" }), h("span", { class: "orb-gloss" }),
      h("span", { class: "orb-ic" }, icon("wave", "#fff", 26)));
    const status = h("div", { class: "vf-status", role: "status" });
    const line = h("div", { class: "vf-line", "aria-live": "polite" });
    const done = h("button", { type: "button", class: "btn btn-o btn-s", hidden: true, onclick: () => orb.click() });
    smoothLevel(orb, () => mode === "live");
    const live = (sid) => sid === session && document.body.contains(orb);
    function setMode(m) {
      mode = m;
      orb.classList.toggle("live", m === "live"); orb.classList.toggle("busy", m === "busy"); orb.classList.toggle("speaking", m === "speaking");
      orb.classList.toggle("orb-idle", m === "idle"); orb.classList.toggle("orb-listening", m === "live");
      orb.classList.toggle("orb-thinking", m === "busy"); orb.classList.toggle("orb-speaking", m === "speaking");
      orb.setAttribute("aria-label", t("tap_to_talk"));
      status.textContent = t(m === "live" ? "listening" : m === "busy" ? "thinking" : m === "speaking" ? "speaking_tap" : "fill_by_voice");
      done.hidden = !(m === "live" || m === "speaking");
      done.textContent = m === "live" ? t("done_talking") : t("stop_audio");
    }
    function halt() { session++; manualStop = false; if (Voice.rec && Voice.rec.state === "recording") Voice.stop(); stopAudio(); setMode("idle"); }
    async function say(text, sid, spoken) { line.replaceChildren(h("span", { class: "msg app", text })); if (!live(sid)) return; setMode("speaking"); await sayAndWait(spoken || text); }
    async function listen(sid) {
      if (!live(sid) || (Voice.rec && Voice.rec.state === "recording")) return;
      if (!Voice.supported()) { toast(t("voice_off")); return; }
      manualStop = false;
      try { await Voice.start((blob, heard) => onAudio(blob, heard, sid), { auto: true }); if (!live(sid)) { Voice.stop(); return; } setMode("live"); }
      catch (e) { toast(t("mic_blocked")); setMode("idle"); }
    }
    async function onAudio(blob, heard, sid) {
      const manual = manualStop; manualStop = false;
      if (!live(sid)) return;
      setMode("busy");
      let r = null, err = null;
      if (heard) { try { r = await Voice.transcribe(blob, langSet ? S.lang : "unknown"); } catch (e) { err = e; } }
      if (!live(sid)) return;
      if (err) { await say(err.message || t("voice_off"), sid); if (live(sid)) setMode("idle"); return; }
      if (!r || !r.transcript || !r.transcript.trim()) {
        if (manual) { setMode("idle"); return; }
        noHear++; await say(t("did_not_hear"), sid); await wait(350);
        if (live(sid) && noHear < 2) listen(sid); else if (live(sid)) setMode("idle");
        return;
      }
      noHear = 0;
      if (!langSet && r.language && LANG_NAMES[r.language]) { langSet = true; if (r.language !== S.lang) { setLang(r.language); renderChrome(); cfg.relabel(); } }
      const text = r.transcript.trim();
      line.replaceChildren(h("span", { class: "msg me", text }));
      let fl = {};
      if (asked !== "question") {
        try { fl = (await api("/api/voice/form", { method: "POST", body: { form: cfg.form, transcript: text, language: S.lang, asked } })).fields; }
        catch (e) { await say(e.message, sid); if (live(sid)) setMode("idle"); return; }
      }
      if (!live(sid)) return;
      if (asked === "confirm") {
        if (fl.yes_no === "yes") { setMode("idle"); asked = null; cfg.submit(); return; }
        if (fl.yes_no === "no") { asked = null; await say(t("edit_then_send"), sid); if (live(sid)) setMode("idle"); return; }
      }
      if (asked === "consent" && fl.yes_no) {
        if (fl.yes_no === "no") { asked = null; await say(t("consent_no"), sid); if (live(sid)) setMode("idle"); return; }
        cfg.apply({ consent: true }, asked, text);
      }
      const changed = cfg.apply(fl, asked, text);
      await next(sid, changed.length > 0);
    }
    async function next(sid, progress) {
      if (!live(sid)) return;
      const need = cfg.need();
      fails = need && need === asked && !progress ? fails + 1 : 0;
      asked = need || "confirm";
      if (need) await say(t(cfg.ask(need)), sid);
      else { const sum = cfg.summary(); await say(sum.text + " " + t("shall_send"), sid, sum.spoken + " " + t("shall_send")); }
      if (!live(sid)) return;
      await wait(350);
      if (fails < 3) listen(sid); else setMode("idle");
    }
    orb.addEventListener("click", () => {
      if (mode === "live") { manualStop = true; Voice.stop(); return; }
      if (mode === "busy" || mode === "speaking") { halt(); return; }
      halt(); fails = 0; noHear = 0;
      if (asked) listen(session); else next(session, true);
    });
    setMode("idle");
    return h("div", { class: "vf-bar" }, orb, h("div", { class: "vf-text" }, status, line), done);
  }
  // Eases the microphone level into the orb every frame so it never jitters; stops when the orb leaves the page.
  function smoothLevel(orb, isLive) {
    let target = 0, cur = 0;
    Voice.onLevel = (rms) => { target = Math.min(1, rms * 14); };
    const step = () => {
      if (!document.body.contains(orb) && cur === 0 && orb.isConnected === false && step.started) return;
      step.started = true;
      if (!isLive()) target = 0;
      cur += (target - cur) * 0.18;
      if (Math.abs(cur) < 0.002) cur = 0;
      orb.style.setProperty("--lvl", cur.toFixed(3));
      if (orb.isConnected || !step.started) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  const flashEl = (el) => { el.classList.remove("filled"); void el.offsetWidth; el.classList.add("filled"); };
  const spacedPhone = (p) => p.replace(/\D/g, "").split("").join(" ");

  ROUTES.ask = (v) => {
    const f = S.f;
    v.append(h("div", { class: "secHead" }, Lt("h1", "ask_title")));
    const q = h("textarea", { id: "q-text", maxlength: "1000" });
    const phone = h("input", { id: "q-phone", type: "tel", inputmode: "numeric", autocomplete: "tel", maxlength: "13", placeholder: "98XXXXXX10" });
    const dSel = h("select", { id: "q-district" });
    dSel.append(Lt("option", "choose_district", { value: "" }));
    for (const d of S.meta.districts) dSel.append(h("option", { value: d.id, selected: d.id === f.district ? true : null }, dName(d)));
    const consent = h("input", { type: "checkbox", id: "q-consent" });
    const err = h("div", { class: "err", role: "alert" });
    const state = h("div", { class: "note" });
    let fromVoice = false, recording = false;
    const mic = h("button", { class: "btn btn-o", type: "button" }, icon("mic", "#1B6B34", 20), t("record_question"));
    mic.addEventListener("click", async () => {
      if (!Voice.supported()) { toast(t("voice_off")); return; }
      if (recording) { Voice.stop(); return; }
      try {
        await Voice.start(async (blob) => {
          recording = false; mic.classList.remove("btn-r"); state.textContent = t("thinking");
          try { const r = await Voice.transcribe(blob); q.value = (q.value ? q.value + " " : "") + r.transcript; fromVoice = true; state.textContent = t("understood"); if (r.transcript) speakLocal(r.transcript); }
          catch (e) { state.textContent = t("voice_off"); }
        });
        recording = true; mic.classList.add("btn-r"); state.textContent = t("listening");
      } catch (e) { toast(t("mic_blocked")); }
    });
    const send = h("button", { class: "btn btn-p", type: "submit" }, t("send"));
    let askCrop = f.crop || null;
    const bar = voiceFormBar({
      form: "ask",
      relabel: () => {},
      need: () => (!dSel.value ? "district" : q.value.trim().length < 3 ? "question" : !/^(\+?91)?[6-9]\d{9}$/.test(phone.value.replace(/[\s-]/g, "")) ? "phone" : !consent.checked ? "consent" : null),
      ask: (k) => ({ district: "ask_district", question: "ask_question", phone: "ask_phone", consent: "ask_consent" })[k],
      apply: (fl, asked, text) => {
        const ch = [];
        if (fl.district) { dSel.value = fl.district; flashEl(dSel); ch.push("district"); }
        if (fl.crop) askCrop = fl.crop;
        if (asked === "question" && text) { q.value = text; flashEl(q); ch.push("question"); fromVoice = true; }
        else if (fl.question && !q.value.trim()) { q.value = fl.question; flashEl(q); ch.push("question"); fromVoice = true; }
        if (fl.phone) { phone.value = fl.phone; flashEl(phone); ch.push("phone"); }
        if (fl.consent) { consent.checked = true; ch.push("consent"); }
        return ch;
      },
      summary: () => {
        const d = dSel.value ? dName(districtById(dSel.value)) : "";
        const base = t("district") + ": " + d + ". " + t("your_question") + ": " + q.value.trim() + ". " + t("phone") + ": ";
        return { text: base + phone.value + ".", spoken: base + spacedPhone(phone.value) + "." };
      },
      submit: () => form.requestSubmit(),
    });
    const form = h("form", { class: "card form", novalidate: true }, bar,
      h("div", null, Lt("label", "district", { for: "q-district" }), dSel),
      h("div", null, Lt("label", "type_question", { for: "q-text" }), h("div", { class: "row", style: "margin-bottom:8px" }, mic, state), q),
      h("div", null, Lt("label", "phone", { for: "q-phone" }), phone),
      h("label", { class: "check", for: "q-consent" }, consent, Lt("span", "consent_text")),
      err, h("div", null, send));
    form.addEventListener("submit", async (e) => {
      e.preventDefault(); err.textContent = "";
      if (!dSel.value) { err.textContent = t("need_district"); dSel.focus(); return; }
      if (q.value.trim().length < 3) { err.textContent = t("type_question"); q.focus(); return; }
      if (!/^(\+?91)?[6-9]\d{9}$/.test(phone.value.replace(/[\s-]/g, ""))) { err.textContent = t("phone"); phone.focus(); return; }
      if (!consent.checked) { err.textContent = t("consent_text"); return; }
      send.disabled = true;
      try {
        const r = await api("/api/questions", { method: "POST", body: { district_id: dSel.value, phone: phone.value, language: S.lang, question: q.value, from_voice: fromVoice, consent: true, context_crop: askCrop || f.crop || null, context_season: f.season || null } });
        try { localStorage.setItem("ss_q_ref", r.ref_code); } catch (x) { /* ignore */ }
        v.replaceChildren(h("div", { class: "secHead" }, h("h1", { text: t("sent_title") })),
          h("div", { class: "ok-box stack" }, h("div", { text: t("your_ref") }), h("div", { class: "ref", text: r.ref_code }), h("div", { text: t("keep_ref") }),
            h("div", null, h("a", { class: "btn btn-p", href: "#status" }, t("nav_status")))));
      } catch (ex) { err.textContent = ex.message; send.disabled = false; }
    });
    v.append(form);
  };

  ROUTES.status = (v) => {
    v.append(h("div", { class: "secHead" }, h("h1", { text: t("status_title") })));
    let saved = ""; try { saved = localStorage.getItem("ss_soil_ref") || localStorage.getItem("ss_q_ref") || ""; } catch (e) { /* ignore */ }
    const ref = h("input", { id: "s-ref", type: "text", autocomplete: "off", placeholder: "SS-ABC234 / ST-ABC234", maxlength: "12", value: saved });
    const last4 = h("input", { id: "s-last4", type: "tel", inputmode: "numeric", maxlength: "4" });
    const err = h("div", { class: "err", role: "alert" }); const out = h("div", { class: "stack", style: "margin-top:14px" });
    const form = h("form", { class: "card form two", novalidate: true },
      h("div", null, h("label", { for: "s-ref", text: t("ref_code") }), ref),
      h("div", null, h("label", { for: "s-last4", text: t("last4") }), last4),
      h("div", null, h("button", { class: "btn btn-p", type: "submit" }, t("check"))), err);
    form.addEventListener("submit", async (e) => {
      e.preventDefault(); err.textContent = ""; out.replaceChildren();
      if (/^st-/i.test(ref.value.trim())) {
        try { soilStatus(out, await api("/api/soil/lookup", { method: "POST", body: { ref_code: ref.value, phone_last4: last4.value } })); }
        catch (ex) { err.textContent = ex.message; }
        return;
      }
      try {
        const r = await api("/api/questions/lookup", { method: "POST", body: { ref_code: ref.value, phone_last4: last4.value } });
        out.append(h("div", { class: "card" }, h("div", { class: "note", text: t("your_question") }), h("p", { text: r.question })));
        if (!r.replies.length) out.append(h("div", { class: "disc", text: t("no_reply_yet") }));
        for (const rep of r.replies) {
          const b = h("button", { class: "btn btn-n btn-s", type: "button" }, icon("speaker", "#fff", 18), t("listen"));
          b.addEventListener("click", async () => {
            try { b.disabled = true; const u = await prepareAudio(rep.reply_text, true); new Audio(u).play(); } catch (x) { toast(t("voice_off")); } finally { b.disabled = false; }
          });
          out.append(h("div", { class: "ok-box stack" }, h("b", { text: t("officer_reply") + " · " + rep.display_name }), h("div", { text: rep.reply_text }), h("div", null, b), h("div", { class: "note", text: fmtDate(rep.created_at) })));
        }
      } catch (ex) { err.textContent = ex.message; }
    });
    v.append(form, out);
  };

  const SOIL_STEPS = ["requested", "visit_scheduled", "sample_collected", "results_ready"];
  function soilTimeline(r, labels) {
    const at = {}; for (const ev of r.history || []) at[ev.event] = ev.at;
    const idx = r.status === "results_ready" || r.status === "closed" ? SOIL_STEPS.length : SOIL_STEPS.indexOf(r.status);
    return h("ol", { class: "timeline" }, SOIL_STEPS.map((st, i) => h("li", { class: i < idx ? "done" : i === idx ? "now" : "" },
      h("b", { text: labels(st) }),
      at[st] ? h("span", { class: "note", text: fmtDate(at[st]) }) : null,
      st === "visit_scheduled" && r.visit_date ? h("span", { class: "note", text: labels("visit_on") + ": " + r.visit_date }) : null)));
  }
  function soilStatus(out, r) {
    out.replaceChildren(h("div", { class: "card stack" }, h("div", { class: "row" }, h("b", { class: "ref", text: r.ref_code })), soilTimeline(r, (k) => t("st_" + k))));
    if (!r.results) { out.append(h("div", { class: "disc", text: t("st_waiting") })); return; }
    const ece = r.ece;
    const say = h("button", { class: "btn btn-n btn-s", type: "button" }, icon("speaker", "#fff", 18), t("listen"));
    const spoken = t("soil_results") + ". EC " + r.results.ec + " dS/m. " + (r.results.ph != null ? "pH " + r.results.ph + ". " : "") + t("sal_c" + saltClass(ece)) + ". " + (r.officer_note || "");
    say.addEventListener("click", () => speakLocal(spoken, say));
    const use = h("button", { class: "btn btn-p", type: "button", onclick: () => {
      Object.assign(S.f, { district: r.district_id, crop: S.f.crop || r.crop, season: S.f.season || r.season, salt: "card", soil_ec: ec12Of(r.results), card: r.results, advice: null, chat: null });
      S.f.step = S.f.crop && S.f.season ? 4 : 1; if (location.hash === "#advice") route(); else location.hash = "#advice";
    } }, t("use_results"));
    out.append(h("section", { class: "card saltcard stack" }, h("h2", { text: t("soil_results") }),
      h("div", { class: "salt-top" }, h("span", { class: "salt-num num", text: ece.toFixed(1) }), h("span", { class: "salt-unit", text: "dS/m ECe" }),
        h("span", { class: "salt-cls c" + saltClass(ece), text: t("sal_c" + saltClass(ece)) })),
      saltMeter(ece), soilTable(r.results),
      r.officer_note ? h("div", { class: "ok-box" }, h("b", { text: t("officer_note") }), h("div", { text: r.officer_note })) : null,
      h("div", { class: "rowacts" }, use, say)));
  }

  ROUTES.notices = async (v) => {
    v.append(h("div", { class: "secHead" }, h("h1", { text: t("notices_title") })));
    const dSel = h("select", { id: "n-district", style: "max-width:420px" });
    for (const d of S.meta.districts) dSel.append(h("option", { value: d.id, selected: d.id === (S.f.district || S.noticeDistrict || "krishna") ? true : null }, dName(d)));
    const list = h("div", { class: "stack", style: "margin-top:14px" });
    async function load() {
      list.replaceChildren(h("div", { class: "note", text: "…" }));
      S.noticeDistrict = dSel.value;
      const rows = await api("/api/advisories?district_id=" + encodeURIComponent(dSel.value));
      list.replaceChildren();
      if (!rows.length) list.append(h("div", { class: "disc", text: t("no_notices") }));
      for (const r of rows) {
        const b = h("button", { class: "btn btn-n btn-s", type: "button" }, icon("speaker", "#fff", 18), t("listen"));
        b.addEventListener("click", () => speak(r.title + ". " + r.body, b));
        list.append(h("div", { class: "card stack" }, h("h2", { text: r.title }), h("div", { text: r.body }), h("div", { class: "row" }, b, h("span", { class: "note", text: fmtDate(r.created_at) }))));
      }
      loadTicker();
    }
    dSel.addEventListener("change", load);
    v.append(h("label", { for: "n-district", text: t("district") }), dSel, list);
    await load();
  };

  // ---------------------------------------------------------------- Farmer Support & Opportunities
  // Verified schemes, NGO work and trainings. "May be eligible" only; the scheme office decides. Saved items and their
  // status stay on this phone (browser storage), never on our server.
  const TRACK_KEY = "lm_support_track", PROF_KEY = "lm_support_profile";
  const store = { get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } }, set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode */ } } };
  ROUTES.support = async (v) => {
    v.append(h("div", { class: "secHead" }, Lt("h1", "sup_title")));
    const P = Object.assign({ district: S.f.district || null, land: null, acres: null, income_tax: null, govt_job: null, group: null, brackish: !!S.f.brackish, soil_tested: S.f.salt === "card" }, store.get(PROF_KEY, {}));
    if (!P.district && S.f.district) P.district = S.f.district;
    const track = store.get(TRACK_KEY, {});
    let tab = "schemes", last = null;
    const dSel = h("select", { id: "sp-d" }, h("option", { value: "" }, t("choose_district")), S.meta.districts.map((d) => h("option", { value: d.id, selected: d.id === P.district ? true : null }, dName(d) + ", " + d.state)));
    const seg = (key, opts) => {
      const box = h("div", { class: "crops", role: "group", "aria-labelledby": "sp-" + key + "-l" });
      const btns = opts.map(([val, lab]) => h("button", { type: "button", class: "cropb", "data-v": String(val), "aria-pressed": String(P[key] === val), onclick: () => {
        P[key] = P[key] === val ? null : val; btns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === String(P[key])))); run();
      } }, Lt("span", lab)));
      box.append(...btns);
      return h("div", { class: "span2" }, Lt("label", key === "land" ? "sup_land_q" : key === "income_tax" ? "sup_tax_q" : key === "govt_job" ? "sup_govt_q" : "sup_group_q", { id: "sp-" + key + "-l" }), box);
    };
    const acres = h("input", { id: "sp-acres", type: "number", min: "0", max: "1000", step: "0.1", inputmode: "decimal", value: P.acres ?? "" });
    acres.addEventListener("change", () => { P.acres = acres.value === "" ? null : Number(acres.value); run(); });
    const chk = (key, lab) => { const c = h("input", { type: "checkbox", id: "sp-" + key }); c.checked = !!P[key]; c.addEventListener("change", () => { P[key] = c.checked; run(); }); return h("label", { class: "check", for: "sp-" + key }, c, Lt("span", lab)); };
    dSel.addEventListener("change", () => { P.district = dSel.value || null; run(); });
    const about = h("details", { class: "card sp-about", open: !P.land ? true : null },
      h("summary", null, Lt("span", "sup_about")),
      h("div", { class: "form two", style: "margin-top:12px" },
        h("div", { class: "span2" }, h("label", { for: "sp-d", text: t("district") }), dSel),
        seg("land", [["own", "land_own"], ["tenant", "land_tenant"], ["none", "land_none"]]),
        h("div", null, Lt("label", "sup_acres", { for: "sp-acres" }), acres),
        seg("income_tax", [[true, "ans_yes"], [false, "ans_no"]]),
        seg("govt_job", [[true, "ans_yes"], [false, "ans_no"]]),
        seg("group", [["sc", "grp_sc"], ["st", "grp_st"], ["woman", "grp_woman"], ["none", "grp_none"]]),
        h("div", { class: "span2 stack", style: "gap:8px" }, chk("brackish", "brackish_q"), chk("soil_tested", "sup_soil_tested"))));
    const tabs = h("div", { class: "sp-tabs", role: "tablist" });
    const mine = h("div");
    const list = h("div", { class: "stack", style: "margin-top:12px" });
    const foot = h("p", { class: "note" });
    v.append(about, mine, tabs, list, foot);

    const STATUS = { may_be_eligible: ["st_may", "g"], need_info: ["st_need", "a"], not_eligible: ["st_not", "r"] };
    const AVAIL = { open: "av_open", seasonal: "av_seasonal", unknown: "av_unknown", closed: "av_closed" };
    const TRACK = ["trk_saved", "trk_applied", "trk_verified", "trk_approved", "trk_rejected"];
    const dateTxt = (d) => new Date(d + "T00:00:00").toLocaleDateString(S.lang === "en" ? "en-IN" : S.lang + "-IN", { day: "numeric", month: "long", year: "numeric" });
    const srcList = (item) => h("div", { class: "sp-src" }, Lt("b", "sup_sources"), h("ul", null, item.sources.map((s) => h("li", null, h("a", { href: s.url, target: "_blank", rel: "noopener", class: "src", text: s.title })))),
      h("p", { class: "note" }, Lt("span", "sup_checked"), " " + dateTxt(item.last_verified)));
    function trackBox(item) {
      const cur = track[item.id];
      const sel = h("select", { "aria-label": t("sup_track") }, TRACK.map((k) => h("option", { value: k, selected: cur && cur.status === k ? true : null }, t(k))));
      sel.addEventListener("change", () => { track[item.id] = { name: item.name, status: sel.value, at: Date.now() }; store.set(TRACK_KEY, track); paintMine(); });
      const save = h("button", { class: "btn btn-o btn-s", type: "button" }, t(cur ? "sup_unsave" : "sup_save"));
      save.addEventListener("click", () => { if (track[item.id]) delete track[item.id]; else track[item.id] = { name: item.name, status: "trk_saved", at: Date.now() }; store.set(TRACK_KEY, track); paintMine(); paint(); });
      return h("div", { class: "row sp-track" }, save, cur ? sel : null);
    }
    function schemeCard(s) {
      const m = s.match, [stKey, tone] = STATUS[m.status];
      const texts = [s.benefit, s.availability_note].concat(m.why, m.notes, m.blocks, s.eligibility, s.documents, s.steps);
      const els = texts.map((x) => h("span", { text: x }));
      translateList(texts.slice(0, 20)).then((tr) => tr.forEach((x, i) => (els[i].textContent = x)));
      let k = 0; const take = (n) => els.slice(k, (k += n));
      const [benefit, avNote] = take(2), why = take(m.why.length), notes = take(m.notes.length), blocks = take(m.blocks.length);
      const elig = take(s.eligibility.length), docs = take(s.documents.length), steps = take(s.steps.length);
      const listen = h("button", { class: "btn btn-n btn-s", type: "button" }, icon("speaker", "#fff", 18), t("listen"));
      listen.addEventListener("click", () => speak(s.name + ". " + benefit.textContent, listen));
      return h("article", { class: "card sp-card" },
        h("div", { class: "sp-head" }, h("h2", { text: s.name }), h("span", { class: "sp-st " + tone, text: t(stKey) })),
        h("p", { class: "sp-benefit" }, benefit),
        h("p", { class: "sp-av" }, h("b", { text: t(AVAIL[s.availability]) + ". " }), avNote),
        why.length ? h("div", null, Lt("b", "sup_why"), h("ul", null, why.map((e) => h("li", null, e)))) : null,
        m.missing.length ? h("div", { class: "sp-miss" }, Lt("b", "sup_tell"), " " + m.missing.map((x) => t("miss_" + x)).join(", ")) : null,
        blocks.length ? h("div", { class: "sp-block" }, Lt("b", "sup_blocks"), h("ul", null, blocks.map((e) => h("li", null, e)))) : null,
        notes.length ? h("ul", { class: "sp-notes" }, notes.map((e) => h("li", null, e))) : null,
        h("details", { class: "sp-more" }, h("summary", null, Lt("span", "sup_details")),
          Lt("b", "sup_elig"), h("ul", null, elig.map((e) => h("li", null, e))),
          Lt("b", "sup_docs"), h("ul", null, docs.map((e) => h("li", null, e))),
          Lt("b", "sup_steps"), h("ol", null, steps.map((e) => h("li", null, e))),
          srcList(s)),
        h("div", { class: "row sp-acts" }, h("a", { class: "btn btn-p btn-s", href: s.apply_url, target: "_blank", rel: "noopener" }, t("sup_apply")), listen, trackBox(s)));
    }
    function otherCard(x, kind) {
      const texts = [x.what, kind === "ngo" ? x.eligibility : x.dates, kind === "ngo" ? x.registration : x.where];
      const els = texts.map((y) => h("span", { text: y }));
      translateList(texts).then((tr) => tr.forEach((y, i) => (els[i].textContent = y)));
      return h("article", { class: "card sp-card" },
        h("div", { class: "sp-head" }, h("h2", { text: x.name }), h("span", { class: "sp-st a", text: t(AVAIL[x.availability]) })),
        h("p", { class: "note" }, Lt("span", "sup_organiser"), ": " + x.organiser + " · " + x.where),
        h("p", null, els[0]),
        h("p", null, Lt("b", kind === "ngo" ? "sup_elig" : "sup_dates"), " ", els[1]),
        kind === "ngo" ? h("p", null, Lt("b", "sup_register"), " ", els[2]) : null,
        srcList(x),
        h("div", { class: "row sp-acts" }, x.link ? h("a", { class: "btn btn-o btn-s", href: x.link, target: "_blank", rel: "noopener" }, t("sup_visit")) : null, trackBox(x)));
    }
    function paintMine() {
      const ids = Object.keys(track);
      if (!ids.length) { mine.replaceChildren(); return; }
      mine.replaceChildren(h("section", { class: "card sp-mine", "aria-labelledby": "sp-mine-h" }, Lt("h2", "sup_my", { id: "sp-mine-h" }),
        h("ul", null, ids.map((id) => h("li", null, h("b", { text: track[id].name }), " · " + t(track[id].status)))), Lt("p", "sup_device", { class: "note" })));
    }
    function paint() {
      if (!last) return;
      tabs.replaceChildren(...[["schemes", "tab_schemes", last.schemes.length], ["ngo", "tab_ngo", last.ngo.length], ["training", "tab_training", last.training.length]].map(([k, lab, n]) =>
        h("button", { type: "button", role: "tab", "aria-selected": String(tab === k), "aria-pressed": String(tab === k), onclick: () => { tab = k; paint(); } }, t(lab) + " (" + n + ")")));
      const items = tab === "schemes" ? last.schemes.map(schemeCard) : last[tab].map((x) => otherCard(x, tab));
      list.replaceChildren(...items);
      if (tab === "schemes") list.prepend(h("p", { class: "note" }, t("sup_disclaimer") + " " + t("sup_state_note")));
      if (tab !== "schemes" && !last[tab].length) list.append(Lt("p", "sup_none", { class: "disc" }));
    }
    async function run() {
      store.set(PROF_KEY, P);
      try {
        last = await api("/api/support/match", { method: "POST", body: { district_id: P.district || null, profile: { land: P.land, acres: P.acres, income_tax: P.income_tax, govt_job: P.govt_job, group: P.group, brackish: !!P.brackish, soil_tested: !!P.soil_tested } } });
        paint();
      } catch (e) { list.replaceChildren(h("div", { class: "disc", text: e.message })); }
    }
    paintMine();
    await run();
  };

  ROUTES.report = (v) => {
    v.append(h("div", { class: "secHead" }, Lt("h1", "report_title")));
    const dSel = h("select", { id: "r-district" }, Lt("option", "choose_district", { value: "" })); for (const d of S.meta.districts) dSel.append(h("option", { value: d.id }, dName(d)));
    dSel.value = S.f.district || "";
    const cSel = h("select", { id: "r-crop" }, Lt("option", "choose_crop", { value: "" })); for (const c of S.meta.crops) cSel.append(h("option", { value: c.id }, cropName(c.id)));
    cSel.value = S.f.crop || "";
    const sSel = h("select", { id: "r-season" }, Lt("option", "choose_season", { value: "" }), Lt("option", "kharif", { value: "kharif" }), Lt("option", "rabi", { value: "rabi" }));
    sSel.value = S.f.season || "";
    const year = h("input", { id: "r-year", type: "number", min: "2020", max: "2030", value: String(new Date().getFullYear()) });
    const yq = h("input", { id: "r-yield", type: "number", min: "0", max: "500", step: "0.1" });
    const ref = h("input", { id: "r-ref", type: "text", maxlength: "12", placeholder: "SS-ABC234" });
    const probs = ["salt", "water_shortage", "flooding", "disease", "pests", "low_price", "no_buyer", "seed"];
    const boxes = probs.map((p) => h("input", { type: "checkbox", value: p, id: "p-" + p }));
    const err = h("div", { class: "err", role: "alert" });
    const bar = voiceFormBar({
      form: "report",
      relabel: () => {},
      need: () => (!dSel.value ? "district" : !cSel.value ? "crop" : !sSel.value ? "season" : yq.value === "" ? "yield_q_acre" : null),
      ask: (k) => ({ district: "ask_district", crop: "ask_crop_report", season: "ask_season", yield_q_acre: "ask_yield" })[k],
      apply: (fl) => {
        const ch = [];
        if (fl.district) { dSel.value = fl.district; flashEl(dSel); ch.push("district"); }
        if (fl.crop) { cSel.value = fl.crop; flashEl(cSel); ch.push("crop"); }
        if (fl.season) { sSel.value = fl.season; flashEl(sSel); ch.push("season"); }
        if (fl.year) { year.value = fl.year; flashEl(year); ch.push("year"); }
        if (fl.yield_q_acre != null) { yq.value = fl.yield_q_acre; flashEl(yq); ch.push("yield"); }
        for (const p of fl.problems || []) { const b = boxes[probs.indexOf(p)]; if (b && !b.checked) { b.checked = true; ch.push("p"); } }
        return ch;
      },
      summary: () => {
        const ps = boxes.filter((b) => b.checked).map((b) => t("prob_" + b.value));
        const txt = t("district") + ": " + (dSel.value ? dName(districtById(dSel.value)) : "") + ". " + t("crop") + ": " + (cSel.value ? cropName(cSel.value) : "") + ". " +
          t("season") + ": " + (sSel.value ? t(sSel.value) : "") + " " + year.value + ". " + t("yield_q") + ": " + yq.value + "." + (ps.length ? " " + t("problems") + ": " + ps.join(", ") + "." : "");
        return { text: txt, spoken: txt };
      },
      submit: () => form.requestSubmit(),
    });
    const form = h("form", { class: "card form two", novalidate: true }, h("div", { class: "span2" }, bar),
      h("div", null, Lt("label", "district", { for: "r-district" }), dSel),
      h("div", null, Lt("label", "crop", { for: "r-crop" }), cSel),
      h("div", null, Lt("label", "season", { for: "r-season" }), sSel),
      h("div", null, Lt("label", "year", { for: "r-year" }), year),
      h("div", null, Lt("label", "yield_q", { for: "r-yield" }), yq),
      h("div", null, Lt("label", "ref_code", { for: "r-ref" }), ref),
      h("fieldset", { style: "border:0;padding:0;margin:0" }, Lt("legend", "problems", { style: "font-weight:600" }),
        h("div", { class: "stack", style: "gap:6px;margin-top:6px" }, probs.map((p, i) => h("label", { class: "check", for: "p-" + p }, boxes[i], Lt("span", "prob_" + p))))),
      err, h("div", null, Lt("button", "submit", { class: "btn btn-p", type: "submit" })));
    form.addEventListener("submit", async (e) => {
      e.preventDefault(); err.textContent = "";
      if (!dSel.value) { err.textContent = t("need_district"); dSel.focus(); return; }
      if (!cSel.value) { err.textContent = t("need_crop"); cSel.focus(); return; }
      if (!sSel.value) { err.textContent = t("need_season"); sSel.focus(); return; }
      try {
        await api("/api/feedback", { method: "POST", body: { district_id: dSel.value, crop_id: cSel.value, season: sSel.value, year: Number(year.value),
          yield_q_acre: yq.value === "" ? null : Number(yq.value), problems: boxes.filter((b) => b.checked).map((b) => b.value), ref_code: ref.value || null } });
        v.replaceChildren(h("div", { class: "ok-box", text: t("thanks_report") }));
        sayAndWait(t("thanks_report"));
      } catch (ex) { err.textContent = ex.message; }
    });
    v.append(form);
  };

  // ================================================================== STAFF VIEWS
  ROUTES.login = (v) => {
    if (S.user) { location.hash = "#" + (S.user.role === "officer" ? "inbox" : S.user.role === "nutrition" ? "nutrition" : S.user.role === "planner" ? "planner" : "desk"); return; }
    const u = h("input", { id: "l-user", type: "text", autocomplete: "username", maxlength: "40" });
    const p = h("input", { id: "l-pass", type: "password", autocomplete: "current-password", maxlength: "128" });
    const err = h("div", { class: "err", role: "alert" });
    const btn = h("button", { class: "btn btn-p", type: "submit" }, "Sign in");
    const form = h("form", { class: "card form", novalidate: true, style: "max-width:440px" },
      h("div", null, h("label", { for: "l-user", text: "Username" }), u),
      h("div", null, h("label", { for: "l-pass", text: "Password" }), p), err, h("div", null, btn),
      h("div", { class: "note", text: "Accounts are created by the portal admin. After 5 wrong tries an account is locked for 15 minutes." }));
    form.addEventListener("submit", async (e) => {
      e.preventDefault(); err.textContent = ""; btn.disabled = true;
      try {
        const r = await api("/api/auth/login", { method: "POST", body: { username: u.value, password: p.value } });
        S.user = r.user; S.csrf = r.csrf_token; p.value = "";
        location.hash = "#" + (S.user.role === "officer" ? "inbox" : S.user.role === "nutrition" ? "nutrition" : S.user.role === "planner" ? "regions" : "regions");
      } catch (ex) { err.textContent = ex.message; btn.disabled = false; }
    });
    v.append(h("div", { class: "secHead" }, h("h1", { text: "Officer and government sign in" })), form);
  };
  function needUser(roles) {
    if (!S.user) { location.hash = "#login"; throw new Error("Please sign in."); }
    if (roles && !roles.includes(S.user.role)) throw new Error("You do not have access to this page.");
  }

  // ---------------------------------------------------------------- analysis desk (What-If, ranking, explain, mix, plan)
  const desk = { district_id: null, current_crop: "rice", season: "kharif", soil_ec: null, soil_test_type: "ece", water_source: null, water_ec: null,
    weights: { grows: 30, pays: 50, feeds: 20 }, salt_change: 0, rain_change_pct: 0, price_change_pct: 0, cost_change_pct: 0, preset: "farmer", selected: null };
  const PRESETS = { farmer: { grows: 30, pays: 50, feeds: 20 }, nutrition: { grows: 30, pays: 30, feeds: 40 }, planner: { grows: 34, pays: 33, feeds: 33 } };

  ROUTES.desk = async (v) => {
    needUser(["officer", "planner", "nutrition", "admin"]);
    if (!desk.district_id) desk.district_id = S.user.district_id || "krishna";
    v.append(h("div", { class: "secHead" }, h("h1", { text: "Analysis desk" })));
    // v33: one picker row on top, then five tabs so only one part shows at a time.
    const TABS = [["summary", "1. Summary"], ["crops", "2. All crops"], ["whatif", "3. What if"], ["plans", "4. Plans"], ["map", "5. Map"]];
    const sec = Object.fromEntries(TABS.map(([k]) => [k, h("div", { class: "dk-sec stack", "data-tab": k })]));
    const tabBar = h("div", { class: "dk-tabs", role: "tablist", "aria-label": "Analysis sections" });
    const pickRow = h("div", { class: "dk-pick form" });
    const dsum = h("div", { class: "dsum" });
    sec.summary.append(dsum);
    const left = h("div", { class: "panel" }, h("h3", { text: "Change the land, weights and what-if" }));
    sec.whatif.append(left);
    const inner = h("div", { class: "in stack" }); left.append(inner);
    v.append(pickRow, tabBar, ...TABS.map(([k]) => sec[k]));
    function showTab(k) {
      desk.tab = k;
      tabBar.replaceChildren(...TABS.map(([id, name]) => h("button", { type: "button", role: "tab", "aria-selected": String(id === k), onclick: () => showTab(id) }, name)));
      for (const [id] of TABS) sec[id].hidden = id !== k;
      if (k === "map") showSat();
    }

    const sel = (id, opts, val, onch) => { const el = h("select", { id }); for (const [k, n] of opts) el.append(h("option", { value: k }, n)); el.value = val; el.addEventListener("change", () => onch(el.value)); return el; };
    pickRow.append(
      h("div", null, h("label", { for: "d-dist", text: "District" }), sel("d-dist", S.meta.districts.map((d) => [d.id, d.name + ", " + d.state]), desk.district_id, (x) => { desk.district_id = x; run(); })),
      h("div", null, h("label", { for: "d-cur", text: "Grows now" }), sel("d-cur", S.meta.crops.map((c) => [c.id, c.name]), desk.current_crop, (x) => { desk.current_crop = x; run(); })),
      h("div", null, h("label", { for: "d-season", text: "Season" }), sel("d-season", [["kharif", "Kharif"], ["rabi", "Rabi"]], desk.season, (x) => { desk.season = x; run(); })));
    const ec = h("input", { id: "d-ec", type: "number", min: "0", max: "80", step: "0.1", value: desk.soil_ec ?? "", placeholder: "District estimate" });
    ec.addEventListener("change", () => { desk.soil_ec = ec.value === "" ? null : Number(ec.value); run(); });
    inner.append(h("div", { class: "form two" },
      h("div", null, h("label", { for: "d-ec", text: "Soil test EC (dS/m)" }), ec),
      h("div", null, h("label", { for: "d-ectype", text: "Test type" }), sel("d-ectype", [["ece", "Saturated paste (ECe)"], ["ec12", "Soil Health Card (1:2)"]], desk.soil_test_type, (x) => { desk.soil_test_type = x; run(); }))),
      h("div", { class: "form two" },
        h("div", null, h("label", { for: "d-ws", text: "Water source" }), sel("d-ws", [["", "District default"], ["canal", "Canal"], ["borewell", "Borewell"], ["rainfed", "Rain only"]], desk.water_source || "", (x) => { desk.water_source = x || null; run(); })),
        h("label", { class: "check", for: "d-brackish" }, (() => { const c = h("input", { type: "checkbox", id: "d-brackish" }); c.checked = !!desk.brackish; c.addEventListener("change", () => { desk.brackish = c.checked; run(); }); return c; })(), h("span", { text: "Brackish or tidal creek water available" })),
        h("div", null, h("label", { for: "d-wec", text: "Water EC (dS/m)" }), (() => { const w = h("input", { id: "d-wec", type: "number", min: "0", max: "60", step: "0.1", value: desk.water_ec ?? "" }); w.addEventListener("change", () => { desk.water_ec = w.value === "" ? null : Number(w.value); run(); }); return w; })())));

    const seg = h("div", { class: "seg", role: "group", "aria-label": "Advising for" });
    const wts = h("div", { class: "stack", style: "gap:8px" });
    function drawWeights() {
      seg.replaceChildren(...Object.keys(PRESETS).map((k) => h("button", { type: "button", "aria-pressed": String(desk.preset === k), onclick: () => { desk.preset = k; desk.weights = { ...PRESETS[k] }; drawWeights(); run(); } }, k[0].toUpperCase() + k.slice(1))));
      wts.replaceChildren(...["grows", "pays", "feeds"].map((k) => {
        const r = h("input", { type: "range", min: "0", max: "100", value: String(desk.weights[k]), "aria-label": k + " weight" });
        const out = h("span", { class: "num", text: desk.weights[k] + "%" });
        r.addEventListener("input", () => (out.textContent = r.value + "%"));
        r.addEventListener("change", () => { desk.weights[k] = Number(r.value); desk.preset = null; drawWeights(); run(); });
        return h("div", { class: "wt" }, h("span", { text: k[0].toUpperCase() + k.slice(1) }), r, out);
      }));
    }
    drawWeights();
    inner.append(h("div", null, h("label", { text: "Advising for" }), seg), wts);

    const whatIf = [["salt_change", "Soil salt change (dS/m)", -4, 8, 0.5], ["rain_change_pct", "Rain change (%)", -60, 60, 5], ["price_change_pct", "Price change (%)", -40, 40, 5], ["cost_change_pct", "Cost change (%)", -30, 50, 5]];
    const wiBox = h("div", { class: "stack", style: "gap:8px" }, h("h3", { text: "What-if simulator" }));
    for (const [k, lab, mn, mx, st] of whatIf) {
      const r = h("input", { type: "range", min: String(mn), max: String(mx), step: String(st), value: String(desk[k]), "aria-label": lab });
      const out = h("span", { class: "num", text: (desk[k] > 0 ? "+" : "") + desk[k] });
      r.addEventListener("input", () => (out.textContent = (Number(r.value) > 0 ? "+" : "") + r.value));
      r.addEventListener("change", () => { desk[k] = Number(r.value); run(); });
      wiBox.append(h("div", null, h("div", { class: "note", text: lab }), h("div", { class: "slider" }, r, out)));
    }
    wiBox.append(h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => { for (const [k] of whatIf) desk[k] = 0; route(); } }, "Reset what-if"));
    inner.append(wiBox);

    const chartBox = h("div", { class: "chart wide" }); const tableBox = h("div", { class: "tbl" }); const detail = h("div", { class: "stack" });
    const salBox = h("div", { class: "disc" });
    const satEl = h("div", { class: "satmap", role: "region", "aria-label": "District from satellite" });
    const satPanel = h("div", { class: "panel" }, h("h3", { text: "District from satellite" }), h("div", { class: "in" }, satEl));
    const plansBox = h("div", { class: "stack" });
    sec.crops.append(salBox, h("div", { class: "panel" }, h("h3", { text: "Profit range per crop" }), h("div", { class: "in" }, chartBox)),
      h("div", { class: "panel" }, h("h3", { text: "All crops compared (tap a row for details)" }), h("div", { class: "in" }, tableBox)), detail);
    sec.plans.append(plansBox); sec.map.append(satPanel);
    wiBox.id = "what-if"; satPanel.id = "desk-sat";
    function drawSummary(res) {
      const d = districtById(desk.district_id), sal = res.salinity, cur = res.crops.find((c) => c.is_current);
      const shown = res.crops.filter((c) => c.in_season);
      const top = shown.filter((c) => c.label !== "NO_DATA").slice(0, 4);
      const priced = shown.filter((c) => c.profit_acre.loss_prob !== null);
      const lowRisk = priced.slice().sort((a1, b1) => a1.profit_acre.loss_prob - b1.profit_acre.loss_prob)[0];
      const protein = shown.slice().sort((a1, b1) => (b1.nutrition.protein || 0) - (a1.nutrition.protein || 0))[0];
      const cls = window.I18N.en["sal_c" + saltClass(sal.ece)];
      const fact = (label, value, note) => h("div", { class: "dfact" }, h("span", { class: "dl", text: label }), h("b", { text: value }), note ? h("span", { class: "dn", text: note }) : null);
      const pct = (x) => (x === null || x === undefined ? "–" : Math.round(x * 100) + "%");
      const recRows = top.map((c) => h("li", { class: "drec" },
        h("div", { class: "drec-main" }, h("b", { text: c.name }),
          h("div", { class: "drec-meta" }, h("span", { class: "num", text: inr(c.profit_acre.p50) + " typical/acre" }), h("span", { text: "keeps " + c.yield_kept_pct + "% at this salt" }),
            h("span", { text: "water met " + c.water_ok_pct + "%" }), h("span", { text: "loss chance " + pct(c.profit_acre.loss_prob) }))),
        h("span", { class: "lbl " + c.label, text: c.label }),
        h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => { desk.selected = c.id; showTab("crops"); showDetail(res, c); detail.scrollIntoView({ behavior: "smooth", block: "start" }); } }, "Details")));
      const insight = (title, name, note) => h("div", { class: "dins" }, h("span", { class: "dl", text: title }), h("b", { text: name }), h("span", { class: "dn", text: note }));
      const steps = [];
      if (sal.confidence !== "high") steps.push(["Collect soil tests in " + d.name.split(" (")[0] + ". The salinity used here is a " + sal.confidence + "-confidence " + (sal.source === "soil test" ? "soil test conversion" : "district estimate") + ".", "#fieldwork", "Field visits"]);
      if (cur && (cur.label === "RISKY" || cur.yield_kept_pct < 70) && top[0] && top[0].id !== cur.id) steps.push(["Farmers growing " + cur.name.toLowerCase() + " keep " + cur.yield_kept_pct + "% of the harvest at this salt. Discuss " + top[0].name + " with them.", "#inbox", "Questions"]);
      steps.push(["Publish a district notice so farmers hear the advice in their language.", "#tools", "Notices"]);
      const stressOut = h("div", { class: "stack" });
      async function stress(preset) {
        stressOut.replaceChildren(h("div", { class: "note", text: "Running 1,000 seasons before and after…" }));
        try {
          const body = { ...desk, preset }; delete body.preset_name; delete body.selected; delete body.preset_ui;
          const r = await api("/api/desk/stress", { method: "POST", body: Object.assign(body, { preset }) });
          const flips = r.rows.filter((x) => x.flipped).length;
          stressOut.replaceChildren(
            h("p", { class: "dn" }, h("b", { text: flips + " of " + r.rows.length + " crops change label. " }), preset === "cyclone" ? "Soil salt " + r.ece_before + " → " + r.ece_after + " dS/m." : preset === "price_crash" ? "All prices 25% lower." : "Season rain 30% lower."),
            h("div", { class: "tbl" }, h("table", null, h("thead", null, h("tr", null, ["Crop", "Before", "After", "Typical profit before", "After", "Harvest kept"].map((x, i) => h("th", { class: i > 2 ? "r" : null, text: x })))),
              h("tbody", null, r.rows.map((x) => h("tr", { class: x.flipped ? "hl" : null }, h("td", null, h("b", { text: x.name })),
                h("td", null, h("span", { class: "lbl " + x.before, text: x.before })), h("td", null, h("span", { class: "lbl " + x.after, text: x.after })),
                h("td", { class: "r num", text: inr(x.p50_before) }), h("td", { class: "r num", text: inr(x.p50_after) }), h("td", { class: "r num", text: x.kept_before + "% → " + x.kept_after + "%" })))))),
            h("div", { class: "note", text: "Same 1,000 simulated seasons before and after, so differences come from the shock only." }));
        } catch (e) { stressOut.replaceChildren(h("div", { class: "err", text: e.message })); }
      }
      const stressPanel = h("section", { class: "panel" }, h("h3", null, h("span", { text: "Coastal stress test" }), res.cyclone ? h("span", { class: "badge st-requested", text: "Cyclone: " + res.cyclone.category }) : null),
        h("div", { class: "in stack" }, h("div", { class: "row" },
          h("button", { class: "btn btn-p btn-s", type: "button", onclick: () => stress("cyclone") }, "Cyclone salt surge (+2.5 dS/m)"),
          h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => stress("price_crash") }, "Mandi price crash (−25%)"),
          h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => stress("weak_monsoon") }, "Weak monsoon (−30% rain)")), stressOut));
      dsum.replaceChildren(
        h("div", { class: "dsum-head" }, h("h2", { text: d.name + ", " + d.state }), h("span", { class: "note", text: (desk.season === "kharif" ? "Kharif" : "Rabi") + " · 1,000 simulated seasons per crop" })),
        h("div", { class: "dfacts" },
          fact("Soil salinity used", sal.ece + " dS/m", cls + " · " + sal.confidence + " confidence"),
          fact("Season", desk.season === "kharif" ? "Kharif" : "Rabi", "rain " + (desk.rain_change_pct ? (desk.rain_change_pct > 0 ? "+" : "") + desk.rain_change_pct + "% what-if" : "as normal")),
          fact("Water", sal.water_source === "canal" ? "Canal" : sal.water_source === "borewell" ? "Borewell" : "Rain only", desk.water_ec ? "water EC " + desk.water_ec + " dS/m" : "district default"),
          fact("Crops compared", String(shown.length), "in season")),
        h("div", { class: "dsum-grid" },
          h("section", { class: "panel" }, h("h3", { text: "Recommended crops" }), h("ul", { class: "drecs" }, recRows)),
          h("section", { class: "panel" }, h("h3", { text: "Key insights" }), h("div", { class: "in dinsights" },
            top[0] ? insight("Best choice", top[0].name, inr(top[0].profit_acre.p10) + " to " + inr(top[0].profit_acre.p90) + " per acre" + (top[0].profit_acre.better_than_now !== null ? "; better than " + (cur ? cur.name.toLowerCase() : "now") + " in " + top[0].profit_acre.better_than_now + " of 10 seasons" : "")) : null,
            lowRisk ? insight("Lowest risk", lowRisk.name, "loses money in " + pct(lowRisk.profit_acre.loss_prob) + " of seasons") : null,
            protein && protein.nutrition.protein ? insight("Most protein", protein.name, "yearly protein need of " + protein.nutrition.protein + " people per acre") : null,
            cur ? insight("Grown now", cur.name, cur.label + " · keeps " + cur.yield_kept_pct + "% at this salt") : null,
            res.freshwater ? insight("Freshwater saved (Blue-Green split)", res.freshwater.split.saved_pct + "% less than regular rice", res.freshwater.split.saved_mm + " mm, about " + res.freshwater.split.saved_lakh_l_acre + " lakh litres per acre per season; 70% salt-tolerant rice + 30% Salicornia on sea or brackish water (FAO Manual 3 crop water needs)") : null,
            res.cyclone ? insight("Cyclone hazard", res.cyclone.category, "IMD study, listed as " + res.cyclone.listed_as) : null))),
        h("div", { class: "dsum-grid3" },
          h("section", { class: "panel" }, h("h3", { text: "Soil condition" }), h("div", { class: "in" }, saltMeter(sal.ece),
            h("p", { class: "dn", text: cls + ". " + (cur ? (sal.ece <= cur.salt_limit ? "Within the limit of " + cur.name.toLowerCase() + " (" + cur.salt_limit + " dS/m)." : "Above the limit of " + cur.name.toLowerCase() + " (" + cur.salt_limit + " dS/m).") : "") + " Source: " + sal.source + "." }))),
          h("section", { class: "panel" }, h("h3", { text: "Next steps" }), h("ol", { class: "dsteps" }, steps.map(([txt, href, lab]) => h("li", null, h("span", { text: txt }), " ", h("a", { href, text: lab })))))));
      const oldStress = sec.whatif.querySelector(".stress-panel"); if (oldStress) oldStress.remove();
      stressPanel.classList.add("stress-panel"); sec.whatif.append(stressPanel);
    }
    let deskMap = null, deskMarker = null;
    async function showSat() {
      if (sec.map.hidden) return;
      const d = districtById(desk.district_id);
      try {
        if (!deskMap) { deskMap = await satMap(satEl, d.lat, d.lon, 11); }
        else { deskMap.invalidateSize(); deskMap.setView([d.lat, d.lon], 11); }
        if (deskMarker) deskMarker.remove();
        deskMarker = L.circleMarker([d.lat, d.lon], { radius: 9, color: "#F08A24", weight: 3, fillOpacity: 0.15 }).addTo(deskMap).bindTooltip(d.name);
      } catch (e) { satEl.replaceChildren(h("div", { class: "note", text: "Satellite view could not load." })); }
    }

    let seq = 0;
    async function run() {
      const my = ++seq;
      showSat();
      chartBox.style.opacity = ".5";
      const body = { ...desk }; delete body.preset; delete body.selected;
      let res;
      try { res = await api("/api/desk/evaluate", { method: "POST", body }); } catch (e) { salBox.textContent = e.message; return; }
      if (my !== seq) return;
      chartBox.style.opacity = "1";
      const sal = res.salinity;
      salBox.replaceChildren(h("b", { text: "Soil salinity used: " + sal.ece + " dS/m ± " + sal.sd }), " · " + sal.source + " · confidence " + sal.confidence + (sal.notes.length ? " · " + sal.notes.join(" ") : ""));
      const shown = res.crops.filter((c) => c.in_season);
      drawSummary(res);
      chartBox.replaceChildren(rangeChart(shown));
      const tb = h("tbody");
      for (const c of shown) {
        const p = c.profit_acre;
        tb.append(h("tr", { class: c.is_current ? "cur" : null, style: "cursor:pointer", tabindex: "0", onclick: () => { desk.selected = c.id; showDetail(res, c); }, onkeydown: (e) => { if (e.key === "Enter") { desk.selected = c.id; showDetail(res, c); } } },
          h("td", { class: "num", text: c.rank }), h("td", null, h("b", { text: c.name }), c.grown_here ? null : h("div", { class: "note", text: "rarely grown in this state" })),
          h("td", { class: "r num", text: c.yield_kept_pct + "%" }), h("td", { class: "r num", text: c.water_ok_pct + "%" }),
          h("td", { class: "r num", text: inr(p.p50) }), h("td", { class: "r num", text: p.loss_prob === null ? "–" : Math.round(p.loss_prob * 100) + "%" }),
          h("td", { class: "r num", text: p.better_than_now === null ? "–" : p.better_than_now + "/10" }),
          h("td", { class: "num", text: c.nutrition.protein ? c.nutrition.protein + " people" : "–" }),
          h("td", null, h("span", { class: "lbl " + c.label, text: c.label.replace("_", " ") })), h("td", null, h("span", { class: "conf " + c.confidence, text: c.confidence })),
          h("td", { class: "r num", text: c.score })));
      }
      tableBox.replaceChildren(h("table", null, h("thead", null, h("tr", null, ["#", "Crop", "Yield kept", "Water met", "Typical profit/acre", "Loss chance", "Better than now", "Protein for", "Label", "Confidence", "Score"].map((x, i) => h("th", { class: i >= 2 && i <= 6 || i === 10 ? "r" : null, text: x })))), tb));
      const sel = shown.find((c) => c.id === desk.selected) || shown[0];
      showDetail(res, sel);
      mixAndPlan(res);
    }

    async function showDetail(res, c) {
      detail.replaceChildren();
      const bars = h("div", { class: "chart" }, factorChart(c.explain));
      const conf = h("ul", null, c.confidence_reasons.map((r) => h("li", { text: r.factor + ": " + r.level + " (" + r.detail + ")" })));
      const sens = h("div", { class: "chart" }, h("div", { class: "note", text: "Working out which input matters most…" }));
      detail.append(h("div", { class: "panel" }, h("h3", null, h("span", { text: c.name + ": why this ranking" }), h("span", { class: "lbl " + c.label, text: c.label.replace("_", " ") })),
        h("div", { class: "in stack" }, bars,
          h("div", null, h("b", { text: "Reasons" }), h("ul", null, c.reasons.map((r) => h("li", { text: r })))),
          c.cautions.length ? h("div", null, h("b", { text: "Cautions" }), h("ul", null, c.cautions.map((r) => h("li", { text: r })))) : null,
          h("div", null, h("b", { text: "Confidence: " + c.confidence }), conf),
          c.notes.length ? h("div", { class: "note", text: c.notes.join(" ") }) : null,
          h("div", null, h("b", { text: "Which input changes the profit most" }), sens))));
      if (c.profit_acre.p50 !== null) {
        try {
          const body = { ...desk, crop_id: c.id }; delete body.preset; delete body.selected;
          const rows = await api("/api/desk/sensitivity", { method: "POST", body });
          sens.replaceChildren(tornado(rows, c.profit_acre.p50));
        } catch (e) { sens.replaceChildren(e.message); }
      } else sens.replaceChildren(h("div", { class: "note", text: "No price data for this crop." }));
    }

    async function mixAndPlan(res) {
      plansBox.replaceChildren();
      const priced = res.crops.filter((c) => c.in_season && c.profit_acre.p50 !== null);
      const a = h("select", { id: "mix-a" }), b = h("select", { id: "mix-b" });
      for (const c of priced) { a.append(h("option", { value: c.id }, c.name)); b.append(h("option", { value: c.id }, c.name)); }
      a.value = priced.find((c) => c.label === "SAFE")?.id || priced[0]?.id; b.value = priced.find((c) => c.id !== a.value && c.profit_acre.p90 > 0)?.id || priced[1]?.id;
      const share = h("input", { type: "range", min: "0", max: "100", step: "10", value: "60", "aria-label": "Share of first crop" });
      const shareOut = h("span", { class: "num", text: "60%" }); share.addEventListener("input", () => (shareOut.textContent = share.value + "%"));
      const out = h("div", { class: "stats3" });
      async function mix() {
        try {
          const body = { ...desk, crop_a: a.value, crop_b: b.value, share_a: Number(share.value) / 100 }; delete body.preset; delete body.selected;
          const r = await api("/api/desk/mix", { method: "POST", body });
          const card = (title, st, hl) => h("div", { class: "stat", style: hl ? "border-color:var(--green);background:var(--green-l)" : null }, h("span", { class: "note", text: title }), h("b", { class: "num", text: Math.round(st.loss_prob * 100) + "% loss chance" }), h("span", { class: "num", text: inr(st.p10) + " to " + inr(st.p90) }));
          out.replaceChildren(card(a.selectedOptions[0].text + " alone", r.only_a), card(b.selectedOptions[0].text + " alone", r.only_b), card(share.value + " / " + (100 - share.value) + " mix", r.mix, true));
        } catch (e) { out.replaceChildren(e.message); }
      }
      [a, b, share].forEach((el) => el.addEventListener("change", mix));
      const plan = h("div", { class: "tbl" });
      const years = h("select", { id: "plan-years" }, h("option", { value: "1" }, "1 year"), h("option", { value: "2" }, "2 years"), h("option", { value: "3", selected: true }, "3 years"));
      async function planRun() {
        try {
          const body = { ...desk, years: Number(years.value) }; delete body.preset; delete body.selected;
          const rows = await api("/api/desk/plan", { method: "POST", body });
          plan.replaceChildren(h("table", null, h("thead", null, h("tr", null, ["Kharif", "Rabi", "Total profit (typical)", "Total (bad years)", "Loss year chance", "Protein for"].map((x) => h("th", { text: x })))),
            h("tbody", null, rows.map((p) => h("tr", null, h("td", { text: p.kharif_name }), h("td", { text: p.rabi_name || "Fallow" }), h("td", { class: "num", text: inr(p.total_p50) }), h("td", { class: "num", text: inr(p.total_p10) }), h("td", { class: "num", text: Math.round(p.loss_year_prob * 100) + "%" }), h("td", { class: "num", text: p.protein_people_per_year + " people/yr" }))))));
        } catch (e) { plan.replaceChildren(e.message); }
      }
      years.addEventListener("change", planRun);
      const bgBox = h("div", { class: "stack" });
      async function bgRun() {
        try {
          const body = { ...desk }; delete body.preset; delete body.selected;
          const g = await api("/api/desk/bluegreen", { method: "POST", body });
          if (!g.applies) { bgBox.replaceChildren(h("div", { class: "note", text: "The Blue-Green pond and bund plan applies when soil salt is 8 dS/m or more, or brackish water is available. This plot: " + g.ece + " dS/m." })); return; }
          const money = (c) => (c.p50 === null ? "no market price data" : inr(c.p10) + " to " + inr(c.p90) + " per acre · " + c.label);
          bgBox.replaceChildren(
            h("ol", { class: "bg-steps" }, g.years.map((yr) => h("li", null, h("b", { text: "Year " + yr.year + ": " + yr.title }), h("p", { class: "dn", text: yr.text }),
              h("ul", null, (yr.pond ? [h("li", { text: "Seaweed + shrimp pond: income not modelled; see ICAR-CIBA facts below." })] : []).concat(yr.crops.map((c) => h("li", null, h("b", { text: c.name + " (" + c.season + "): " }), money(c)))))))),
            g.risk ? h("p", { class: "dn", text: "Risk check on the same seasons: salt-tolerant rice alone loses money in " + Math.round(g.risk.only_csr_loss * 100) + "% of years; followed by " + g.risk.second.toLowerCase() + " in rabi, " + Math.round(g.risk.both_loss * 100) + "% of years. Bad-year (1 in 10) result: " + inr(g.risk.only_csr_p10) + " vs " + inr(g.risk.both_p10) + "." }) : null,
            h("ul", { class: "pond-facts" }, g.pond.facts.map((x) => h("li", { text: x }))),
            h("div", { class: "note", text: g.salt_note + " Sources: ICAR-CIBA; NACA; engine figures at today's salt." }));
        } catch (e) { bgBox.replaceChildren(h("div", { class: "err", text: e.message })); }
      }
      plansBox.append(h("div", { class: "panel", "data-mix": "1" }, h("h3", { text: "Crop mix check" }), h("div", { class: "in stack" },
        h("div", { class: "form two" }, h("div", null, h("label", { for: "mix-a", text: "First crop" }), a), h("div", null, h("label", { for: "mix-b", text: "Second crop" }), b)),
        h("div", null, h("div", { class: "note", text: "Share of first crop" }), h("div", { class: "slider" }, share, shareOut)), out,
        h("div", { class: "note", text: "The same 1,000 seasons are used for each option, so the comparison is fair." }))));
      plansBox.append(h("div", { class: "panel", id: "plan-panel" }, h("h3", null, h("span", { text: "Multi-year crop plan" }), years), h("div", { class: "in stack" }, plan,
        h("div", { class: "note", text: "Soil salinity is kept at today's level. Year-to-year salt change is not modelled because the data is not strong enough." }))));
      plansBox.append(h("div", { class: "panel", id: "bg-plan" }, h("h3", { text: "Blue-Green transition: pond + bund, 3 years" }), h("div", { class: "in" }, bgBox)));
      mix(); planRun(); bgRun();
    }
    showTab(desk.tab || "summary");
    await run();
  };

  function rangeChart(crops) {
    const priced = crops.filter((c) => c.profit_acre.p50 !== null);
    const W = 760, rowH = 34, top = 30, left = 200, right = 20, H = top + crops.length * rowH + 40;
    const lo = Math.min(-20000, ...priced.map((c) => c.profit_acre.p10)), hi = Math.max(40000, ...priced.map((c) => c.profit_acre.p90));
    const step = 10000 * Math.ceil((hi - lo) / 60000);
    const mn = Math.floor(lo / step) * step, mx = Math.ceil(hi / step) * step;
    const X = (v) => left + (v - mn) / (mx - mn) * (W - left - right);
    const col = { SAFE: "#1E7B3A", OKAY: "#9A6200", RISKY: "#B23A26", NO_DATA: "#5B6770" };
    const g = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Profit range per crop over 1,000 simulated seasons" });
    g.append(s("text", { x: left, y: 14, "font-size": "12", fill: "#56616A" }, "Profit per acre over 1,000 seasons. Bar: 10th to 90th percentile. Circle: typical. Left of the dark line is a loss."));
    for (let v = mn; v <= mx; v += step) {
      g.append(s("line", { x1: X(v), x2: X(v), y1: top - 6, y2: top + crops.length * rowH, stroke: v === 0 ? "#56616A" : "#D5DCD8", "stroke-width": v === 0 ? 1.5 : 1, "stroke-dasharray": v === 0 ? "" : "3 3" }));
      g.append(s("text", { x: X(v), y: top + crops.length * rowH + 16, "font-size": "11", "text-anchor": "middle", fill: "#56616A" }, inrK(v)));
    }
    crops.forEach((c, i) => {
      const y = top + i * rowH + rowH / 2;
      g.append(s("text", { x: left - 10, y: y + 4, "font-size": "13", "text-anchor": "end", fill: "#1C2526", "font-weight": c.is_current ? 700 : 500 }, c.name.split(" (")[0] + (c.is_current ? " (now)" : "")));
      const p = c.profit_acre;
      if (p.p50 === null) { g.append(s("text", { x: X(0) + 6, y: y + 4, "font-size": "12", fill: "#5B6770" }, "no price data")); return; }
      const colr = col[c.label];
      g.append(s("rect", { x: X(p.p10), y: y - 7, width: Math.max(3, X(p.p90) - X(p.p10)), height: 14, rx: 7, fill: colr }));
      g.append(s("circle", { cx: X(p.p50), cy: y, r: 7, fill: "#fff", stroke: colr, "stroke-width": 2.5 }));
    });
    return g;
  }
  function factorChart(bars) {
    const W = 640, rowH = 30, left = 170, mid = left + (W - left) / 2, H = bars.length * rowH + 10;
    const g = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "How each factor pushed this crop up or down" });
    g.append(s("line", { x1: mid, x2: mid, y1: 0, y2: H, stroke: "#56616A" }));
    bars.forEach((b, i) => {
      const y = i * rowH + 6, w = Math.abs(b.impact) / 100 * (W - left) / 2;
      g.append(s("text", { x: left - 8, y: y + 14, "font-size": "13", "text-anchor": "end", fill: "#1C2526" }, b.factor));
      g.append(s("rect", { x: b.impact >= 0 ? mid : mid - w, y, width: Math.max(2, w), height: 18, rx: 3, fill: b.impact >= 0 ? "#1E7B3A" : "#B23A26" }, s("title", null, b.text)));
    });
    return g;
  }
  function tornado(rows, base) {
    const valid = rows.filter((r) => r.delta !== null);
    const W = 640, rowH = 28, left = 160, mid = left + (W - left) / 2, H = valid.length * rowH + 24;
    const maxd = Math.max(1000, ...valid.map((r) => Math.abs(r.delta)));
    const g = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Change in typical profit for each input change" });
    g.append(s("line", { x1: mid, x2: mid, y1: 0, y2: H - 18, stroke: "#56616A" }));
    valid.forEach((r, i) => {
      const y = i * rowH + 4, w = Math.abs(r.delta) / maxd * (W - left) / 2 * 0.9;
      g.append(s("text", { x: left - 8, y: y + 14, "font-size": "13", "text-anchor": "end", fill: "#1C2526" }, r.change));
      g.append(s("rect", { x: r.delta >= 0 ? mid : mid - w, y, width: Math.max(2, w), height: 18, rx: 3, fill: r.delta >= 0 ? "#1E7B3A" : "#B23A26" }));
      g.append(s("text", { x: r.delta >= 0 ? mid + w + 4 : mid - w - 4, y: y + 14, "font-size": "12", "text-anchor": r.delta >= 0 ? "start" : "end", fill: "#1C2526" }, (r.delta > 0 ? "+" : "") + inr(r.delta)));
    });
    g.append(s("text", { x: mid, y: H - 4, "font-size": "11", "text-anchor": "middle", fill: "#56616A" }, "Typical profit now " + inr(base) + " per acre"));
    return g;
  }

  // ---------------------------------------------------------------- officer inbox
  ROUTES.inbox = async (v) => {
    needUser(["officer", "admin"]);
    let status = "open";
    v.append(h("div", { class: "secHead" }, h("h1", { text: "Farmer questions" }), h("span", { class: "note", text: S.user.district_id ? districtById(S.user.district_id).name : "All districts" })));
    const tabs = h("div", { class: "tabs", role: "tablist" });
    const list = h("div", { class: "stack" }); const pane = h("div", { class: "stack" });
    v.append(tabs, h("div", { class: "grid2 wide-left" }, list, pane));
    function drawTabs() {
      tabs.replaceChildren(...[["open", "Open"], ["answered", "Answered"], ["closed", "Closed"], ["all", "All"]].map(([k, n]) =>
        h("button", { type: "button", role: "tab", "aria-selected": String(status === k), onclick: () => { status = k; drawTabs(); load(); } }, n)));
    }
    async function load() {
      list.replaceChildren(h("div", { class: "note", text: "Loading…" }));
      const rows = await api("/api/officer/questions?status=" + status);
      list.replaceChildren();
      if (!rows.length) list.append(h("div", { class: "disc", text: "No questions here." }));
      for (const q of rows) {
        const item = h("button", { type: "button", class: "q-item", style: "text-align:left;cursor:pointer", onclick: () => { list.querySelectorAll(".q-item").forEach((x) => x.classList.remove("sel")); item.classList.add("sel"); open(q.id); } },
          h("div", { class: "row" }, h("b", { text: q.ref_code }), h("span", { class: "badge " + q.status, text: q.status }), h("span", { class: "badge", text: LANG_NAMES[q.language] || q.language }), q.from_voice ? h("span", { class: "badge", text: "voice" }) : null),
          h("div", { text: q.question_text.length > 140 ? q.question_text.slice(0, 140) + "…" : q.question_text }),
          h("div", { class: "note", text: fmtDate(q.created_at) + " · " + q.phone_masked + (q.reply_count ? " · " + q.reply_count + " reply" : "") }));
        list.append(item);
      }
    }
    async function open(id) {
      pane.replaceChildren(h("div", { class: "note", text: "Loading…" }));
      const q = await api("/api/officer/questions/" + id);
      const phoneBox = h("span", { text: q.phone_masked });
      const showPhone = h("button", { class: "btn btn-o btn-s", type: "button" }, "Show number to call");
      showPhone.addEventListener("click", async () => { try { const r = await api(`/api/officer/questions/${id}/phone`, { method: "POST" }); phoneBox.textContent = r.phone; showPhone.remove(); } catch (e) { toast(e.message); } });
      const listen = h("button", { class: "btn btn-n btn-s", type: "button" }, icon("speaker", "#fff", 18), "Listen");
      listen.addEventListener("click", async () => {
        const keep = S.lang; S.lang = q.language;
        try { listen.disabled = true; const u = await prepareAudio(q.question, true); new Audio(u).play(); } catch (e) { toast("Voice is not available right now."); } finally { S.lang = keep; listen.disabled = false; }
      });
      const reply = h("textarea", { id: "reply", maxlength: "1500", placeholder: "Write or speak a short, clear reply. The farmer can hear it read aloud in " + (LANG_NAMES[q.language] || "their language") + "." });
      const dictate = dictateButton((txt) => { reply.value = (reply.value ? reply.value + " " : "") + txt; });
      const err = h("div", { class: "err", role: "alert" });
      const send = h("button", { class: "btn btn-p", type: "button" }, "Send reply");
      send.addEventListener("click", async () => {
        err.textContent = ""; if (reply.value.trim().length < 2) { err.textContent = "Write a reply first."; return; }
        send.disabled = true;
        try { await api(`/api/officer/questions/${id}/reply`, { method: "POST", body: { reply: reply.value } }); toast("Reply sent"); load(); open(id); } catch (e) { err.textContent = e.message; send.disabled = false; }
      });
      const close = h("button", { class: "btn btn-o", type: "button" }, "Close question");
      close.addEventListener("click", async () => { try { await api(`/api/officer/questions/${id}/close`, { method: "POST" }); toast("Closed"); load(); pane.replaceChildren(); } catch (e) { toast(e.message); } });
      const ctx = q.context || {};
      pane.replaceChildren(h("div", { class: "panel" }, h("h3", null, h("span", { text: q.ref_code }), h("span", { class: "badge " + q.status, text: q.status })),
        h("div", { class: "in stack" },
          h("div", { style: "font-size:18px", text: q.question }),
          h("div", { class: "row" }, listen, h("span", { class: "note", text: (LANG_NAMES[q.language] || q.language) + (q.from_voice ? " · spoken" : "") + " · " + fmtDate(q.created_at) })),
          h("div", { class: "row" }, h("b", { text: "Phone:" }), phoneBox, showPhone),
          ctx.crop ? h("div", { class: "note", text: "Context: grows " + ctx.crop + (ctx.season ? ", " + ctx.season + " season" : "") }) : null,
          q.replies.length ? h("div", { class: "stack" }, q.replies.map((r) => h("div", { class: "ok-box" }, h("b", { text: r.display_name }), h("div", { text: r.reply_text }), h("div", { class: "note", text: fmtDate(r.created_at) })))) : null,
          q.status !== "closed" ? h("div", { class: "stack" }, h("div", { class: "row" }, h("label", { for: "reply", text: "Your reply" }), dictate), reply, err, h("div", { class: "row" }, send, close)) : null,
          h("div", { class: "note", text: "Viewing the full number is recorded in the audit log." }))));
    }
    drawTabs(); await load();
  };

  // Officer voice: tap, speak (any language), the words come back as text. Stops by itself after a pause.
  function dictateButton(onText, label) {
    let busy = false;
    const b = h("button", { class: "btn btn-o btn-s dict", type: "button" }, icon("mic", "#1B6B34", 18), label || "Speak");
    b.addEventListener("click", async () => {
      if (busy) { Voice.stop(); return; }
      if (!Voice.supported()) { toast("Voice is not available in this browser."); return; }
      try {
        await Voice.start(async (blob, heard) => {
          b.classList.remove("btn-r"); b.lastChild.textContent = "Understanding…";
          try { if (heard) { const r = await Voice.transcribe(blob, "unknown"); if (r.transcript) await onText(r.transcript); } }
          catch (e) { toast(e.message); }
          busy = false; b.lastChild.textContent = label || "Speak";
        }, { auto: true });
        busy = true; b.classList.add("btn-r"); b.lastChild.textContent = "Listening… tap to stop";
      } catch (e) { toast("Microphone is blocked."); }
    });
    b.replaceChildren(icon("mic", "#1B6B34", 18), document.createTextNode(label || "Speak"));
    return b;
  }

  const ST_LABEL = { requested: "Requested", visit_scheduled: "Field visit fixed", sample_collected: "Sample taken", results_ready: "Results sent", closed: "Closed", visit_on: "Visit" };
  ROUTES.fieldwork = async (v) => {
    needUser(["officer", "admin"]);
    let filter = "active";
    v.append(h("div", { class: "secHead" }, h("h1", { text: "Field visits and soil tests" }), h("span", { class: "note", text: S.user.district_id ? districtById(S.user.district_id).name : "All districts" })));
    const tabs = h("div", { class: "tabs", role: "tablist" });
    const list = h("div", { class: "stack" }), pane = h("div", { class: "stack" });
    v.append(tabs, h("div", { class: "grid2 wide-left" }, list, pane));
    let counts = {};
    function drawTabs() {
      const active = (counts.requested || 0) + (counts.visit_scheduled || 0) + (counts.sample_collected || 0);
      tabs.replaceChildren(...[["active", "To do", active], ["requested", "Requested", counts.requested], ["visit_scheduled", "Visit fixed", counts.visit_scheduled],
        ["sample_collected", "Sample taken", counts.sample_collected], ["results_ready", "Results sent", counts.results_ready], ["all", "All", null]].map(([k, n, c]) =>
        h("button", { type: "button", role: "tab", "aria-selected": String(filter === k), onclick: () => { filter = k; drawTabs(); load(); } }, n, c != null ? h("span", { class: "tab-n", text: String(c || 0) }) : null)));
    }
    async function load(keepId) {
      list.replaceChildren(h("div", { class: "note", text: "Loading…" }));
      const r = await api("/api/officer/soil?status=" + filter);
      counts = r.counts; drawTabs();
      list.replaceChildren();
      if (!r.items.length) list.append(h("div", { class: "disc", text: "No soil test requests here." }));
      for (const it of r.items) {
        const item = h("button", { type: "button", class: "q-item" + (it.id === keepId ? " sel" : ""), style: "text-align:left;cursor:pointer", onclick: () => { list.querySelectorAll(".q-item").forEach((x) => x.classList.remove("sel")); item.classList.add("sel"); open(it); } },
          h("div", { class: "row" }, h("b", { text: it.ref_code }), h("span", { class: "badge st-" + it.status, text: ST_LABEL[it.status] }), h("span", { class: "badge", text: LANG_NAMES[it.language] || it.language })),
          h("div", { text: [it.village, districtById(it.district_id).name, it.crop ? cropName(it.crop) : null, it.season].filter(Boolean).join(" · ") }),
          h("div", { class: "note", text: fmtDate(it.created_at) + " · " + it.phone_masked + (it.visit_date ? " · visit " + it.visit_date : "") }));
        list.append(item);
        if (it.id === keepId) open(it);
      }
    }
    function open(it) {
      const phoneBox = h("span", { text: it.phone_masked });
      const showPhone = h("button", { class: "btn btn-o btn-s", type: "button" }, "Show number to call");
      showPhone.addEventListener("click", async () => { try { const r = await api(`/api/officer/soil/${it.id}/phone`, { method: "POST" }); phoneBox.textContent = r.phone; showPhone.remove(); } catch (e) { toast(e.message); } });
      const err = h("div", { class: "err", role: "alert" });
      async function stage(status, extra) {
        err.textContent = "";
        try { await api(`/api/officer/soil/${it.id}/stage`, { method: "POST", body: Object.assign({ status }, extra || {}) }); toast(ST_LABEL[status]); load(it.id); }
        catch (e) { err.textContent = e.message; }
      }
      const actions = h("div", { class: "stack" });
      if (it.status === "requested" || it.status === "visit_scheduled") {
        const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
        const date = h("input", { type: "date", id: "fv-date", value: it.visit_date || tomorrow, min: new Date().toISOString().slice(0, 10) });
        actions.append(h("div", { class: "fw-step" }, h("b", { text: "1. Fix the field visit" }),
          h("div", { class: "row" }, h("label", { class: "sr", for: "fv-date", text: "Visit date" }), date,
            h("button", { class: "btn btn-p", type: "button", onclick: () => stage("visit_scheduled", { visit_date: date.value }) }, it.status === "visit_scheduled" ? "Change date" : "Fix visit"))));
      }
      if (it.status === "visit_scheduled") {
        actions.append(h("div", { class: "fw-step" }, h("b", { text: "2. After the visit" }),
          h("div", null, h("button", { class: "btn btn-p", type: "button", onclick: () => stage("sample_collected") }, "Soil sample taken, sent to lab"))));
      }
      if (it.status === "sample_collected" || it.status === "results_ready") actions.append(resultsForm(it, () => load(it.id)));
      const salt = { yes: "Sees salt signs", no: "No salt signs", unsure: "Not sure about salt", card: "Has a Soil Health Card" }[it.salt_signs] || "Not asked";
      pane.replaceChildren(h("div", { class: "panel" }, h("h3", null, h("span", { text: it.ref_code }), h("span", { class: "badge st-" + it.status, text: ST_LABEL[it.status] })),
        h("div", { class: "in stack" },
          h("dl", { class: "kv" },
            h("dt", { text: "Village" }), h("dd", { text: (it.village || "Not given") + " · " + districtById(it.district_id).name }),
            h("dt", { text: "Crop" }), h("dd", { text: it.crop ? cropName(it.crop) + (it.season ? ", " + it.season : "") : "Not given" }),
            h("dt", { text: "Salt" }), h("dd", { text: salt }),
            h("dt", { text: "Language" }), h("dd", { text: LANG_NAMES[it.language] || it.language })),
          h("div", { class: "row" }, h("b", { text: "Phone:" }), phoneBox, showPhone),
          soilTimeline(it, (k) => ST_LABEL[k]),
          actions, err,
          it.status !== "closed" && it.status !== "requested" ? h("div", null, h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => stage("closed") }, "Close request")) : null,
          h("div", { class: "note", text: "Viewing the full number is recorded in the audit log." }))));
    }
    function resultsForm(it, done) {
      const vals = Object.assign({}, it.results || {});
      const inputs = {};
      let source = it.result_source || "typed";
      const method = h("select", { id: "r-method" }, h("option", { value: "1:2" }, "1:2 extract (Soil Health Card)"), h("option", { value: "paste" }, "Saturated paste (ECe)"));
      method.value = vals.ec_method || "1:2";
      const live = h("div", { class: "salt-live", role: "status" });
      function showLive() {
        const ec = Number(inputs.ec.value);
        if (!inputs.ec.value || isNaN(ec)) { live.textContent = ""; return; }
        const ece = method.value === "paste" ? ec : ec * 2.2;
        live.replaceChildren(h("b", { text: "ECe " + ece.toFixed(1) + " dS/m" }), " · " + window.I18N.en["sal_c" + saltClass(ece)]);
      }
      const grid = h("div", { class: "soilgrid" }, SOIL_FIELDS.map(([k, label, unit]) => {
        const inp = inputs[k] = h("input", { id: "r-" + k, type: "number", step: "any", inputmode: "decimal", value: vals[k] ?? "" });
        inp.addEventListener("input", showLive);
        return h("div", null, h("label", { for: "r-" + k, text: label + (unit ? " (" + unit + ")" : "") }), inp);
      }));
      method.addEventListener("change", showLive);
      function fill(v, src) {
        source = src;
        for (const [k] of SOIL_FIELDS) if (v[k] != null) { inputs[k].value = v[k]; inputs[k].classList.remove("filled"); void inputs[k].offsetWidth; inputs[k].classList.add("filled"); }
        if (v.ec_method) method.value = v.ec_method;
        showLive();
      }
      const note = h("textarea", { id: "r-note", maxlength: "1500", placeholder: "Advice for the farmer, for example: apply gypsum before sowing, grow CSR 27 rice." });
      note.value = it.officer_note || "";
      const status = h("div", { class: "note", role: "status" });
      const speak = dictateButton(async (txt) => {
        status.textContent = "Heard: " + txt;
        const r = await api("/api/officer/soil/spoken", { method: "POST", body: { transcript: txt } });
        const n = Object.keys(r.values).filter((k) => k !== "village" && k !== "sample_date").length;
        if (!n) { status.textContent = "Heard: " + txt + " · no values found, try again"; return; }
        fill(r.values, "voice");
      }, "Speak results");
      const upload = h("button", { class: "btn btn-o btn-s", type: "button", onclick: () => pickFile(async (file) => {
        status.textContent = "Reading the card…";
        try { const r = await readCard(file, "/api/officer/soil/read-card"); fill(r.values, "card"); status.textContent = "Card read. Check the values, then send."; }
        catch (e) { status.textContent = e.message; }
      }) }, icon("camera", "#1B6B34", 18), "Upload card");
      const noteMic = dictateButton((txt) => { note.value = (note.value ? note.value + " " : "") + txt; }, "Speak advice");
      const err = h("div", { class: "err", role: "alert" });
      const send = h("button", { class: "btn btn-p", type: "button" }, it.status === "results_ready" ? "Update results" : "Send results to farmer");
      send.addEventListener("click", async () => {
        err.textContent = "";
        const out = {}; for (const [k] of SOIL_FIELDS) if (inputs[k].value !== "") out[k] = Number(inputs[k].value);
        out.ec_method = method.value;
        if (out.ec == null) { err.textContent = "Enter at least the soil EC."; inputs.ec.focus(); return; }
        send.disabled = true;
        try { await api(`/api/officer/soil/${it.id}/results`, { method: "POST", body: { values: out, source, note: note.value || null } }); toast("Results sent to " + it.ref_code); done(); }
        catch (e) { err.textContent = e.message; send.disabled = false; }
      });
      setTimeout(showLive, 0);
      return h("div", { class: "fw-step" }, h("b", { text: it.status === "results_ready" ? "Results sent to the farmer" : "3. Enter the lab results" }),
        h("div", { class: "row" }, speak, upload), status,
        h("div", null, h("label", { for: "r-method", text: "EC measured in" }), method), grid, live,
        h("div", { class: "row" }, h("label", { for: "r-note", text: "Advice for the farmer" }), noteMic), note, err, h("div", null, send));
    }
    drawTabs(); await load();
  };

  // ---------------------------------------------------------------- officer tools: advisories, visits, feedback
  ROUTES.tools = async (v) => {
    needUser(["officer", "planner", "admin"]);
    v.append(h("div", { class: "secHead" }, h("h1", { text: "Notices, visits and feedback" })));
    const advList = h("div", { class: "stack" }), visList = h("div", { class: "tbl" }), fbList = h("div", { class: "tbl" });
    // advisories
    const dSel = h("select", { id: "a-dist" }); for (const d of S.meta.districts) if (S.user.role !== "officer" || d.id === S.user.district_id) dSel.append(h("option", { value: d.id }, d.name));
    const title = h("input", { id: "a-title", type: "text", maxlength: "120" }), body = h("textarea", { id: "a-body", maxlength: "1000" });
    const days = h("input", { id: "a-days", type: "number", min: "1", max: "180", value: "30" });
    const aErr = h("div", { class: "err", role: "alert" });
    const aForm = h("form", { class: "form", novalidate: true },
      h("div", { class: "form two" }, h("div", null, h("label", { for: "a-dist", text: "District" }), dSel), h("div", null, h("label", { for: "a-days", text: "Show for (days)" }), days)),
      h("div", null, h("label", { for: "a-title", text: "Title" }), title), h("div", null, h("label", { for: "a-body", text: "Notice" }), body), aErr,
      h("div", null, h("button", { class: "btn btn-p", type: "submit" }, "Publish notice")));
    aForm.addEventListener("submit", async (e) => {
      e.preventDefault(); aErr.textContent = "";
      try { await api("/api/officer/advisories", { method: "POST", body: { district_id: dSel.value, title: title.value, body: body.value, days_valid: Number(days.value) } }); title.value = ""; body.value = ""; toast("Notice published"); loadAdv(); }
      catch (ex) { aErr.textContent = ex.message; }
    });
    async function loadAdv() {
      const rows = await api("/api/officer/advisories");
      advList.replaceChildren(...(rows.length ? rows.map((r) => h("div", { class: "q-item" }, h("div", { class: "row" }, h("b", { text: r.title }), h("span", { class: "badge", text: districtById(r.district_id).name }), h("span", { class: "badge", text: r.active && r.expires_at > Date.now() / 1000 ? "live" : "ended" })),
        h("div", { text: r.body }), r.active ? h("div", null, h("button", { class: "btn btn-r btn-s", type: "button", onclick: async () => { try { await api(`/api/officer/advisories/${r.id}/remove`, { method: "POST" }); loadAdv(); } catch (e) { toast(e.message); } } }, "Remove")) : null)) : [h("div", { class: "note", text: "No notices yet." })]));
    }
    // visits
    const village = h("input", { id: "v-village", type: "text", maxlength: "80" });
    const vCrop = h("select", { id: "v-crop" }); for (const c of S.meta.crops) vCrop.append(h("option", { value: c.id }, c.name));
    const vCount = h("input", { id: "v-count", type: "number", min: "1", max: "500", value: "1" });
    const vDate = h("input", { id: "v-date", type: "date", value: new Date().toISOString().slice(0, 10) });
    const vNotes = h("input", { id: "v-notes", type: "text", maxlength: "500" });
    const vErr = h("div", { class: "err", role: "alert" });
    const vForm = h("form", { class: "form", novalidate: true },
      h("div", { class: "form two" }, h("div", null, h("label", { for: "v-village", text: "Village" }), village), h("div", null, h("label", { for: "v-date", text: "Date" }), vDate),
        h("div", null, h("label", { for: "v-crop", text: "Crop advised" }), vCrop), h("div", null, h("label", { for: "v-count", text: "Farmers met" }), vCount)),
      h("div", null, h("label", { for: "v-notes", text: "Notes" }), vNotes), vErr, h("div", null, h("button", { class: "btn btn-p", type: "submit" }, "Log visit")));
    vForm.addEventListener("submit", async (e) => {
      e.preventDefault(); vErr.textContent = "";
      try { await api("/api/officer/visits", { method: "POST", body: { village: village.value, crop_advised: vCrop.value, farmers_count: Number(vCount.value), notes: vNotes.value || null, visit_date: vDate.value } }); village.value = ""; vNotes.value = ""; toast("Visit logged"); loadVis(); }
      catch (ex) { vErr.textContent = ex.message; }
    });
    async function loadVis() {
      const rows = await api("/api/officer/visits");
      visList.replaceChildren(h("table", null, h("thead", null, h("tr", null, ["Date", "District", "Village", "Crop advised", "Farmers", "Notes"].map((x) => h("th", { text: x })))),
        h("tbody", null, rows.length ? rows.map((r) => h("tr", null, h("td", { text: r.visit_date }), h("td", { text: districtById(r.district_id).name }), h("td", { text: r.village }), h("td", { text: r.crop_advised }), h("td", { class: "num", text: r.farmers_count }), h("td", { text: r.notes || "" }))) : h("tr", null, h("td", { colspan: "6", text: "No visits logged yet." })))));
    }
    async function loadFb() {
      const rows = await api("/api/officer/feedback");
      fbList.replaceChildren(h("table", null, h("thead", null, h("tr", null, ["Reported", "District", "Crop", "Season", "Actual q/acre", "Predicted q/acre", "Problems", "Status", ""].map((x) => h("th", { text: x })))),
        h("tbody", null, rows.length ? rows.map((r) => h("tr", null, h("td", { text: fmtDate(r.created_at) }), h("td", { text: districtById(r.district_id).name }), h("td", { text: r.crop_id }), h("td", { text: r.season + " " + r.year }),
          h("td", { class: "num", text: r.yield_q_acre ?? "–" }), h("td", { class: "num", text: r.predicted_q_acre ?? "–" }), h("td", { text: (r.problems || "").replace(/_/g, " ").replace(/,/g, ", ") }), h("td", null, h("span", { class: "badge", text: r.status })),
          h("td", null, S.user.role === "officer" && r.status === "reported" ? h("span", { class: "row" },
            h("button", { class: "btn btn-p btn-s", type: "button", onclick: async () => { try { await api(`/api/officer/feedback/${r.id}/verify`, { method: "POST", body: { status: "verified" } }); loadFb(); } catch (e) { toast(e.message); } } }, "Verify"),
            h("button", { class: "btn btn-r btn-s", type: "button", onclick: async () => { try { await api(`/api/officer/feedback/${r.id}/verify`, { method: "POST", body: { status: "rejected" } }); loadFb(); } catch (e) { toast(e.message); } } }, "Reject")) : null))) :
          h("tr", null, h("td", { colspan: "9", text: "No harvest reports yet. Farmers can report from the Report harvest page." })))));
    }
    v.append(h("div", { class: "stack" },
      h("div", { class: "panel" }, h("h3", { text: "District notices (shown to farmers, can be heard aloud)" }), h("div", { class: "in stack" }, aForm, advList)),
      S.user.role === "officer" ? h("div", { class: "panel" }, h("h3", { text: "Field visit log" }), h("div", { class: "in stack" }, vForm, visList)) : h("div", { class: "panel" }, h("h3", { text: "Field visits" }), h("div", { class: "in" }, visList)),
      h("div", { class: "panel" }, h("h3", { text: "Harvest reports from farmers (ground validation)" }), h("div", { class: "in" }, fbList))));
    await Promise.all([loadAdv(), loadVis(), loadFb()]);
  };

  // ---------------------------------------------------------------- planner
  ROUTES.planner = async (v) => {
    needUser(["planner", "admin"]);
    let season = S.meta.season_now;
    v.append(h("div", { class: "secHead" }, h("h1", { text: "District planner" })));
    const segBox = h("div", { class: "seg", style: "max-width:320px" });
    const mapEl = h("div", { id: "map", role: "region", "aria-label": "Map of demo districts" });
    const legend = h("div", { class: "legend" }, h("span", null, h("i", { style: "background:#1E7B3A" }), "Best crop is safe"), h("span", null, h("i", { style: "background:#9A6200" }), "Okay"), h("span", null, h("i", { style: "background:#B23A26" }), "Risky"), h("span", { text: "Circle size: estimated soil salinity" }));
    const table = h("div", { class: "tbl" }), conf = h("div", { class: "tbl" }), act = h("div", { class: "tbl" }), val = h("div", { class: "tbl" });
    const seedOut = h("div", { class: "note" });
    const seedCrop = h("select", { id: "sd-crop" }); for (const c of S.meta.crops) seedCrop.append(h("option", { value: c.id }, c.name));
    const seedArea = h("input", { id: "sd-area", type: "number", min: "1", max: "1000000", value: "1000" });
    const seedBtn = h("button", { class: "btn btn-o btn-s", type: "button" }, "Work out seed need");
    seedBtn.addEventListener("click", async () => { try { const r = await api(`/api/planner/seed-demand?crop_id=${encodeURIComponent(seedCrop.value)}&area_ha=${Number(seedArea.value)}`); seedOut.textContent = r.seed_tonnes === null ? "No seed rate data for this crop." : `${r.seed_tonnes} tonnes of seed for ${r.area_ha} ha (at ${r.seed_rate_kg_ha} kg/ha, typical ICAR seed rate).`; } catch (e) { seedOut.textContent = e.message; } });
    // v33: season on top, then five tabs so only one part shows at a time.
    const PT = [["map", "1. Map"], ["best", "2. Best crop per district"], ["soil", "3. Soil tests"], ["seed", "4. Seed and activity"], ["check", "5. Check results"]];
    const psec = Object.fromEntries(PT.map(([k]) => [k, h("div", { class: "dk-sec stack" })]));
    const ptabs = h("div", { class: "dk-tabs", role: "tablist", "aria-label": "Planner sections" });
    psec.map.append(h("div", { class: "panel" }, h("h3", { text: "Best crop and salinity by district" }), h("div", { class: "in stack" }, mapEl, legend)));
    psec.best.append(h("div", { class: "panel" }, h("h3", { text: "Best crop to promote and income gain" }), h("div", { class: "in" }, table)));
    psec.soil.append(h("div", { class: "panel" }, h("h3", { text: "Where to test soil first" }), h("div", { class: "in stack" }, conf, h("div", { class: "note", text: "Priority = salinity spread ÷ salinity estimate. Wide spread means the district average hides very different fields." }))));
    psec.seed.append(h("div", { class: "grid2" },
      h("div", { class: "panel" }, h("h3", { text: "Seed demand" }), h("div", { class: "in stack" }, h("div", null, h("label", { for: "sd-crop", text: "Crop" }), seedCrop), h("div", null, h("label", { for: "sd-area", text: "Area (ha)" }), seedArea), seedBtn, seedOut)),
      h("div", { class: "panel" }, h("h3", { text: "Farmer contact activity" }), h("div", { class: "in" }, act))));
    psec.check.append(h("div", { class: "panel" }, h("h3", { text: "Predicted vs actual harvest (verified farmer reports)" }), h("div", { class: "in" }, val)));
    let map = null, layer = null;
    function pShow(k) {
      S.plannerTab = k;
      ptabs.replaceChildren(...PT.map(([id, name]) => h("button", { type: "button", role: "tab", "aria-selected": String(id === k), onclick: () => pShow(id) }, name)));
      for (const [id] of PT) psec[id].hidden = id !== k;
      if (k === "map" && map) setTimeout(() => map.invalidateSize(), 30);
    }
    v.append(h("div", { class: "row" }, h("b", { text: "Season" }), segBox), ptabs, ...PT.map(([k]) => psec[k]));
    pShow(S.plannerTab || "map");
    try { map = await satMap(mapEl, 18.5, 80, 5); } catch (e) { mapEl.replaceChildren(h("div", { class: "note", style: "padding:12px", text: "Map could not load." })); }
    async function load() {
      segBox.replaceChildren(...[["kharif", "Kharif"], ["rabi", "Rabi"]].map(([k, n]) => h("button", { type: "button", "aria-pressed": String(season === k), onclick: () => { season = k; load(); } }, n)));
      const rows = await api("/api/planner/summary?season=" + season);
      const col = { SAFE: "#1E7B3A", OKAY: "#9A6200", RISKY: "#B23A26" };
      if (map) {
        if (layer) layer.remove();
        layer = L.layerGroup().addTo(map);
        for (const r of rows) {
          const m = L.circleMarker([r.lat, r.lon], { radius: 8 + r.salinity_ece * 1.6, color: col[r.best_label] || "#5B6770", weight: 2, fillOpacity: 0.35 }).addTo(layer);
          const pop = h("div", null, h("b", { text: r.name }), h("div", { text: "Best crop: " + (r.best_name || "none") + " (" + (r.best_label || "-") + ")" }), h("div", { text: "Salinity about " + r.salinity_ece + " ± " + r.salinity_sd + " dS/m" }), h("div", { text: "Gain over rice: " + (r.gain_vs_rice_per_acre === null ? "–" : inr(r.gain_vs_rice_per_acre) + " per acre") }));
          m.bindPopup(pop); m.bindTooltip(r.name);
        }
      }
      table.replaceChildren(h("table", null, h("thead", null, h("tr", null, ["District", "Best crop", "Label", "Typical profit/acre", "Gain over rice/acre", "Income gain per 1,000 ha"].map((x) => h("th", { text: x })))),
        h("tbody", null, rows.map((r) => h("tr", null, h("td", null, h("b", { text: r.name }), h("div", { class: "note", text: r.state })), h("td", { text: r.best_name || "–" }), h("td", null, r.best_label ? h("span", { class: "lbl " + r.best_label, text: r.best_label }) : "–"),
          h("td", { class: "num", text: inr(r.best_p50) }), h("td", { class: "num", text: r.gain_vs_rice_per_acre === null ? "–" : inr(r.gain_vs_rice_per_acre) }), h("td", { class: "num", text: r.income_gain_lakh_per_1000_ha === null ? "–" : "₹" + r.income_gain_lakh_per_1000_ha + " lakh" }))))));
      const byPrio = rows.slice().sort((a, b) => a.soil_test_rank - b.soil_test_rank);
      conf.replaceChildren(h("table", null, h("thead", null, h("tr", null, ["Soil test priority", "District", "Salinity estimate (dS/m)", "Data confidence", "Why"].map((x) => h("th", { text: x })))),
        h("tbody", null, byPrio.map((r) => h("tr", null, h("td", { class: "num", text: "#" + r.soil_test_rank }), h("td", { text: r.name }), h("td", { class: "num", text: r.salinity_ece + " ± " + r.salinity_sd }), h("td", null, h("span", { class: "conf " + (r.salinity_confidence === "high" ? "High" : r.salinity_confidence === "medium" ? "Medium" : "Low"), text: r.salinity_confidence })), h("td", { text: districtById(r.district).salinity.note }))))));
      try {
        const a = await api("/api/planner/activity");
        act.replaceChildren(h("table", null, h("thead", null, h("tr", null, ["District", "Questions", "Open", "Visits", "Farmers met"].map((x) => h("th", { text: x })))), h("tbody", null, a.map((r) => h("tr", null, h("td", { text: districtById(r.district_id).name }), h("td", { class: "num", text: r.questions || 0 }), h("td", { class: "num", text: r.open || 0 }), h("td", { class: "num", text: r.visits || 0 }), h("td", { class: "num", text: r.farmers || 0 }))))));
        const vr = await api("/api/planner/validation");
        val.replaceChildren(vr.length ? h("table", null, h("thead", null, h("tr", null, ["District", "Crop", "Reports", "Actual q/acre", "Predicted q/acre", "Error"].map((x) => h("th", { text: x })))), h("tbody", null, vr.map((r) => h("tr", null, h("td", { text: districtById(r.district_id).name }), h("td", { text: r.crop_id }), h("td", { class: "num", text: r.reports }), h("td", { class: "num", text: r.actual.toFixed(1) }), h("td", { class: "num", text: r.predicted ? r.predicted.toFixed(1) : "–" }), h("td", { class: "num", text: r.error_pct === undefined ? "–" : r.error_pct + "%" })))))
          : h("div", { class: "note", text: "No verified harvest reports yet. When officers verify farmer reports, predicted and actual harvests are compared here." }));
      } catch (e) { /* planner-only sections */ }
    }
    await load();
    setTimeout(() => map && map.invalidateSize(), 50);
  };

  const SAT_URL = "/tiles/sat/{z}/{x}/{y}.jpg"; // cached on our server in India
  const SAT_ATTR = "Sentinel-2 cloudless 2021 © EOX, modified Copernicus Sentinel data";
  async function satMap(el, lat, lon, zoom, opts) {
    opts = opts || {};
    await loadLeaflet();
    const map = L.map(el, { scrollWheelZoom: false, zoomControl: true }).setView([lat, lon], zoom);
    map.attributionControl.setPrefix(false);
    const sat = L.tileLayer(SAT_URL, { maxNativeZoom: 14, maxZoom: 16, attribution: SAT_ATTR, keepBuffer: 4, updateWhenZooming: false });
    const streets = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 16, attribution: "© OpenStreetMap contributors" });
    (opts.start === "map" ? streets : sat).addTo(map);
    const overlays = {};
    if (opts.salt) {
      map.saltLayer = L.tileLayer("/tiles/salt/{z}/{x}/{y}.png", { minZoom: 3, maxNativeZoom: 12, maxZoom: 16, opacity: 0.9, attribution: "Salt-affected soils © NRSC/ISRO, Bhuvan" }).addTo(map);
      overlays["Salt-affected soils (NRSC)"] = map.saltLayer;
    }
    L.control.layers({ [t("satellite")]: sat, [t("map")]: streets }, overlays, { collapsed: false, position: "topright" }).addTo(map);
    L.control.scale({ metric: true, imperial: false }).addTo(map);
    if (opts.marker) L.circleMarker([lat, lon], { radius: 9, color: "#F08A24", weight: 3, fillOpacity: 0.15 }).addTo(map);
    setTimeout(() => map.invalidateSize(), 60);
    return map;
  }

  function loadLeaflet() {
    if (window.L) return Promise.resolve();
    if (loadLeaflet.p) return loadLeaflet.p;
    const css = document.createElement("link"); css.rel = "stylesheet"; css.href = "/static/vendor/leaflet/leaflet.css"; document.head.append(css);
    loadLeaflet.p = new Promise((ok, bad) => { const sc = document.createElement("script"); sc.src = "/static/vendor/leaflet/leaflet.js"; sc.onload = ok; sc.onerror = bad; document.head.append(sc); });
    return loadLeaflet.p;
  }


  // ---------------------------------------------------------------- regional overview: India > State > District > Village
  const RG = { level: "india", state: null, district: null, season: null };
  const kha = (v) => (v >= 1000 ? (v / 1000).toFixed(2) + " M ha" : Math.round(v).toLocaleString("en-IN") + " thousand ha");
  const PRIO = { High: "RISKY", Medium: "OKAY", Low: "SAFE" };

  ROUTES.regions = async (v) => {
    needUser(["officer", "planner", "nutrition", "admin"]);
    if (!RG.season) RG.season = S.meta.season_now;
    const crumbs = h("nav", { class: "drill", "aria-label": "Region level" });
    const seg = h("div", { class: "seg", style: "max-width:240px" });
    const body = h("div", { class: "stack" });
    v.append(h("div", { class: "secHead" }, h("h1", { text: "Regional overview" }), seg), crumbs, body);

    function go(level, extra) { Object.assign(RG, { level }, extra || {}); draw(); }
    function drawCrumbs(stateName, districtName) {
      const parts = [["india", "India"]];
      if (RG.state) parts.push(["state", stateName || RG.state]);
      if (RG.district) parts.push(["district", districtName || RG.district]);
      if (RG.level === "village") parts.push(["village", "Village"]);
      crumbs.replaceChildren(...parts.map(([lvl, name], i) => {
        const last = i === parts.length - 1;
        const el = last ? h("span", { class: "on", "aria-current": "page", text: name })
          : h("button", { type: "button", onclick: () => go(lvl, lvl === "india" ? { state: null, district: null } : lvl === "state" ? { district: null } : {}) }, name);
        return i ? [h("span", { class: "sep", "aria-hidden": "true", text: "›" }), el] : [el];
      }).flat());
    }
    function drawSeason() {
      seg.replaceChildren(...[["kharif", "Kharif"], ["rabi", "Rabi"]].map(([k, n]) => h("button", { type: "button", "aria-pressed": String(RG.season === k), onclick: () => { RG.season = k; drawSeason(); draw(); } }, n)));
    }
    async function draw() {
      body.replaceChildren(h("div", { class: "skel" }));
      try {
        if (RG.level === "india") await drawIndia();
        else if (RG.level === "state") await drawState();
        else if (RG.level === "district") await drawDistrict();
        else await drawVillage();
      } catch (e) { body.replaceChildren(h("div", { class: "disc", text: e.message })); }
    }

    const LAYERS = {
      salt: ["Salt-affected soils (NRSC map)", "Official mapped salt-affected soil polygons from NRSC/ISRO (Bhuvan layer CSALTALAND). Colours are the classes as published by NRSC; see the legend. Survey mapping, not a model; mapping year and scale vary by area."],
      saline: ["Saline land, state totals", "One figure per state (thousand ha), shown at the state's centre. NRSA and Associates (1996) via Kumar and Sharma (2020). No georeferenced saline map below state level is used here."],
      sodic: ["Sodic land, state totals", "One figure per state (thousand ha), shown at the state's centre. NRSA and Associates (1996) via Kumar and Sharma (2020). No georeferenced sodic map is available to this portal."],
      underused: ["Underused farmland, state totals", "Current fallow + other fallow + cultivable waste land, thousand ha. Agricultural Statistics at a Glance 2024-25, Table 4.5 (2022-23)."],
      tests: ["Soil tests and pending inspections", "Soil test requests recorded in this portal: results sent and still pending (requested, visit fixed or sample at the lab). National Soil Health Card records are not connected."],
      crops: ["Crop opportunity (model)", "Best in-season crop from this portal's model for each covered district. Model output, not a measurement."],
      priority: ["Field intervention priority (model)", "Model ranking for covered districts: 50% salinity severity, 30% agricultural dependence of the state, 20% pending soil tests and questions. Weights are this portal's choice."],
    };
    async function drawIndia() {
      drawCrumbs();
      const [d, m, plan] = await Promise.all([api("/api/regions/india"), api("/api/regions/schemes?season=" + RG.season), api("/api/regions/planning?season=" + RG.season)]);
      RG.layer = RG.layer || "salt";
      const mapEl = h("div", { id: "map", role: "region", "aria-label": "Salt-affected land map of India" });
      const legend = h("div", { class: "map-legend" });
      const layerSel = h("select", { id: "rg-layer", "aria-label": "Map layer" }, Object.entries(LAYERS).map(([k, [name]]) => h("option", { value: k, selected: RG.layer === k ? true : null }, name)));
      const reset = h("button", { class: "btn btn-o btn-s", type: "button" }, "Reset to India");
      // state table with sorting and the last opened state highlighted
      let sortKey = RG.sortKey || "total";
      const tb = h("tbody");
      const sorters = { total: (s1) => -s1.salt_kha.total, share: (s1) => -s1.salt_share_of_area_pct, sodic: (s1) => -s1.salt_kha.sodic, underused: (s1) => -s1.underused.kha };
      function drawTable() {
        const rows = d.states.slice().sort((a1, b1) => sorters[sortKey](a1) - sorters[sortKey](b1));
        tb.replaceChildren(...rows.map((st) => h("tr", { tabindex: "0", class: RG.lastState === st.code ? "hl" : null, style: "cursor:pointer", onclick: () => { RG.lastState = st.code; go("state", { state: st.code }); }, onkeydown: (e) => e.key === "Enter" && go("state", { state: st.code }) },
          h("td", null, h("b", { text: st.name }), st.covered_districts ? h("div", { class: "note", text: st.covered_districts + " district" + (st.covered_districts > 1 ? "s" : "") + " with crop detail" }) : null),
          h("td", { class: "r num", text: Math.round(st.salt_kha.saline).toLocaleString("en-IN") }), h("td", { class: "r num", text: Math.round(st.salt_kha.sodic).toLocaleString("en-IN") }),
          h("td", { class: "r num" }, h("b", { text: Math.round(st.salt_kha.total).toLocaleString("en-IN") })),
          h("td", { class: "r num", text: st.salt_share_of_area_pct + "%" }),
          h("td", { class: "r num", text: Math.round(st.underused.kha).toLocaleString("en-IN") + " (" + st.underused.share_of_agri_land_pct + "%)" }))));
      }
      const sortBtn = (k, label) => h("button", { type: "button", class: "linkbtn th-sort" + (sortKey === k ? " on" : ""), onclick: (e) => { sortKey = RG.sortKey = k; drawTable(); e.currentTarget.closest("tr").querySelectorAll(".th-sort").forEach((x) => x.classList.toggle("on", x === e.currentTarget)); } }, label);
      drawTable();
      const prioBody = h("tbody", null, plan.rows.map((r, i) => h("tr", { tabindex: "0", style: "cursor:pointer", onclick: () => go("district", { state: r.state_code, district: r.id }) },
        h("td", { class: "num", text: String(i + 1) }),
        h("td", null, h("b", { text: r.name }), h("div", { class: "note", text: r.state })),
        h("td", { class: "r num", text: r.ece + " dS/m · " + r.confidence }),
        h("td", { class: "r num", text: Math.round((r.dependence || 0) * 100) + "%" }),
        h("td", { class: "r num", text: r.tests.results_ready + " / " + r.pending }),
        h("td", { class: "r num", text: String(r.open_questions) }),
        h("td", null, r.best ? r.best.name : "–"),
        h("td", { class: "r num" }, h("b", { text: String(r.score) })))));
      body.replaceChildren(
        h("div", { class: "summary-line" }, h("b", { text: kha(d.salt_kha.total) }), " salt-affected · ", kha(d.salt_kha.saline), " saline · ", kha(d.salt_kha.sodic), " sodic · projected " + d.projected_2050_mha + " M ha by 2050"),
        h("div", { class: "map-bar" }, h("label", { for: "rg-layer", text: "Layer" }), layerSel, reset),
        mapEl, legend,
        h("div", { class: "panel" }, h("h3", { text: "States (thousand hectares)" }), h("div", { class: "in" },
          h("div", { class: "tbl" }, h("table", null, h("thead", null, h("tr", null,
            h("th", { text: "State" }), h("th", { class: "r", text: "Saline" }), h("th", { class: "r" }, sortBtn("sodic", "Sodic")),
            h("th", { class: "r" }, sortBtn("total", "Total salt-affected")), h("th", { class: "r" }, sortBtn("share", "Share of state area")),
            h("th", { class: "r" }, sortBtn("underused", "Underused farmland")))), tb)),
          h("div", { class: "note", style: "margin-top:8px", text: d.notes.salt + " " + d.notes.land + " " + d.notes.underused }))),
        h("div", { class: "panel" }, h("h3", null, h("span", { text: "Field intervention priority" }), h("span", { class: "badge", text: "Model ranking" })), h("div", { class: "in stack" },
          h("div", { class: "tbl" }, h("table", null, h("thead", null, h("tr", null, ["#", "District", "Salinity estimate", "State land sown", "Tests: results / pending", "Open questions", "Crop opportunity", "Score"].map((x, i) => h("th", { class: i > 1 && i !== 6 ? "r" : null, text: x })))), prioBody)),
          h("div", { class: "note", text: "Score = 50% salinity severity (district estimate ÷ 12 dS/m) + 30% agricultural dependence (state net sown area ÷ geographical area) + 20% pending soil tests and open questions in this portal. The weights are this portal's choice; resources available on the ground are not in our data." }))),
        schemeMatrix(m),
        h("div", { class: "panel" }, h("h3", { text: "Not available in this portal yet" }), h("div", { class: "in" }, h("ul", { class: "gaps" },
          h("li", { text: "Number of farmers and plots affected: district holdings data (Agricultural Census) is not loaded, so no count is shown." }),
          h("li", { text: "Trend over time: only single-year state totals and the 2050 projection are sourced. The ISRIC global salinity maps (1986 to 2016) exist, but their class codes are not defined in the public metadata, so they are not used." }),
          h("li", { text: "Sodic soils below state level, and NGO programmes by region: no verified source is connected." })))));
      const map = await satMap(mapEl, 22, 80, 4.4, { salt: true }).catch((e) => { console.error("map", e); return null; });
      if (!map) return;
      let marks = L.layerGroup().addTo(map);
      const mxOf = (f) => Math.max(...d.states.map(f), 1);
      const label = (lat, lon, text, sub, onClick, tone) => L.marker([lat, lon], { icon: L.divIcon({ className: "map-lbl" + (tone ? " " + tone : ""), html: "", iconSize: null }), keyboard: true, title: text })
        .on("add", (e) => { const el = e.target.getElement(); el.replaceChildren(h("b", { text }), sub ? h("span", { text: sub }) : ""); })
        .on("click", onClick);
      function drawLayer() {
        marks.clearLayers();
        const k = RG.layer;
        if (map.saltLayer) { if (k === "salt") map.saltLayer.addTo(map); else map.removeLayer(map.saltLayer); }
        if (k === "salt" || k === "saline" || k === "sodic" || k === "underused") {
          for (const st of d.states) {
            const v = k === "saline" ? st.salt_kha.saline : k === "sodic" ? st.salt_kha.sodic : k === "underused" ? st.underused.kha : st.salt_kha.total;
            label(st.lat, st.lon, st.name, kha(v), () => { RG.lastState = st.code; go("state", { state: st.code }); }, k === "salt" ? "quiet" : null).addTo(marks);
          }
        } else {
          for (const r of plan.rows) {
            const sub = k === "tests" ? r.tests.results_ready + " results · " + r.pending + " pending" : k === "crops" ? (r.best ? r.best.name : "no price data") : "score " + r.score;
            label(r.lat, r.lon, r.name.split(" (")[0], sub, () => go("district", { state: r.state_code, district: r.id }), k === "priority" && r.score >= 60 ? "hot" : null).addTo(marks);
          }
        }
        legend.replaceChildren(h("b", { text: LAYERS[k][0] }), h("p", { text: LAYERS[k][1] }),
          k === "salt" ? h("img", { src: "/tiles/salt/legend.png", alt: "NRSC salt-affected soil classes", class: "legend-img", loading: "lazy" }) : null);
      }
      layerSel.addEventListener("change", () => { RG.layer = layerSel.value; drawLayer(); });
      reset.addEventListener("click", () => map.setView([22, 80], 4.4));
      drawLayer();
    }

    function schemeMatrix(m) {
      const keys = Object.keys(m.schemes);
      return h("div", { class: "panel" }, h("h3", { text: "Scheme targeting by district (" + (RG.season === "kharif" ? "Kharif" : "Rabi") + ")" }), h("div", { class: "in stack" },
        h("div", { class: "tbl" }, h("table", null,
          h("thead", null, h("tr", null, h("th", { text: "District" }), keys.map((k) => h("th", { text: m.schemes[k].split(" (")[0] })))),
          h("tbody", null, m.rows.map((r) => h("tr", null, h("td", null, h("button", { class: "linkbtn", type: "button", onclick: () => { const st = districtById(r.district); go("district", { state: stateCodeOf(r.district), district: r.district }); } }, r.name)),
            keys.map((k) => { const c = r.schemes[k]; return h("td", null, c ? h("span", { class: "lbl " + PRIO[c.priority], title: c.reason, text: c.priority }) : h("span", { class: "note", text: "–" })); })))))),
        h("div", { class: "note", text: m.note })));
    }
    function stateCodeOf(did) { return districtById(did).state_code; }

    async function drawState() {
      const st = await api(`/api/regions/state/${RG.state}?season=${RG.season}`);
      drawCrumbs(st.name);
      const mapEl = h("div", { class: "satmap", role: "region", "aria-label": st.name + " map" });
      const land = st.land_kha;
      const row = (label, val) => h("tr", null, h("td", { text: label }), h("td", { class: "r num", text: Math.round(val).toLocaleString("en-IN") }));
      body.replaceChildren(
        h("div", { class: "grid2" },
          h("div", { class: "panel" }, h("h3", { text: "Salt-affected land (thousand ha)" }), h("div", { class: "in" }, h("table", null, h("tbody", null,
            row("Saline", st.salt_kha.saline), row("Sodic", st.salt_kha.sodic), h("tr", null, h("td", null, h("b", { text: "Total" })), h("td", { class: "r num" }, h("b", { text: Math.round(st.salt_kha.total).toLocaleString("en-IN") }))))))),
          h("div", { class: "panel" }, h("h3", { text: "Farmland use, 2022-23 (thousand ha)" }), h("div", { class: "in" }, h("table", null, h("tbody", null,
            row("Net sown area", land.net_sown), row("Current fallow", land.fallow_current), row("Other fallow", land.fallow_other), row("Cultivable waste land", land.culturable_waste),
            h("tr", null, h("td", null, h("b", { text: "Underused farmland" })), h("td", { class: "r num" }, h("b", { text: Math.round(st.underused.kha).toLocaleString("en-IN") + " (" + st.underused.share_of_agri_land_pct + "%)" })))))))),
        mapEl,
        h("div", { class: "note", text: "Map layer: salt-affected soils mapped by NRSC/ISRO (Bhuvan). Labels show this portal's district salinity estimates; tap one to open the district." }),
        h("div", { class: "panel" }, h("h3", { text: "Districts with crop detail" }), h("div", { class: "in stack" },
          st.districts.length ? st.districts.map((d) => h("button", { type: "button", class: "q-item", style: "text-align:left;cursor:pointer", onclick: () => go("district", { district: d.id }) },
            h("div", { class: "row" }, h("b", { text: d.name }), d.best ? h("span", { class: "lbl " + d.best.label, text: d.best.label }) : null),
            h("div", { text: "Best crop to promote: " + (d.best ? d.best.name + " · typical " + inr(d.best.p50) + " per acre" : "none with price data") }),
            h("div", { class: "note", text: "Salinity about " + d.salinity.ece + " ± " + d.salinity.sd + " dS/m · " + d.cause })))
            : [h("div", { class: "disc", text: "District-level crop detail is available for coastal districts of Andhra Pradesh, Tamil Nadu, West Bengal and Gujarat. This state shows state-level figures only." })])));
      const map = await satMap(mapEl, st.lat, st.lon, 6, { salt: true }).catch(() => null);
      if (map) for (const d of st.districts) L.marker([d.lat, d.lon], { icon: L.divIcon({ className: "map-lbl", html: "", iconSize: null }), title: d.name })
        .on("add", (e) => e.target.getElement().replaceChildren(h("b", { text: d.name.split(" (")[0] }), h("span", { text: d.salinity.ece + " dS/m est." })))
        .on("click", () => go("district", { district: d.id })).addTo(map);
    }

    async function drawDistrict() {
      const d = await api(`/api/regions/district/${RG.district}?season=${RG.season}`);
      drawCrumbs(d.state, d.name);
      const mapEl = h("div", { class: "satmap", role: "region", "aria-label": d.name + " from satellite" });
      const kv = (pairs) => h("dl", { class: "kv" }, pairs.map(([a, b]) => [h("dt", { text: a }), h("dd", { text: b })]).flat());
      body.replaceChildren(
        h("div", { class: "grid2" }, mapEl, h("div", { class: "stack" },
          h("div", { class: "panel" }, h("h3", null, h("span", { text: "Soil salinity (district estimate)" }), h("span", { class: "lbl " + (d.salinity.severity === "Low" ? "SAFE" : d.salinity.severity === "Moderate" ? "OKAY" : "RISKY"), text: d.salinity.severity })),
            h("div", { class: "in" }, kv([["Estimate", d.salinity.ece + " ± " + d.salinity.sd + " dS/m (ECe)"], ["Confidence", d.salinity.confidence], ["Main cause", d.cause]]), h("div", { class: "note", text: d.salinity.note }))),
          h("div", { class: "panel" }, h("h3", { text: "Water and climate" }), h("div", { class: "in" }, kv([
            ["Water source", d.water.default_source], ["Kharif rain", d.water.season_rain_mm.kharif + " mm"], ["Rabi rain", d.water.season_rain_mm.rabi + " mm"],
            ["Annual rain", d.climate.rain_annual_mm + " mm"], ["Mean temperature", d.climate.temp_mean_c + " °C"], ["Humidity", d.climate.humidity_pct + "%"]]), h("div", { class: "note", text: d.water.note }))))),
        h("div", { class: "panel" }, h("h3", { text: "Crops compared (" + (RG.season === "kharif" ? "Kharif" : "Rabi") + ")" }), h("div", { class: "in" }, h("div", { class: "tbl" }, h("table", null,
          h("thead", null, h("tr", null, ["Crop", "Label", "Yield kept", "Typical profit/acre", "Loss chance", "Protein for"].map((x) => h("th", { text: x })))),
          h("tbody", null, d.crops.map((c) => h("tr", null, h("td", null, h("b", { text: c.name })), h("td", null, h("span", { class: "lbl " + c.label, text: c.label })), h("td", { class: "num", text: c.yield_kept_pct + "%" }),
            h("td", { class: "num", text: inr(c.p50) }), h("td", { class: "num", text: c.loss_prob === null ? "–" : Math.round(c.loss_prob * 100) + "%" }), h("td", { class: "num", text: c.protein_people + " people/yr" })))))))),
        h("div", { class: "panel" }, h("h3", { text: "Soil testing and field inspections" }), h("div", { class: "in stack" },
          h("dl", { class: "kv" },
            h("dt", { text: "Results sent to farmers" }), h("dd", { class: "num", text: String(d.field.results_ready) }),
            h("dt", { text: "Waiting for a field visit" }), h("dd", { class: "num", text: String(d.field.requested) }),
            h("dt", { text: "Visit fixed" }), h("dd", { class: "num", text: String(d.field.visit_scheduled) }),
            h("dt", { text: "Sample at the lab" }), h("dd", { class: "num", text: String(d.field.sample_collected) }),
            h("dt", { text: "Open farmer questions" }), h("dd", { class: "num", text: String(d.field.open_questions) })),
          h("div", { class: "note", text: "Counts are this portal's own records. Village-level salinity is not available; national Soil Health Card records are not connected." }),
          S.user.role === "officer" || S.user.role === "admin" ? h("div", { class: "row" }, h("a", { class: "btn btn-p btn-s", href: "#fieldwork" }, "Open field visits and soil tests"), h("a", { class: "btn btn-o btn-s", href: "#inbox" }, "Open farmer questions")) : null)),
        h("div", { class: "panel" }, h("h3", { text: "Underused farmland" }), h("div", { class: "in" },
          h("div", null, h("b", { text: Math.round(d.state_underused.kha).toLocaleString("en-IN") + " thousand ha" }), " in " + d.state + " is fallow or cultivable waste land (" + d.state_underused.share_of_agri_land_pct + "% of farmland)."),
          h("div", { class: "note", text: d.underused_note }))),
        h("div", { class: "panel" }, h("h3", { text: "Government schemes that may help here" }), h("div", { class: "in stack" },
          d.schemes.map((sc) => h("div", { class: "q-item" }, h("div", { class: "row" }, h("span", { class: "lbl " + PRIO[sc.priority], text: sc.priority }), h("b", { text: sc.name })),
            h("div", { text: sc.reason }), h("div", { class: "note" }, sc.what + " · ", h("a", { href: sc.url, target: "_blank", rel: "noopener noreferrer", text: "Official site" })))),
          h("div", { class: "note", text: "Suggestions come from this portal's data. Check current guidelines and eligibility with the state department." }))),
        h("div", null, h("button", { class: "btn btn-o", type: "button", onclick: () => go("village") }, "Inspect a village from satellite")));
      const map = await satMap(mapEl, d.lat, d.lon, 10, { marker: true, salt: true }).catch(() => null);
      if (map) setTimeout(() => map.invalidateSize(), 120);
    }

    async function drawVillage() {
      const d = districtById(RG.district);
      drawCrumbs(d.state, d.name);
      const mapEl = h("div", { class: "satmap tall", role: "region", "aria-label": "Satellite view, pick a village" });
      const info = h("div", { class: "disc", text: "Tap a village on the satellite map to mark it." });
      body.replaceChildren(info, mapEl, h("div", { class: "note", text: "Village-level salinity and land-use data are not publicly available, so a marked village uses " + d.name + " district figures. A soil test at the village gives the most reliable advice." }));
      const map = await satMap(mapEl, d.lat, d.lon, 12).catch(() => null);
      if (!map) return;
      let mk = null;
      map.on("click", (e) => {
        if (mk) mk.remove();
        mk = L.circleMarker(e.latlng, { radius: 9, color: "#F08A24", weight: 3, fillOpacity: 0.2 }).addTo(map);
        info.replaceChildren(h("b", { text: "Marked point " + e.latlng.lat.toFixed(4) + ", " + e.latlng.lng.toFixed(4) }), " · uses " + d.name + " data: salinity about " + d.salinity.ece + " ± " + d.salinity.sd + " dS/m. ",
          h("button", { class: "linkbtn", type: "button", onclick: () => go("district") }, "Back to district results"));
      });
    }

    drawSeason(); await draw();
  };

  // ---------------------------------------------------------------- nutrition
  ROUTES.nutrition = async (v) => {
    needUser(["nutrition", "planner", "admin"]);
    let district = "krishna", season = S.meta.season_now;
    v.append(h("div", { class: "secHead" }, h("h1", { text: "Nutrition and livelihood" })));
    const dSel = h("select", { id: "nu-d" }); for (const d of S.meta.districts) dSel.append(h("option", { value: d.id }, d.name + ", " + d.state));
    const sSel = h("select", { id: "nu-s" }, h("option", { value: "kharif" }, "Kharif"), h("option", { value: "rabi" }, "Rabi")); sSel.value = season;
    const chart = h("div", { class: "chart" }), table = h("div", { class: "tbl" });
    v.append(h("div", { class: "form two", style: "max-width:640px" }, h("div", null, h("label", { for: "nu-d", text: "District" }), dSel), h("div", null, h("label", { for: "nu-s", text: "Season" }), sSel)),
      h("div", { class: "stack", style: "margin-top:14px" }, chart, table,
        h("div", { class: "panel" }, h("h3", { text: "Group livelihood options for self-help groups" }), h("div", { class: "in stack" },
          h("div", null, h("b", { text: "Seaweed with shrimp in brackish ponds. " }), "ICAR-CIBA harvested about 1.2 t of seaweed from a 0.1 ha pond with shrimp survival above 95%. In Tamil Nadu, Kappaphycus seaweed is mostly farmed by women's groups."),
          h("div", null, h("b", { text: "Risk to plan for: " }), "Kappaphycus prices rose from about ₹4 to ₹35 per kg, then ice-ice disease in 2013 to 2014 wiped out most crops and farmer numbers fell from about 2,000 to 200 to 300. Groups should start small, insure, and secure more than one buyer."),
          h("div", null, h("b", { text: "Salicornia. " }), "CSIR-CSMCRI reports about 41 t fresh biomass per hectare on saline land, but there is no public market price; sell only through a contract buyer.")))),
      h("div", { class: "note", style: "margin-top:10px", text: "People fed per acre per year, using ICMR-NIN 2020 daily needs: protein 0.83 g per kg body weight (60 kg adult), iron 19 mg, zinc 17 mg. Nutrient values from IFCT 2017." }));
    const cmpBox = h("div", { class: "panel" }, h("h3", { text: "Blue-Green advantage: regular rice alone vs 70% salt-tolerant rice + 30% Salicornia" }), h("div", { class: "in stack" }));
    chart.before(cmpBox);
    // Food security: Strategy A (highest income crop on all land) vs Strategy B (same crop + the best food crop).
    const share = h("input", { id: "fs-share", type: "range", min: "10", max: "90", step: "10", value: "50" });
    const shareOut = h("output", { class: "num", for: "fs-share", text: "50%" });
    const fsBody = h("div", { class: "in stack" });
    const fsBox = h("div", { class: "panel", id: "food-strat" }, h("h3", { text: "Food security: income first vs income + food crops" }),
      h("div", { class: "in stack" }, h("div", { class: "salt-try" }, h("label", { for: "fs-share", text: "Land given to the food crop in Strategy B" }), shareOut, share), fsBody));
    cmpBox.before(fsBox);
    async function loadFood() {
      shareOut.textContent = share.value + "%";
      let r;
      try { r = await api(`/api/nutrition/strategies?district_id=${dSel.value}&season=${sSel.value}&food_share=${Number(share.value) / 100}`); }
      catch (e) { fsBody.replaceChildren(h("div", { class: "note", text: e.message })); return; }
      if (!r.available) { fsBody.replaceChildren(h("div", { class: "note", text: r.reason })); return; }
      const cols = [["Strategy A: income first", r.a], ["Strategy B: income + food", r.b]].filter((c) => c[1]);
      const ppl = (v) => (v === null || v === undefined ? "no data" : v.toLocaleString("en-IN") + " people");
      const row = (label, fn) => h("tr", null, h("th", { scope: "row", text: label }), cols.map(([, s]) => h("td", { class: "num" }, fn(s))));
      const kids = [h("div", { class: "ptable-wrap" }, h("table", { class: "ptable" },
        h("thead", null, h("tr", null, h("td"), cols.map(([n, s]) => h("th", { scope: "col" }, h("div", { text: n }), h("b", { text: s.parts.map((p) => p.name.split(" (")[0] + (s.parts.length > 1 ? " " + Math.round(p.share * 100) + "%" : "")).join(" + ") }))))),
        h("tbody", null,
          row("Profit per acre", (s) => h("div", null, h("div", { text: s.money ? inr(s.money.p10) + " to " + inr(s.money.p90) : "no price data" }), s.money ? h("span", { class: "lbl " + s.money.label, text: s.money.label }) : null)),
          row("Crop labels", (s) => s.parts.map((p) => p.name.split(" (")[0] + ": " + p.label).join(" · ")),
          row("Edible food per acre", (s) => s.edible_kg_acre.toLocaleString("en-IN") + " kg"),
          row("Protein need met, per acre", (s) => ppl(s.people_acre.protein)),
          row("Iron need met, per acre", (s) => ppl(s.people_acre.iron)),
          row("Zinc need met, per acre", (s) => ppl(s.people_acre.zinc)),
          row("Energy need met, per acre", (s) => ppl(s.people_acre.energy)),
          row("Income per 1,000 ha", (s) => (s.per_1000_ha.income_lakh === null ? "no price data" : "₹" + s.per_1000_ha.income_lakh + " lakh")),
          row("Edible food per 1,000 ha", (s) => s.per_1000_ha.food_tonnes.toLocaleString("en-IN") + " t"),
          row("Protein need met, per 1,000 ha", (s) => ppl(s.per_1000_ha.people.protein)),
          row("Iron need met, per 1,000 ha", (s) => ppl(s.per_1000_ha.people.iron)))))];
      if (r.trade) {
        const ch = r.trade.income_change_acre;
        kids.push(h("p", { class: "dn" }, h("b", { text: "Trade-off per acre: " }),
          (ch >= 0 ? "₹" + ch.toLocaleString("en-IN") + " more" : "₹" + Math.abs(ch).toLocaleString("en-IN") + " less") + " typical profit; protein for " +
          (r.trade.protein_people_change_acre ?? "–") + " more people and iron for " + (r.trade.iron_people_change_acre ?? "–") + " more people."));
      }
      if (r.b_none) kids.push(h("div", { class: "note", text: r.b_none }));
      kids.push(h("div", { class: "note", text: r.note + " Soil salt used: " + r.salt + " dS/m." }));
      fsBody.replaceChildren(...kids);
    }
    share.addEventListener("change", loadFood);
    share.addEventListener("input", () => (shareOut.textContent = share.value + "%"));
    async function load() {
      district = dSel.value; season = sSel.value;
      loadFood();
      const cmp = await api(`/api/nutrition/compare?district_id=${district}&season=${season}`);
      const cell = (v) => (v === null ? "no data" : v + " people");
      cmpBox.querySelector(".in").replaceChildren(
        h("div", { class: "tbl" }, h("table", null, h("thead", null, h("tr", null, ["Need met per acre each year", "Regular rice alone", "Blue-Green mix"].map((x, i) => h("th", { class: i ? "r" : null, text: x })))),
          h("tbody", null, cmp.rows.map((r) => h("tr", null, h("td", { text: r.nutrient[0].toUpperCase() + r.nutrient.slice(1) }), h("td", { class: "r num", text: cell(r.rice) }), h("td", { class: "r num" }, h("b", { text: cell(r.blue_green) }))))))),
        h("p", { class: "dn" }, h("b", { text: "Marine and halophyte bonus. " }), cmp.bonus),
        h("div", { class: "note", text: cmp.note + " Soil salt used: " + cmp.salt + " dS/m. Sources: ICMR-NIN IFCT 2017 and RDA 2020; Salicornia protein; Indian seaweed iodine review." }));
      const rows = await api(`/api/nutrition/view?district_id=${district}&season=${season}`);
      chart.replaceChildren(nutriChart(rows));
      table.replaceChildren(h("table", null, h("thead", null, h("tr", null, ["Crop", "Label", "Protein for", "Iron for", "Zinc for", "Energy for", "Typical profit/acre"].map((x) => h("th", { text: x })))),
        h("tbody", null, rows.map((r) => h("tr", null, h("td", null, h("b", { text: r.name }), r.grown_here ? null : h("div", { class: "note", text: "rarely grown here" })), h("td", null, h("span", { class: "lbl " + r.label, text: r.label.replace("_", " ") })),
          ...["protein_people", "iron_people", "zinc_people", "energy_people"].map((k) => h("td", { class: "num", text: r[k] === null ? "no data" : r[k] + " people" })), h("td", { class: "num", text: inr(r.profit_p50) }))))));
    }
    dSel.addEventListener("change", load); sSel.addEventListener("change", load);
    await load();
  };
  function nutriChart(rows) {
    const food = rows.filter((r) => r.protein_people || r.iron_people);
    const W = 680, rowH = 30, left = 200, H = food.length * rowH + 40;
    const mx = Math.max(1, ...food.map((r) => Math.max(r.protein_people || 0, r.iron_people || 0)));
    const g = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "People whose yearly protein and iron needs one acre can meet" });
    g.append(s("text", { x: left, y: 14, "font-size": "12", fill: "#56616A" }, "People per acre per year: green = protein, orange = iron"));
    food.forEach((r, i) => {
      const y = 26 + i * rowH; const sc = (x) => (x || 0) / mx * (W - left - 60);
      g.append(s("text", { x: left - 8, y: y + 12, "font-size": "13", "text-anchor": "end", fill: "#1C2526" }, r.name.split(" (")[0]));
      g.append(s("rect", { x: left, y, width: Math.max(2, sc(r.protein_people)), height: 10, rx: 2, fill: "#1E7B3A" }));
      g.append(s("rect", { x: left, y: y + 12, width: Math.max(2, sc(r.iron_people)), height: 10, rx: 2, fill: "#C9771B" }));
      g.append(s("text", { x: left + sc(Math.max(r.protein_people || 0, r.iron_people || 0)) + 6, y: y + 16, "font-size": "11", fill: "#56616A" }, (r.protein_people || 0) + " / " + (r.iron_people ?? "–")));
    });
    return g;
  }

  // ---------------------------------------------------------------- admin
  ROUTES.admin = async (v) => {
    needUser(["admin"]);
    v.append(h("div", { class: "secHead" }, h("h1", { text: "Admin" })));
    const users = h("div", { class: "tbl" }), audit = h("div", { class: "tbl" }), out = h("div");
    const un = h("input", { id: "u-name", type: "text", maxlength: "40" }), dn = h("input", { id: "u-dn", type: "text", maxlength: "80" });
    const role = h("select", { id: "u-role" }, ...["officer", "planner", "nutrition", "admin"].map((r) => h("option", { value: r }, r)));
    const dist = h("select", { id: "u-dist" }, h("option", { value: "" }, "None"), ...S.meta.districts.map((d) => h("option", { value: d.id }, d.name)));
    const err = h("div", { class: "err", role: "alert" });
    const form = h("form", { class: "form", novalidate: true }, h("div", { class: "form two" },
      h("div", null, h("label", { for: "u-name", text: "Username" }), un), h("div", null, h("label", { for: "u-dn", text: "Display name" }), dn),
      h("div", null, h("label", { for: "u-role", text: "Role" }), role), h("div", null, h("label", { for: "u-dist", text: "District (officers)" }), dist)), err,
      h("div", null, h("button", { class: "btn btn-p", type: "submit" }, "Create account")), out);
    form.addEventListener("submit", async (e) => {
      e.preventDefault(); err.textContent = ""; out.replaceChildren();
      try { const r = await api("/api/admin/users", { method: "POST", body: { username: un.value, display_name: dn.value, role: role.value, district_id: dist.value || null } });
        out.append(h("div", { class: "ok-box" }, "Temporary password (shown once): ", h("b", { class: "num", text: r.temporary_password })));
        un.value = ""; dn.value = ""; loadUsers();
      } catch (ex) { err.textContent = ex.message; }
    });
    async function loadUsers() {
      const rows = await api("/api/admin/users");
      users.replaceChildren(h("table", null, h("thead", null, h("tr", null, ["User", "Name", "Role", "District", "Status", ""].map((x) => h("th", { text: x })))),
        h("tbody", null, rows.map((u) => h("tr", null, h("td", { text: u.username }), h("td", { text: u.display_name }), h("td", { text: u.role }), h("td", { text: u.district_id ? districtById(u.district_id).name : "–" }), h("td", { text: u.active ? "active" : "disabled" }),
          h("td", null, h("span", { class: "row" },
            h("button", { class: "btn btn-o btn-s", type: "button", onclick: async () => { try { const r = await api(`/api/admin/users/${u.id}/reset-password`, { method: "POST" }); out.replaceChildren(h("div", { class: "ok-box" }, "New temporary password for " + u.username + ": ", h("b", { class: "num", text: r.temporary_password }))); } catch (e) { toast(e.message); } } }, "Reset password"),
            h("button", { class: "btn btn-r btn-s", type: "button", onclick: async () => { try { await api(`/api/admin/users/${u.id}/active`, { method: "POST", body: { active: !u.active } }); loadUsers(); } catch (e) { toast(e.message); } } }, u.active ? "Disable" : "Enable"))))))));
    }
    async function loadAudit() {
      const rows = await api("/api/admin/audit");
      audit.replaceChildren(h("table", null, h("thead", null, h("tr", null, ["Time", "User", "Action", "Target", "IP"].map((x) => h("th", { text: x })))),
        h("tbody", null, rows.map((a) => h("tr", null, h("td", { text: fmtDate(a.created_at) }), h("td", { text: a.username || "public" }), h("td", { text: a.action }), h("td", { text: a.target || "" }), h("td", { text: a.ip || "" }))))));
    }
    v.append(h("div", { class: "stack" }, h("div", { class: "panel" }, h("h3", { text: "Create an account" }), h("div", { class: "in" }, form)),
      h("div", { class: "panel" }, h("h3", { text: "Accounts" }), h("div", { class: "in" }, users)),
      h("div", { class: "panel" }, h("h3", { text: "Audit log (latest 300)" }), h("div", { class: "in" }, audit))));
    await Promise.all([loadUsers(), loadAudit()]);
  };

  // ------------------------------------------------------------------ boot
  async function boot() {
    const ls = $("#lang-select");
    for (const [code, name] of Object.entries(LANG_NAMES)) ls.append(h("option", { value: code }, name));
    ls.addEventListener("change", () => { setLang(ls.value); S.f.audioCache = {}; route(); });
    $("#ts-normal").addEventListener("click", () => { document.body.classList.remove("big"); $("#ts-normal").setAttribute("aria-pressed", "true"); $("#ts-big").setAttribute("aria-pressed", "false"); });
    $("#ts-big").addEventListener("click", () => { document.body.classList.add("big"); $("#ts-big").setAttribute("aria-pressed", "true"); $("#ts-normal").setAttribute("aria-pressed", "false"); });
    setLang(S.lang);
    S.meta = await api("/api/meta");
    try { const me = await api("/api/auth/me"); if (me.user) { S.user = me.user; S.csrf = me.csrf_token; } } catch (e) { /* signed out */ }
    window.addEventListener("hashchange", route);
    setupNavToggle();
    setupDock();
    await route();
    loadTicker();
  }
  boot().catch((e) => { $("#view").replaceChildren(h("div", { class: "disc", text: "Could not load the portal: " + e.message })); });
})();
