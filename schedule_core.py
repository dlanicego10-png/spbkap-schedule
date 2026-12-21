import io
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta
from urllib.parse import unquote, urljoin

import pandas as pd
import pdfplumber
import requests
import urllib3
from PIL import Image, ImageDraw, ImageFont

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ================= НАСТРОЙКИ =================
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
    RESOURCE_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    RESOURCE_DIR = BASE_DIR

BASE_URL = "https://www.spbkap.ru/students/schedule/uchitelskaya"
STAFF_URL = "https://spbkap.ru/students/schedule/staff"

TARGET_GROUP = "18 143-26"
TEACHER_NAME = "Стадникова Анна Викторовна"


TEACHERS_EXCEL = os.path.join(BASE_DIR, "latest_teachers.xlsx")
LAST_TEACHERS_URL_FILE = os.path.join(BASE_DIR, "last_teachers_url.txt")

# =============================================

DAYS_OF_WEEK = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"]
PAIR_TIMES = {
    1: "9:00-10:30",
    2: "10:40-12:10",
    3: "12:30-14:00",
    4: "14:20-15:50",
    5: "16:00-17:30",
    6: "17:40-19:10",
}

_http = requests.Session()
_http.headers.update({"User-Agent": "Mozilla/5.0"})
_http.verify = False

_font_cache = {}


def get_font(name, size):
    key = (name, size)
    if key in _font_cache:
        return _font_cache[key]

    candidates = [
        os.path.join(RESOURCE_DIR, name),
        os.path.join(BASE_DIR, name),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name),
        f"/usr/share/fonts/truetype/dejavu/{'DejaVuSans-Bold.ttf' if 'bd' in name.lower() else 'DejaVuSans.ttf'}",
    ]
    font = None
    for path in candidates:
        if os.path.exists(path):
            try:
                font = ImageFont.truetype(path, size)
                break
            except OSError:
                continue
    if font is None:
        font = ImageFont.load_default()

    _font_cache[key] = font
    return font


def read_text_file(path):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    return ""


def write_text_file(path, value):
    with open(path, "w", encoding="utf-8") as f:
        f.write(str(value))


def download_file(url, save_path):
    resp = _http.get(url, stream=True, timeout=30)
    resp.raise_for_status()
    with open(save_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=16384):
            if chunk:
                f.write(chunk)


def wrap_text_to_width(draw, text, font, max_width):
    """Переносит текст по ширине в пикселях, включая длинные слова."""
    text = text.strip()
    if not text:
        return []
    words = text.split()
    lines = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = ""
        if draw.textlength(word, font=font) <= max_width:
            current = word
        else:
            part = ""
            for ch in word:
                if part and draw.textlength(part + ch, font=font) > max_width:
                    lines.append(part)
                    part = ch
                else:
                    part += ch
            current = part
    if current:
        lines.append(current)
    return lines


def get_header_dates(date_str):
    try:
        start_dt = datetime.strptime(date_str, "%d.%m.%Y")
        return [(start_dt + timedelta(days=i)).strftime("%d.%m") for i in range(6)]
    except ValueError:
        return [""] * 6


# ================= ПАРСИНГ РАСПИСАНИЯ ГРУППЫ =================
def get_main_schedules(base_url):
    resp = _http.get(base_url, timeout=20)
    resp.raise_for_status()

    parts = re.split(r"(?i)Замены\s+преподавателей", resp.text)
    main_html = parts[0]

    matches = re.findall(r'<a[^>]+href="([^">]+\.pdf)"[^>]*>(.*?)</a>', main_html, re.IGNORECASE | re.DOTALL)
    weekly = []
    fallback = []

    for href, text in matches:
        href_decoded = unquote(href)
        href_lower = href_decoded.lower()
        clean_text = re.sub(r"<[^>]+>", "", text).strip()

        # Пропускаем экзаменационные PDF, чтобы они не перекрывали недельное расписание
        filename = os.path.basename(href_lower)
        if "/exams/" in href_lower or filename.startswith("рэ_") or "рэ_" in filename:
            continue

        date_match = re.search(r"(\d{2})[\._-](\d{2})[\._-](\d{2,4})", clean_text)
        if not date_match:
            date_match = re.search(r"(\d{2})[\._-](\d{2})[\._-](\d{2,4})", href_decoded)
        if not date_match:
            continue

        day, month, year = date_match.groups()
        year = "20" + year if len(year) == 2 else year
        try:
            date_obj = datetime(int(year), int(month), int(day))
        except ValueError:
            continue

        entry = {
            "date_obj": date_obj,
            "date_str": date_obj.strftime("%d.%m.%Y"),
            "url": urljoin(base_url, href),
            "label": clean_text,
        }
        if "/uchitelskaya/files/" in href_lower:
            weekly.append(entry)
        else:
            fallback.append(entry)

    candidates = weekly if weekly else fallback
    candidates.sort(key=lambda x: x["date_obj"], reverse=True)

    unique = []
    seen = set()
    for item in candidates:
        if item["date_str"] not in seen:
            seen.add(item["date_str"])
            unique.append(item)
    return unique


def extract_cell_text_smart(cell_crop):
    chars = cell_crop.chars
    if not chars:
        return "", None

    x_centers = {}
    for c in chars:
        cx = round((c["x0"] + c["x1"]) / 2 / 5) * 5
        x_centers.setdefault(cx, []).append(c)

    chars_to_exclude = set()
    found_location = None
    campus_patterns = [
        ("Каменноостровский", ("каменноостр", "каменно", "островск")),
        ("Миргородская", ("миргородск", "миргород", "городска")),
        ("Руставели", ("руставели", "руставе")),
    ]
    for group in x_centers.values():
        if len(group) >= 7:
            group.sort(key=lambda c: c["top"])
            seq = "".join(c["text"].lower() for c in group)
            matched = False
            for campus_name, keys in campus_patterns:
                if any(k in seq or k in seq[::-1] for k in keys):
                    found_location, matched = campus_name, True
                    break
            if matched:
                for c in group:
                    chars_to_exclude.add(id(c))

    chars = [c for c in chars if id(c) not in chars_to_exclude]
    if not chars:
        return "", found_location

    chars.sort(key=lambda c: (c["top"], c["x0"]))
    lines = []
    for c in chars:
        placed = False
        for line in lines:
            line_top = min(ch["top"] for ch in line)
            line_bottom = max(ch["bottom"] for ch in line)
            c_center = (c["top"] + c["bottom"]) / 2
            if line_top <= c_center <= line_bottom:
                line.append(c)
                placed = True
                break
        if not placed:
            lines.append([c])

    text_lines = []
    for line in lines:
        line.sort(key=lambda c: c["x0"])
        line_str = ""
        for i, c in enumerate(line):
            if i > 0 and c["x0"] - line[i - 1]["x1"] > 2:
                line_str += " "
            line_str += c["text"]
        text_lines.append(line_str.strip())

    final_lines = []
    for line in text_lines:
        line = re.sub(r" +", " ", line)
        if not line:
            continue
        words = line.split()
        if len(words) >= 2 and all(len(w) <= 2 for w in words):
            joined = "".join(words)
            line = re.sub(r"([а-яА-Яa-zA-Z])(\d)", r"\1 \2", joined)
        final_lines.append(line)

    return "\n".join(final_lines), found_location


def get_pair_num(t_text, last_num):
    time_text = t_text.replace(" ", "")
    if "9.00" in time_text or "9:00" in time_text:
        return 1
    if "10.40" in time_text or "10:40" in time_text:
        return 2
    if "12.30" in time_text or "12:30" in time_text:
        return 3
    if "14.20" in time_text or "14:20" in time_text:
        return 4
    if "16.00" in time_text or "16:00" in time_text:
        return 5
    if "17.40" in time_text or "17:40" in time_text:
        return 6
    return last_num + 1


def get_times_from_page(page, max_x):
    times = []
    chars = [c for c in page.chars if c["x0"] < max_x]
    chars.sort(key=lambda c: (c["top"], c["x0"]))
    lines = []
    for c in chars:
        placed = False
        for line in lines:
            line_top = min(ch["top"] for ch in line)
            line_bottom = max(ch["bottom"] for ch in line)
            c_center = (c["top"] + c["bottom"]) / 2
            if line_top <= c_center <= line_bottom:
                line.append(c)
                placed = True
                break
        if not placed:
            lines.append([c])

    for line in lines:
        line.sort(key=lambda c: c["x0"])
        text = "".join(c["text"] for c in line).replace(" ", "")
        match = re.search(r"(\d{1,2}[\.:]\d{2}[-–—]\d{1,2}[\.:]\d{2})", text)
        if match:
            times.append(
                {
                    "text": match.group(1),
                    "top": min(c["top"] for c in line),
                    "bottom": max(c["bottom"] for c in line),
                }
            )
    return times


def split_subject_and_teacher(raw_text):
    """Разделяет текст ячейки расписания на предмет и преподавателя."""
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in raw_text.split("\n") if ln.strip()]
    if not lines:
        return "", ""

    teacher_re = re.compile(r"[А-ЯЁ][а-яё\-]+\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.")
    subject_lines = []
    teacher_lines = []
    in_teacher = False

    for ln in lines:
        if teacher_re.search(ln) or ln.lower().startswith(("гр.", "гр ")):
            in_teacher = True
        if in_teacher:
            teacher_lines.append(ln)
        else:
            subject_lines.append(ln)

    if not subject_lines and teacher_lines:
        # Если в ячейке только подгруппы/ФИО (например, иностранный язык по подгруппам)
        return "", "\n".join(teacher_lines)

    return " ".join(subject_lines), "\n".join(teacher_lines)


def detect_locations_from_page(page, col_x0, col_x1, table_rows_bboxes):
    """Ищет вертикальные подписи площадок (Каменноостровский/Миргородская/Руставели) в колонке группы."""
    locs = {}
    for day, (y0, y1) in table_rows_bboxes.items():
        try:
            crop = page.within_bbox((max(0, col_x0 - 2), max(0, y0), min(page.width, col_x1 + 2), min(page.height, y1)))
            _, found_loc = extract_cell_text_smart(crop)
            if found_loc:
                locs[day] = found_loc
        except Exception:
            continue
    return locs


def parse_schedule_by_table(pdf_path, target_group):
    """Точный табличный парсер PDF расписания СПб КАП с учётом объединённых ячеек (rowspan)."""
    schedule_dict = {str(i): {day: None for day in DAYS_OF_WEEK} for i in range(1, 7)}
    location_dict = {day: "Учительская" for day in DAYS_OF_WEEK}
    target_clean = target_group.replace("-", "").replace("–", "").replace(" ", "").lower()
    found_group = False

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            tables = page.find_tables()
            if not tables:
                continue

            for t_obj in tables:
                tb = t_obj.extract()
                if not tb or len(tb) < 2:
                    continue

                header_row = tb[0]
                grp_col = None
                for ci, cell in enumerate(header_row):
                    if not cell:
                        continue
                    cell_clean = str(cell).replace("-", "").replace("–", "").replace(" ", "").replace("\n", "").lower()
                    if target_clean in cell_clean:
                        grp_col = ci
                        break
                if grp_col is None:
                    continue

                found_group = True
                # Колонка кабинета обычно идёт следующей объединённой/пустой ячейкой в шапке
                has_room_col = (grp_col + 1 < len(header_row)) and (header_row[grp_col + 1] is None or str(header_row[grp_col + 1]).strip() == "")
                room_col = grp_col + 1 if has_room_col else None

                current_day = None
                last_pair_num = 0
                day_y_ranges = {}
                active_entry = None  # для переноса объединённых (None) ячеек

                for ri in range(1, len(tb)):
                    row = tb[ri]
                    row_bbox = t_obj.rows[ri].bbox if ri < len(t_obj.rows) else None

                    day_raw = row[0] if len(row) > 0 else None
                    if day_raw:
                        day_compact = re.sub(r"\s+", "", str(day_raw)).lower()
                        matched_day = next((d for d in DAYS_OF_WEEK if d.lower() in day_compact), None)
                        if matched_day:
                            current_day = matched_day
                            last_pair_num = 0
                            active_entry = None

                    if not current_day:
                        continue

                    if row_bbox:
                        if current_day not in day_y_ranges:
                            day_y_ranges[current_day] = [row_bbox[1], row_bbox[3]]
                        else:
                            day_y_ranges[current_day][0] = min(day_y_ranges[current_day][0], row_bbox[1])
                            day_y_ranges[current_day][1] = max(day_y_ranges[current_day][1], row_bbox[3])

                    time_raw = str(row[1] or "").replace("\n", "") if len(row) > 1 else ""
                    if not time_raw.strip():
                        continue
                    pair_num = get_pair_num(time_raw, last_pair_num)
                    last_pair_num = pair_num
                    if str(pair_num) not in schedule_dict:
                        continue

                    subj_cell = row[grp_col] if grp_col < len(row) else ""
                    room_cell = row[room_col] if (room_col is not None and room_col < len(row)) else ""

                    # None означает продолжение вертикально объединённой ячейки (rowspan)
                    if subj_cell is None:
                        if active_entry is not None:
                            active_entry["rowspan"] += 1
                            schedule_dict[str(pair_num)][current_day] = {"continuation": True}
                        continue

                    subj_text = str(subj_cell).strip()
                    room_text = re.sub(r"\s+", " ", str(room_cell or "").strip())

                    # Проверяем вертикальный текст площадки внутри самой ячейки предмета
                    if subj_text.lower() in ("", "нет", "нет нет", "-"):
                        active_entry = None
                        continue

                    # Отсеиваем редкий артефакт, если в конец предмета прилип номер кабинета без отдельной колонки
                    subject, teacher = split_subject_and_teacher(subj_text)
                    entry = {
                        "subject": subject,
                        "teacher": teacher,
                        "room": room_text,
                        "rowspan": 1,
                        "continuation": False,
                    }
                    schedule_dict[str(pair_num)][current_day] = entry
                    active_entry = entry

                # Пробуем определить выездную площадку по вертикальному тексту в колонке группы
                if day_y_ranges and t_obj.rows:
                    col_x0, col_x1 = None, None
                    header_cells = t_obj.rows[0].cells
                    if grp_col < len(header_cells) and header_cells[grp_col]:
                        col_x0 = header_cells[grp_col][0]
                        col_x1 = header_cells[grp_col][2]
                        if room_col is not None and room_col < len(header_cells) and header_cells[room_col]:
                            col_x1 = header_cells[room_col][2]
                    if col_x0 is not None and col_x1 is not None:
                        found_locs = detect_locations_from_page(page, col_x0, col_x1, day_y_ranges)
                        location_dict.update(found_locs)

                break

            if found_group:
                break

    if not found_group:
        return None, None

    return schedule_dict, location_dict


def parse_schedule_by_bbox(pdf_path, target_group):
    """Резервный парсер по координатам, если в PDF нет табличной сетки."""
    schedule_dict = {str(i): {day: None for day in DAYS_OF_WEEK} for i in range(1, 7)}
    location_dict = {day: "Учительская" for day in DAYS_OF_WEEK}
    target_clean = target_group.replace("-", "").replace("–", "").replace(" ", "").lower()
    day_idx, last_pair_num = -1, 0
    found_group = False

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            all_groups = page.search(r"\d{2}\s*\d{3}\s*[-–]\s*\d{2}", regex=True)
            if not all_groups:
                continue
            target_g = next(
                (
                    g
                    for g in all_groups
                    if target_clean in g["text"].replace("-", "").replace("–", "").replace(" ", "").lower()
                ),
                None,
            )
            if not target_g:
                continue

            found_group = True
            header_groups = [g for g in all_groups if abs(g["top"] - target_g["top"]) < 15]
            header_groups.sort(key=lambda g: g["x0"])

            target_x0, target_x1 = None, None
            for i, g in enumerate(header_groups):
                if target_clean in g["text"].replace("-", "").replace("–", "").replace(" ", "").lower():
                    target_x0 = g["x0"] - 45 if i == 0 else (header_groups[i - 1]["x1"] + g["x0"]) / 2
                    target_x1 = (
                        (g["x1"] + header_groups[i + 1]["x0"]) / 2
                        if i + 1 < len(header_groups)
                        else page.width
                    )
                    break

            min_group_x0 = min(g["x0"] for g in header_groups)
            times = [t for t in get_times_from_page(page, min_group_x0) if t["top"] > target_g["bottom"]]

            for i, t in enumerate(times):
                pair_num = get_pair_num(t["text"], last_pair_num)
                if day_idx == -1:
                    day_idx = 0
                elif pair_num <= last_pair_num:
                    day_idx += 1
                last_pair_num = pair_num
                if day_idx >= len(DAYS_OF_WEEK):
                    break

                current_day = DAYS_OF_WEEK[day_idx]
                if i == 0:
                    top_y = target_g["bottom"] + 2
                else:
                    prev_pair = get_pair_num(times[i - 1]["text"], 0)
                    top_y = (times[i - 1]["bottom"] + t["top"]) / 2 if pair_num > prev_pair else t["top"] - 15

                if i + 1 < len(times):
                    next_pair = get_pair_num(times[i + 1]["text"], pair_num)
                    bottom_y = (t["bottom"] + times[i + 1]["top"]) / 2 if next_pair > pair_num else t["bottom"] + 25
                else:
                    bottom_y = t["bottom"] + 25

                if str(pair_num) not in schedule_dict:
                    continue

                try:
                    cell_crop = page.within_bbox((target_x0, top_y, target_x1, bottom_y))
                    cell_text, loc = extract_cell_text_smart(cell_crop)
                    if loc:
                        location_dict[current_day] = loc
                except Exception:
                    cell_text = ""

                if not cell_text:
                    continue

                clean_text = cell_text.strip().replace(target_group, "").strip()
                clean_text = re.sub(r"\d{1,2}[\.:]\d{2}\s*[-–—]\s*\d{1,2}[\.:]\d{2}", "", clean_text).strip()
                if clean_text.lower() in ("нет", "нет нет", "") or not clean_text:
                    continue

                lines = [line.strip() for line in clean_text.split("\n") if line.strip()]
                if not lines:
                    continue

                room = ""
                last_line = lines[-1]
                if len(last_line) <= 6 and (any(c.isdigit() for c in last_line) or "сп" in last_line.lower()):
                    room = lines.pop()
                subject, teacher = split_subject_and_teacher("\n".join(lines))
                schedule_dict[str(pair_num)][current_day] = {
                    "subject": subject,
                    "teacher": teacher,
                    "room": room,
                    "rowspan": 1,
                    "continuation": False,
                }

    if not found_group:
        raise RuntimeError(f"Группа {target_group} не найдена в PDF расписании.")

    return schedule_dict, location_dict


def parse_group_schedule(pdf_path, target_group):
    sched, locs = parse_schedule_by_table(pdf_path, target_group)
    if sched is not None:
        return sched, locs
    print("      [!] Табличная сетка не найдена, использую резервный bbox-парсер...")
    return parse_schedule_by_bbox(pdf_path, target_group)


def create_schedule_image(schedule_dict, location_dict, schedule_date, group=TARGET_GROUP):
    header_dates = get_header_dates(schedule_date)
    max_pair = 6 if any(schedule_dict.get("6", {}).get(d) for d in DAYS_OF_WEEK) else 5

    col_widths = [135] + [225] * 6
    title_h, header_h, loc_h = 52, 60, 40
    min_cell_h = 112
    pad_x, pad_y, line_h = 10, 12, 20

    bg_color = "#1E1E1E"
    grid_color = "#3A3A3A"
    title_bg = "#161616"
    header_bg = "#2C2C2C"
    time_bg = "#252525"
    exam_bg = "#2B2418"
    text_main = "#FFFFFF"
    text_sub = "#BBBBBB"
    text_room = "#FFD700"

    font_title = get_font("arialbd.ttf", 20)
    font_bold = get_font("arialbd.ttf", 16)
    font_normal = get_font("arial.ttf", 15)

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))

    # Предварительно переносим ячейки и считаем адаптивную высоту каждой строки
    rendered_cells = {}
    row_heights = {p: min_cell_h for p in range(1, max_pair + 1)}

    for p in range(1, max_pair + 1):
        for j, day in enumerate(DAYS_OF_WEEK):
            cell = schedule_dict.get(str(p), {}).get(day)
            if not cell or cell.get("continuation"):
                continue

            max_w = col_widths[j + 1] - pad_x * 2
            items = []
            if cell.get("subject"):
                for ln in wrap_text_to_width(probe, cell["subject"], font_bold, max_w):
                    items.append((ln, font_bold, text_main))
            if cell.get("teacher"):
                for tln in cell["teacher"].split("\n"):
                    for ln in wrap_text_to_width(probe, tln, font_normal, max_w):
                        items.append((ln, font_normal, text_sub))
            if cell.get("room"):
                room_label = f"Каб.: {cell['room']}" if any(ch.isdigit() for ch in cell["room"]) else cell["room"]
                for ln in wrap_text_to_width(probe, room_label, font_normal, max_w):
                    items.append((ln, font_normal, text_room))

            span = min(cell.get("rowspan", 1), max_pair - p + 1)
            rendered_cells[(p, day)] = {"items": items, "span": span, "subject": cell.get("subject", "")}

            if span == 1 and items:
                needed = pad_y * 2 + len(items) * line_h + 10
                if needed > row_heights[p]:
                    row_heights[p] = needed

    # Координаты Y каждой строки пар
    y_starts = {}
    cur_y = title_h + header_h + loc_h
    for p in range(1, max_pair + 1):
        y_starts[p] = cur_y
        cur_y += row_heights[p]

    img_w = sum(col_widths)
    img_h = cur_y

    image = Image.new("RGB", (img_w, img_h), bg_color)
    draw = ImageDraw.Draw(image)

    # Заголовок
    title_text = f"Расписание группы {group}  •  с {schedule_date}"
    draw.rectangle([0, 0, img_w, title_h], outline=grid_color, fill=title_bg)
    tb = draw.textbbox((0, 0), title_text, font=font_title)
    draw.text(((img_w - (tb[2] - tb[0])) // 2, (title_h - (tb[3] - tb[1])) // 2 - 2), title_text, font=font_title, fill=text_main)

    # Шапка дней недели
    y_hdr = title_h
    headers = ["Время"] + [f"{dt}\n{d}" if dt else d for d, dt in zip(DAYS_OF_WEEK, header_dates)]
    x = 0
    for j, h in enumerate(headers):
        w = col_widths[j]
        draw.rectangle([x, y_hdr, x + w, y_hdr + header_h], outline=grid_color, fill=header_bg)
        if "\n" in h:
            day_date, day_name = h.split("\n")
            db = draw.textbbox((0, 0), day_date, font=font_normal)
            draw.text((x + (w - (db[2] - db[0])) // 2, y_hdr + 9), day_date, font=font_normal, fill=text_sub)
            nb = draw.textbbox((0, 0), day_name, font=font_bold)
            draw.text((x + (w - (nb[2] - nb[0])) // 2, y_hdr + 30), day_name, font=font_bold, fill=text_main)
        else:
            hb = draw.textbbox((0, 0), h, font=font_bold)
            draw.text((x + (w - (hb[2] - hb[0])) // 2, y_hdr + 20), h, font=font_bold, fill=text_main)
        x += w

    # Строка площадок
    y_loc = title_h + header_h
    x = 0
    w = col_widths[0]
    draw.rectangle([x, y_loc, x + w, y_loc + loc_h], outline=grid_color, fill=time_bg)
    lb = draw.textbbox((0, 0), "Площадка", font=font_bold)
    draw.text((x + (w - (lb[2] - lb[0])) // 2, y_loc + 10), "Площадка", font=font_bold, fill=text_main)
    x += w
    for j, day in enumerate(DAYS_OF_WEEK):
        w = col_widths[j + 1]
        draw.rectangle([x, y_loc, x + w, y_loc + loc_h], outline=grid_color, fill=bg_color)
        loc_text = location_dict.get(day, "Учительская")
        loc_color = "#FFD700" if loc_text != "Учительская" else "#888888"
        ltb = draw.textbbox((0, 0), loc_text, font=font_bold)
        draw.text((x + (w - (ltb[2] - ltb[0])) // 2, y_loc + 10), loc_text, font=font_bold, fill=loc_color)
        x += w

    # Колонка времени + пустая сетка
    col_x = {}
    x = col_widths[0]
    for j, day in enumerate(DAYS_OF_WEEK):
        col_x[day] = x
        x += col_widths[j + 1]

    for p in range(1, max_pair + 1):
        y = y_starts[p]
        rh = row_heights[p]
        draw.rectangle([0, y, col_widths[0], y + rh], outline=grid_color, fill=time_bg)
        time_text = f"{p} пара\n{PAIR_TIMES[p]}"
        draw.multiline_text((10, y + rh // 2 - 20), time_text, font=font_bold, fill=text_main, spacing=4)

        for j, day in enumerate(DAYS_OF_WEEK):
            cx = col_x[day]
            w = col_widths[j + 1]
            draw.rectangle([cx, y, cx + w, y + rh], outline=grid_color, fill=bg_color)

    # Отрисовка заполненных ячеек (с поддержкой объединённых блоков вроде экзаменов)
    for (p, day), info in rendered_cells.items():
        j = DAYS_OF_WEEK.index(day)
        cx = col_x[day]
        w = col_widths[j + 1]
        span = info["span"]
        y0 = y_starts[p]
        y1 = y0 + sum(row_heights[p + k] for k in range(span))

        is_exam = "экзамен" in info["subject"].lower()
        fill_color = exam_bg if is_exam else bg_color
        draw.rectangle([cx, y0, cx + w, y1], outline=grid_color, fill=fill_color)

        items = info["items"]
        total_h = len(items) * line_h
        if span > 1:
            # Объединённый блок (например, экзамен) выравниваем по вертикальному центру
            ty = y0 + max(pad_y, (y1 - y0 - total_h) // 2)
        else:
            ty = y0 + pad_y

        prev_font = None
        for ln, fnt, color in items:
            if prev_font is font_bold and fnt is font_normal:
                ty += 4
            draw.text((cx + pad_x, ty), ln, font=fnt, fill=color)
            ty += line_h
            prev_font = fnt

    buf = io.BytesIO()
    image.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return buf


# ================= РАСПИСАНИЕ ПРЕПОДАВАТЕЛЯ =================
def get_teachers_excel_url():
    resp = _http.get(STAFF_URL, timeout=20)
    resp.raise_for_status()

    matches = re.findall(r'<a[^>]+href="([^">]+\.xlsx?)"[^>]*>(.*?)</a>', resp.text, re.IGNORECASE | re.DOTALL)
    if not matches:
        return None, None

    latest_date, latest_url = None, None
    for href, text in matches:
        href_decoded = unquote(href)
        clean_text = re.sub(r"<[^>]+>", "", text).strip()
        date_match = re.search(r"(\d{2})[\._-](\d{2})[\._-](\d{2,4})", clean_text)
        if not date_match:
            date_match = re.search(r"(\d{2})[\._-](\d{2})[\._-](\d{2,4})", href_decoded)
        if date_match:
            day, month, year = date_match.groups()
            year = "20" + year if len(year) == 2 else year
            try:
                date_obj = datetime(int(year), int(month), int(day))
                if latest_date is None or date_obj > latest_date:
                    latest_date, latest_url = date_obj, href
            except ValueError:
                continue

    if latest_url:
        date_str = latest_date.strftime("%d.%m.%Y")
    else:
        latest_url = matches[0][0]
        date_str = "актуальное"

    return urljoin(STAFF_URL, latest_url), date_str


def detect_pair_columns(df):
    """Определяет столбцы (день -> пара -> col_idx) по шапке Excel с откатом на стандартную сетку."""
    pair_cols = {d: {} for d in DAYS_OF_WEEK}
    if len(df) >= 2:
        current_day = None
        for col in range(3, df.shape[1]):
            day_cell = df.iloc[0, col]
            if pd.notna(day_cell):
                day_str = str(day_cell).strip()
                matched_day = next((d for d in DAYS_OF_WEEK if d.lower() in day_str.lower()), None)
                if matched_day:
                    current_day = matched_day
            pair_cell = df.iloc[1, col]
            if current_day and pd.notna(pair_cell):
                try:
                    p_num = int(float(str(pair_cell).strip()))
                    if 0 <= p_num <= 6:
                        pair_cols[current_day][p_num] = col
                except ValueError:
                    pass
        if all(1 in pair_cols[d] for d in DAYS_OF_WEEK[:5]):
            return pair_cols

    # Откат на стандартную сетку (по 7 столбцов на день начиная с col=3)
    col_idx = 3
    for day in DAYS_OF_WEEK:
        pair_cols[day] = {}
        for pair in range(7):
            pair_cols[day][pair] = col_idx
            col_idx += 1
    return pair_cols


def parse_teacher_schedule(file_path, teacher_name):
    df = pd.read_excel(file_path, sheet_name=0, header=None, engine="openpyxl")
    col1_norm = df[1].fillna("").astype(str).str.strip()

    target_norm = teacher_name.strip()
    teacher_rows = df[col1_norm == target_norm]
    matched_name = target_norm

    if teacher_rows.empty:
        target_low = target_norm.lower()
        teacher_rows = df[col1_norm.str.lower() == target_low]
        if not teacher_rows.empty:
            matched_name = str(teacher_rows.iloc[0, 1]).strip()

    if teacher_rows.empty:
        parts = target_norm.lower().split()
        mask = col1_norm.str.lower().apply(lambda s: all(p in s for p in parts[:2])) if len(parts) >= 2 else col1_norm.str.lower().str.contains(parts[0])
        teacher_rows = df[mask]
        if not teacher_rows.empty:
            matched_name = str(teacher_rows.iloc[0, 1]).strip()

    if teacher_rows.empty:
        raise RuntimeError(f"Преподаватель '{teacher_name}' не найден в Excel-файле.")

    pair_cols = detect_pair_columns(df)
    schedule = {str(p): {d: [] for d in DAYS_OF_WEEK} for p in range(1, 7)}
    building_map = {"Б": "Басков", "К": "Камен.", "У": "Учител."}

    for i in range(0, len(teacher_rows) - 1, 2):
        subj_row = teacher_rows.iloc[i]
        group_row = teacher_rows.iloc[i + 1]

        building_code = str(subj_row[2]).strip()[0] if pd.notna(subj_row[2]) and str(subj_row[2]).strip() else ""
        building_name = building_map.get(building_code, building_code)

        for day in DAYS_OF_WEEK:
            for pair in range(1, 7):
                col = pair_cols.get(day, {}).get(pair)
                if col is None or col >= len(subj_row):
                    continue
                subj = str(subj_row[col]).strip() if pd.notna(subj_row[col]) else ""
                grp = str(group_row[col]).strip() if pd.notna(group_row[col]) else ""

                if subj and subj.lower() != "nan":
                    entry = {"subject": subj, "group": "" if grp.lower() == "nan" else grp, "building": building_name}
                    schedule[str(pair)][day].append(entry)

    return matched_name, schedule


def create_teacher_schedule_image(schedule_dict, teacher_name, excel_date):
    header_dates = get_header_dates(excel_date)
    col_widths = [135] + [225] * 6
    title_h, header_h = 52, 60
    min_cell_h = 125
    pad_x, pad_y, line_h = 10, 12, 19

    bg_color = "#1E1E1E"
    grid_color = "#3A3A3A"
    title_bg = "#161616"
    header_bg = "#2C2C2C"
    time_bg = "#252525"
    text_main = "#FFFFFF"
    text_group = "#8ED6FF"
    text_bld = "#FFD700"
    text_sub = "#AAAAAA"

    font_title = get_font("arialbd.ttf", 20)
    font_bold = get_font("arialbd.ttf", 16)
    font_normal = get_font("arial.ttf", 15)

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))

    rendered_cells = {}
    row_heights = {}
    for p in range(1, 7):
        max_h = min_cell_h
        for j, day in enumerate(DAYS_OF_WEEK):
            entries = schedule_dict.get(str(p), {}).get(day, [])
            max_w = col_widths[j + 1] - pad_x * 2
            blocks = []
            total_lines_h = 0
            for idx, entry in enumerate(entries):
                block = []
                for ln in wrap_text_to_width(probe, entry["subject"], font_bold, max_w):
                    block.append((ln, font_bold, text_main))
                if entry["group"]:
                    for ln in wrap_text_to_width(probe, entry["group"], font_normal, max_w):
                        block.append((ln, font_normal, text_group))
                if entry["building"]:
                    block.append((f"({entry['building']})", font_normal, text_bld))
                blocks.append(block)
                total_lines_h += len(block) * line_h + (10 if idx < len(entries) - 1 else 0)
            rendered_cells[(p, day)] = blocks
            if blocks:
                needed = pad_y * 2 + total_lines_h + 4
                if needed > max_h:
                    max_h = needed
        row_heights[p] = max_h

    img_w = sum(col_widths)
    img_h = title_h + header_h + sum(row_heights.values())

    image = Image.new("RGB", (img_w, img_h), bg_color)
    draw = ImageDraw.Draw(image)

    title_text = f"Преподаватель: {teacher_name}  •  с {excel_date}"
    draw.rectangle([0, 0, img_w, title_h], outline=grid_color, fill=title_bg)
    tb = draw.textbbox((0, 0), title_text, font=font_title)
    draw.text(((img_w - (tb[2] - tb[0])) // 2, (title_h - (tb[3] - tb[1])) // 2 - 2), title_text, font=font_title, fill=text_main)

    y_hdr = title_h
    headers = ["Время"] + [f"{dt}\n{d}" if dt else d for d, dt in zip(DAYS_OF_WEEK, header_dates)]
    x = 0
    for j, h in enumerate(headers):
        w = col_widths[j]
        draw.rectangle([x, y_hdr, x + w, y_hdr + header_h], outline=grid_color, fill=header_bg)
        if "\n" in h:
            day_date, day_name = h.split("\n")
            db = draw.textbbox((0, 0), day_date, font=font_normal)
            draw.text((x + (w - (db[2] - db[0])) // 2, y_hdr + 9), day_date, font=font_normal, fill=text_sub)
            nb = draw.textbbox((0, 0), day_name, font=font_bold)
            draw.text((x + (w - (nb[2] - nb[0])) // 2, y_hdr + 30), day_name, font=font_bold, fill=text_main)
        else:
            hb = draw.textbbox((0, 0), h, font=font_bold)
            draw.text((x + (w - (hb[2] - hb[0])) // 2, y_hdr + 20), h, font=font_bold, fill=text_main)
        x += w

    y = title_h + header_h
    for p in range(1, 7):
        rh = row_heights[p]
        x = 0
        w = col_widths[0]
        draw.rectangle([x, y, x + w, y + rh], outline=grid_color, fill=time_bg)
        time_text = f"{p} пара\n{PAIR_TIMES[p]}"
        draw.multiline_text((x + 10, y + rh // 2 - 20), time_text, font=font_bold, fill=text_main, spacing=4)
        x += w

        for j, day in enumerate(DAYS_OF_WEEK):
            w = col_widths[j + 1]
            draw.rectangle([x, y, x + w, y + rh], outline=grid_color, fill=bg_color)
            ty = y + pad_y
            for idx, block in enumerate(rendered_cells[(p, day)]):
                for ln, fnt, color in block:
                    draw.text((x + pad_x, ty), ln, font=fnt, fill=color)
                    ty += line_h
                if idx < len(rendered_cells[(p, day)]) - 1:
                    ty += 10
            x += w
        y += rh

    buf = io.BytesIO()
    image.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return buf


def fetch_group_schedule_image(selected_date=None):
    schedules = get_main_schedules(BASE_URL)
    if not schedules:
        raise RuntimeError("На сайте не найдено ни одного недельного PDF-расписания.")

    if selected_date and selected_date != "AUTO":
        chosen = next((s for s in schedules if s["date_str"] == selected_date), None)
        if not chosen:
            chosen = schedules[0]
    else:
        chosen = schedules[0]

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        temp_pdf = tmp.name
    try:
        download_file(chosen["url"], temp_pdf)
        sched_dict, loc_dict = parse_group_schedule(temp_pdf, TARGET_GROUP)
    finally:
        if os.path.exists(temp_pdf):
            os.remove(temp_pdf)

    img_buf = create_schedule_image(sched_dict, loc_dict, chosen["date_str"], TARGET_GROUP)
    count = sum(1 for p in sched_dict.values() for v in p.values() if v and not v.get("continuation"))
    return chosen["date_str"], img_buf, count


def fetch_teacher_schedule_image(use_cache=True):
    excel_url, excel_date = get_teachers_excel_url()
    if not excel_url:
        raise RuntimeError("На сайте не найден Excel-файл с расписанием преподавателей.")

    if use_cache:
        saved_url = read_text_file(LAST_TEACHERS_URL_FILE)
        if saved_url != excel_url or not os.path.exists(TEACHERS_EXCEL):
            download_file(excel_url, TEACHERS_EXCEL)
            write_text_file(LAST_TEACHERS_URL_FILE, excel_url)
        matched_name, teacher_sched = parse_teacher_schedule(TEACHERS_EXCEL, TEACHER_NAME)
    else:
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            temp_xlsx = tmp.name
        try:
            download_file(excel_url, temp_xlsx)
            matched_name, teacher_sched = parse_teacher_schedule(temp_xlsx, TEACHER_NAME)
        finally:
            if os.path.exists(temp_xlsx):
                os.remove(temp_xlsx)

    img_buf = create_teacher_schedule_image(teacher_sched, matched_name, excel_date)
    count = sum(len(v) for p in teacher_sched.values() for v in p.values())
    return excel_date, matched_name, img_buf, count
