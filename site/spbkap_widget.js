// Виджет СПб КАП • 18 143-26 для iPhone (приложение Scriptable)
// Размеры: Малый (2×2), Средний (4×2), Большой (4×4) и Экран блокировки

const META_URL = "https://dlanicego10-png.github.io/spbkap-schedule/data/meta.json";
const SITE_URL = "https://dlanicego10-png.github.io/spbkap-schedule/";
const CACHE_NAME = "spbkap_meta_cache_v1.json";

const C = {
  bgTop: new Color("#171C28"),
  bgBot: new Color("#0F1117"),
  rowBg: new Color("#1F2533"),
  rowBorder: new Color("#2B3447"),
  rowNowBg: new Color("#1C2F57"),
  rowNowBorder: new Color("#60A5FA"),
  rowExamBg: new Color("#2B2313"),
  rowExamBorder: new Color("#D99B1E"),
  text: new Color("#F9FAFB"),
  textSoft: new Color("#F3F4F6"),
  sub: new Color("#9CA3AF"),
  muted: new Color("#6B7280"),
  blue: new Color("#93C5FD"),
  blueBg: new Color("#1D325A"),
  emerald: new Color("#34D399"),
  amber: new Color("#FBBF24"),
  amberBg: new Color("#3B2C11"),
};

function mskNow() {
  // МСК круглый год UTC+3 (без перехода на летнее время с 2014)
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
    try {
      return JSON.parse(fm.readString(cachePath));
    } catch (_) {}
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
          } else if (isToday) {
            nextLabel = "СЕГОДНЯ ДАЛЕЕ";
          } else if (isTomorrow) {
            nextLabel = "ЗАВТРА";
          } else {
            nextLabel = `${day.day.toUpperCase()} • ${day.short_date}`;
          }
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

function makeBaseWidget(pad = 13) {
  const w = new ListWidget();
  const grad = new LinearGradient();
  grad.colors = [C.bgTop, C.bgBot];
  grad.locations = [0, 1];
  w.backgroundGradient = grad;
  w.setPadding(pad, pad, pad, pad);
  w.url = SITE_URL;
  w.refreshAfterDate = new Date(Date.now() + 30 * 60 * 1000);
  return w;
}

function addPill(parent, text, bgColor, textColor, fontSize = 10, px = 7, py = 2) {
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

function addLessonRow(parent, lesson, isToday, nowMin, compact = false) {
  const isNow = isToday && nowMin >= lesson.start_min && nowMin < lesson.end_min;
  const row = parent.addStack();
  row.layoutHorizontally();
  row.centerAlignContent();
  row.spacing = 8;
  row.cornerRadius = 11;
  row.borderWidth = 1;
  row.setPadding(compact ? 4 : 5, 8, compact ? 4 : 5, 7);

  if (lesson.is_exam) {
    row.backgroundColor = C.rowExamBg;
    row.borderColor = C.rowExamBorder;
  } else if (isNow) {
    row.backgroundColor = C.rowNowBg;
    row.borderColor = C.rowNowBorder;
  } else {
    row.backgroundColor = C.rowBg;
    row.borderColor = C.rowBorder;
  }

  const timeCol = row.addStack();
  timeCol.layoutVertically();
  timeCol.size = new Size(34, 0);
  const t1 = timeCol.addText(lesson.start);
  t1.font = Font.boldSystemFont(compact ? 9 : 9.5);
  t1.textColor = lesson.is_exam ? C.amber : C.blue;
  t1.lineLimit = 1;
  const t2 = timeCol.addText(lesson.end);
  t2.font = Font.mediumSystemFont(compact ? 8.5 : 9);
  t2.textColor = lesson.is_exam ? C.amber : C.sub;
  t2.lineLimit = 1;

  const mainCol = row.addStack();
  mainCol.layoutVertically();
  const subj = mainCol.addText(lesson.subject);
  subj.font = Font.boldSystemFont(compact ? 11 : 11.5);
  subj.textColor = C.textSoft;
  subj.lineLimit = 1;
  if (!compact && lesson.teacher) {
    const teach = mainCol.addText(lesson.teacher);
    teach.font = Font.systemFont(9.5);
    teach.textColor = C.sub;
    teach.lineLimit = 1;
  }

  row.addSpacer();

  if (lesson.room) {
    addPill(row, lesson.room, C.amberBg, C.amber, compact ? 9 : 9.5, 6, 2);
  }
}

function buildSmall(snap) {
  const w = makeBaseWidget(14);
  const top = w.addStack();
  top.layoutHorizontally();
  top.centerAlignContent();
  addPill(top, "18 143-26", C.blueBg, C.blue, 9.5, 7, 2);
  top.addSpacer();

  w.addSpacer(8);

  if (!snap || !snap.nextLesson) {
    const lbl = w.addText("НЕТ ДАННЫХ");
    lbl.font = Font.boldSystemFont(9.5);
    lbl.textColor = C.sub;
    w.addSpacer(4);
    const msg = w.addText("Проверьте интернет");
    msg.font = Font.boldSystemFont(14);
    msg.textColor = C.text;
    w.addSpacer();
    return w;
  }

  const lbl = w.addText(snap.nextLabel);
  lbl.font = Font.boldSystemFont(9.5);
  lbl.textColor = snap.nextIsNow ? C.emerald : C.sub;
  lbl.lineLimit = 1;

  w.addSpacer(4);

  const subj = w.addText(snap.nextLesson.subject);
  subj.font = Font.boldSystemFont(14.5);
  subj.textColor = C.text;
  subj.lineLimit = 3;
  subj.minimumScaleFactor = 0.72;

  w.addSpacer();

  const bot = w.addStack();
  bot.layoutHorizontally();
  bot.centerAlignContent();
  const timeTxt = bot.addText(`${snap.nextLesson.start}–${snap.nextLesson.end}`);
  timeTxt.font = Font.semiboldSystemFont(11.5);
  timeTxt.textColor = C.textSoft;
  timeTxt.lineLimit = 1;
  bot.addSpacer();
  if (snap.nextLesson.room) {
    addPill(bot, snap.nextLesson.room, C.amberBg, C.amber, 10, 7, 2);
  }
  return w;
}

function buildMedium(snap) {
  const w = makeBaseWidget(12);
  const head = w.addStack();
  head.layoutHorizontally();
  head.centerAlignContent();

  if (!snap || !snap.primary) {
    const t = head.addText("СПб КАП • 18 143-26");
    t.font = Font.boldSystemFont(12.5);
    t.textColor = C.text;
    w.addSpacer();
    const empty = w.addText("Нет данных о расписании");
    empty.font = Font.systemFont(12.5);
    empty.textColor = C.sub;
    w.addSpacer();
    return w;
  }

  const title = head.addText(getDayTitle(snap.primary, snap.nowInfo));
  title.font = Font.boldSystemFont(12.5);
  title.textColor = C.text;
  title.lineLimit = 1;
  head.addSpacer();
  addPill(head, pluralPairs(snap.primary.lessons.length), C.blueBg, C.blue, 9.5, 7, 2);

  w.addSpacer(7);

  const isToday = snap.primary.date_iso === snap.nowInfo.todayIso;
  const maxRows = Math.min(snap.primary.lessons.length, 3);
  for (let i = 0; i < maxRows; i++) {
    addLessonRow(w, snap.primary.lessons[i], isToday, snap.nowInfo.nowMin, maxRows >= 3);
    if (i < maxRows - 1) w.addSpacer(4);
  }
  w.addSpacer();
  return w;
}

function buildLarge(snap) {
  const w = makeBaseWidget(13);
  const head = w.addStack();
  head.layoutHorizontally();
  head.centerAlignContent();
  const title = head.addText("СПб КАП • 18 143-26");
  title.font = Font.boldSystemFont(13);
  title.textColor = C.text;
  head.addSpacer();
  if (snap && snap.updLabel) {
    const upd = head.addText(snap.updLabel);
    upd.font = Font.systemFont(9.5);
    upd.textColor = C.muted;
  }

  w.addSpacer(8);

  if (!snap || !snap.primary) {
    const empty = w.addText("Нет данных о расписании");
    empty.font = Font.systemFont(13);
    empty.textColor = C.sub;
    w.addSpacer();
    return w;
  }

  const addDaySection = (day, color, maxRows) => {
    const dTitle = w.addText(getDayTitle(day, snap.nowInfo).toUpperCase());
    dTitle.font = Font.boldSystemFont(10);
    dTitle.textColor = color;
    dTitle.lineLimit = 1;
    w.addSpacer(4);
    const isToday = day.date_iso === snap.nowInfo.todayIso;
    const count = Math.min(day.lessons.length, maxRows);
    for (let i = 0; i < count; i++) {
      addLessonRow(w, day.lessons[i], isToday, snap.nowInfo.nowMin, count >= 4);
      if (i < count - 1) w.addSpacer(4);
    }
  };

  addDaySection(snap.primary, C.blue, snap.secondary ? 3 : 5);
  if (snap.secondary) {
    w.addSpacer(9);
    addDaySection(snap.secondary, C.amber, 3);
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
  const m = w.addText(it.room ? `Каб. ${it.room} • до ${it.end}` : `До ${it.end}`);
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
  w.addText(`${it.start} ${short}${it.room ? ` (${it.room})` : ""}`);
  return w;
}

async function run() {
  const meta = await loadMeta();
  const snap = buildSnapshot(meta);
  const fam = config.widgetFamily || "medium";

  let widget;
  if (fam === "small") widget = buildSmall(snap);
  else if (fam === "large" || fam === "extraLarge") widget = buildLarge(snap);
  else if (fam === "accessoryRectangular") widget = buildAccessoryRectangular(snap);
  else if (fam === "accessoryInline") widget = buildAccessoryInline(snap);
  else widget = buildMedium(snap);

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
    if (choice === 0) await buildSmall(snap).presentSmall();
    else if (choice === 1) await buildMedium(snap).presentMedium();
    else if (choice === 2) await buildLarge(snap).presentLarge();
  }
  Script.complete();
}

await run().catch((err) => {
  if (config.runsInWidget) {
    const w = new ListWidget();
    w.backgroundColor = C.bgBot;
    const t = w.addText(`Ошибка: ${err && err.message ? err.message : err}`);
    t.textColor = C.amber;
    t.font = Font.systemFont(11);
    Script.setWidget(w);
  }
  Script.complete();
});
