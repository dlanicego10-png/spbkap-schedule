// Виджет СПб КАП • 18 143-26 для iPhone (приложение Scriptable)
// Размеры: Малый (2×2), Средний (4×2 — до 6 пар!), Большой (4×4) и Экран блокировки

const CONFIG = /*__SPBKAP_CONFIG__*/ {
  theme: "obsidian",     // obsidian | oled | mono | graphite | midnight | light
  accent: "blue",        // blue | indigo | emerald | amber | pink | mono
  bgOpacity: 92,         // 0..100 (0 = полностью прозрачный фон)
  rowOpacity: 88,        // 0..100 (прозрачность плашек пар)
  showBorder: true,
  showTeacher: true,
  showRoom: true,
  showUpdated: true,
  density: "auto",       // auto | compact | full
  fontScale: "normal",   // small | normal | large
  title: ""              // пусто = "СПб КАП"
};

const META_URL = "https://dlanicego10-png.github.io/spbkap-schedule/data/meta.json";
const SITE_URL = "https://dlanicego10-png.github.io/spbkap-schedule/";
const CACHE_NAME = "spbkap_meta_cache_v1.json";

const THEMES = {
  obsidian: { light: false, bgTop: "#171C28", bgBot: "#0F1117", row: "#1F2533", border: "#2B3447", text: "#F9FAFB", textSoft: "#F3F4F6", sub: "#9CA3AF", muted: "#6B7280" },
  oled:     { light: false, bgTop: "#09090B", bgBot: "#000000", row: "#141418", border: "#26262C", text: "#FAFAFA", textSoft: "#F4F4F5", sub: "#A1A1AA", muted: "#71717A" },
  mono:     { light: false, bgTop: "#141414", bgBot: "#0A0A0A", row: "#1F1F1F", border: "#303030", text: "#FFFFFF", textSoft: "#F5F5F5", sub: "#A3A3A3", muted: "#737373" },
  graphite: { light: false, bgTop: "#20242C", bgBot: "#16181D", row: "#282D38", border: "#363C4A", text: "#F3F4F6", textSoft: "#E5E7EB", sub: "#9CA3AF", muted: "#6B7280" },
  midnight: { light: false, bgTop: "#121C30", bgBot: "#0B1220", row: "#1A2742", border: "#2A3B5E", text: "#F8FAFC", textSoft: "#E2E8F0", sub: "#94A3B8", muted: "#64748B" },
  light:    { light: true,  bgTop: "#FFFFFF", bgBot: "#EBEEF3", row: "#E5EAF2", border: "#CBD5E1", text: "#111827", textSoft: "#1F2937", sub: "#4B5563", muted: "#6B7280" },
};

const ACCENTS = {
  blue:    { main: "#2563EB", soft: "#93C5FD", softLight: "#1D4ED8", bg: "#1D325A", bgLight: "#DBEAFE" },
  indigo:  { main: "#6366F1", soft: "#A5B4FC", softLight: "#4338CA", bg: "#23265A", bgLight: "#E0E7FF" },
  emerald: { main: "#10B981", soft: "#6EE7B7", softLight: "#047857", bg: "#123A30", bgLight: "#D1FAE5" },
  amber:   { main: "#F59E0B", soft: "#FBBF24", softLight: "#B45309", bg: "#3B2C11", bgLight: "#FEF3C7" },
  pink:    { main: "#EC4899", soft: "#F9A8D4", softLight: "#BE185D", bg: "#431932", bgLight: "#FCE7F3" },
  mono:    { main: "#E5E7EB", soft: "#F5F5F5", softLight: "#111827", bg: "#2B2B2B", bgLight: "#E5E7EB" },
};

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, Number(v) || 0));
}

function getPalette() {
  const t = THEMES[CONFIG.theme] || THEMES.obsidian;
  const a = ACCENTS[CONFIG.accent] || ACCENTS.blue;
  const mult = CONFIG.fontScale === "small" ? 0.9 : (CONFIG.fontScale === "large" ? 1.12 : 1.0);
  const bgA = clamp(CONFIG.bgOpacity, 0, 100) / 100;
  const rowA = clamp(CONFIG.rowOpacity, 0, 100) / 100;
  return {
    light: t.light,
    mult,
    bgA,
    rowA,
    bgTop: new Color(t.bgTop, bgA),
    bgBot: new Color(t.bgBot, bgA),
    borderHex: t.border,
    border: CONFIG.showBorder ? new Color(t.border, bgA > 0 ? Math.min(0.85, bgA * 0.5 + 0.25) : 0.35) : new Color("#000000", 0),
    rowBg: new Color(t.row, rowA),
    rowBorder: new Color(t.border, rowA > 0.08 ? Math.min(0.75, rowA) : 0),
    rowNowBg: new Color(a.main, t.light ? Math.max(rowA * 0.22, 0.16) : Math.max(rowA * 0.32, 0.24)),
    rowNowBorder: new Color(t.light ? a.softLight : a.soft, 0.8),
    rowExamBg: new Color(t.light ? "#FEF3C7" : "#3B2C11", Math.max(rowA, 0.45)),
    rowExamBorder: new Color(t.light ? "#D97706" : "#D99B1E", 0.82),
    text: new Color(t.text),
    textSoft: new Color(t.textSoft),
    sub: new Color(t.sub),
    muted: new Color(t.muted),
    accent: new Color(t.light ? a.softLight : a.soft),
    accentBg: new Color(t.light ? a.bgLight : a.bg, 0.92),
    emerald: new Color(t.light ? "#059669" : "#34D399"),
    amber: new Color(t.light ? "#92400E" : "#FBBF24"),
    amberBg: new Color(t.light ? "#FEF3C7" : "#3B2C11", 0.92),
    titleText: (CONFIG.title && String(CONFIG.title).trim()) || "СПб КАП",
  };
}

function mskNow() {
  const d = new Date(Date.now() + 3 * 3600 * 1000);
  const y = d.getUTCFullYear();
  const m = d.getUTCMonth();
  const day = d.getUTCDate();
  const hh = d.getUTCHours();
  const mm = d.getUTCMinutes();
  const pad = (n) => String(n).padStart(2, "0");
  const todayIso = `${y}-${pad(m + 1)}-${pad(day)}`;
  const tom = new Date(Date.UTC(y, m, day + 1));
  const tomorrowIso = `${tom.getUTCFullYear()}-${pad(tom.getUTCMonth() + 1)}-${pad(tom.getUTCDate())}`;
  return { todayIso, tomorrowIso, nowMin: hh * 60 + mm };
}

function pluralPairs(n) {
  const a = n % 10;
  const b = n % 100;
  if (a === 1 && b !== 11) return `${n} пара`;
  if (a >= 2 && a <= 4 && (b < 10 || b >= 20)) return `${n} пары`;
  return `${n} пар`;
}

async function loadMeta() {
  const fm = FileManager.local();
  const cachePath = fm.joinPath(fm.documentsDirectory(), CACHE_NAME);
  try {
    const req = new Request(`${META_URL}?t=${Date.now()}`);
    req.timeoutInterval = 10;
    const data = await req.loadJSON();
    if (data && Array.isArray(data.weeks)) {
      fm.writeString(cachePath, JSON.stringify(data));
      return data;
    }
  } catch (_) {}
  if (fm.fileExists(cachePath)) {
    try { return JSON.parse(fm.readString(cachePath)); } catch (_) {}
  }
  return null;
}

function getDayTitle(day, nowInfo) {
  if (day.date_iso === nowInfo.todayIso) return `Сегодня • ${day.short_date}`;
  if (day.date_iso === nowInfo.tomorrowIso) return `Завтра • ${day.short_date}`;
  return `${day.day} • ${day.short_date}`;
}

function buildSnapshot(meta) {
  if (!meta || !Array.isArray(meta.weeks) || !meta.weeks.length) return null;
  const week = meta.weeks[0];
  if (!Array.isArray(week.days)) return null;

  const nowInfo = mskNow();
  const upcoming = [];
  let nextLesson = null;
  let nextLabel = "РАСПИСАНИЕ";
  let nextIsNow = false;

  for (const day of week.days) {
    if (!day.lessons || !day.lessons.length) continue;
    const isToday = day.date_iso === nowInfo.todayIso;
    const isTomorrow = day.date_iso === nowInfo.tomorrowIso;
    const isFuture = day.date_iso > nowInfo.todayIso;
    if (!isToday && !isFuture) continue;
    if (isToday && day.lessons.every((l) => l.end_min <= nowInfo.nowMin)) continue;

    upcoming.push(day);
    if (!nextLesson) {
      for (const l of day.lessons) {
        if (!isToday || l.end_min > nowInfo.nowMin) {
          nextLesson = l;
          if (isToday && nowInfo.nowMin >= l.start_min && nowInfo.nowMin < l.end_min) {
            nextLabel = "СЕЙЧАС ИДЁТ";
            nextIsNow = true;
          } else if (isToday) nextLabel = "СЕГОДНЯ ДАЛЕЕ";
          else if (isTomorrow) nextLabel = "ЗАВТРА";
          else nextLabel = `${day.day.toUpperCase()} • ${day.short_date}`;
          break;
        }
      }
    }
  }

  if (!upcoming.length) {
    for (const day of week.days) {
      if (!day.lessons || !day.lessons.length) continue;
      upcoming.push(day);
      if (!nextLesson) {
        nextLesson = day.lessons[0];
        nextLabel = `${day.day.toUpperCase()} • ${day.short_date}`;
      }
      if (upcoming.length >= 2) break;
    }
  }

  const updTime = meta.updated_at ? (meta.updated_at.slice(11, 16) || meta.updated_at) : "";
  return {
    primary: upcoming[0] || null,
    secondary: upcoming[1] || null,
    nextLesson,
    nextLabel,
    nextIsNow,
    updLabel: updTime ? `обн. ${updTime}` : "",
    nowInfo,
  };
}

function makeBaseWidget(p, padV = 10, padH = 11) {
  const w = new ListWidget();
  if (p.bgA > 0) {
    const grad = new LinearGradient();
    grad.colors = [p.bgTop, p.bgBot];
    grad.locations = [0, 1];
    w.backgroundGradient = grad;
  } else {
    w.backgroundColor = new Color("#000000", 0);
  }
  w.setPadding(padV, padH, padV, padH);
  w.url = SITE_URL;
  w.refreshAfterDate = new Date(Date.now() + 30 * 60 * 1000);
  return w;
}

function addPill(parent, text, bgColor, textColor, fontSize = 9.5, px = 6, py = 1.5) {
  const pill = parent.addStack();
  pill.backgroundColor = bgColor;
  pill.cornerRadius = 999;
  pill.setPadding(py, px, py, px);
  const t = pill.addText(text);
  t.font = Font.boldSystemFont(fontSize);
  t.textColor = textColor;
  t.lineLimit = 1;
  return pill;
}

function addLessonRow(parent, lesson, isToday, nowMin, p, mode) {
  // mode: "full" (2 строки), "compact" (1 строка, 4..5 пар), "ultra" (1 строка, 6 пар)
  const isNow = isToday && nowMin >= lesson.start_min && nowMin < lesson.end_min;
  const row = parent.addStack();
  row.layoutHorizontally();
  row.centerAlignContent();
  row.spacing = mode === "ultra" ? 5 : 7;
  row.cornerRadius = mode === "ultra" ? 7 : 10;

  if (lesson.is_exam) {
    row.backgroundColor = p.rowExamBg;
    row.borderColor = p.rowExamBorder;
    row.borderWidth = 1;
  } else if (isNow) {
    row.backgroundColor = p.rowNowBg;
    row.borderColor = p.rowNowBorder;
    row.borderWidth = 1;
  } else if (p.rowA > 0) {
    row.backgroundColor = p.rowBg;
    row.borderColor = p.rowBorder;
    row.borderWidth = p.rowA > 0.1 ? 0.75 : 0;
  }

  if (mode === "ultra") row.setPadding(1.5, 6, 1.5, 5);
  else if (mode === "compact") row.setPadding(2.5, 7, 2.5, 6);
  else row.setPadding(4.5, 8, 4.5, 7);

  const timeCol = row.addStack();
  timeCol.layoutVertically();
  timeCol.size = new Size(mode === "full" ? 34 : 32, 0);
  const t1 = timeCol.addText(lesson.start);
  t1.font = Font.boldSystemFont((mode === "ultra" ? 8.5 : (mode === "compact" ? 9 : 9.5)) * p.mult);
  t1.textColor = lesson.is_exam ? p.amber : p.accent;
  t1.lineLimit = 1;
  if (mode === "full") {
    const t2 = timeCol.addText(lesson.end);
    t2.font = Font.mediumSystemFont(9 * p.mult);
    t2.textColor = lesson.is_exam ? p.amber : p.sub;
    t2.lineLimit = 1;
  }

  const mainCol = row.addStack();
  mainCol.layoutVertically();
  const subj = mainCol.addText(lesson.subject);
  subj.font = Font.boldSystemFont((mode === "ultra" ? 9.5 : (mode === "compact" ? 10.5 : 11.5)) * p.mult);
  subj.textColor = p.textSoft;
  subj.lineLimit = 1;
  if (mode === "full" && CONFIG.showTeacher && lesson.teacher) {
    const teach = mainCol.addText(lesson.teacher);
    teach.font = Font.systemFont(9.2 * p.mult);
    teach.textColor = p.sub;
    teach.lineLimit = 1;
  }

  if (mode !== "full" && CONFIG.showTeacher && lesson.teacher) {
    const tShort = row.addText(lesson.teacher.split(" ")[0]);
    tShort.font = Font.systemFont((mode === "ultra" ? 7.8 : 8.5) * p.mult);
    tShort.textColor = p.sub;
    tShort.lineLimit = 1;
  }

  row.addSpacer();

  if (CONFIG.showRoom && lesson.room) {
    addPill(row, lesson.room, p.amberBg, p.amber, (mode === "ultra" ? 8 : 9) * p.mult, mode === "ultra" ? 5 : 6, mode === "ultra" ? 1 : 1.5);
  }
}

function buildSmall(snap, p) {
  const w = makeBaseWidget(p, 13, 13);
  const top = w.addStack();
  top.layoutHorizontally();
  top.centerAlignContent();
  addPill(top, "18 143-26", p.accentBg, p.accent, 9.5 * p.mult, 7, 2);
  top.addSpacer();
  w.addSpacer(8);

  if (!snap || !snap.nextLesson) {
    const lbl = w.addText("НЕТ ДАННЫХ");
    lbl.font = Font.boldSystemFont(9.5 * p.mult);
    lbl.textColor = p.sub;
    w.addSpacer(4);
    const msg = w.addText("Проверьте интернет");
    msg.font = Font.boldSystemFont(14 * p.mult);
    msg.textColor = p.text;
    w.addSpacer();
    return w;
  }

  const lbl = w.addText(snap.nextLabel);
  lbl.font = Font.boldSystemFont(9.5 * p.mult);
  lbl.textColor = snap.nextIsNow ? p.emerald : p.sub;
  lbl.lineLimit = 1;
  w.addSpacer(4);

  const subj = w.addText(snap.nextLesson.subject);
  subj.font = Font.boldSystemFont(14.5 * p.mult);
  subj.textColor = p.text;
  subj.lineLimit = 3;
  subj.minimumScaleFactor = 0.72;
  w.addSpacer();

  const bot = w.addStack();
  bot.layoutHorizontally();
  bot.centerAlignContent();
  const timeTxt = bot.addText(`${snap.nextLesson.start}–${snap.nextLesson.end}`);
  timeTxt.font = Font.semiboldSystemFont(11.5 * p.mult);
  timeTxt.textColor = p.textSoft;
  timeTxt.lineLimit = 1;
  bot.addSpacer();
  if (CONFIG.showRoom && snap.nextLesson.room) {
    addPill(bot, snap.nextLesson.room, p.amberBg, p.amber, 10 * p.mult, 7, 2);
  }
  return w;
}

function buildMedium(snap, p) {
  const count = (snap && snap.primary) ? snap.primary.lessons.length : 0;
  const isSix = count >= 6;
  const w = makeBaseWidget(p, isSix ? 6 : 9, 10);
  const head = w.addStack();
  head.layoutHorizontally();
  head.centerAlignContent();

  if (!snap || !snap.primary) {
    const t = head.addText(`${p.titleText} • 18 143-26`);
    t.font = Font.boldSystemFont(12 * p.mult);
    t.textColor = p.text;
    w.addSpacer();
    const empty = w.addText("Нет данных о расписании");
    empty.font = Font.systemFont(12 * p.mult);
    empty.textColor = p.sub;
    w.addSpacer();
    return w;
  }

  const title = head.addText(getDayTitle(snap.primary, snap.nowInfo));
  title.font = Font.boldSystemFont((isSix ? 10.5 : 12) * p.mult);
  title.textColor = p.text;
  title.lineLimit = 1;
  head.addSpacer();
  addPill(head, pluralPairs(count), p.accentBg, p.accent, (isSix ? 8.5 : 9.5) * p.mult, 6, 1.5);

  w.addSpacer(isSix ? 3 : 5);

  const isToday = snap.primary.date_iso === snap.nowInfo.todayIso;
  const maxRows = Math.min(count, 6);
  let mode = "full";
  if (CONFIG.density === "compact" || maxRows >= 4) mode = maxRows >= 6 ? "ultra" : "compact";
  if (CONFIG.density === "full" && maxRows <= 3) mode = "full";

  for (let i = 0; i < maxRows; i++) {
    addLessonRow(w, snap.primary.lessons[i], isToday, snap.nowInfo.nowMin, p, mode);
    if (i < maxRows - 1) w.addSpacer(isSix ? 2 : 3);
  }
  w.addSpacer();
  return w;
}

function buildLarge(snap, p) {
  const w = makeBaseWidget(p, 10, 11);
  const head = w.addStack();
  head.layoutHorizontally();
  head.centerAlignContent();
  const title = head.addText(`${p.titleText} • 18 143-26`);
  title.font = Font.boldSystemFont(12.5 * p.mult);
  title.textColor = p.text;
  head.addSpacer();
  if (CONFIG.showUpdated && snap && snap.updLabel) {
    const upd = head.addText(snap.updLabel);
    upd.font = Font.systemFont(9 * p.mult);
    upd.textColor = p.muted;
  }
  w.addSpacer(6);

  if (!snap || !snap.primary) {
    const empty = w.addText("Нет данных о расписании");
    empty.font = Font.systemFont(12.5 * p.mult);
    empty.textColor = p.sub;
    w.addSpacer();
    return w;
  }

  const total = snap.primary.lessons.length + (snap.secondary ? snap.secondary.lessons.length : 0);
  const mode = (CONFIG.density === "compact" || total > 6) ? (total >= 10 ? "ultra" : "compact")
    : (CONFIG.density === "full" && total <= 5 ? "full" : (total > 5 ? "compact" : "full"));

  const addDaySection = (day, color) => {
    const dTitle = w.addText(getDayTitle(day, snap.nowInfo).toUpperCase());
    dTitle.font = Font.boldSystemFont(9.5 * p.mult);
    dTitle.textColor = color;
    dTitle.lineLimit = 1;
    w.addSpacer(3);
    const isToday = day.date_iso === snap.nowInfo.todayIso;
    const count = Math.min(day.lessons.length, 6);
    for (let i = 0; i < count; i++) {
      addLessonRow(w, day.lessons[i], isToday, snap.nowInfo.nowMin, p, mode);
      if (i < count - 1) w.addSpacer(mode === "ultra" ? 2 : 3);
    }
  };

  addDaySection(snap.primary, p.accent);
  if (snap.secondary) {
    w.addSpacer(mode === "ultra" ? 5 : 8);
    addDaySection(snap.secondary, p.amber);
  }
  w.addSpacer();
  return w;
}

function buildAccessoryRectangular(snap) {
  const w = new ListWidget();
  w.url = SITE_URL;
  if (!snap || !snap.nextLesson) {
    w.addText("СПб КАП: нет данных").font = Font.systemFont(12);
    return w;
  }
  const it = snap.nextLesson;
  const h = w.addText(`${snap.nextLabel} • ${it.start}`);
  h.font = Font.boldSystemFont(11);
  h.lineLimit = 1;
  const s = w.addText(it.subject);
  s.font = Font.semiboldSystemFont(12);
  s.lineLimit = 1;
  const m = w.addText(CONFIG.showRoom && it.room ? `Каб. ${it.room} • до ${it.end}` : `До ${it.end}`);
  m.font = Font.systemFont(11);
  m.lineLimit = 1;
  return w;
}

function buildAccessoryInline(snap) {
  const w = new ListWidget();
  w.url = SITE_URL;
  if (!snap || !snap.nextLesson) {
    w.addText("СПб КАП: нет данных");
    return w;
  }
  const it = snap.nextLesson;
  const short = it.subject.length > 18 ? `${it.subject.slice(0, 17)}…` : it.subject;
  w.addText(`${it.start} ${short}${CONFIG.showRoom && it.room ? ` (${it.room})` : ""}`);
  return w;
}

async function run() {
  const meta = await loadMeta();
  const snap = buildSnapshot(meta);
  const p = getPalette();
  const fam = config.widgetFamily || "medium";

  let widget;
  if (fam === "small") widget = buildSmall(snap, p);
  else if (fam === "large" || fam === "extraLarge") widget = buildLarge(snap, p);
  else if (fam === "accessoryRectangular") widget = buildAccessoryRectangular(snap);
  else if (fam === "accessoryInline") widget = buildAccessoryInline(snap);
  else widget = buildMedium(snap, p);

  if (config.runsInWidget) {
    Script.setWidget(widget);
  } else {
    const alert = new Alert();
    alert.title = "Предпросмотр виджета";
    alert.message = "Выберите размер для проверки:";
    alert.addAction("Малый (2×2)");
    alert.addAction("Средний (4×2)");
    alert.addAction("Большой (4×4)");
    alert.addCancelAction("Отмена");
    const choice = await alert.presentSheet();
    if (choice === 0) await buildSmall(snap, p).presentSmall();
    else if (choice === 1) await buildMedium(snap, p).presentMedium();
    else if (choice === 2) await buildLarge(snap, p).presentLarge();
  }
  Script.complete();
}

await run().catch((err) => {
  if (config.runsInWidget) {
    const w = new ListWidget();
    w.backgroundColor = new Color("#0F1117");
    const t = w.addText(`Ошибка: ${err && err.message ? err.message : err}`);
    t.textColor = new Color("#FBBF24");
    t.font = Font.systemFont(11);
    Script.setWidget(w);
  }
  Script.complete();
});
