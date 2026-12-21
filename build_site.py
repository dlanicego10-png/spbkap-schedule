import json
import os
import sys
from datetime import datetime, timedelta, timezone

import schedule_core as core

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SITE_DIR = os.path.join(BASE_DIR, "site")
DATA_DIR = os.path.join(SITE_DIR, "data")

PAIR_SCHEDULE_TIMES = {
    1: ((9, 0), (10, 30)),
    2: ((10, 40), (12, 10)),
    3: ((12, 30), (14, 0)),
    4: ((14, 20), (15, 50)),
    5: ((16, 0), (17, 30)),
    6: ((17, 40), (19, 10)),
}


def escape_ics(text):
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def generate_ics(schedule_dict, location_dict, schedule_date, group=core.TARGET_GROUP):
    start_dt = datetime.strptime(schedule_date, "%d.%m.%Y")
    now_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:-//SPb KAP//{group}//RU",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:Расписание {escape_ics(group)}",
        "X-WR-TIMEZONE:Europe/Moscow",
        "BEGIN:VTIMEZONE",
        "TZID:Europe/Moscow",
        "X-LIC-LOCATION:Europe/Moscow",
        "BEGIN:STANDARD",
        "TZOFFSETFROM:+0300",
        "TZOFFSETTO:+0300",
        "TZNAME:MSK",
        "DTSTART:19700101T000000",
        "END:STANDARD",
        "END:VTIMEZONE",
    ]

    events = 0
    for day_idx, day_name in enumerate(core.DAYS_OF_WEEK):
        day_date = start_dt + timedelta(days=day_idx)
        loc = location_dict.get(day_name, "Учительская")

        for pair_num in range(1, 7):
            cell = schedule_dict.get(str(pair_num), {}).get(day_name)
            if not cell or cell.get("continuation"):
                continue

            span = max(1, min(int(cell.get("rowspan", 1)), 7 - pair_num))
            end_pair = pair_num + span - 1

            (sh, sm), _ = PAIR_SCHEDULE_TIMES[pair_num]
            _, (eh, em) = PAIR_SCHEDULE_TIMES[end_pair]
            dt_start = day_date.replace(hour=sh, minute=sm, second=0)
            dt_end = day_date.replace(hour=eh, minute=em, second=0)

            subject = (cell.get("subject") or "Занятие").strip()
            teacher = (cell.get("teacher") or "").replace("\n", ", ").strip()
            room = (cell.get("room") or "").strip()

            summary = f"{subject} ({room})" if room else subject
            location = f"Каб. {room}, площадка {loc}" if room else f"Площадка {loc}"
            pair_label = f"{pair_num} пара" if pair_num == end_pair else f"{pair_num}–{end_pair} пара"
            time_range = f"{sh:02d}:{sm:02d} - {eh:02d}:{em:02d}"

            desc_parts = [f"{pair_label} ({time_range})"]
            if teacher:
                desc_parts.append(f"Преподаватель: {teacher}")
            if room:
                desc_parts.append(f"Кабинет: {room}")
            desc_parts.append(f"Площадка: {loc}")
            desc_parts.append(f"Группа: {group}")

            uid = f"{day_date.strftime('%Y%m%d')}-p{pair_num}-{group.replace(' ', '')}@spbkap"
            lines.extend(
                [
                    "BEGIN:VEVENT",
                    f"UID:{uid}",
                    f"DTSTAMP:{now_stamp}",
                    f"DTSTART;TZID=Europe/Moscow:{dt_start.strftime('%Y%m%dT%H%M%S')}",
                    f"DTEND;TZID=Europe/Moscow:{dt_end.strftime('%Y%m%dT%H%M%S')}",
                    f"SUMMARY:{escape_ics(summary)}",
                    f"DESCRIPTION:{escape_ics(chr(10).join(desc_parts))}",
                    f"LOCATION:{escape_ics(location)}",
                    "STATUS:CONFIRMED",
                    "BEGIN:VALARM",
                    "TRIGGER:-PT15M",
                    "ACTION:DISPLAY",
                    f"DESCRIPTION:{escape_ics('Скоро пара: ' + subject)}",
                    "END:VALARM",
                    "END:VEVENT",
                ]
            )
            events += 1

    lines.append("END:VCALENDAR")
    return ("\r\n".join(lines) + "\r\n").encode("utf-8"), events


def build_days_data(schedule_dict, location_dict, schedule_date):
    start_dt = datetime.strptime(schedule_date, "%d.%m.%Y")
    days = []
    for day_idx, day_name in enumerate(core.DAYS_OF_WEEK):
        day_date = start_dt + timedelta(days=day_idx)
        loc = location_dict.get(day_name, "Учительская")
        lessons = []
        for pair_num in range(1, 7):
            cell = schedule_dict.get(str(pair_num), {}).get(day_name)
            if not cell or cell.get("continuation"):
                continue

            span = max(1, min(int(cell.get("rowspan", 1)), 7 - pair_num))
            end_pair = pair_num + span - 1
            (sh, sm), _ = PAIR_SCHEDULE_TIMES[pair_num]
            _, (eh, em) = PAIR_SCHEDULE_TIMES[end_pair]
            subject = (cell.get("subject") or "Занятие").strip()
            teacher = (cell.get("teacher") or "").replace("\n", ", ").strip()
            room = (cell.get("room") or "").strip()
            lessons.append(
                {
                    "pair_label": f"{pair_num} пара" if pair_num == end_pair else f"{pair_num}–{end_pair} пара",
                    "start": f"{sh:02d}:{sm:02d}",
                    "end": f"{eh:02d}:{em:02d}",
                    "start_min": sh * 60 + sm,
                    "end_min": eh * 60 + em,
                    "subject": subject,
                    "teacher": teacher,
                    "room": room,
                    "is_exam": "экзамен" in subject.lower(),
                }
            )
        days.append(
            {
                "day": day_name,
                "date": day_date.strftime("%d.%m.%Y"),
                "short_date": day_date.strftime("%d.%m"),
                "date_iso": day_date.strftime("%Y-%m-%d"),
                "location": loc,
                "lessons": lessons,
            }
        )
    return days


def build_all():
    os.makedirs(DATA_DIR, exist_ok=True)
    # Очищаем старые сгенерированные файлы, чтобы не копились устаревшие недели
    for fname in os.listdir(DATA_DIR):
        fpath = os.path.join(DATA_DIR, fname)
        if os.path.isfile(fpath):
            os.remove(fpath)

    msk = timezone(timedelta(hours=3))
    now_msk = datetime.now(msk)
    version_tag = now_msk.strftime("%Y%m%d%H%M%S")

    meta = {
        "group": core.TARGET_GROUP,
        "teacher": core.TEACHER_NAME,
        "updated_at": now_msk.strftime("%d.%m.%Y %H:%M МСК"),
        "version": version_tag,
        "weeks": [],
        "teacher_file": None,
        "errors": [],
    }

    # 1. Расписание группы (все доступные недели на сайте)
    try:
        schedules = core.get_main_schedules(core.BASE_URL)
        for item in schedules:
            date_str = item["date_str"]
            tmp_pdf = os.path.join(BASE_DIR, f"_tmp_{date_str}.pdf")
            try:
                core.download_file(item["url"], tmp_pdf)
                sched_dict, loc_dict = core.parse_group_schedule(tmp_pdf, core.TARGET_GROUP)
            finally:
                if os.path.exists(tmp_pdf):
                    os.remove(tmp_pdf)

            png_name = f"group_{date_str}.png"
            png_buf = core.create_schedule_image(sched_dict, loc_dict, date_str, core.TARGET_GROUP)
            with open(os.path.join(DATA_DIR, png_name), "wb") as f:
                f.write(png_buf.getvalue())

            ics_name = f"schedule_{date_str}.ics"
            ics_bytes, ev_count = generate_ics(sched_dict, loc_dict, date_str, core.TARGET_GROUP)
            with open(os.path.join(DATA_DIR, ics_name), "wb") as f:
                f.write(ics_bytes)

            days_data = build_days_data(sched_dict, loc_dict, date_str)
            meta["weeks"].append(
                {
                    "date": date_str,
                    "png": f"data/{png_name}",
                    "ics": f"data/{ics_name}",
                    "count": ev_count,
                    "days": days_data,
                }
            )
            print(f"[OK] Группа {date_str}: {ev_count} занятий -> {png_name}, {ics_name}")
    except Exception as e:
        err = f"Группа: {e}"
        print(f"[ERR] {err}", file=sys.stderr)
        meta["errors"].append(err)

    # 2. Расписание Стадниковой Анны Викторовны
    try:
        excel_date, matched_name, teacher_img, t_count = core.fetch_teacher_schedule_image(use_cache=False)
        t_png_name = "stadnikova.png"
        with open(os.path.join(DATA_DIR, t_png_name), "wb") as f:
            f.write(teacher_img.getvalue())
        meta["teacher_file"] = {
            "name": matched_name,
            "date": excel_date,
            "png": f"data/{t_png_name}",
            "count": t_count,
        }
        print(f"[OK] Преподаватель {matched_name} ({excel_date}): {t_count} пар -> {t_png_name}")
    except Exception as e:
        err = f"Преподаватель: {e}"
        print(f"[ERR] {err}", file=sys.stderr)
        meta["errors"].append(err)

    meta_path = os.path.join(DATA_DIR, "meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    print(f"[DONE] meta.json записан ({meta['updated_at']})")

    if not meta["weeks"] and not meta["teacher_file"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(build_all())
