// angel save me — фронт без сборки. Все тексты из API вставляются через textContent.
const $ = (id) => document.getElementById(id);
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

// тема: ?theme=blood|bone|ice|infrared (запоминается), ?theme=ctos — исходная
const THEMES = ["redshift", "ctos", "blood", "bone", "ice", "infrared"];
const DEFAULT_THEME = "redshift";
{
  const q = new URLSearchParams(location.search).get("theme");
  const saved = localStorage.getItem("theme");
  const t = THEMES.includes(q) ? q : THEMES.includes(saved) ? saved : DEFAULT_THEME;
  if (q && THEMES.includes(q) && !new URLSearchParams(location.search).has("preview")) localStorage.setItem("theme", q);
  if (t && t !== "ctos") document.documentElement.dataset.theme = t;
}
// ---------- звёздное поле ----------
function sky() {
  const c = $("sky"), g = c.getContext("2d");
  let stars = [], w = 0, h = 0;
  const dpr = Math.min(devicePixelRatio || 1, 2);
  const tint = () => [cssVar("--ink"), cssVar("--act"), cssVar("--sig")];
  function resize() {
    w = innerWidth; h = innerHeight;
    c.width = w * dpr; c.height = h * dpr; g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const n = Math.round((w * h) / 2600);
    const [ink, act, sigc] = tint();
    stars = Array.from({ length: n }, () => {
      const r = Math.random();
      return {
        x: Math.random() * w, y: Math.random() * h,
        z: Math.random() ** 2 * 0.9 + 0.1,          // глубина: дальние мельче и медленнее
        tw: Math.random() * Math.PI * 2,
        col: r < 0.06 ? act : r < 0.1 ? sigc : ink,
      };
    });
  }
  function frame(t) {
    g.clearRect(0, 0, w, h);
    for (const s of stars) {
      if (!reduced) {
        s.x -= s.z * 0.06;                          // медленный дрейф влево
        if (s.x < -2) { s.x = w + 2; s.y = Math.random() * h; }
      }
      const a = s.z * (reduced ? 0.8 : 0.55 + 0.45 * Math.sin(t / 900 + s.tw));
      g.globalAlpha = Math.max(0.08, a);
      g.fillStyle = s.col;
      const size = s.z > 0.85 ? 2 : 1;
      g.fillRect(Math.round(s.x), Math.round(s.y), size, size);
    }
    g.globalAlpha = 1;
    if (!reduced && !document.hidden) requestAnimationFrame(frame);
  }
  resize();
  addEventListener("resize", () => { resize(); if (reduced) frame(0); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && !reduced) requestAnimationFrame(frame); });
  requestAnimationFrame(frame);
}

// ---------- расшифровка и подвисания ----------
// Текст «принимается по каналу»: сначала мусор, потом символы встают на место слева направо.
const NOISE = "█▓▒░#%&@$*<>/\\|=+?01ΞΔΣЖЩЫЮ";
const noise = () => NOISE[Math.floor(Math.random() * NOISE.length)];
function decode(node, text, ms = 650) {
  if (node.dataset.text === text) return; // уже показан (progress-события приходят часто)
  node.dataset.text = text;
  const token = (node._decode = {}); // новая расшифровка отменяет предыдущую
  if (reduced || !text) { node.textContent = text; return; }
  const start = performance.now();
  const step = (now) => {
    if (node._decode !== token) return;
    const k = Math.min(1, (now - start) / ms);
    const fixed = Math.floor(k * text.length);
    let out = text.slice(0, fixed);
    for (let i = fixed; i < text.length; i++) out += text[i] === " " ? " " : noise();
    node.textContent = out;
    if (k < 1) requestAnimationFrame(step); else node.textContent = text;
  };
  requestAnimationFrame(step);
}
// ---------- сбои: станция постоянно ломается и чинится ----------
// Каждые 1–2.5 с один случайный сбой; каждый сам откатывается через долю секунды.
const HANG_TARGETS = ["np-title", "np-artist", "np-status", "mood-label", "utc"];
const rnd = (a, b) => a + Math.random() * (b - a);
const pick = (xs) => xs[Math.floor(Math.random() * xs.length)];
const visible = (n) => n && n.offsetParent && !n.classList.contains("gl-busy");

// на время сбоя вешает класс и снимает его потом; занятый элемент второй раз не ломаем
function glitch(node, cls, ms) {
  if (!visible(node)) return false;
  node.classList.add("gl-busy", cls);
  setTimeout(() => node.classList.remove("gl-busy", cls), ms);
  return true;
}

// текст: на миг ломаются 1–3 символа, строка двоится
function hangText() {
  const pool = [...HANG_TARGETS.map($), ...document.querySelectorAll(".view:not([hidden]) .path")]
    .filter((n) => visible(n) && n.textContent.trim() && !n.children.length
      && !(n.dataset.text && n.textContent !== n.dataset.text)); // не трогаем то, что ещё расшифровывается
  const node = pick(pool);
  if (!node) return;
  const orig = node.textContent;
  const chars = [...orig];
  for (let i = 0; i < 1 + Math.floor(Math.random() * 3); i++) {
    const at = Math.floor(Math.random() * chars.length);
    if (chars[at] !== " ") chars[at] = noise();
  }
  const broken = chars.join("");
  node.textContent = broken;
  glitch(node, "hang", rnd(90, 320));
  // за это время текст мог обновиться по-настоящему (новый трек) — тогда не трогаем
  setTimeout(() => { if (node.textContent === broken) node.textContent = orig; }, 330);
}

// обложка: битые блоки поверх картинки
function coverBlocks() {
  const wrap = $("cover-wrap");
  if (!visible(wrap) || !coverFree()) return;
  const layer = el("div", { className: "gl-blocks" });
  for (let i = 0; i < 4 + Math.floor(Math.random() * 7); i++) {
    const b = el("i");
    b.style.cssText = `left:${rnd(0, 85)}%;top:${rnd(0, 92)}%;width:${rnd(6, 40)}%;height:${rnd(2, 9)}%;`
      + `background:var(${pick(["--act", "--sig", "--void", "--ink"])});opacity:${rnd(0.5, 1)}`;
    layer.append(b);
  }
  wrap.append(layer);
  setTimeout(() => layer.remove(), rnd(120, 380));
}

const GLITCHES = [
  [4, hangText],
  [2, () => coverFree() && glitch($("cover-wrap"), "gl-lost", rnd(400, 1600))], // картинка пропала: «сигнал потерян»
  [3, () => coverFree() && glitch($("cover-wrap"), "gl-tear", 420)], // обложку рвёт на полосы
  [3, coverBlocks],
  [3, () => glitch(pick([...document.querySelectorAll( // элемент «падает» и встаёт на место
    ".view:not([hidden]) .btn, .np-meta, .tabs button, .station-time, .link-state, .view:not([hidden]) .path, .progress, .logo")]
    .filter(visible)), "gl-drop", 900)],
  [2, () => glitch(pick([$("np-title"), $("np-artist"), $("cover"), document.querySelector(".tabs")]), "gl-split", rnd(150, 400))],
  [1, () => glitch($("app"), "gl-shake", 260)], // весь экран дёрнуло
];
const GLITCH_TOTAL = GLITCHES.reduce((a, [w]) => a + w, 0);
function glitchLoop() {
  setTimeout(() => {
    if (!document.hidden) {
      let r = Math.random() * GLITCH_TOTAL;
      const [, fn] = GLITCHES.find(([w]) => (r -= w) < 0);
      fn();
    }
    glitchLoop();
  }, storm ? rnd(120, 350) : rnd(1000, 2500));
}


const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const state = {
  now: null,          // последний снапшот /api/now (живой эфир; позиции считает stateAt)
  sync: false,
  range: "24h",
  lastTrackId: null,
};

// ---------- утилиты ----------
const fmt = (ms) => {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};
// журнал приходит с временем, округлённым сервером; секунды не показываем
const clock = (ts) => new Date(ts * 1000).toLocaleTimeString("ru-RU", { hour12: false, hour: "2-digit", minute: "2-digit" });
const el = (tag, props = {}, ...kids) => {
  const n = Object.assign(document.createElement(tag), props);
  for (const k of kids) n.append(k);
  return n;
};
async function api(path) {
  const r = await fetch(path, { headers: { Accept: "application/json" } });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

// ---------- загрузка ----------
const BOOT = [
  ["> docking request: station angel", 280],
  ["> airlock: pressure nominal", 300],
  ["> locking onto yandex.music stream", 360],
  ["> redshift: compensated", 300],
];
async function boot() {
  const box = $("boot");
  // «взлом» показываем один раз за сессию; ?noboot — для скриншотов
  if (sessionStorage.getItem("booted") || new URLSearchParams(location.search).has("noboot")) {
    box.remove(); $("app").hidden = false; return;
  }
  sessionStorage.setItem("booted", "1");
  const skip = () => (box.dataset.skip = "1");
  addEventListener("keydown", skip, { once: true });
  box.addEventListener("click", skip, { once: true });
  const wait = (ms) => new Promise((r) => setTimeout(r, box.dataset.skip || reduced ? 0 : ms));
  for (const [line, ms] of BOOT) {
    const row = el("div", { textContent: line });
    box.append(row);
    await wait(ms);
    row.append(el("span", { className: "ok", textContent: "  ok" }));
  }
  box.append(el("div", { className: "granted", textContent: "docking complete" }));
  await wait(500);
  box.remove();
  $("app").hidden = false;
}

// ---------- вкладки ----------
const VIEWS = ["now", "mood", "log", "pl", "term"];
function showView(name) {
  if (!VIEWS.includes(name)) name = "now";
  for (const v of VIEWS) $(`v-${v}`).hidden = v !== name;
  const path = $(`v-${name}`).querySelector(".path");
  if (path) {
    const text = path.dataset.text ?? path.textContent; // исходный текст, даже если прошлая расшифровка не дошла
    delete path.dataset.text;
    decode(path, text, 400);
  }
  document.querySelectorAll(".tabs button").forEach((b) => {
    const on = b.dataset.view === name;
    b.classList.toggle("on", on);
    if (on) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  if (location.hash.slice(1) !== name) history.replaceState(null, "", name === "now" ? location.pathname : `#${name}`);
  if (name === "term" && matchMedia("(min-width: 1000px)").matches === false) $("cmd").focus({ preventScroll: true });
}

// ---------- эфир: лента состояний ----------
// Каждый снапшот SSE запоминаем с моментом получения. stateAt(t) отвечает, что было у angel
// в момент t: так радио идёт с задержкой RADIO_DELAY_MS и заранее видит следующий трек.
const RADIO_DELAY_MS = 3000;
const timeline = []; // [{snap, at}], по возрастанию at
function stateAt(t) {
  let e = timeline[0];
  for (let i = timeline.length - 1; i >= 0; i--) if (timeline[i].at <= t) { e = timeline[i]; break; }
  if (!e) return null;
  const n = e.snap;
  let pos = n.status === "offline" ? 0 : n.progress_ms;
  if (n.status === "playing") pos += t - e.at; // до первой записи (только зашли) — экстраполяция назад
  if (n.duration_ms) pos = Math.min(pos, n.duration_ms);
  return { n, pos: Math.max(0, pos) };
}

// ---------- экран «сейчас играет» ----------
// view.snap — что показано. Без радио это живой эфир; с радио — то, что реально звучит у слушателя.
const view = { snap: null, pos: 0 };
const STATUS = { playing: "on air", paused: "paused", offline: "out of range" };
const VIA = { phone: "from phone", tablet: "from tablet", computer: "from computer", web: "from browser",
  speaker: "from speaker", tv: "from TV", car: "from car", watch: "from watch" };
const NO_COLOR = "#999999"; // так Яндекс отдаёт цвет обложки, когда его не посчитал

function paint(n) {
  view.snap = n;
  const t = n.track;
  const title = $("np-title");
  if (title.classList.contains("lore") && t?.id !== lore.titleFor) title.classList.remove("lore");
  if (!title.classList.contains("lore")) decode(title, t ? t.title : "radio silence");
  decode($("np-artist"), t ? t.artists.join(", ") : "angel is not listening to anything right now", 900);
  $("np-genre").textContent = t?.genre ?? "";
  $("np-via").textContent = VIA[n.via] ?? "";
  $("np-status").textContent = STATUS[n.status] + (n.source === "demo" ? " · demo" : "");
  document.documentElement.dataset.status = n.status;
  const cover = $("cover");
  if (t?.cover) cover.src = t.cover; else cover.removeAttribute("src");
  const glow = [t?.color_accent, t?.color_avg].find((c) => /^#[0-9a-f]{6}$/i.test(c || "") && c.toLowerCase() !== NO_COLOR);
  if (glow) $("cover-wrap").style.setProperty("--glow", glow); else $("cover-wrap").style.removeProperty("--glow");
  const open = $("np-open");
  open.href = t ? t.url : "#";
  open.setAttribute("aria-disabled", String(!t));
  document.title = t && n.status === "playing" ? `▶ ${t.title} — angel save me` : "angel save me";
  renderBar();
}

function renderBar() {
  const n = view.snap;
  const live = n && n.status !== "offline";
  if (live) {
    // позиция того, что показано: у радио с задержкой; во время перехода полоса замирает
    const s = stateAt(performance.now() - (state.sync ? RADIO_DELAY_MS : 0));
    if (s && s.n.track?.id === n.track?.id) view.pos = s.pos;
  } else view.pos = 0;
  const dur = live ? n.duration_ms : 0;
  $("np-fill").style.width = dur ? `${(Math.min(view.pos, dur) / dur) * 100}%` : "0";
  $("np-pos").textContent = fmt(view.pos);
  $("np-dur").textContent = fmt(dur);
  $("np-approx").textContent = live && n.approx ? "≈ estimate" : "";
}

// приём снапшота из SSE / /api/now
function renderNow(n, event) {
  const now = performance.now();
  state.now = n;
  timeline.push({ snap: n, at: now });
  while (timeline.length > 1 && timeline[1].at < now - 60_000) timeline.shift();
  const t = n.track;
  const first = state.lastTrackId === null;
  const changed = event === "track" && t && t.id !== state.lastTrackId;
  if (t) state.lastTrackId = t.id;
  if (changed) { loadHistory(); loadLore(); }
  if (state.sync) { // экран ведёт радио: оно переключит трек, когда тот зазвучит у слушателя
    if (changed) radioLookup(t.id);
    radioTick();
    return;
  }
  if (changed && !first && !document.hidden && !reduced) showWithTransition(n);
  else if (!transition.active) paint(n);
}

// ---------- переход «incoming signal»: взлом, пока грузится новый трек ----------
const HACK_LINES = ["> intercepting carrier", "> breaking encryption", "> decoding stream", "> spoofing handshake",
  "> locking on station angel", "> rerouting relay", "> bypassing firewall"];
let storm = false; // glitchLoop в режиме шторма
const scramble = (s) => [...(s || "——————")].map((c) => (c === " " ? " " : noise())).join("");
const transition = {
  active: false, timer: 0, tick: 0, seq: 0,
  start() {
    if (this.active) return;
    this.active = true;
    this.seq++;
    $("incoming-log").textContent = "";
    $("incoming").hidden = false;
    loreIntercept();
    if (reduced) return;
    storm = true;
    this.tick = 0;
    this.timer = setInterval(() => {
      for (const id of ["np-title", "np-artist"]) {
        const node = $(id);
        node._decode = null; // останавливаем идущую расшифровку
        node.textContent = scramble(node.dataset.text);
      }
      if (this.tick++ % 5 === 0 && !meterBusy()) { // у радио вместо взлома печатается загрузка (drawMeter)
        const log = $("incoming-log");
        const lines = log.textContent ? log.textContent.split("\n") : [];
        lines.push(pick(HACK_LINES) + "".padEnd(1 + Math.floor(Math.random() * 3), "."));
        log.textContent = lines.slice(-4).join("\n");
      }
    }, 90);
  },
  // снимаем взлом и показываем снапшот (или ничего не меняем, если перехода не было)
  end(snap) {
    if (!this.active) { if (snap) paint(snap); return; }
    clearInterval(this.timer);
    this.active = false; storm = false;
    $("incoming").hidden = true;
    for (const id of ["np-title", "np-artist"]) delete $(id).dataset.text; // заставить decode расшифровать заново
    paint(snap ?? view.snap ?? state.now);
    if (!reduced) { const w = $("cover-wrap"); w.classList.remove("swap"); void w.offsetWidth; w.classList.add("swap"); }
  },
};

// без радио: держим старый трек, пока не загрузится новая обложка (не меньше 1.2 с, не больше 4 с)
let transitionId = 0;
function showWithTransition(n) {
  transition.start();
  const my = ++transitionId;
  const t0 = performance.now();
  let fired = false;
  const done = () => {
    if (fired) return;
    fired = true;
    setTimeout(() => { if (my === transitionId && !state.sync) transition.end(state.now); }, Math.max(0, 1200 - (performance.now() - t0)));
  };
  const url = n.track?.cover;
  if (url) { const img = new Image(); img.onload = img.onerror = done; img.src = url; } else done();
  setTimeout(done, 4000);
}

// ---------- радио (sync): невидимый плеер YouTube, на 3 с позади angel ----------
// Звук играет встроенный плеер YouTube, он спрятан под обложкой; сервер подбирает ролик к треку.
// Плеер показывается, только если браузер требует нажать на него для старта звука.
// Скрипт YouTube грузится после нажатия sync; тем, кто уже включал радио, — заранее и без звука.
// Временный сбой (связь, YouTube не отдаёт поток) не означает «ждите следующий трек»: радио честно пишет
// «signal not caught» и пробует этот же трек ещё раз, а когда попытки кончились — показывает кнопку retry.
const SYNC_TOLERANCE_MS = 2500;
const SEEK_LEAD_MS = 1000;      // перемотка тоже буферизуется: прыгаем чуть вперёд
const LOOKUP_TIMEOUT_MS = 25_000; // сервер ищет ролик двумя запросами к YouTube, через прокси бывает долго
const BLOCKED_MS = 6000;        // ролик стоит без загрузки столько — браузер не дал звук сам
const STALL_MS = 20_000;        // грузится столько и не зазвучал — YouTube не отдаёт поток (реклама тоже влезает)
const MID_STALL_MS = 12_000;    // посреди трека поток встал на столько — перезагружаем ролик
const RETRY_DELAYS = [4000, 8000, 16_000]; // повторы внутри трека
const LAG_MIN = 800, LAG_MAX = 8000;
const RADIO_KEY = "radio";      // localStorage: включал ли этот слушатель радио раньше
const radio = {
  player: null, ready: null,   // плеер и обещание его готовности
  trackId: undefined,          // трек, под который настроено радио; null — эфир молчит
  pending: null,               // снапшот трека, который грузится: покажем его, когда зазвучит
  found: new Map(),            // trackId -> обещание ответа /api/radio (запрашиваем сразу при смене трека)
  candidates: [], cand: 0,     // ролики к треку (лучший + запасные) и какой играем
  videoId: null, ytDuration: 0,
  tuning: 0,                   // номер настройки: ответ на устаревший запрос игнорируем
  ourPause: false,             // паузу поставили мы (angel на паузе), а не слушатель
  loadAt: 0,                   // когда попросили ролик: по этому меряем задержку старта
  lag: 2500,                   // сколько YouTube раскачивается до звука; уточняется на каждом треке
  tapAsked: false,             // просили нажать: время старта тогда не про сеть
  awaitTap: false,             // прямо сейчас ждём нажатия на обложку
  unlocked: false,             // плеер уже играл со звуком: дальше треки включаются сами
  retry: null,                 // {track, attempt, at, text}: повтор после временного сбоя
  bufferingSince: 0, reloadedFor: null, endedAt: 0,
  lastSeek: 0, timer: 0, startCheck: 0,
};
const coverFree = () => !$("cover-wrap").classList.contains("tap");
const radioSay = (text) => { const n = $("radio-status"); if (n.textContent !== text) n.textContent = text; };
const showRetry = (on) => { $("radio-retry").hidden = !on; };
const SAY_ON = "radio on: synced with angel (3 s delay)";
const SAY_OFF_AIR = "station is off air";
const SAY_NO_LINK = "no link to the radio server";
const SAY_NO_YT = "YouTube is unreachable (in Russia a VPN may help)";
const SAY_SLOW = "YouTube stream is too slow here (a VPN may help)";
// встроенный браузер Telegram: там плеер YouTube капризнее, чем в обычном браузере
const TG = typeof window.TelegramWebviewProxy !== "undefined";
const remember = (on) => { try { on ? localStorage.setItem(RADIO_KEY, "1") : localStorage.removeItem(RADIO_KEY); } catch { /* приватный режим */ } };
const remembered = () => { try { return localStorage.getItem(RADIO_KEY) === "1"; } catch { return false; } };
const setTap = (on) => {
  const w = $("cover-wrap");
  w.classList.toggle("tap", on);
  if (!on) w.classList.remove("tapped");
};
// iPhone/iPad (и Telegram на них): звук из встроенного плеера только после нажатия на сам плеер,
// нажатие на нашу кнопку не считается. Поэтому первый старт там — всегда через нажатие на обложку
const IOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
// просим нажать: прозрачный плеер ложится поверх обложки, нажатие на обложку попадает в него.
// Обложка пульсирует, пока ждём; от нажатия расходится волна (tapped)
function askTap() {
  clearTimeout(radio.startCheck); radio.startCheck = 0;
  radio.tapAsked = true;
  radio.awaitTap = true;
  storm = false;
  $("cover-wrap").classList.remove("tapped");
  setTap(true);
  // фокус уже в плеере (прошлое нажатие): возвращаем его странице, чтобы следующее нажатие снова дало blur окна
  if (document.activeElement?.tagName === "IFRAME") document.activeElement.blur();
  if (radio.pending) syncStage("tap");
  radioSay("tap the cover to start the radio");
}

// нажатие ушло в чужой iframe, click страница не получит. Узнаём по blur окна (ПК, Android)
// или по первому отклику плеера после просьбы (iOS) — что раньше
function tapped() {
  if (!radio.awaitTap) return;
  radio.awaitTap = false;
  $("cover-wrap").classList.add("tapped");
  tapWave();
  radioSay("tuning in…");
  if (radio.pending) syncStage("buffer");
  if (radio.player) watchStart(radio.tuning, radio.player);
}

// волна от обложки: три кольца друг за другом
function tapWave() {
  const wrap = $("cover-wrap");
  for (const delay of reduced ? [0] : [0, 140, 280]) {
    const ring = el("span", { className: "tap-wave" });
    ring.setAttribute("aria-hidden", "true");
    ring.style.animationDelay = `${delay}ms`;
    ring.addEventListener("animationend", () => ring.remove(), { once: true });
    setTimeout(() => ring.remove(), 2000); // фоновая вкладка может не дать animationend
    wrap.append(ring);
  }
}

// ---------- загрузка: лог в стиле conda на обложке, пока идёт переход ----------
// Сколько займёт этап, заранее не известно: прогресс прыгает к началу этапа и ползёт к его концу.
const STAGES = { search: [3, 20], player: [20, 50], buffer: [50, 85], tap: [55, 85], align: [85, 98], done: [100, 100] };
const STEP = { search: 0, player: 1, buffer: 2, tap: 2, align: 3, done: 3 }; // какая строка conda сейчас идёт
const SPIN = "|/-\\";
const meter = { stage: null, shown: 0, to: 0, timer: 0, spin: 0 };
function syncStage(name) {
  const [from, to] = STAGES[name];
  meter.stage = name;
  meter.to = to;
  meter.shown = Math.max(meter.shown, from);
  if (!meter.timer) meter.timer = setInterval(drawMeter, 120);
  drawMeter();
}
function hideMeter() {
  clearInterval(meter.timer);
  meter.timer = 0; meter.stage = null; meter.shown = 0;
}
const meterBusy = () => meter.stage !== null && meter.stage !== "done";

// «пакет» — трек, который сейчас загружается: имя, примерный размер (≈128 кбит/с), полоса tqdm
function condaLog() {
  const k = STEP[meter.stage] ?? 0;
  const spin = SPIN[meter.spin % SPIN.length];
  const lines = [`Collecting signal metadata: ${k > 0 ? "done" : spin}`];
  if (k >= 1) lines.push(`Solving environment: ${k > 1 ? "done" : spin}`);
  if (meter.stage === "tap") {
    lines.push("", `Proceed ([y]/n)? tap the cover${meter.spin % 8 < 4 ? " _" : ""}`);
  } else if (k >= 2) {
    const t = radio.pending?.track ?? view.snap?.track;
    const name = (t ? t.title : "signal").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "") || "signal";
    const mb = `${(((t?.duration_ms || 200_000) / 1000) * 16 / 1024).toFixed(1)} MB`;
    const p = k >= 3 ? 100 : Math.min(99, Math.max(0, Math.floor(((meter.shown - 50) / 35) * 100)));
    const bar = "#".repeat(Math.floor(p / 10)) + (p % 10 && p < 100 ? String(p % 10) : "");
    lines.push("", "Downloading and Extracting Packages:",
      `${name.slice(0, 10).padEnd(10)} | ${mb.padStart(6)} | ${bar.padEnd(10)} | ${String(p).padStart(3)}%`);
  }
  if (k >= 3) lines.push("Preparing transaction: done", "Verifying transaction: done", "Executing transaction: done");
  return lines.join("\n");
}
function drawMeter() {
  if (meter.shown < meter.to) meter.shown += (meter.to - meter.shown) * 0.035;
  meter.spin++;
  if (state.sync && transition.active) $("incoming-log").textContent = condaLog();
}

function loadYT() {
  if (radio.ready) return radio.ready;
  const timeout = (ms, reject) => setTimeout(() => reject(new Error("timeout")), ms);
  radio.ready = new Promise((resolve, reject) => {
    if (window.YT?.Player) return resolve(); // скрипт уже загружен прошлой попыткой
    const t = timeout(20_000, reject); // YouTube из РФ бывает очень медленным: не путаем с недоступным
    window.onYouTubeIframeAPIReady = () => { clearTimeout(t); resolve(); };
    const s = el("script", { src: "https://www.youtube.com/iframe_api", async: true });
    s.onerror = () => { clearTimeout(t); reject(new Error("load")); };
    document.head.append(s);
  }).then(() => new Promise((resolve, reject) => {
    const t = timeout(20_000, reject);
    radio.player = new YT.Player("yt", {
      host: "https://www.youtube-nocookie.com",
      width: "100%", height: "100%",
      playerVars: { playsinline: 1, rel: 0, controls: 0, disablekb: 1, fs: 0, iv_load_policy: 3 },
      events: {
        onReady: () => { clearTimeout(t); resolve(radio.player); },
        onStateChange: onRadioState,
        onError: onRadioError,
      },
    });
  }));
  radio.ready.catch(() => { // в следующий раз пробуем заново, с чистым местом под плеер
    radio.ready = null; radio.player = null;
    $("yt-slot").replaceChildren(el("div", { id: "yt" }));
  });
  return radio.ready;
}

// ролик к треку: запрашиваем сразу при смене трека, у радио есть 3 с запаса.
// Помним только удачный ответ про этот трек: ошибку, таймаут или ответ про другой трек спросим заново
function radioLookup(id) {
  let p = radio.found.get(id);
  if (!p) {
    const timeout = new Promise((_, reject) => setTimeout(() => reject(new Error("/api/radio: timeout")), LOOKUP_TIMEOUT_MS));
    p = Promise.race([api("/api/radio"), timeout]).catch((error) => ({ error }));
    radio.found.set(id, p);
    p.then((r) => { if ((r.error || r.track_id !== id || !r.video_id) && radio.found.get(id) === p) radio.found.delete(id); });
    while (radio.found.size > 6) radio.found.delete(radio.found.keys().next().value);
  }
  return p;
}

function onRadioState(e) {
  const S = YT.PlayerState;
  if (e.data === S.BUFFERING || e.data === S.PLAYING) tapped(); // плеер откликнулся: нажатие было
  if (e.data === S.ENDED && radio.videoId) radio.endedAt = performance.now();
  if (e.data !== S.PLAYING) return;
  clearTimeout(radio.startCheck); radio.startCheck = 0;
  if (radio.loadAt && !radio.tapAsked) { // первый звук после загрузки ролика: сколько YouTube раскачивался
    const took = performance.now() - radio.loadAt;
    radio.lag = Math.min(LAG_MAX, Math.max(LAG_MIN, Math.round((radio.lag + took) / 2)));
  }
  radio.loadAt = 0;
  radio.tapAsked = false;
  radio.awaitTap = false;
  radio.ourPause = false;
  radio.unlocked = true;
  radio.bufferingSince = 0;
  radio.retry = null;
  showRetry(false);
  setTap(false);
  radioSay(SAY_ON);
  if (radio.pending) {
    const snap = radio.pending, seq = transition.seq;
    radio.pending = null;
    syncStage("done");
    setTimeout(() => { if (transition.seq === seq) transition.end(snap); hideMeter(); }, 600);
  } else hideMeter();
  follow(stateAt(performance.now() - RADIO_DELAY_MS));
}

// ролик не играет у этого слушателя (регион, запрет встраивания, сбой плеера): пробуем запасной
function onRadioError() {
  const my = radio.tuning;
  // ошибка старого ролика, пока настраиваемся на новый трек, — не наша забота
  if (!state.sync || !radio.videoId || radio.videoId !== radio.candidates[radio.cand]?.video_id) return;
  if (radio.cand + 1 < radio.candidates.length && radio.player) {
    radio.cand++;
    return play(my, radio.player, radio.pending);
  }
  giveUp(my, radio.pending, "this track can't play here (change VPN bro), radio resumes on the next one");
}

function radioStop() {
  clearTimeout(radio.startCheck); radio.startCheck = 0;
  radio.videoId = null;
  radio.loadAt = 0;
  radio.awaitTap = false;
  radio.bufferingSince = 0;
  radio.endedAt = 0;
  setTap(false);
  radio.player?.stopVideo?.();
}

// сколько ещё звучать треку у слушателя (с задержкой радио); неизвестно — бесконечно
function trackLeft(id) {
  const live = stateAt(performance.now());
  if (!live || live.n.track?.id !== id || !live.n.duration_ms) return Infinity;
  return live.n.duration_ms - live.pos + RADIO_DELAY_MS;
}

// настройка не удалась: показываем трек без звука и объясняем почему.
// transient — сбой временный (связь, YouTube): пробуем этот же трек ещё раз, пока он не кончился
function giveUp(my, snap, text, transient = false) {
  if (my !== radio.tuning || !state.sync) return;
  radioStop();
  radio.pending = null;
  hideMeter();
  transition.end(snap);
  if (!transient) {
    radio.retry = null;
    showRetry(false);
    return radioSay(text);
  }
  const id = radio.trackId;
  const r = radio.retry?.track === id ? radio.retry : (radio.retry = { track: id, attempt: 0, at: 0 });
  r.text = `signal not caught: ${text}`;
  const wait = RETRY_DELAYS[r.attempt];
  if (wait !== undefined && trackLeft(id) > wait + 20_000) {
    r.attempt++;
    r.at = performance.now() + wait;
    radioSay(`${r.text}. retrying in ${Math.ceil(wait / 1000)} s (${r.attempt}/${RETRY_DELAYS.length})`);
    return;
  }
  r.at = 0;
  showRetry(true);
  radioSay(`${r.text}. ${wait === undefined ? "press retry or wait for the next track" : "joining on the next track"}`
    + (TG ? ", or open the page in your browser" : ""));
}

// кнопка retry: заново, с чистого листа
function radioRetry() {
  if (!state.sync) return;
  radio.retry = null;
  showRetry(false);
  if (radio.trackId) radio.found.delete(radio.trackId);
  radio.trackId = undefined;
  radioTick();
}

// раз в 250 мс, пока радио включено
function radioTick() {
  if (!state.sync) return;
  const now = performance.now();
  // ролик кончился, а нового трека нет: вдруг поток SSE пропустил смену — спросим сервер
  if (radio.endedAt && now - radio.endedAt > 3000) { radio.endedAt = 0; resume(); }
  const due = stateAt(now - RADIO_DELAY_MS + radio.lag); // что должно звучать, когда догрузится следующий ролик
  if (!due) return;
  const id = due.n.status === "offline" ? null : due.n.track?.id ?? null;
  const r = radio.retry;
  if (id !== null && id === radio.trackId && r?.at && r.track === id && !radio.pending) {
    if (now >= r.at) { r.at = 0; radio.trackId = undefined; } // пора повторить: ниже начнётся настройка
    else radioSay(`${r.text}. retrying in ${Math.ceil((r.at - now) / 1000)} s (${r.attempt}/${RETRY_DELAYS.length})`);
  }
  if (id !== radio.trackId) {
    if (id === null) {
      radio.tuning++; radio.trackId = null; radio.pending = null; radio.retry = null;
      radioStop(); hideMeter(); showRetry(false); transition.end(due.n); radioSay(SAY_OFF_AIR);
    } else tune(id, due.n);
    return;
  }
  if (radio.pending) return; // идёт переход: экран не трогаем
  const heard = stateAt(now - RADIO_DELAY_MS);
  if (heard && heard.n.track?.id === view.snap?.track?.id && heard.n !== view.snap) paint(heard.n);
  else renderBar();
  follow(heard);
}

async function tune(id, snap) {
  const my = ++radio.tuning;
  const stale = () => my !== radio.tuning || !state.sync;
  if (radio.retry?.track !== id) radio.retry = null;
  showRetry(false);
  // старый ролик доигрывает, пока ищем новый (loadVideoById его заменит); старые ожидания снимаем
  clearTimeout(radio.startCheck); radio.startCheck = 0;
  radio.awaitTap = false;
  setTap(false);
  radio.trackId = id;
  radio.pending = snap;
  radio.candidates = []; radio.cand = 0;
  radio.reloadedFor = null; // у каждой настройки один шанс перезагрузить вставший поток
  transition.start();
  syncStage("search");
  radioSay(radio.retry ? `retrying (${radio.retry.attempt}/${RETRY_DELAYS.length})…` : "tuning in…");
  const r = await radioLookup(id);
  if (stale()) return;
  if (r.error) {
    if (r.error.message.endsWith(": 404")) return giveUp(my, snap, "radio is not set up on this station");
    return giveUp(my, snap, SAY_NO_LINK, true);
  }
  if (r.reason === "offline") return giveUp(my, snap, SAY_OFF_AIR);
  if (r.track_id !== id) return giveUp(my, snap, "joining on the next track"); // зашли на стыке треков: этот уже не найти
  if (!r.video_id) {
    if (r.reason === "error") return giveUp(my, snap, SAY_NO_LINK, true); // сервер не достучался до YouTube
    return giveUp(my, snap, r.reason === "quota" ? "radio search limit reached for today"
      : "this track isn't on YouTube, radio resumes on the next one");
  }
  radio.candidates = [{ video_id: r.video_id, duration_ms: r.yt_duration_ms }, ...(r.alternates || [])];
  if (!radio.player) syncStage("player");
  let player;
  try {
    player = await loadYT();
  } catch {
    return giveUp(my, snap, SAY_NO_YT, true);
  }
  if (stale()) return;
  play(my, player, snap);
}

// включить текущий ролик-кандидат с позиции, которую услышит слушатель
function play(my, player, snap) {
  const c = radio.candidates[radio.cand];
  const id = radio.trackId;
  // позиция на момент, когда ролик зазвучит: angel за это время уйдёт вперёд на radio.lag
  const due = stateAt(performance.now() - RADIO_DELAY_MS + radio.lag);
  const at = due && due.n.track?.id === id ? due.pos : 0;
  radio.videoId = c.video_id;
  radio.ytDuration = c.duration_ms;
  radio.bufferingSince = 0;
  radio.endedAt = 0;
  if (due?.n.status !== "playing") {
    player.cueVideoById({ videoId: c.video_id, startSeconds: at / 1000 });
    radio.pending = null;
    hideMeter();
    transition.end(due?.n ?? snap);
    radioSay("angel paused");
    return;
  }
  if (radio.ytDuration && at >= radio.ytDuration - 1000) return giveUp(my, snap, "joining on the next track");
  if (IOS && !radio.unlocked) { // без нажатия на плеер iOS звук не даст: готовим ролик и просим нажать
    player.cueVideoById({ videoId: c.video_id, startSeconds: at / 1000 });
    return askTap();
  }
  if (radio.pending) syncStage("buffer");
  radio.loadAt = performance.now();
  radio.tapAsked = false;
  player.loadVideoById({ videoId: c.video_id, startSeconds: at / 1000 });
  watchStart(my, player);
}

// ролик попросили играть: следим, зазвучал ли. Стоит без загрузки — браузер не дал звук сам, просим нажать;
// грузится и не звучит дольше STALL_MS — YouTube не отдаёт поток, нажатие тут не поможет: повторяем
function watchStart(my, player) {
  clearTimeout(radio.startCheck);
  const t0 = performance.now();
  const check = () => {
    radio.startCheck = 0;
    if (my !== radio.tuning || !state.sync || radio.awaitTap) return;
    const S = YT.PlayerState, st = player.getPlayerState(), waited = performance.now() - t0;
    if (st === S.PLAYING) return;
    if (st === S.BUFFERING && waited >= STALL_MS) return giveUp(my, radio.pending, SAY_SLOW, true);
    if (st !== S.BUFFERING && waited >= BLOCKED_MS) return askTap();
    radio.startCheck = setTimeout(check, 1000);
  };
  radio.startCheck = setTimeout(check, 1000);
}

// держим плеер на позиции, которую слышит слушатель: пауза, продолжение, сдвиг больше допуска
function follow(h) {
  const p = radio.player;
  if (!state.sync || !radio.videoId || radio.pending || radio.awaitTap || !p?.getPlayerState || !h
    || h.n.track?.id !== radio.trackId) return;
  const st = p.getPlayerState();
  const S = YT.PlayerState;
  if (h.n.status === "paused") {
    if (radio.startCheck) { clearTimeout(radio.startCheck); radio.startCheck = 0; }
    if (st === S.PLAYING || st === S.BUFFERING) { radio.ourPause = true; p.pauseVideo(); }
    hideMeter();
    radioSay("angel paused");
    return;
  }
  if (radio.startCheck) return; // ролик только что попросили играть: ждём, что скажет watchStart
  if (radio.ytDuration && h.pos >= radio.ytDuration - 500) return; // ролик кончился раньше трека: ждём следующий
  const now = performance.now();
  // angel продолжил после паузы (наша пауза или ролик подготовлен на паузе)
  if ((st === S.PAUSED && radio.ourPause) || st === S.CUED) {
    radio.ourPause = false;
    p.seekTo((h.pos + SEEK_LEAD_MS) / 1000, true); p.playVideo();
    watchStart(radio.tuning, p);
    return;
  }
  // посреди трека поток встал: один раз перезагружаем ролик на текущей позиции, дальше — повтор с паузой
  if (st === S.BUFFERING) {
    radio.bufferingSince ||= now;
    if (now - radio.bufferingSince > MID_STALL_MS) {
      radio.bufferingSince = 0;
      if (radio.reloadedFor === radio.videoId) return giveUp(radio.tuning, null, SAY_SLOW, true);
      radio.reloadedFor = radio.videoId;
      radioSay("weak signal, re-tuning…");
      p.loadVideoById({ videoId: radio.videoId, startSeconds: (h.pos + SEEK_LEAD_MS) / 1000 });
      watchStart(radio.tuning, p);
    }
    return;
  }
  radio.bufferingSince = 0;
  if (st !== S.PLAYING) return;
  if (Math.abs(p.getCurrentTime() * 1000 - h.pos) > SYNC_TOLERANCE_MS) {
    if (now - radio.lastSeek > 3000) { // после перемотки даём плееру догрузиться
      radio.lastSeek = now;
      p.seekTo((h.pos + SEEK_LEAD_MS) / 1000, true);
    }
  }
}

function toggleSync(on = !state.sync) {
  state.sync = on;
  remember(on);
  $("sync-btn").setAttribute("aria-pressed", String(on));
  $("sync-label").textContent = on ? "sync: on" : "sync";
  $("sync-box").hidden = !on;
  $("cover-wrap").classList.toggle("radio", on);
  clearInterval(radio.timer);
  transitionId++; // переход без радио (если шёл) больше не наш
  radio.retry = null;
  showRetry(false);
  if (on) {
    loadYT().catch(() => {}); // начинаем грузить плеер сразу, пока идёт поиск ролика
    if (state.now?.track) radioLookup(state.now.track.id);
    radio.trackId = undefined;
    radioTick();
    radio.timer = setInterval(radioTick, 250);
  } else {
    radio.tuning++; radio.trackId = undefined; radio.pending = null;
    radioStop(); hideMeter();
    transition.end(state.now);
  }
  return on ? "radio on" : "radio off";
}

// ---------- лор: иногда сквозь интерфейс прорывается голос angel ----------
// Фразы под играющий трек приходят с сервера (/api/lore: YandexGPT по лору владельца + его строки).
// Раз в 50–110 с, пока трек играет, одна фраза на 4–6 с подменяет логотип, название трека или
// всплывает предупреждением станции; интерфейс на это время перекрашивается в цвет обложки.
// ?lore в адресе — просмотр: событие каждые 8 с.
const lore = { trackId: null, lines: {}, used: new Set(), busy: false, titleFor: null };
const LORE_PREVIEW = new URLSearchParams(location.search).has("lore");
const LORE_KINDS = [["title", 35], ["logo", 25], ["warning", 25]];
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
const coverColor = (t) => [t?.color_accent, t?.color_avg].find((c) => /^#[0-9a-f]{6}$/i.test(c || "") && c.toLowerCase() !== NO_COLOR);

async function loadLore() {
  try {
    const r = await api("/api/lore");
    if (r.track_id !== lore.trackId) lore.used.clear();
    lore.trackId = r.track_id;
    lore.lines = r.lines || {};
  } catch { /* без лора станция просто молчит */ }
}

// фраза, которая ещё не звучала на этом треке (если все звучали — любая)
function lorePick(kind) {
  const all = lore.lines[kind] || [];
  const fresh = all.filter((p) => !lore.used.has(p));
  const p = pick(fresh.length ? fresh : all);
  if (p) lore.used.add(p);
  return p;
}

function loreColor(on) {
  const root = document.documentElement;
  const c = on && coverColor(view.snap?.track);
  if (c) root.style.setProperty("--lore", c); else root.style.removeProperty("--lore");
  root.classList.toggle("lore-on", on);
}

const LORE_SHOW = {
  async logo(text) {
    const node = $("logo-name"), top = document.querySelector(".top");
    // длинная фраза: шрифт ужимается под ширину шапки (--len: «> » + фраза + курсор),
    // на телефоне панель связи справа на это время прячется
    top.style.setProperty("--len", String(text.length + 3));
    top.classList.add("lore-logo");
    if (!reduced) glitch(document.querySelector(".logo"), "gl-split", 300);
    decode(node, text, 500);
    await pause(rnd(4000, 6000));
    decode(node, "angel_save_me", 500);
    await pause(600);
    top.classList.remove("lore-logo");
  },
  async title(text) {
    const node = $("np-title");
    lore.titleFor = view.snap?.track?.id;
    node.classList.add("lore"); // paint() не трогает название, пока на нём фраза
    decode(node, text, 600);
    await pause(rnd(4000, 6000));
    if (node.classList.contains("lore")) { // трек мог смениться: тогда paint() уже вернул название сам
      node.classList.remove("lore");
      decode(node, view.snap?.track?.title ?? "", 600);
    }
  },
  async warning(text) {
    const box = $("toast");
    delete $("toast-text").dataset.text;
    $("toast-text").textContent = "";
    box.hidden = false;
    if (!reduced) glitch(box, "gl-split", 260);
    decode($("toast-text"), text, 700);
    await pause(5000);
    if (!reduced) { box.classList.add("out"); await pause(320); box.classList.remove("out"); }
    box.hidden = true;
  },
};

async function loreEvent() {
  const n = view.snap;
  if (lore.busy || !n?.track || n.status !== "playing" || transition.active || document.hidden) return;
  if (lore.trackId !== n.track.id) return loadLore(); // фразы ещё от прошлого трека
  const kinds = LORE_KINDS.filter(([k]) => lore.lines[k]?.length);
  if (!kinds.length) return;
  let r = Math.random() * kinds.reduce((a, [, w]) => a + w, 0);
  const [kind] = kinds.find(([, w]) => (r -= w) < 0);
  lore.busy = true;
  loreColor(true);
  try {
    await LORE_SHOW[kind](lorePick(kind));
  } finally {
    loreColor(false);
    lore.busy = false;
  }
}

function loreLoop(first = true) {
  const delay = LORE_PREVIEW ? 8000 : first ? rnd(20_000, 40_000) : rnd(50_000, 110_000);
  setTimeout(async () => {
    try { await loreEvent(); } finally { loreLoop(false); }
  }, delay);
}

// экран взлома: среди строк проскакивает перехваченная фраза (нового трека или прошлого, если новая не готова)
function loreIntercept() {
  const node = $("incoming-lore");
  delete node.dataset.text;
  node.textContent = "";
  const p = lorePick("intercept");
  if (p) setTimeout(() => { if (transition.active) decode(node, `> перехвачено: ${p}`, 700); }, 500);
}

// ---------- SSE ----------
let es = null, retryTimer = 0, retryDelay = 5000;
let lastSseAt = 0; // когда пришло последнее событие (включая ping сервера раз в 15 с)
const SSE_SILENT_MS = 40_000;
const setConn = (cls, text) => { $("conn").className = `dot ${cls}`; $("conn-text").textContent = text; };
function connect() {
  clearTimeout(retryTimer);
  if (es) es.close();
  es = new EventSource("/api/stream");
  lastSseAt = performance.now();
  es.onopen = () => { retryDelay = 5000; lastSseAt = performance.now(); setConn("live", "link established"); };
  es.onerror = () => {
    if (es.readyState !== EventSource.CLOSED) return setConn("err", "link lost, retrying…");
    // сервер ответил не 200 (лимит 429/503, деплой 502): EventSource сам не повторит — повторяем мы
    setConn("err", "station busy, retrying…");
    clearTimeout(retryTimer);
    retryTimer = setTimeout(connect, retryDelay + Math.random() * 2000);
    retryDelay = Math.min(retryDelay * 2, 60_000);
  };
  for (const ev of ["track", "status", "progress"]) {
    es.addEventListener(ev, (e) => { lastSseAt = performance.now(); renderNow(JSON.parse(e.data), ev); });
  }
  es.addEventListener("ping", () => { lastSseAt = performance.now(); });
}
// Мобильная сеть может молча порвать поток: EventSource остаётся «открытым» и не узнаёт о смене трека.
// Сервер шлёт ping раз в 15 с; тишина дольше SSE_SILENT_MS — поток мёртв, открываем заново
function sseWatchdog() {
  if (document.hidden || !es || es.readyState !== EventSource.OPEN) return;
  if (performance.now() - lastSseAt < SSE_SILENT_MS) return;
  setConn("err", "link lost, retrying…");
  es.close(); es = null;
  resume(); // свежий снапшот и новый поток
}
// Встроенный браузер Telegram замораживает страницу в фоне и рвёт поток.
// При возврате обновляем состояние и, если EventSource сдался, открываем его заново.
function resume() {
  if (document.hidden) return;
  // "track": если в фоне сменился трек, обновятся журнал и радио (renderNow сверяет id)
  api("/api/now")
    .then((n) => { if (!state.now || n.server_time >= state.now.server_time) renderNow(n, "track"); }) // не затираем более свежее из SSE
    .catch((e) => { console.warn("resume /api/now", e); setConn("err", "no link to station"); });
  if (!es || es.readyState === EventSource.CLOSED) connect();
}

// ---------- mood ----------
function drawScope(m) {
  const c = $("scope"), g = c.getContext("2d");
  const W = c.width, H = c.height, pad = 22;
  g.clearRect(0, 0, W, H);
  g.font = "12px 'Share Tech Mono', monospace";
  g.strokeStyle = cssVar("--line"); g.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const x = pad + ((W - 2 * pad) * i) / 4, y = pad + ((H - 2 * pad) * i) / 4;
    g.beginPath(); g.moveTo(x, pad); g.lineTo(x, H - pad); g.stroke();
    g.beginPath(); g.moveTo(pad, y); g.lineTo(W - pad, y); g.stroke();
  }
  g.fillStyle = cssVar("--dim");
  g.fillText("rage", pad + 4, pad + 14);
  g.fillText("euphoria", W - pad - 64, pad + 14);
  g.fillText("melancholy", pad + 4, H - pad - 6);
  g.fillText("chill", W - pad - 44, H - pad - 6);
  if (m.label === "NO_SIGNAL") return;
  const x = pad + m.valence * (W - 2 * pad);
  const y = H - pad - m.energy * (H - 2 * pad);
  g.strokeStyle = cssVar("--sig");
  g.beginPath(); g.moveTo(x, pad); g.lineTo(x, H - pad); g.moveTo(pad, y); g.lineTo(W - pad, y); g.stroke();
  g.fillStyle = cssVar("--act"); g.fillRect(x - 5, y - 5, 10, 10);
}
const BLOCKS = " ▁▂▃▄▅▆▇█";
async function loadMood() {
  try {
    const m = await api(`/api/mood?range=${state.range}`);
    drawScope(m);
    decode($("mood-label"), m.label.toLowerCase());
    decode($("mood-hint"), m.label_hint, 900);
    $("hours").textContent =
      m.hourly_energy.map((e) => (e == null ? "·" : BLOCKS[Math.round(e * 8)])).join("") + "\n00    06    12    18   23";
    $("reasons").replaceChildren(...m.reasons.map((r) => el("li", { textContent: r })));
    return m;
  } catch (e) {
    $("mood-label").textContent = "no data";
    $("reasons").replaceChildren(el("li", { textContent: `analysis unavailable: ${e.message}` }));
  }
}

// ---------- history ----------
async function loadHistory() {
  try {
    const rows = await api("/api/history?limit=40");
    $("log").replaceChildren(
      ...rows.map((r) => {
        const url = r.album_id ? `https://music.yandex.ru/album/${r.album_id}/track/${r.track_id}` : null;
        const name = `${r.artists} — ${r.title}`;
        const tag = r.skipped ? el("span", { className: "skip", textContent: "skip" })
          : r.liked ? el("span", { className: "like", textContent: "♥" }) : el("span");
        return el("li", {},
          el("time", { textContent: clock(r.started_at) }),
          url ? el("a", { href: url, target: "_blank", rel: "noopener", textContent: name }) : el("span", { textContent: name }),
          tag);
      }),
    );
    if (!rows.length) $("log").append(el("li", { className: "dim", textContent: "log is empty: entries appear from the first track" }));
    return rows;
  } catch (e) {
    $("log").replaceChildren(el("li", { className: "dim", textContent: `log unavailable: ${e.message}` }));
  }
}

// ---------- playlist ----------
async function loadPlaylist() {
  try {
    const p = await api("/api/playlist");
    const head = el("div", { className: "pl-head" });
    head.append(el("div", {},
      el("h3", { textContent: p.title }),
      el("div", { className: "dim", textContent: `${p.count} tracks, ${Math.round((p.duration_ms || 0) / 60000)} min` })));
    const list = el("ol", {}, ...p.tracks.slice(0, 50).map((t) => el("li", { textContent: `${t.artists.join(", ")} — ${t.title}` })));
    const go = el("a", { className: "btn", href: p.url, target: "_blank", rel: "noopener" },
      el("span", { className: "glyph", ariaHidden: "true", textContent: "▶" }), "open playlist");
    $("pl").replaceChildren(head, list, go);
    return p;
  } catch {
    /* 404 — плейлист не настроен, оставляем заглушку */
  }
}

// ---------- волна ----------
async function loadWave() {
  try {
    const w = await api("/api/wave");
    if (w.my_wave) { $("wave-btn").href = w.my_wave; $("wave-btn").hidden = false; }
  } catch { /* без волны кнопки просто нет */ }
}

// ---------- CLI ----------
const COMMANDS = {
  help: () => "now · mood [24h|7d|30d] · history · playlist · sync · wave · open now|mood|log|pl · clear\n"
    + "msg <text> — anonymous message to angel (no name or address kept)",
  now: () => {
    const t = state.now?.track;
    const via = VIA[state.now?.via] ? ` (${VIA[state.now.via]})` : "";
    return t ? `${STATUS[state.now.status]}${via}: ${t.artists.join(", ")} — ${t.title}\n${t.url}` : "nothing is playing right now";
  },
  mood: async (arg) => {
    if (arg && ["24h", "7d", "30d"].includes(arg)) setRange(arg);
    const m = await loadMood();
    return m ? `${m.label.toLowerCase()} (${m.label_hint}), tracks: ${m.plays}` : "no data";
  },
  history: async () => { const r = await loadHistory(); return `entries: ${r?.length ?? 0} (module "log")`; },
  playlist: async () => { const p = await loadPlaylist(); return p ? `${p.title}\n${p.url}` : "playlist not configured"; },
  sync: () => toggleSync(),
  wave: async () => {
    const w = await api("/api/wave");
    return [w.my_wave ? `my wave: ${w.my_wave}` : "wave not connected", w.track && `current track: ${w.track}`, w.genre_url && `genre ${w.genre}: ${w.genre_url}`].filter(Boolean).join("\n");
  },
  open: (arg) => { showView(arg); return `opened module ${arg}`; },
  clear: () => "",
  msg: (text, out) => sendMessage(text, out),
};

// ---------- msg: анонимная передача ----------
const sleep = (ms) => new Promise((r) => setTimeout(r, reduced ? 0 : ms));
const MSG_ERR = {
  413: "too long: 500 characters max",
  415: "transmission failed",
  422: "empty message",
  429: "channel overheated. try again in about ten minutes",
  507: "mailbox full. try again tomorrow",
};
let sending = false;
async function sendMessage(text, out) {
  text = (text || "").trim();
  if (!text) return "usage: msg <text>";
  if (text.length > 500) return "> too long: 500 characters max";
  if (sending) return "> channel busy: previous transmission still in progress";
  sending = true;
  // запрос уходит сразу, анимация идёт параллельно и ждёт ответа в конце
  const req = fetch("/api/msg", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  }).then((r) => r.status, () => 0);
  const lines = [];
  const show = (...extra) => { out.textContent = [...lines, ...extra].join("\n"); };
  try {
    // 1. текст на глазах превращается в шифр
    const chars = [...text];
    for (let k = 0; k <= chars.length; k += Math.max(1, Math.ceil(chars.length / 18))) {
      const cipher = chars.map((c, i) => (i < k && c !== " " ? noise() : c)).join("");
      show(`> packet: ${cipher}`);
      await sleep(35);
    }
    lines.push(`> packet: ${chars.map((c) => (c === " " ? " " : noise())).join("")}`);
    // 2. шифрование
    for (let p = 0; p <= 10; p++) {
      show(`> encrypting ▕${"█".repeat(p)}${"░".repeat(10 - p)}▏ ${p * 10}%`);
      await sleep(70);
    }
    lines.push("> encrypting ▕██████████▏ ok");
    // 3. передача: точки бегут, пока не придёт ответ (но не меньше ~0.7 с)
    let status = null;
    req.then((st) => (status = st));
    for (let dots = 0; (status === null || dots < 6) && !reduced; dots++) {
      show(`> transmitting to station angel ${"▸".repeat(dots % 4)}`);
      await sleep(120); // настоящая пауза на каждом шаге: цикл не крутится вхолостую
    }
    status = await req;
    lines.push("> transmitting to station angel ▸▸▸");
    if (status === 204) {
      lines.push("> delivered. sender not recorded.");
    } else {
      lines.push(`> ${MSG_ERR[status] ?? "link dropped. message not delivered"}`);
    }
    show();
  } finally {
    sending = false;
  }
}
async function runCommand(line) {
  const [cmd, arg] = line.trim().split(/\s+/);
  const rest = line.trim().slice(cmd?.length ?? 0).trim(); // всё после команды (для msg)
  const out = $("cli-out");
  if (!cmd) return;
  const fn = COMMANDS[cmd.toLowerCase()];
  try {
    if (!fn) { out.textContent = `${cmd}: command not found. List of commands: help`; return; }
    const res = await fn(cmd.toLowerCase() === "msg" ? rest : arg, out);
    if (res !== undefined) out.textContent = res; // undefined: команда сама нарисовала вывод
  } catch (e) {
    out.textContent = `error: ${e.message}`;
  }
}

function setRange(r) {
  state.range = r;
  document.querySelectorAll(".range button").forEach((b) => b.classList.toggle("on", b.dataset.range === r));
}

// ---------- старт ----------
async function main() {
  sky();
  await boot();
  if (!reduced) glitchLoop();
  document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => showView(b.dataset.view)));
  addEventListener("hashchange", () => showView(location.hash.slice(1)));
  showView(location.hash.slice(1));
  $("sync-btn").addEventListener("click", () => toggleSync());
  $("radio-retry").addEventListener("click", radioRetry);
  // нажатие на обложку в режиме «tap» уходит в плеер YouTube: окно теряет фокус в пользу iframe
  addEventListener("blur", () => setTimeout(() => { if ($("yt-slot").contains(document.activeElement)) tapped(); }, 0));
  document.querySelectorAll(".range button").forEach((b) =>
    b.addEventListener("click", () => { setRange(b.dataset.range); loadMood(); }));
  $("cli").addEventListener("submit", (e) => {
    e.preventDefault();
    const v = $("cmd").value; $("cmd").value = "";
    runCommand(v);
  });
  try { renderNow(await api("/api/now"), "status"); } catch { /* SSE догонит */ }
  connect();
  document.addEventListener("visibilitychange", resume);
  addEventListener("pageshow", (e) => { if (e.persisted) resume(); });
  // сеть вернулась или сменилась (Wi-Fi -> мобильная): старое соединение скорее всего мертво
  // (в фоне не трогаем: resume() там ничего не делает, а при возврате сработает visibilitychange и сторож)
  addEventListener("online", () => { if (document.hidden) return; if (es) { es.close(); es = null; } resume(); });
  setInterval(sseWatchdog, 10_000);
  loadMood(); loadHistory(); loadPlaylist(); loadWave(); loadLore();
  loreLoop();
  // слушал радио раньше: заранее и без звука готовим плеер YouTube, чтобы sync включался быстрее
  if (remembered()) setTimeout(() => loadYT().catch(() => {}), 1500);
  const utc = () => ($("utc").textContent = new Date().toISOString().slice(11, 19));
  utc();
  setInterval(() => { renderBar(); utc(); }, 1000);
  setInterval(loadMood, 120_000);
}
main();
