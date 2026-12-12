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
  }, rnd(1000, 2500));
}


const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const state = {
  now: null,          // последний снапшот /api/now
  receivedAt: 0,      // performance.now() при получении — для экстраполяции прогресса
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

// ---------- now playing ----------
// где сейчас трек у angel: последний прогресс + сколько прошло с его получения
function livePosition() {
  const n = state.now;
  if (!n || n.status === "offline") return 0;
  let p = n.progress_ms;
  if (n.status === "playing") p += performance.now() - state.receivedAt;
  return n.duration_ms ? Math.min(p, n.duration_ms) : p;
}
function renderBar() {
  const n = state.now;
  const live = n && n.status !== "offline";
  const p = livePosition();
  const dur = live ? n.duration_ms : 0;
  $("np-fill").style.width = dur ? `${(p / dur) * 100}%` : "0";
  $("np-pos").textContent = fmt(p);
  $("np-dur").textContent = fmt(dur);
  $("np-approx").textContent = live && n.approx ? "≈ estimate" : "";
}

const STATUS = { playing: "on air", paused: "paused", offline: "out of range" };
const VIA = { phone: "from phone", tablet: "from tablet", computer: "from computer", web: "from browser",
  speaker: "from speaker", tv: "from TV", car: "from car", watch: "from watch" };
function renderNow(n, event) {
  state.now = n;
  state.receivedAt = performance.now();
  const t = n.track;
  decode($("np-title"), t ? t.title : "radio silence");
  decode($("np-artist"), t ? t.artists.join(", ") : "angel is not listening to anything right now", 900);
  $("np-genre").textContent = t?.genre ?? "";
  $("np-via").textContent = VIA[n.via] ?? "";
  $("np-status").textContent = STATUS[n.status] + (n.source === "demo" ? " · demo" : "");
  document.documentElement.dataset.status = n.status;
  const cover = $("cover");
  if (t?.cover) cover.src = t.cover; else cover.removeAttribute("src");
  const open = $("np-open");
  open.href = t ? t.url : "#";
  open.setAttribute("aria-disabled", String(!t));
  renderBar();

  if (event === "track" && t && t.id !== state.lastTrackId) {
    if (state.lastTrackId !== null && !reduced && coverFree()) {
      const w = $("cover-wrap");
      w.classList.remove("swap"); void w.offsetWidth; w.classList.add("swap");
    }
    loadHistory();
  }
  if (t) state.lastTrackId = t.id;
  if (state.sync) radioUpdate();
  document.title = t && n.status === "playing" ? `▶ ${t.title} — angel save me` : "angel save me";
}

// ---------- радио (sync): плеер YouTube, синхронный с angel ----------
// Звук играет официальный встроенный плеер YouTube (канал «… - Topic»: вместо видео обложка),
// сервер только подбирает ролик к текущему треку. Скрипт YouTube грузится после нажатия sync;
// тем, кто уже включал радио, — заранее, в фоне и без звука, чтобы старт был быстрее.
const SYNC_TOLERANCE_MS = 2500;
const SEEK_LEAD_MS = 1000;      // перемотка тоже буферизуется: прыгаем чуть вперёд
const RADIO_KEY = "radio";      // localStorage: включал ли этот слушатель радио раньше
const radio = {
  player: null, ready: null,   // плеер и обещание его готовности
  trackId: null,               // трек, под который настроено радио (или настраивается)
  videoId: null, ytDuration: 0,
  tuning: 0,                   // номер настройки: ответ на устаревший запрос игнорируем
  ourPause: false,             // паузу поставили мы (angel на паузе), а не слушатель
  loadAt: 0,                   // когда попросили ролик: по этому меряем задержку старта
  lag: 2500,                   // сколько YouTube раскачивается до звука; уточняется на каждом треке
  tapAsked: false,             // просили нажать на плеер: время старта тогда не про сеть
  timer: 0, startCheck: 0,
};
const coverFree = () => !state.sync;
const radioSay = (text) => { $("radio-status").textContent = text; };
const SAY_ON = "radio on: synced with angel";
const SAY_OFF_AIR = "station is off air";
const remember = (on) => { try { on ? localStorage.setItem(RADIO_KEY, "1") : localStorage.removeItem(RADIO_KEY); } catch { /* приватный режим */ } };
const remembered = () => { try { return localStorage.getItem(RADIO_KEY) === "1"; } catch { return false; } };

// ---------- полоса «synchronization» ----------
// Сколько займёт каждый этап, заранее не известно: полоса прыгает к началу этапа
// и дальше медленно ползёт к его концу, не доходя до него.
const STAGES = {
  search: [3, 20, "searching the track"],
  player: [20, 50, "loading YouTube"],
  buffer: [50, 85, "buffering"],
  tap: [55, 85, "tap the player if it doesn't start"],
  align: [85, 98, "aligning with angel"],
  done: [100, 100, "synced"],
};
const meter = { shown: 0, from: 0, to: 0, timer: 0, hideTimer: 0 };
function syncStage(name) {
  const [from, to, label] = STAGES[name];
  clearTimeout(meter.hideTimer);
  if ($("sync-meter").hidden) meter.shown = 0;
  $("sync-meter").hidden = false;
  $("sync-stage").textContent = `synchronization: ${label}`;
  meter.from = from; meter.to = to;
  meter.shown = Math.max(meter.shown, from);
  if (!meter.timer) meter.timer = setInterval(drawMeter, 150);
  drawMeter();
  if (name === "done") meter.hideTimer = setTimeout(hideMeter, 1500);
}
function drawMeter() {
  if (meter.shown < meter.to) meter.shown += (meter.to - meter.shown) * 0.035;
  const p = Math.floor(meter.shown);
  $("sync-fill").style.width = `${p}%`;
  $("sync-pct").textContent = `${p}%`;
}
function hideMeter() {
  clearInterval(meter.timer); clearTimeout(meter.hideTimer);
  meter.timer = 0;
  $("sync-meter").hidden = true;
}
const meterBusy = () => !$("sync-meter").hidden && meter.to < 100;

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
      // без кнопок и полоски: слушатель не уводит плеер от позиции angel
      playerVars: { playsinline: 1, rel: 0, controls: 0, disablekb: 1, fs: 0, iv_load_policy: 3 },
      events: {
        onReady: () => { clearTimeout(t); resolve(radio.player); },
        onStateChange: onRadioState,
        onError: () => { hideMeter(); radioSay("this track can't play here, radio resumes on the next one"); },
      },
    });
  }));
  radio.ready.catch(() => { // в следующий раз пробуем заново, с чистым местом под плеер
    radio.ready = null; radio.player = null;
    $("yt-slot").replaceChildren(el("div", { id: "yt" }));
  });
  return radio.ready;
}

function onRadioState(e) {
  if (e.data !== YT.PlayerState.PLAYING) return;
  clearTimeout(radio.startCheck);
  if (radio.loadAt && !radio.tapAsked) { // первый звук после загрузки ролика: сколько YouTube раскачивался
    const took = performance.now() - radio.loadAt;
    if (took < 30_000) radio.lag = Math.round((radio.lag + took) / 2);
  }
  radio.loadAt = 0;
  radio.tapAsked = false;
  radio.ourPause = false;
  radioSay(SAY_ON);
  if (meterBusy()) syncStage("align");
  follow(); // старт мог занять время: сразу подтягиваем позицию
}

function radioStop() {
  clearTimeout(radio.startCheck);
  radio.videoId = null;
  radio.loadAt = 0;
  radio.player?.stopVideo?.();
}

// вызывается на каждом событии SSE, пока радио включено
function radioUpdate() {
  const n = state.now;
  if (!n?.track || n.status === "offline") {
    radio.tuning++; radio.trackId = null; radioStop(); hideMeter(); radioSay(SAY_OFF_AIR);
    return;
  }
  if (n.track.id !== radio.trackId) tune(n.track.id);
  else follow();
}

async function tune(trackId) {
  const my = ++radio.tuning;
  const stale = () => my !== radio.tuning || !state.sync;
  const fail = (text) => { if (!stale()) { hideMeter(); radioSay(text); } };
  radio.trackId = trackId; // до ответа сервера: события прогресса не запускают поиск повторно
  radioStop();
  syncStage("search");
  radioSay("tuning in…");
  let r;
  try {
    r = await api("/api/radio");
  } catch (e) {
    return fail(e.message.endsWith(": 404") ? "radio is not set up on this station" : "radio link failed, retrying on the next track");
  }
  if (stale()) return;
  // сервер уже на другом треке: событие о нём вот-вот придёт по SSE и запустит настройку заново
  if (r.track_id !== trackId) return;
  if (!r.video_id) {
    return fail(r.reason === "quota" ? "radio search limit reached for today"
      : r.reason === "error" ? "radio link failed, retrying on the next track"
      : r.reason === "offline" ? SAY_OFF_AIR
      : "this track isn't on YouTube, radio resumes on the next one");
  }
  let player;
  if (!radio.player) syncStage("player");
  try {
    player = await loadYT();
  } catch {
    return fail("YouTube is unreachable. In Russia you may need a VPN");
  }
  if (stale()) return;
  radio.videoId = r.video_id;
  radio.ytDuration = r.yt_duration_ms;
  if (state.now.status !== "playing") {
    player.cueVideoById({ videoId: r.video_id, startSeconds: livePosition() / 1000 });
    hideMeter();
    radioSay("angel paused");
    return;
  }
  // стартуем с упреждением: пока YouTube раскачивается, angel уйдёт вперёд на radio.lag
  const at = livePosition() + radio.lag;
  if (radio.ytDuration && at >= radio.ytDuration - 1000) { radio.videoId = null; return fail("joining on the next track"); }
  syncStage("buffer");
  radio.loadAt = performance.now();
  radio.tapAsked = false;
  player.loadVideoById({ videoId: r.video_id, startSeconds: at / 1000 });
  // браузер мог не дать запустить звук без нажатия. Медленная загрузка выглядит так же
  // (плеер ещё не стартовал), поэтому ждём подольше и просим мягко
  clearTimeout(radio.startCheck);
  radio.startCheck = setTimeout(() => {
    const st = player.getPlayerState();
    if (stale() || (st !== YT.PlayerState.UNSTARTED && st !== YT.PlayerState.CUED)) return;
    radio.tapAsked = true;
    syncStage("tap");
    radioSay("if the radio doesn't start, tap the player");
  }, 10_000);
}

// держим плеер рядом с позицией angel: пауза, продолжение, сдвиг больше допуска
function follow() {
  const p = radio.player;
  if (!state.sync || !radio.videoId || !p?.getPlayerState) return;
  const n = state.now;
  const st = p.getPlayerState();
  const S = YT.PlayerState;
  if (n.status === "paused") {
    if (st === S.PLAYING || st === S.BUFFERING) { radio.ourPause = true; p.pauseVideo(); }
    hideMeter();
    radioSay("angel paused");
    return;
  }
  const target = livePosition();
  if (radio.ytDuration && target >= radio.ytDuration - 500) return; // ролик кончился раньше трека: ждём следующий
  // angel продолжил после паузы (наша пауза или ролик только подготовлен на паузе)
  if ((st === S.PAUSED && radio.ourPause) || st === S.CUED) {
    radio.ourPause = false;
    syncStage("align");
    p.seekTo((target + SEEK_LEAD_MS) / 1000, true); p.playVideo();
    return;
  }
  if (st !== S.PLAYING) return;
  if (Math.abs(p.getCurrentTime() * 1000 - target) > SYNC_TOLERANCE_MS) {
    syncStage("align");
    p.seekTo((target + SEEK_LEAD_MS) / 1000, true);
  } else if (meterBusy()) {
    syncStage("done");
  }
}

function toggleSync(on = !state.sync) {
  state.sync = on;
  remember(on);
  $("sync-btn").setAttribute("aria-pressed", String(on));
  $("sync-label").textContent = on ? "sync: on" : "sync";
  $("sync-box").hidden = !on;
  $("cover-wrap").classList.toggle("radio", on);
  $("yt-slot").hidden = !on;
  clearInterval(radio.timer);
  if (on) {
    loadYT().catch(() => {}); // начинаем грузить плеер сразу, пока идёт поиск ролика
    radio.trackId = null;
    radioUpdate();
    radio.timer = setInterval(follow, 3000);
  } else {
    radio.tuning++; radio.trackId = null; radioStop(); hideMeter();
  }
  return on ? "radio on" : "radio off";
}

// ---------- SSE ----------
let es = null, retryTimer = 0, retryDelay = 5000;
const setConn = (cls, text) => { $("conn").className = `dot ${cls}`; $("conn-text").textContent = text; };
function connect() {
  clearTimeout(retryTimer);
  if (es) es.close();
  es = new EventSource("/api/stream");
  es.onopen = () => { retryDelay = 5000; setConn("live", "link established"); };
  es.onerror = () => {
    if (es.readyState !== EventSource.CLOSED) return setConn("err", "link lost, retrying…");
    // сервер ответил не 200 (лимит 429/503, деплой 502): EventSource сам не повторит — повторяем мы
    setConn("err", "station busy, retrying…");
    clearTimeout(retryTimer);
    retryTimer = setTimeout(connect, retryDelay + Math.random() * 2000);
    retryDelay = Math.min(retryDelay * 2, 60_000);
  };
  for (const ev of ["track", "status", "progress"]) {
    es.addEventListener(ev, (e) => renderNow(JSON.parse(e.data), ev));
  }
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
    const via = VIA[state.now.via] ? ` (${VIA[state.now.via]})` : "";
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
  loadMood(); loadHistory(); loadPlaylist(); loadWave();
  // слушал радио раньше: заранее и без звука готовим плеер YouTube, чтобы sync включался быстрее
  if (remembered()) setTimeout(() => loadYT().catch(() => {}), 1500);
  const utc = () => ($("utc").textContent = new Date().toISOString().slice(11, 19));
  utc();
  setInterval(() => { renderBar(); utc(); }, 1000);
  setInterval(loadMood, 120_000);
}
main();
