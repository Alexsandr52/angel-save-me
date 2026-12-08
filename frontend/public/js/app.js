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
  ["> запрос стыковки: станция angel", 280],
  ["> шлюз: давление в норме", 300],
  ["> захват потока yandex.music", 360],
  ["> красное смещение: компенсировано", 300],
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
  box.append(el("div", { className: "granted", textContent: "стыковка завершена" }));
  await wait(500);
  box.remove();
  $("app").hidden = false;
}

// ---------- вкладки ----------
const VIEWS = ["now", "mood", "log", "pl", "term"];
function showView(name) {
  if (!VIEWS.includes(name)) name = "now";
  for (const v of VIEWS) $(`v-${v}`).hidden = v !== name;
  document.querySelectorAll(".tabs button").forEach((b) => {
    const on = b.dataset.view === name;
    b.classList.toggle("on", on);
    if (on) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  if (location.hash.slice(1) !== name) history.replaceState(null, "", name === "now" ? location.pathname : `#${name}`);
  if (name === "term" && matchMedia("(min-width: 1000px)").matches === false) $("cmd").focus({ preventScroll: true });
}

// ---------- now playing ----------
function renderBar() {
  const n = state.now;
  const live = n && n.status !== "offline";
  let p = live ? n.progress_ms : 0;
  if (live && n.status === "playing") p += performance.now() - state.receivedAt;
  const dur = live ? n.duration_ms : 0;
  if (dur) p = Math.min(p, dur);
  $("np-fill").style.width = dur ? `${(p / dur) * 100}%` : "0";
  $("np-pos").textContent = fmt(p);
  $("np-dur").textContent = fmt(dur);
  $("np-approx").textContent = live && n.approx ? "≈ оценка" : "";
}

const STATUS_RU = { playing: "в эфире", paused: "пауза", offline: "вне зоны связи" };
function renderNow(n, event) {
  state.now = n;
  state.receivedAt = performance.now();
  const t = n.track;
  $("np-title").textContent = t ? t.title : "радиотишина";
  $("np-artist").textContent = t ? t.artists.join(", ") : "angel сейчас ничего не слушает";
  $("np-genre").textContent = t?.genre ?? "";
  $("np-status").textContent = STATUS_RU[n.status] + (n.source === "demo" ? " · demo" : "");
  const cover = $("cover");
  if (t?.cover) cover.src = t.cover; else cover.removeAttribute("src");
  const open = $("np-open");
  open.href = t ? t.url : "#";
  open.setAttribute("aria-disabled", String(!t));
  renderBar();

  if (event === "track" && t && t.id !== state.lastTrackId) {
    if (state.lastTrackId !== null && !reduced) {
      const w = $("cover-wrap");
      w.classList.remove("swap"); void w.offsetWidth; w.classList.add("swap");
    }
    if (state.sync && state.lastTrackId !== null) pushSync(t);
    loadHistory();
  }
  if (t) state.lastTrackId = t.id;
  document.title = t && n.status === "playing" ? `▶ ${t.title} — angel save me` : "angel save me";
}

// ---------- sync ----------
function pushSync(t) {
  const feed = $("sync-feed");
  const a = el("a", { href: t.url, target: "_blank", rel: "noopener", textContent: `${t.artists.join(", ")} — ${t.title}` });
  feed.prepend(el("div", {}, el("span", { className: "dim", textContent: `[${clock(Date.now() / 1000)}] входящая передача: ` }), a));
  while (feed.children.length > 5) feed.lastChild.remove();
}
function toggleSync(on = !state.sync) {
  state.sync = on;
  $("sync-btn").setAttribute("aria-pressed", String(on));
  $("sync-label").textContent = on ? "синхрон: вкл" : "синхрон";
  $("sync-box").hidden = !on;
  if (on && state.now?.track) pushSync(state.now.track);
  return on ? "синхрон включён" : "синхрон выключен";
}

// ---------- SSE ----------
let es = null, retryTimer = 0, retryDelay = 5000;
const setConn = (cls, text) => { $("conn").className = `dot ${cls}`; $("conn-text").textContent = text; };
function connect() {
  clearTimeout(retryTimer);
  if (es) es.close();
  es = new EventSource("/api/stream");
  es.onopen = () => { retryDelay = 5000; setConn("live", "связь установлена"); };
  es.onerror = () => {
    if (es.readyState !== EventSource.CLOSED) return setConn("err", "потеря связи, повтор…");
    // сервер ответил не 200 (лимит 429/503, деплой 502): EventSource сам не повторит — повторяем мы
    setConn("err", "станция занята, повтор…");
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
  // "track": если в фоне сменился трек, обновятся журнал и лента синхрона (renderNow сверяет id)
  api("/api/now")
    .then((n) => { if (!state.now || n.server_time >= state.now.server_time) renderNow(n, "track"); }) // не затираем более свежее из SSE
    .catch((e) => { console.warn("resume /api/now", e); setConn("err", "нет связи со станцией"); });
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
    $("mood-label").textContent = m.label.toLowerCase();
    $("mood-ru").textContent = m.label_ru;
    $("hours").textContent =
      m.hourly_energy.map((e) => (e == null ? "·" : BLOCKS[Math.round(e * 8)])).join("") + "\n00    06    12    18   23";
    $("reasons").replaceChildren(...m.reasons.map((r) => el("li", { textContent: r })));
    return m;
  } catch (e) {
    $("mood-label").textContent = "нет данных";
    $("reasons").replaceChildren(el("li", { textContent: `анализ недоступен: ${e.message}` }));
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
    if (!rows.length) $("log").append(el("li", { className: "dim", textContent: "журнал пуст: записи появятся с первого трека" }));
    return rows;
  } catch (e) {
    $("log").replaceChildren(el("li", { className: "dim", textContent: `лог недоступен: ${e.message}` }));
  }
}

// ---------- playlist ----------
async function loadPlaylist() {
  try {
    const p = await api("/api/playlist");
    const head = el("div", { className: "pl-head" });
    head.append(el("div", {},
      el("h3", { textContent: p.title }),
      el("div", { className: "dim", textContent: `${p.count} треков, ${Math.round((p.duration_ms || 0) / 60000)} мин` })));
    const list = el("ol", {}, ...p.tracks.slice(0, 50).map((t) => el("li", { textContent: `${t.artists.join(", ")} — ${t.title}` })));
    const go = el("a", { className: "btn", href: p.url, target: "_blank", rel: "noopener" },
      el("span", { className: "glyph", ariaHidden: "true", textContent: "▶" }), "открыть плейлист");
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
  help: () => "now · mood [24h|7d|30d] · history · playlist · sync · wave · open now|mood|log|pl · clear",
  now: () => {
    const t = state.now?.track;
    return t ? `${STATUS_RU[state.now.status]}: ${t.artists.join(", ")} — ${t.title}\n${t.url}` : "сейчас ничего не играет";
  },
  mood: async (arg) => {
    if (arg && ["24h", "7d", "30d"].includes(arg)) setRange(arg);
    const m = await loadMood();
    return m ? `${m.label.toLowerCase()} (${m.label_ru}), треков: ${m.plays}` : "нет данных";
  },
  history: async () => { const r = await loadHistory(); return `записей: ${r?.length ?? 0} (модуль «журнал»)`; },
  playlist: async () => { const p = await loadPlaylist(); return p ? `${p.title}\n${p.url}` : "плейлист не настроен"; },
  sync: () => toggleSync(),
  wave: async () => {
    const w = await api("/api/wave");
    return [w.my_wave ? `моя волна: ${w.my_wave}` : "волна не подключена", w.track && `текущий трек: ${w.track}`, w.genre_url && `жанр ${w.genre}: ${w.genre_url}`].filter(Boolean).join("\n");
  },
  open: (arg) => { showView(arg); return `открыт модуль ${arg}`; },
  clear: () => "",
};
async function runCommand(line) {
  const [cmd, arg] = line.trim().split(/\s+/);
  const out = $("cli-out");
  if (!cmd) return;
  const fn = COMMANDS[cmd.toLowerCase()];
  try {
    out.textContent = fn ? await fn(arg) : `${cmd}: команда не найдена. Список команд: help`;
  } catch (e) {
    out.textContent = `ошибка: ${e.message}`;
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
  const utc = () => ($("utc").textContent = new Date().toISOString().slice(11, 19));
  utc();
  setInterval(() => { renderBar(); utc(); }, 1000);
  setInterval(loadMood, 120_000);
}
main();
