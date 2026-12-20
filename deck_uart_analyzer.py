# -*- coding: utf-8 -*-
"""
Repair-Fix UART analyzer — аналізатор UART-логу EC.
© 2026 Repair-Fix, https://repair-fix.in.ua
License: GNU GPL v3 or later (see LICENSE). Вільна програма, без гарантій.
Профіль: Steam Deck OLED (Galileo, EC ITE IT81302).

Кольори:
  зелений  — етап пройдено / подія в нормі
  жовтий   — щось не підключено або не видно (АКБ, дисплей, SSD, контролер)
  червоний — помилка або зависання
  сірий    — рядок без розшифровки

Потрібно: Python 3.8+, pyserial (pip install pyserial).
"""
import re
import sys
import time
import queue
import threading
import datetime
import webbrowser
import os
import struct
import textwrap

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    import serial
    import serial.tools.list_ports
except ImportError:  # програма відкриває файли логів і без pyserial
    serial = None

APP_NAME = "Repair-Fix UART analyzer"
APP_VER = "1.7.5"
APP_SITE = "https://repair-fix.in.ua"
FW_URL = "https://github.com/Olarkal/Steam-Deck-UART-Analizer/tree/main/firmware"
APP_COPY = "© 2026 Repair-Fix · repair-fix.in.ua"

OK, WARN, ERR, INFO, PLAIN = "ok", "warn", "err", "info", "plain"

# ---------------------------------------------------------------- тексти UI
UI = {
    "ru": {
        "port": "Порт:", "baud": "Скорость:", "refresh": "Обновить",
        "connect": "Подключить", "disconnect": "Отключить",
        "open": "Открыть лог…", "save": "Сохранить лог…", "clear": "Очистить",
        "lang": "Язык:", "profile": "Профиль:",
        "stage": "Этап", "status": "Состояние", "time": "Время, с", "ref": "Ожидалось, с", "dev": "Δ, с", "slow": "отклонение", "sec": "с",
        "log": "Лог", "decoded": "Расшифровка",
        "no_serial": "Модуль pyserial не установлен. Установите: pip install pyserial\nОткрытие файлов лога работает и без него.",
        "no_port": "Выберите COM-порт.",
        "open_fail": "Не удалось открыть порт {p}:\n{e}",
        "connected": "Подключено: {p} @ {b}", "disconnected": "Отключено",
        "file_loaded": "Файл разобран: {f}",
        "wait": "ожидание…", "not_seen": "не видно",
        "saved": "Сохранено: {f}",
        "verdict_ok": "Плата прошла запуск до ОС. Замечаний нет.",
        "verdict_warn": "Плата запускается, но есть замечания (жёлтые этапы).",
        "verdict_err": "Есть ошибки или зависание (красные этапы).",
        "verdict_run": "Идёт запуск…",
        "hint": "Подсказка:",
        "wiring": "Распиновка UART", "wiring_title": "Распиновка UART Steam Deck",
        "firmware": "Прошивка LCD…",
        "load_ref": "Эталон…", "compare": "Сравнить с эталоном", "tab_log": "Лог", "tab_ref": "Эталон", "ref_cleared": "Эталон сброшен",
        "signals_title": "Сигналы (уровни)", "col_exp": "Ожид.", "col_fact": "Факт", "col_note": "Что проверить",
        "wiring_text": "Точка «UART RX» на плате → вход RX адаптера USB-UART (EC передаёт, адаптер принимает).\nGND → GND адаптера. TX адаптера не подключать.\nАдаптер 3,3 В (не 5 В), 115200, 8N1. Сначала подключите и запустите запись, потом подавайте АКБ / зарядку.",
        "lcd_note": "Steam Deck LCD (EC ITE IT5570): штатно UART не выводит. Лог получается только с диагностической прошивкой EC — двоичный поток на 115200 8N1. Точка TX на плате — «UART RX» (шарик M1 / GPE6), рядом с EC. GND → GND, адаптер 3,3 В, TX адаптера не подключать. Выберите режим LCD вверху. Обе ревизии платы — один EC, распиновка та же. Перед снятием лога: сохраните родной дамп SPI → прошейте диагностический образ → снимите лог → верните родной дамп.",
        "lcd_c1_note": "DAF7AAMBAC1 rev C1: отдельной точки/разъёма нет — TX (M1 / GPE6) выводится из-под мультиконтроллера (EC). Тонким проводом поднимитесь к шарику M1 под EC, GND — на любой земле рядом. EC и распиновка те же, что на rev F, отличается только доступ к точке. Перед снятием лога: сохраните родной дамп SPI → прошейте диагностический образ → снимите лог → верните родной дамп.",
        "oled_note": "Steam Deck OLED — EC ITE IT81302.",
    },
    "uk": {
        "port": "Порт:", "baud": "Швидкість:", "refresh": "Оновити",
        "connect": "Підключити", "disconnect": "Відключити",
        "open": "Відкрити лог…", "save": "Зберегти лог…", "clear": "Очистити",
        "lang": "Мова:", "profile": "Профіль:",
        "stage": "Етап", "status": "Стан", "time": "Час, с", "ref": "Очікувано, с", "dev": "Δ, с", "slow": "відхилення", "sec": "с",
        "log": "Лог", "decoded": "Розшифровка",
        "no_serial": "Модуль pyserial не встановлено. Встановіть: pip install pyserial\nВідкриття файлів логу працює і без нього.",
        "no_port": "Виберіть COM-порт.",
        "open_fail": "Не вдалося відкрити порт {p}:\n{e}",
        "connected": "Підключено: {p} @ {b}", "disconnected": "Відключено",
        "file_loaded": "Файл розібрано: {f}",
        "wait": "очікування…", "not_seen": "не видно",
        "saved": "Збережено: {f}",
        "verdict_ok": "Плата пройшла запуск до ОС. Зауважень немає.",
        "verdict_warn": "Плата запускається, але є зауваження (жовті етапи).",
        "verdict_err": "Є помилки або зависання (червоні етапи).",
        "verdict_run": "Триває запуск…",
        "hint": "Підказка:",
        "wiring": "Розпіновка UART", "wiring_title": "Розпіновка UART Steam Deck",
        "firmware": "Прошивка LCD…",
        "load_ref": "Еталон…", "compare": "Порівняти з еталоном", "tab_log": "Лог", "tab_ref": "Еталон", "ref_cleared": "Еталон скинуто",
        "signals_title": "Сигнали (рівні)", "col_exp": "Очік.", "col_fact": "Факт", "col_note": "Що перевірити",
        "wiring_text": "Точка «UART RX» на платі → вхід RX адаптера USB-UART (EC передає, адаптер приймає).\nGND → GND адаптера. TX адаптера не підключати.\nАдаптер 3,3 В (не 5 В), 115200, 8N1. Спочатку підключіть і запустіть запис, потім подавайте АКБ / зарядку.",
        "lcd_note": "Steam Deck LCD (EC ITE IT5570): штатно UART не виводить. Лог отримується лише з діагностичною прошивкою EC — двійковий потік на 115200 8N1. Точка TX на платі — «UART RX» (кулька M1 / GPE6), поруч з EC. GND → GND, адаптер 3,3 В, TX адаптера не підключати. Виберіть режим LCD вгорі. Обидві ревізії плати — один EC, розпіновка та сама. Перед зняттям логу: збережіть рідний дамп SPI → прошийте діагностичний образ → зніміть лог → поверніть рідний дамп.",
        "lcd_c1_note": "DAF7AAMBAC1 rev C1: окремої точки/розʼєму немає — TX (M1 / GPE6) виводиться з-під мультиконтролера (EC). Тонким дротом підніміться до кульки M1 під EC, GND — на будь-якій землі поруч. EC і розпіновка ті самі, що на rev F, відрізняється лише доступ до точки. Перед зняттям логу: збережіть рідний дамп SPI → прошийте діагностичний образ → зніміть лог → поверніть рідний дамп.",
        "oled_note": "Steam Deck OLED — EC ITE IT81302.",
    },
    "en": {
        "port": "Port:", "baud": "Baud:", "refresh": "Refresh",
        "connect": "Connect", "disconnect": "Disconnect",
        "open": "Open log…", "save": "Save log…", "clear": "Clear",
        "lang": "Language:", "profile": "Profile:",
        "stage": "Stage", "status": "Status", "time": "Time, s", "ref": "Expected, s", "dev": "Δ, s", "slow": "deviation", "sec": "s",
        "log": "Log", "decoded": "Decoded",
        "no_serial": "pyserial is not installed. Install it: pip install pyserial\nOpening log files works without it.",
        "no_port": "Select a COM port.",
        "open_fail": "Cannot open port {p}:\n{e}",
        "connected": "Connected: {p} @ {b}", "disconnected": "Disconnected",
        "file_loaded": "File analyzed: {f}",
        "wait": "waiting…", "not_seen": "not detected",
        "saved": "Saved: {f}",
        "verdict_ok": "The board boots to the OS. No remarks.",
        "verdict_warn": "The board boots, but there are remarks (yellow stages).",
        "verdict_err": "Errors or a hang detected (red stages).",
        "verdict_run": "Booting…",
        "hint": "Hint:",
        "wiring": "UART pinout", "wiring_title": "Steam Deck UART pinout",
        "firmware": "LCD firmware…",
        "load_ref": "Reference…", "compare": "Compare with reference", "tab_log": "Log", "tab_ref": "Reference", "ref_cleared": "Reference cleared",
        "signals_title": "Signals (levels)", "col_exp": "Exp.", "col_fact": "Act.", "col_note": "What to check",
        "wiring_text": "Board point \u201cUART RX\u201d → RX input of the USB-UART adapter (EC transmits, adapter receives).\nGND → adapter GND. Do not connect adapter TX.\n3.3 V adapter (not 5 V), 115200, 8N1. Connect and start capture first, then apply battery / charger.",
        "lcd_note": "Steam Deck LCD (EC ITE IT5570): no UART by default. A log is only available with the diagnostic EC firmware — a binary stream at 115200 8N1. Board TX point is \"UART RX\" (ball M1 / GPE6) next to the EC. GND → GND, 3.3 V adapter, do not connect adapter TX. Select LCD mode at the top. Both board revisions share the same EC and pinout. Before capturing: save the stock SPI dump → flash the diagnostic image → capture → flash the stock dump back.",
        "lcd_c1_note": "DAF7AAMBAC1 rev C1: no dedicated point/connector — TX (M1 / GPE6) is routed out from under the multicontroller (EC). Run a thin wire to ball M1 beneath the EC; GND to any nearby ground. Same EC and pinout as rev F — only the access to the point differs. Before capturing: save the stock SPI dump → flash the diagnostic image → capture → flash the stock dump back.",
        "oled_note": "Steam Deck OLED — EC ITE IT81302.",
    },
}

# ---------------------------------------------------------------- етапи
# key, ru, uk, en, еталонний час (лог «без АКБ і контролерів»)
STAGES = [
    # key, ru, uk, en, еталон від старту EC (с), еталон від G3→S5 (с), допуск (с)
    ("ec",      "Старт EC (RO → RW)",              "Старт EC (RO → RW)", "EC start (RO → RW)",              0.006, None, None),
    ("boardid", "Board ID (ревизия платы)",         "Board ID (ревізія плати)", "Board ID (board revision)",         0.29,  None, None),
    ("panel",   "Дисплей (Panel ID)",               "Дисплей (Panel ID)", "Display (Panel ID)",               0.29,  None, None),
    ("battery", "АКБ",                              "АКБ", "Battery",                              None,  None, None),
    ("ac",      "Зарядка (AC in)",                  "Зарядка (AC in)", "Charger (AC in)",                  None,  None, None),
    ("pd",      "USB-PD контракт",                  "USB-PD контракт", "USB-PD contract",                  None,  None, None),
    ("g3s5",    "G3 → S5 (дежурные шины)",          "G3 → S5 (чергові шини)", "G3 → S5 (standby rails)",           None,  0.0,   None),
    ("rsmrst",  "RSMRST → APU",                     "RSMRST → APU", "RSMRST → APU",                     None,  1.102, 0.05),
    ("s5",      "S5 готово",                        "S5 готово", "S5 ready",                        None,  1.240, 0.05),
    ("s3",      "S5 → S3 (память)",                 "S5 → S3 (пам'ять)", "S5 → S3 (memory)",                None,  1.336, 0.05),
    ("s0",      "S3 → S0 (ядро APU, PWROK)",        "S3 → S0 (ядро APU, PWROK)", "S3 → S0 (APU core, PWROK)",        None,  1.537, 0.05),
    ("vwrst",   "PSP / ABL → VW PLTRST",            "PSP / ABL → VW PLTRST", "PSP / ABL → VW PLTRST",            None,  19.90, 1.5),
    ("bios1",   "BIOS, проход 1",                   "BIOS, прохід 1", "BIOS, pass 1",                   None,  20.18, 1.5),
    ("warm",    "Тёплый сброс (Pin PLTRST)",        "Тепле скидання (Pin PLTRST)", "Warm reset (Pin PLTRST)",      None,  21.21, 1.5),
    ("abl",     "ABL: тренировка памяти",           "ABL: тренування пам'яті", "ABL: memory training",          None,  21.21, 1.5),
    ("bios2",   "BIOS, проход 2",                   "BIOS, прохід 2", "BIOS, pass 2",                   None,  37.79, 2.0),
    ("video",   "BDS: видео / логотип",             "BDS: відео / логотип", "BDS: video / logo",             None,  40.95, 2.0),
    ("usb",     "USB-устройства (контроллер)",      "USB-пристрої (контролер)", "USB devices (controller)",         None,  None, None),
    ("boot",    "Загрузочное устройство (SSD)",     "Завантажувальний пристрій (SSD)", "Boot device (SSD)",  None,  41.9,  2.0),
    ("os",      "ОС стартовала (ACPI enable)",      "ОС стартувала (ACPI enable)", "OS started (ACPI enable)",      None,  42.4,  2.0),
]
STAGE_KEYS = [s[0] for s in STAGES]
OLED_STAGES = STAGES


def hint_dir():
    """Папка hints/ з фото точок замера. Шукає поряд з програмою (exe/скрипт),
    у бандлі PyInstaller та в поточній папці. Повертає перший існуючий шлях або None."""
    cands = []
    if getattr(sys, "frozen", False):
        cands.append(os.path.join(os.path.dirname(sys.executable), "hints"))
        mp = getattr(sys, "_MEIPASS", None)
        if mp:
            cands.append(os.path.join(mp, "hints"))
    else:
        cands.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hints"))
    cands.append(os.path.join(os.getcwd(), "hints"))
    for d in cands:
        if os.path.isdir(d):
            return d
    return None


# Підказки «точка замера»: ключ етапу → список (файл у папці hints/, підпис-сигнал).
# Фото НЕ вшиті в код — кладуться у папку hints/ поряд з програмою (публічна/приватна збірка на розсуд).
# Підпис — кортеж (ru, uk, en); порожнє → без перекладу.
HINTS = {
    "rsmrst": [
        ("rsmrst_1.png", ("RSMRST_L# и +1.8V_S5_ROM_APU — у SPI-флешки",
                          "RSMRST_L# і +1.8V_S5_ROM_APU — біля SPI-флешки",
                          "RSMRST_L# and +1.8V_S5_ROM_APU — at the SPI flash")),
        ("rsmrst_2.png", ("APU_SYS_PWRGD — у APU", "APU_SYS_PWRGD — біля APU", "APU_SYS_PWRGD — at the APU")),
        ("rsmrst_3.png", ("APU_PWRGD — обратная сторона, у MP8892",
                          "APU_PWRGD — зворотний бік, біля MP8892",
                          "APU_PWRGD — back side, at MP8892")),
    ],
    "vwrst": [          # «APU не стартует / нет PLTRST» + «APU не отвечает» (heartbeat/eSPI)
        ("pltrst_1.png", ("VCORE — CPU-ядро APU", "VCORE — CPU-ядро APU", "VCORE — APU CPU core")),
        ("pltrst_2.png", ("+SOC_CORE_SW — SoC-ядро", "+SOC_CORE_SW — SoC-ядро", "+SOC_CORE_SW — SoC core")),
        ("pltrst_3.png", ("APU_VDDCR_CPU_FB_H / APU_VDDCR_SOC_FB_H — тест-точки обратной связи",
                          "APU_VDDCR_CPU_FB_H / APU_VDDCR_SOC_FB_H — тест-точки зворотного зв'язку",
                          "APU_VDDCR_CPU_FB_H / APU_VDDCR_SOC_FB_H — feedback test points")),
        ("espi_1.png",   ("ESPI_RESET#_R / ESPI_ALERT#_R — линии eSPI к APU (если heartbeat не читается)",
                          "ESPI_RESET#_R / ESPI_ALERT#_R — лінії eSPI до APU (якщо heartbeat не читається)",
                          "ESPI_RESET#_R / ESPI_ALERT#_R — eSPI lines to the APU (if heartbeat can't be read)")),
    ],
}

# еталонні інтервали (с) для перевірки таймінгів
REF_S0_TO_VW = 18.37      # S0 → VW PLTRST (PSP/ABL)
REF_VW_TO_PIN = 1.31      # VW PLTRST → Pin PLTRST
LIVE_SEQ_TIMEOUT = 3.0    # секвенсор: немає нового кроку N с — зависання (кроки суб-секундні)
LIVE_PSP_TIMEOUT = 60.0   # S0 → немає PLTRST (єдиний поріг, як у LCD)
LIVE_BIOS_TIMEOUT = 60.0  # BIOS: немає нового POST-коду
# У збереженому OLED-лозі рядки bat:/charge не мають міток часу, тож тривалість зависання
# з файлу не вимірюється — рахуємо heartbeat-рядки як приблизний замінник секунд.
HB_LIMIT = 60             # стільки heartbeat-рядків поспіль ≈ довге зависання (файл)

# Віхи прогресу OLED за реальними рядками лога (монотонний порядок до ОС).
# Для порівняння з еталоном: показуємо, на якій віх-рядку поточний зупинився
# і який рядок мав бути наступним за еталоном. Назви — як у лозі EC (універсальні).
OLED_MILE = [
    (r"5V_S5_ON by SEQ",          "5V_S5_ON by SEQ"),
    (r"S5_ON_Here",               "S5_ON_Here"),
    (r"RSMRST_High_Here",         "RSMRST_High_Here"),
    (r"power state 6 = S5->S3",   "power state 6 = S5->S3"),
    (r"power state 7 = S3->S0",   "power state 7 = S3->S0"),
    (r"power state 4 = S0",       "power state 4 = S0"),
    (r"VW PLTRST_L deasserted",   "VW PLTRST_L deasserted"),
    (r"Pin PLTRST_L deasserted",  "Pin PLTRST_L deasserted"),
    (r"Processing platform reset","Processing platform reset"),
    (r"P80 : ",                   "POST (P80)"),
    (r"KB enable",                "KB enable"),
]

# ---------------------------------------------------------------- POST-коди
# 16-бітний код 0xYYXX із запису «P80 : [XX,YY]»
# Insyde H2O (PostCode.h) — 0x02XX; AMD AGESA — за серверними мануалами Gigabyte (EPYC),
# для Van Gogh номери можуть відрізнятися.
POST = {
    0x0209: ("Insyde SEC: кеш BIOS ROM, конец SEC", "Insyde SEC: кеш BIOS ROM, кінець SEC", "Insyde SEC: BIOS ROM cache, end of SEC"),
    0x0280: ("Insyde PEI: тест памяти", "Insyde PEI: тест пам'яті", "Insyde PEI: memory test"),
    0x0283: ("Insyde PEI: кеширование памяти", "Insyde PEI: кешування пам'яті", "Insyde PEI: memory cache setup"),
    0x0244: ("Insyde DXE: SMM Access", "Insyde DXE: SMM Access", "Insyde DXE: SMM Access"),
    0x024D: ("Insyde DXE: MTC", "Insyde DXE: MTC", "Insyde DXE: MTC"),
    0x0251: ("Insyde DXE: 8259", "Insyde DXE: 8259", "Insyde DXE: 8259"),
    0x0252: ("Insyde DXE: инициализация RTC", "Insyde DXE: ініціалізація RTC", "Insyde DXE: RTC init"),
    0x0259: ("Insyde DXE: Legacy BIOS", "Insyde DXE: Legacy BIOS", "Insyde DXE: Legacy BIOS"),
    0x0211: ("Insyde BDS: сервис горячих клавиш", "Insyde BDS: сервіс гарячих клавіш", "Insyde BDS: hotkey service"),
    0x0216: ("Insyde BDS: клавиатурный контроллер", "Insyde BDS: клавіатурний контролер", "Insyde BDS: keyboard controller"),
    0x0217: ("Insyde BDS: видео (дисплей)", "Insyde BDS: відео (дисплей)", "Insyde BDS: video (display)"),
    0x0218: ("Insyde BDS: вывод ошибок", "Insyde BDS: вивід помилок", "Insyde BDS: error output device"),
    0x021A: ("Insyde BDS: USB-шина", "Insyde BDS: USB-шина", "Insyde BDS: USB bus"),
    0x021B: ("Insyde BDS: USB-устройства", "Insyde BDS: USB-пристрої", "Insyde BDS: USB devices"),
    0x021D: ("Insyde BDS: логотип", "Insyde BDS: логотип", "Insyde BDS: logo"),
    0x0220: ("Insyde BDS: контроллер SIO (EC)", "Insyde BDS: контролер SIO (EC)", "Insyde BDS: SIO controller (EC)"),
    0x0227: ("Insyde BDS: список загрузочных устройств", "Insyde BDS: список завантажувальних пристроїв", "Insyde BDS: boot device list"),
    0x02F9: ("Insyde: НЕТ ЗАГРУЗОЧНОГО УСТРОЙСТВА", "Insyde: НЕМАЄ ЗАВАНТАЖУВАЛЬНОГО ПРИСТРОЮ", "Insyde: NO BOOT DEVICE"),
    0x02FB: ("Insyde: запуск UEFI-загрузчика", "Insyde: запуск UEFI-завантажувача", "Insyde: UEFI bootloader start"),
    0x02A7: ("Insyde SMM: ОС включила ACPI", "Insyde SMM: ОС увімкнула ACPI", "Insyde SMM: OS enabled ACPI"),
    0xE001: ("AMD ABL: структуры памяти", "AMD ABL: структури пам'яті", "AMD ABL: memory structures"),
    0xE014: ("AMD ABL: PMU, до загрузки прошивки (тренировка)", "AMD ABL: PMU, до завантаження прошивки (тренування)", "AMD ABL: PMU, before firmware load (training)"),
    0xE015: ("AMD ABL: PMU, после загрузки прошивки", "AMD ABL: PMU, після завантаження прошивки", "AMD ABL: PMU, after firmware load"),
    0xE03E: ("AMD ABL: чтение SPD", "AMD ABL: читання SPD", "AMD ABL: SPD read"),
    0xE090: ("AMD ABL: ранний GNB", "AMD ABL: ранній GNB", "AMD ABL: early GNB"),
    0xE091: ("AMD ABL: ранний интерфейс GNB", "AMD ABL: ранній інтерфейс GNB", "AMD ABL: early GNB interface"),
    0xE099: ("AMD ABL: отладочный код GNB", "AMD ABL: налагоджувальний код GNB", "AMD ABL: GNB debug code"),
    0xE0BE: ("AMD ABL: конец ABL 2", "AMD ABL: кінець ABL 2", "AMD ABL: end of ABL 2"),
    0xE0C2: ("AMD ABL: ключи UMC", "AMD ABL: ключі UMC", "AMD ABL: UMC keys"),
    0xE0C9: ("AMD ABL: тест памяти (холодный старт)", "AMD ABL: тест пам'яті (холодний старт)", "AMD ABL: memory test (cold boot)"),
    0xE0D1: ("AMD ABL: конец ABL 4", "AMD ABL: кінець ABL 4", "AMD ABL: end of ABL 4"),
    0xE0D2: ("AMD ABL: инициализация памяти ABL 2", "AMD ABL: ініціалізація пам'яті ABL 2", "AMD ABL: ABL 2 memory init"),
    0xA002: ("AMD: выход из модуля ACPI", "AMD: вихід із модуля ACPI", "AMD: ACPI module exit"),
    0xA52C: ("AMD PSP: выход из Boot Services → ОС", "AMD PSP: вихід із Boot Services → ОС", "AMD PSP: ExitBootServices → OS"),
    0xA545: ("AMD PSP: fTPM DXE", "AMD PSP: fTPM DXE", "AMD PSP: fTPM DXE"),
    0xA59E: ("AMD PSP: мейлбокс", "AMD PSP: мейлбокс", "AMD PSP: mailbox"),
    0xA5F0: ("AMD PSP: команда fTPM", "AMD PSP: команда fTPM", "AMD PSP: fTPM command"),
    0xA5F3: ("AMD PSP: ответ fTPM", "AMD PSP: відповідь fTPM", "AMD PSP: fTPM response"),
    0xA914: ("AMD NBIO: старт SMU", "AMD NBIO: старт SMU", "AMD NBIO: SMU start"),
    0xA915: ("AMD NBIO: выход SMU", "AMD NBIO: вихід SMU", "AMD NBIO: SMU exit"),
    0xA921: ("AMD NBIO: IOMMU", "AMD NBIO: IOMMU", "AMD NBIO: IOMMU"),
    0xA923: ("AMD NBIO: APCB DXE", "AMD NBIO: APCB DXE", "AMD NBIO: APCB DXE"),
    0xA955: ("AMD NBIO: линии PCIe (DXIO)", "AMD NBIO: лінії PCIe (DXIO)", "AMD NBIO: PCIe lanes (DXIO)"),
    0xAC70: ("AMD CCX: запуск ядер", "AMD CCX: запуск ядер", "AMD CCX: starting cores"),
    0xAF15: ("AMD FCH: выход DXE", "AMD FCH: вихід DXE", "AMD FCH: DXE exit"),
}
# коди помилок (червоні)
POST_ERR = {
    0xE0F9: ("AMD ABL: ОШИБКА тренировки памяти (PMU)", "AMD ABL: ПОМИЛКА тренування пам'яті (PMU)", "AMD ABL: memory training ERROR (PMU)"),
    0xA1F9: ("AMD: ОШИБКА тренировки памяти (PMU)", "AMD: ПОМИЛКА тренування пам'яті (PMU)", "AMD: memory training ERROR (PMU)"),
    0x024C: ("Insyde DXE: ошибка Variable Service (NVRAM)", "Insyde DXE: помилка Variable Service (NVRAM)", "Insyde DXE: Variable Service error (NVRAM)"),
    0x021C: ("Insyde BDS: нет консоли (видео/клавиатура)", "Insyde BDS: немає консолі (відео/клавіатура)", "Insyde BDS: no console (video/keyboard)"),
    0x0286: ("Insyde PEI: образ восстановления не найден", "Insyde PEI: образ відновлення не знайдено", "Insyde PEI: recovery image not found"),
}
MODULES = {0xE0: "AMD ABL", 0xA5: "AMD PSP", 0xA9: "AMD NBIO", 0xAA: "AMD NBIO",
           0xAC: "AMD CCX", 0xAD: "AMD DF", 0xAF: "AMD FCH", 0xA0: "AMD AGESA", 0xA1: "AMD AGESA"}

# ---- Класичні тест-пойнти AGESA (0x00xx), спільні для всіх AMD-платформ.
# Джерело: таблиця AGESA_TESTPOINT (той самий enum, що в POST-кодах Xbox One/Series).
AGESA_CAT = {
    "mem":   ("AGESA память",    "AGESA пам'ять",    "AGESA memory"),
    "cpu":   ("AGESA процессор", "AGESA процесор",   "AGESA CPU"),
    "ht":    ("AGESA HT/DF",     "AGESA HT/DF",      "AGESA HT/DF"),
    "nb":    ("AGESA NBIO",      "AGESA NBIO",       "AGESA NBIO"),
    "fch":   ("AGESA FCH",       "AGESA FCH",        "AGESA FCH"),
    "if":    ("AGESA интерфейс", "AGESA інтерфейс",  "AGESA interface"),
    "agesa": ("AGESA",           "AGESA",            "AGESA"),
}

AGESA_TP = {
    0x00: ("agesa", "Start Processor Test Points"),
    0x01: ("mem", "Before Mem Data Init"),
    0x02: ("mem", "Before Spd Processing"),
    0x03: ("mem", "Amd Mem Auto"),
    0x04: ("mem", "Dram Init"),
    0x05: ("mem", "SPDChecking"),
    0x06: ("mem", "Mode Checking"),
    0x07: ("mem", "Speed Tcl Config"),
    0x08: ("mem", "Spd Timing"),
    0x09: ("mem", "Dram Mapping"),
    0x0A: ("mem", "Platform Specific Config"),
    0x0B: ("agesa", "TPProc Mem Phy Compensation"),
    0x0C: ("mem", "Start Dcts"),
    0x0D: ("mem", "Before Dram Init"),
    0x0E: ("mem", "Phy Fence Training"),
    0x0F: ("mem", "Synchronize Dcts"),
    0x10: ("mem", "System Memory Mapping"),
    0x11: ("mem", "Mtrr Configuration"),
    0x12: ("mem", "Dram Training"),
    0x13: ("mem", "Before Any Training"),
    0x14: ("mem", "Write Levelization Training"),
    0x16: ("mem", "Wl Second Pass"),
    0x17: ("mem", "Wl Train Target Dimm"),
    0x18: ("mem", "Wl Prep Dimms"),
    0x19: ("mem", "Wl Config Dimm"),
    0x1A: ("mem", "Receiver Enable Training"),
    0x1B: ("mem", "Rcvr Start Sweep"),
    0x1C: ("mem", "Rcvr Set Delay"),
    0x1D: ("mem", "Rcvr Write Patternr"),
    0x1E: ("mem", "Rcvr Read Pattern"),
    0x1F: ("mem", "Rcvr Test Pattern"),
    0x20: ("mem", "Rcvr Calc Latency"),
    0x21: ("mem", "Receive Dqs Training"),
    0x22: ("mem", "Rcv Dqs Set Delay"),
    0x23: ("mem", "Rcv Dqs Write Pattern"),
    0x24: ("mem", "Rcv Dqs Start Sweep"),
    0x25: ("mem", "Rcv Dqs Set Rcv Delay"),
    0x26: ("mem", "Rcv Dqs Read Pattern"),
    0x27: ("mem", "Rcv Dqs Tst Pattern"),
    0x28: ("mem", "Rcv Dqs Results"),
    0x29: ("mem", "Rcv Dqs Find Window"),
    0x2A: ("mem", "Transmit Dqs Training"),
    0x2B: ("mem", "Tx Dq Start Sweep"),
    0x2C: ("mem", "Tx Dq Set Delay"),
    0x2D: ("mem", "Tx Dq Write Pattern"),
    0x2E: ("mem", "Tx Dq Read Pattern"),
    0x2F: ("mem", "Tx Dq Test Pattern"),
    0x30: ("mem", "Tx Dq Results"),
    0x31: ("mem", "Tx Dq Find Window"),
    0x32: ("mem", "Max Rd Latency Training"),
    0x33: ("mem", "Max Rd Lat Start Sweep"),
    0x34: ("mem", "Max Rd Lat Set Delay"),
    0x35: ("mem", "Max Rd Lat Write Pattern"),
    0x36: ("mem", "Max Rd Lat Read Pattern"),
    0x37: ("mem", "Max Rd Lat Test Pattern"),
    0x38: ("mem", "Online Spare Init"),
    0x39: ("mem", "Bank Interleave Init"),
    0x3A: ("mem", "Node Interleave Init"),
    0x3B: ("mem", "Channel Interleave Init"),
    0x3C: ("mem", "Ecc Initialization"),
    0x3D: ("mem", "Platform Specific Init"),
    0x3E: ("mem", "Before Agesa Read Spd"),
    0x3F: ("mem", "After Agesa Read Spd"),
    0x40: ("mem", "Before Agesa Hook Before Dram Init"),
    0x41: ("mem", "After Agesa Hook Before Dram Init"),
    0x42: ("mem", "Before Agesa Hook Before DQSTreaning"),
    0x43: ("mem", "After Agesa Hook Before DQSTreaning"),
    0x44: ("mem", "Before Agesa Hook Before Exit Self Ref"),
    0x45: ("mem", "After Agesa Hook Before Exit Self Ref"),
    0x46: ("mem", "After Mem Data Init"),
    0x47: ("mem", "Initialize MCT"),
    0x48: ("mem", "Lv Ddr3"),
    0x49: ("mem", "Init MCT"),
    0x4A: ("mem", "Other Timing"),
    0x4B: ("mem", "UMAMem Typing"),
    0x4C: ("mem", "Set Dqs Ecc Tmgs"),
    0x4D: ("mem", "Mem Clr"),
    0x4E: ("mem", "On Dimm Thermal"),
    0x4F: ("mem", "Dmi"),
    0x50: ("mem", "End"),
    0x51: ("cpu", "Entry Dmi"),
    0x52: ("cpu", "Entry Pstate"),
    0x53: ("cpu", "Entry Pstate Leveling"),
    0x54: ("cpu", "Entry Pstate Gather"),
    0x55: ("cpu", "Entry Whea"),
    0x56: ("cpu", "Entry Srat"),
    0x57: ("cpu", "Entry Slit"),
    0x58: ("cpu", "Process Register Table"),
    0x59: ("cpu", "Set Brand ID"),
    0x5A: ("cpu", "Local Apic Init"),
    0x5B: ("cpu", "Load Ucode"),
    0x5C: ("cpu", "Before PMFeature Init"),
    0x5D: ("cpu", "Power Mgmt Init"),
    0x5E: ("cpu", "Early Feature Init"),
    0x5F: ("cpu", "Core Leveling"),
    0x60: ("cpu", "Ap Mtrr Sync"),
    0x61: ("cpu", "Post Feature Init"),
    0x62: ("cpu", "Feature Leveling"),
    0x63: ("cpu", "Before Relinquish APs Feature Init"),
    0x64: ("cpu", "Before Allocate Whea Buffer"),
    0x65: ("cpu", "After Allocate Whea Buffer"),
    0x66: ("cpu", "Before Allocate Srat Buffer"),
    0x67: ("cpu", "After Allocate Srat Buffer"),
    0x68: ("cpu", "Before Locate Ssdt Buffer"),
    0x69: ("cpu", "After Locate Ssdt Buffer"),
    0x6A: ("cpu", "Before Allocate Ssdt Buffer"),
    0x6B: ("cpu", "After Allocate Ssdt Buffer"),
    0x71: ("ht", "Entry"),
    0x72: ("ht", "Topology"),
    0x73: ("ht", "Manual Nc"),
    0x74: ("ht", "Auto Nc"),
    0x75: ("ht", "Opt Gather"),
    0x76: ("ht", "Opt Regang"),
    0x77: ("ht", "Opt Links"),
    0x78: ("ht", "Opt Sub Links"),
    0x79: ("ht", "Opt Finisht"),
    0x7A: ("ht", "Traffic Dist"),
    0x7B: ("ht", "Tuning"),
    0x7C: ("ht", "Done"),
    0x7D: ("ht", "Ap Map Entry"),
    0x7E: ("ht", "Ap Map Done"),
    0x80: ("mem", "Send MRS2"),
    0x81: ("mem", "Send MRS3"),
    0x82: ("mem", "Send MRS1"),
    0x83: ("mem", "Send MRS0"),
    0x84: ("mem", "Contin Pattern Gen Read"),
    0x85: ("mem", "Contin Pattern Gen Write"),
    0x86: ("mem", "TpProcMem"),
    0x87: ("mem", "Before"),
    0x88: ("mem", "After"),
    0x90: ("nb", "Start Nb Test Points"),
    0x91: ("nb", "xxx"),
    0x92: ("nb", "End Nb Test Points"),
    0xB0: ("fch", "Start Fch Test Points"),
    0xB1: ("fch", "Init Reset Dispatching"),
    0xB2: ("fch", "Gpp Before Port Training"),
    0xB3: ("fch", "Gpp Gen1 Port Polling"),
    0xB4: ("fch", "Gpp Gen2 Port Polling"),
    0xB5: ("fch", "Gpp After Port Training"),
    0xB6: ("fch", "Init Env Dispatching"),
    0xB7: ("fch", "Init Mid Dispatching"),
    0xB8: ("fch", "Init Late Dispatching"),
    0xB9: ("fch", "Gpp Hot Plugging"),
    0xBA: ("fch", "Gpp Hot Unplugging"),
    0xBB: ("fch", "Init S3 Early Dispatching"),
    0xBC: ("fch", "Init S3 Late Dispatching"),
    0xBD: ("fch", "End Fch Test Points"),
    0xC0: ("if", "Init Reset Entry"),
    0xC1: ("if", "Init Reset Exit"),
    0xC2: ("if", "Init Recovery Entry"),
    0xC3: ("if", "Init Recovery Exit"),
    0xC4: ("if", "Init Early Entry"),
    0xC5: ("if", "Init Early Exit"),
    0xC6: ("if", "Init Post Entry"),
    0xC7: ("if", "Init Post Exit"),
    0xC8: ("if", "Init Env Entry"),
    0xC9: ("if", "Init Env Exit"),
    0xCA: ("if", "Init Mid Entry"),
    0xCB: ("if", "Init Mid Exit"),
    0xCC: ("if", "Init Late Entry"),
    0xCD: ("if", "Init Late Exit"),
    0xCE: ("if", "S3 Save Entry"),
    0xCF: ("if", "S3 Save Exit"),
    0xD0: ("if", "Init Resume Entry"),
    0xD1: ("if", "Init Resume Exit"),
    0xD2: ("if", "S3 Late Restore Entry"),
    0xD3: ("if", "S3 Late Restore Exit"),
    0xD4: ("if", "Late Run Ap Task Entry"),
    0xD5: ("if", "Late Run Ap Task Exit"),
    0xD6: ("if", "Read Event Log Entry"),
    0xD7: ("if", "Read Event Log Exit"),
    0xD8: ("if", "Get Apic Id Entry"),
    0xD9: ("if", "Get Apic Id Exit"),
    0xDA: ("if", "Get Pci Address Entr"),
    0xDB: ("if", "Get Pci Address Exit"),
    0xDC: ("if", "Identify Core Entry"),
    0xDD: ("if", "Identify Core Exi"),
    0xDE: ("if", "Before Run Ap From Ids"),
    0xDF: ("if", "After Run Ap From Ids"),
    0xE0: ("if", "Before Get Ids Data"),
    0xE1: ("if", "After Get Ids Data"),
    0xE2: ("if", "Before Allocate Heap Buffer"),
    0xE3: ("if", "After Allocate Heap Buffer"),
    0xE4: ("if", "Before Deallocate Heap Buffer"),
    0xE5: ("if", "After Deallocate Heap Buffer"),
    0xE6: ("if", "Before Locate Heap Buffer"),
    0xE7: ("if", "After Locate Heap Buffer"),
    0xE8: ("if", "Before Run Ap From All Aps"),
    0xE9: ("if", "After Run Ap From All Aps"),
    0xEA: ("if", "Before Run Ap From All Core0s"),
    0xEB: ("if", "After Run Ap From All Core0s"),
    0xEC: ("if", "Before Allocate S3 Save Buffer"),
    0xED: ("if", "After Allocate S3 Save Buffer"),
    0xEE: ("if", "Before Allocate Memory S3 Save Buffer"),
    0xF0: ("if", "Before Locate S3 Pci Buffer"),
    0xF1: ("if", "After Locate S3 Pci Buffer"),
    0xF2: ("if", "Before Locate S3 CPci Buffer"),
    0xF3: ("if", "After Locate S3 CPci Buffer"),
    0xF4: ("if", "Before Locate S3 Msr Buffer"),
    0xF5: ("if", "After Locate S3 Msr Buffer"),
    0xF6: ("if", "Before Locate S3 CMsr Buffer"),
    0xF7: ("if", "After Locate S3 CMsr Buffer"),
    0xF8: ("agesa", "Per Found"),
    0xFF: ("agesa", "End Agesa Tps"),
}

# ---------------------------------------------------------------- підказки секвенсора
# (фаза, крок від, крок до): (ru, uk). Сигнали — за референсом Chromebook, «предп.»
SEQ_HINTS = [
    ("G3->S5", 0, 3, ("дежурные шины / EN_PP3300 (шар K11)", "чергові шини / EN_PP3300 (кулька K11)", "standby rails / EN_PP3300 (ball K11)")),
    ("G3->S5", 4, 5, ("PGOOD 3,3 В / 5 В (PG_PP50, шар C15), EN 5V_S5", "PGOOD 3,3 В / 5 В (PG_PP50, кулька C15), EN 5V_S5", "PGOOD 3.3 V / 5 V (PG_PP50, ball C15), EN 5V_S5")),
    ("G3->S5", 6, 6, ("RSMRST_PWRGD_L (B14): дежурное питание APU", "RSMRST_PWRGD_L (B14): чергове живлення APU", "RSMRST_PWRGD_L (B14): APU standby power")),
    ("G3->S5", 7, 16, ("ответ APU после RSMRST: SLP_SUS_L (F8)", "відповідь APU після RSMRST: SLP_SUS_L (F8)", "APU response after RSMRST: SLP_SUS_L (F8)")),
    ("S5->S3", 0, 1, ("SLP_S4_L / SLP_S5 от APU (G11)", "SLP_S4_L / SLP_S5 від APU (G11)", "SLP_S4_L / SLP_S5 from APU (G11)")),
    ("S5->S3", 2, 9, ("шины памяти LPDDR5, PG_DRAM_OD (G2)", "шини пам'яті LPDDR5, PG_DRAM_OD (G2)", "LPDDR5 memory rails, PG_DRAM_OD (G2)")),
    ("S3->S0", 0, 1, ("SLP_S3_L от APU (B10)", "SLP_S3_L від APU (B10)", "SLP_S3_L from APU (B10)")),
    ("S3->S0", 2, 17, ("шины ядра APU (VDDCR_CPU / SOC / GFX)", "шини ядра APU (VDDCR_CPU / SOC / GFX)", "APU core rails (VDDCR_CPU / SOC / GFX)")),
    ("S3->S0", 18, 18, ("ALL_SYS_PWRGD (B2): PGOOD всех шин", "ALL_SYS_PWRGD (B2): PGOOD усіх шин", "ALL_SYS_PWRGD (B2): PGOOD of all rails")),
    ("S3->S0", 19, 20, ("PWROK в APU (P9)", "PWROK в APU (P9)", "PWROK to APU (P9)")),
]


def L(lang, ru, uk, en=None):
    if lang == "ru":
        return ru
    if lang == "en" and en is not None:
        return en
    return uk


# Причини скидання EC («[Reset cause: <name>]») → (рівень, ru, uk, en).
# Класифікує ребут: живлення / APU / EC / норма.
RESET_CAUSE = {
    "reset-pin":   (ERR, "питание не держится, что-то дёргает reset (brownout/защита)",
                         "живлення не тримається, щось смикає reset (brownout/захист)",
                         "power not held, something pulls reset (brownout/protection)"),
    "brownout":    (ERR, "просадка питания — рельса провалилась",
                         "просадка живлення — рейка провалилася",
                         "supply sagged — a rail collapsed"),
    "low-battery": (ERR, "низкое питание (АКБ или вход просел)",
                         "низьке живлення (АКБ або вхід просів)",
                         "low power (battery or input sagged)"),
    "ap-watchdog": (ERR, "APU завис или крашнулся",
                         "APU завис або крашнувся",
                         "APU hung or crashed"),
    "watchdog":    (ERR, "зависла прошивка EC",
                         "зависла прошивка EC",
                         "EC firmware hung"),
    "power-on":    (INFO, "холодное включение (норма)", "холодне ввімкнення (норма)", "cold power-on (normal)"),
    "hard":        (INFO, "жёсткий сброс (запрошен)", "жорстке скидання (запрошено)", "hard reset (requested)"),
    "soft":        (INFO, "мягкий сброс (запрошен)", "м'яке скидання (запрошено)", "soft reset (requested)"),
    "sysjump":     (INFO, "переход RO→RW (норма)", "перехід RO→RW (норма)", "RO→RW jump (normal)"),
    "hibernate":   (INFO, "выход из hibernate", "вихід з hibernate", "resume from hibernate"),
    "rtc-alarm":   (INFO, "пробуждение по RTC", "пробудження по RTC", "RTC-alarm wake"),
    "wake-pin":    (INFO, "пробуждение по пину", "пробудження по піну", "wake-pin"),
    "usb-resume":  (INFO, "пробуждение по USB", "пробудження по USB", "USB resume"),
}


class Analyzer:
    """Розбір рядків логу. feed() повертає (рівень, розшифровка) і оновлює етапи."""

    STAGES = OLED_STAGES
    TS = re.compile(r"\[(\d+\.\d+)")
    P80 = re.compile(r"P80 : \[(0x[0-9a-fA-F]+),(0x[0-9a-fA-F]+)\]")

    def __init__(self, lang="uk"):
        self.lang = lang
        self.reset()

    def reset(self):
        self.stages = {k: [None, "", None] for k in STAGE_KEYS}  # рівень, текст, час
        self.t = None              # останній час EC
        self.phase = None          # G3->S5 / S5->S3 / S3->S0
        self.step = None           # останній P_Seq
        self.state = None          # S5 / S3 / S0 / G3
        self.t_s0 = None
        self.t_vw = None
        self.warm_done = False
        self.last_post = None
        self.battery_ok = None
        self._last_bat = None
        self.nlines = 0
        self.hb_idle = 0           # heartbeat-рядків поспіль (замінник часу тиші у файлі)
        self.t_wall = None         # час від першого рядка (жива/збережена мітка «@сек»), якщо є
        self.t_wall_event = None   # те саме для останнього НЕ-heartbeat рядка
        self.t_s0_wall = None      # мітка часу на момент входу в S0
        self.seq_seen = False      # секвенсор живлення вже запускався у цьому циклі
        self.reboots = 0           # скільки разів плата перезапустилася під час запуску
        self.events = []           # (рівень, текст) — для підказки

    def tr(self, ru, uk, en=None):
        return L(self.lang, ru, uk, en)

    def set(self, key, level, text="", t=None, force=False):
        cur = self.stages[key]
        rank = {None: 0, OK: 1, WARN: 2, ERR: 3}
        if cur[0] == level and cur[2] is not None:
            if text:
                cur[1] = text  # той самий рівень — оновлюємо лише текст, час першої події лишаємо
            return
        if force or cur[0] is None or rank[level] > rank.get(cur[0], 0):
            self.stages[key] = [level, text, t if t is not None else self.t]

    def seq_hint(self):
        if self.phase is None or self.step is None:
            return ""
        for ph, a, b, txt in SEQ_HINTS:
            if ph == self.phase and a <= self.step <= b:
                return L(self.lang, *txt)
        return ""

    def decode_post(self, lo, hi):
        v = (hi << 8) | lo
        i = {"ru": 0, "uk": 1, "en": 2}[self.lang]
        if v in POST_ERR:
            return v, ERR, POST_ERR[v][i]
        if v in POST:
            lvl = WARN if v == 0x02F9 else OK
            return v, lvl, POST[v][i]
        if hi == 0x00 and lo in AGESA_TP:
            cat, name = AGESA_TP[lo]
            return v, OK, AGESA_CAT[cat][i] + ": " + name
        mod = MODULES.get(hi)
        if mod:
            return v, PLAIN, mod + self.tr(": код не расшифрован", ": код не розшифровано", ": code not decoded")
        return v, PLAIN, self.tr("код не расшифрован", "код не розшифровано", "code not decoded")

    def feed(self, line, wt=None):
        line = line.rstrip("\r\n")
        if wt is not None:
            self.t_wall = wt
        m = self.TS.search(line)
        if m:
            try:
                tv = float(m.group(1))
                if tv < 4000:  # 4294.967295 — сміття до старту таймера
                    self.t = tv
            except ValueError:
                pass
        s = line
        out = []  # (рівень, текст)

        # heartbeat (bat:/charge) без нових подій = тиша; рахуємо як замінник часу у файлі
        if re.match(r"\s*(bat:\d|charge_request)", s):
            self.hb_idle = getattr(self, "hb_idle", 0) + 1
        elif s.strip():
            self.hb_idle = 0
            if wt is not None:
                self.t_wall_event = wt

        self.nlines = getattr(self, "nlines", 0) + 1
        if any(ord(c) > 126 for c in s) and self.nlines <= 2:
            out.append((INFO, self.tr("мусор при подключении UART (норма)", "сміття під час підключення UART (норма)", "garbage on UART connect (normal)")))
        elif any(ord(c) > 126 for c in s):
            out.append((WARN, self.tr("помехи на UART (проверьте землю и скорость)", "завади на UART (перевірте землю і швидкість)", "UART noise (check ground and baud rate)")))

        # секвенсор живлення вже пішов — запам'ятовуємо (для детекції аварійного перезапуску)
        if re.search(r"Power sequence run|5V_S5_ON by SEQ|\bP_Seq \d", s):
            self.seq_seen = True
        # «... EC get power !! rsts:(0)» — рядок перезапуску EC (сміття на початку рядка — норма).
        # Перший старт платі штатний; але якщо секвенсор уже йшов — це АВАРІЙНИЙ перезапуск
        # (reset-pin): плата не тримає живлення й перезавантажується по колу → червоним.
        if "EC get power" in s and "rsts" in s:
            if self.seq_seen:
                self.reboots += 1
                out.append((ERR, self.tr(
                    f"ПЕРЕЗАПУСК платы (reset-pin) во время запуска — цикл #{self.reboots}: плата не держит питание",
                    f"ПЕРЕЗАПУСК плати (reset-pin) під час запуску — цикл #{self.reboots}: плата не тримає живлення",
                    f"BOARD REBOOT (reset-pin) during startup — cycle #{self.reboots}: board can't hold power")))
                self.events.append(out[-1])
                self.seq_seen = False
        if "UART initialized after reboot" in s:
            if self.stages["s0"][0] is not None:
                out.append((ERR, self.tr("EC ПЕРЕЗАГРУЗИЛСЯ во время работы", "EC ПЕРЕЗАВАНТАЖИВСЯ під час роботи", "EC REBOOTED while running")))
                self.events.append(out[-1])
            elif self.reboots == 0:
                out.append((INFO, self.tr("старт EC", "старт EC", "EC start")))
        mrc = re.search(r"Reset cause:\s*([a-z0-9\-]+)", s, re.I)
        if mrc:
            name = mrc.group(1).lower()
            if name in RESET_CAUSE:
                lvl, ru, uk, en = RESET_CAUSE[name]
                txt = self.tr(f"причина сброса: {name} — {ru}", f"причина скидання: {name} — {uk}", f"reset cause: {name} — {en}")
                out.append((lvl, txt))
                if lvl == ERR:
                    self.events.append((ERR, txt))
            else:
                out.append((INFO, self.tr(f"причина сброса: {name}", f"причина скидання: {name}", f"reset cause: {name}")))
        if re.search(r"\*\*\s*PANIC|PANIC_SW_|\bexception\b|assert fail", s, re.I):
            out.append((ERR, self.tr("сбой прошивки EC (panic/exception)", "збій прошивки EC (panic/exception)", "EC firmware fault (panic/exception)")))
            self.events.append(out[-1])

        if "Jumping to image RW" in s or "system_run_image_rw" in s:
            self.set("ec", OK, "RO → RW")
            out.append((OK, self.tr("EC перешёл в RW", "EC перейшов у RW", "EC jumped to RW")))

        m = re.search(r"BoardID average 3 times :(\d+) mV", s)
        if m:
            mv = int(m.group(1))
            if 2800 <= mv <= 3150:
                self.set("boardid", OK, f"{mv} mV (EV2)")
                out.append((OK, f"Board ID {mv} mV"))
            else:
                self.set("boardid", WARN, f"{mv} mV")
                out.append((WARN, self.tr(f"Board ID {mv} mV — нетипичная ревизия или делитель", f"Board ID {mv} mV — нетипова ревізія або дільник", f"Board ID {mv} mV — unusual revision or divider")))

        m = re.search(r"Get Panel_ID :(\d+) mV", s)
        if m:
            mv = int(m.group(1))
            if mv < 1500:
                self.set("panel", OK, self.tr(f"подключён ({mv} mV)", f"підключено ({mv} mV)", f"connected ({mv} mV)"))
                out.append((OK, self.tr("дисплей подключён", "дисплей підключено", "display connected")))
            else:
                self.set("panel", WARN, self.tr(f"не виден ({mv} mV)", f"не видно ({mv} mV)", f"not detected ({mv} mV)"))
                out.append((WARN, self.tr("дисплей не подключён (Panel ID ~3 В)", "дисплей не підключено (Panel ID ~3 В)", "display not connected (Panel ID ~3 V)")))

        m = re.search(r"bat:(\d),ac:(\d),\(err:(\d+)\)", s)
        if m and m.group(0) == getattr(self, "_last_bat", None):
            m = None  # повтор того самого статусу — не засмічуємо лог
            out.append((PLAIN, ""))
        elif m:
            self._last_bat = m.group(0)
            bat, ac, err = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if bat and err == 0:
                self.battery_ok = True
                self.set("battery", OK, self.tr("на связи", "на зв'язку", "responding"), force=True)
                out.append((OK, self.tr("АКБ на связи", "АКБ на зв'язку", "battery responding")))
            elif bat and err:
                if not self.battery_ok:
                    self.set("battery", WARN, self.tr("не отвечает (нет АКБ?)", "не відповідає (немає АКБ?)", "not responding (no battery?)"))
                out.append((WARN, self.tr("нет связи с АКБ (норма, если АКБ отключена)", "немає зв'язку з АКБ (норма, якщо АКБ відключено)", "no battery communication (normal if battery is disconnected)")))
            else:
                out.append((INFO, self.tr("статус питания", "статус живлення", "power status")))
        if "charge problem" in s:
            out.append((WARN, self.tr("АКБ не отвечает по SMBus", "АКБ не відповідає по SMBus", "battery does not answer on SMBus")))
        m = re.search(r"charge_request\((\d+)mV, (\d+)mA\)", s)
        if m:
            self.battery_ok = True
            self.set("battery", OK, self.tr(f"заряд {int(m.group(1))/1000:.1f} В", f"заряд {int(m.group(1))/1000:.1f} В", f"charging {int(m.group(1))/1000:.1f} V"), force=True)
            out.append((OK, self.tr(f"заряд {m.group(1)} мВ / {m.group(2)} мА", f"заряд {m.group(1)} мВ / {m.group(2)} мА", f"charging {m.group(1)} mV / {m.group(2)} mA")))
        if "Battery MOS status" in s or "enable PSYS" in s:
            out.append((OK, self.tr("переход на питание от АКБ", "перехід на живлення від АКБ", "switched to battery power")))

        if "evt 'AC in' assert" in s:
            self.set("ac", OK)
            out.append((OK, self.tr("зарядка подключена", "зарядку підключено", "charger connected")))
        if "evt 'AC in' de-assert" in s:
            out.append((INFO, self.tr("зарядка отключена", "зарядку відключено", "charger disconnected")))
        m = re.search(r"pd_connected voltage = (\d+)\s*,current = (\d+)", s)
        if m:
            mv, ma = int(m.group(1)), int(m.group(2))
            txt = f"{mv/1000:.0f} V / {ma/1000:.1f} A" if self.lang == "en" else f"{mv/1000:.0f} В / {ma/1000:.1f} А"
            if mv >= 9000:
                self.set("pd", OK, txt)
                out.append((OK, "USB-PD " + txt))
            else:
                self.set("pd", WARN, txt)
                out.append((WARN, self.tr(f"USB-PD только {txt}: слабый БП или кабель", f"USB-PD лише {txt}: слабкий БЖ або кабель", f"USB-PD only {txt}: weak charger or cable")))

        m = re.search(r"power state (\d+) = ([A-Z0-9>\-]+)", s)
        if m:
            st = m.group(2)
            if st == "G3->S5":
                self.phase, self.step = "G3->S5", None
                self.set("g3s5", OK, self.tr("старт", "старт", "start"))
            elif st == "S5->S3":
                self.phase, self.step = "S5->S3", None
            elif st == "S3->S0":
                self.phase, self.step = "S3->S0", None
            elif st == "S5" and "0x0003" in s:
                self.set("s5", OK); self.phase = None; self.state = "S5"
            elif st == "S3":
                self.set("s3", OK); self.phase = None; self.state = "S3"
            elif st == "S0":
                self.set("s0", OK); self.phase = None; self.state = "S0"; self.t_s0 = self.t; self.t_s0_wall = self.t_wall
            elif st in ("S5->G3", "G3") and self.stages["s0"][0] is not None:
                self.state = "G3"
                out.append((WARN, self.tr("система выключилась (→ G3)", "система вимкнулася (→ G3)", "system powered off (→ G3)")))
            elif st == "S0->S3":
                out.append((WARN, self.tr("уход в сон / выключение (S0 → S3)", "перехід у сон / вимкнення (S0 → S3)", "going to sleep / shutdown (S0 → S3)")))
            out.append((OK, self.tr(f"состояние: {st}", f"стан: {st}", f"state: {st}")))

        mf = re.search(r"P_Seq (\d+)\s*Failed", s)
        if mf:
            self.step = int(mf.group(1))
            txt = self.tr(f"шаг секвенса P_Seq {self.step} ПРОВАЛЕН ({self.phase or '—'})",
                          f"крок секвенсу P_Seq {self.step} ПРОВАЛЕНО ({self.phase or '—'})",
                          f"power-seq step P_Seq {self.step} FAILED ({self.phase or '—'})")
            out.append((ERR, txt)); self.events.append((ERR, txt))
            if self.phase:
                key = {"G3->S5": "rsmrst" if self.stages["rsmrst"][0] is None else "s5", "S5->S3": "s3", "S3->S0": "s0"}[self.phase]
                self.set(key, ERR, txt, force=True)
        else:
            m = re.search(r"P_Seq (\d+)", s)
            if m:
                self.step = int(m.group(1))
                out.append((OK, f"{self.phase or ''} P_Seq {self.step}"))
        if "RTC reset deassert" in s:
            out.append((OK, self.tr("сброс RTC снят", "скидання RTC знято", "RTC reset released")))
        if "5V_S5_ON" in s:
            out.append((OK, self.tr("включена 5V_S5", "увімкнено 5V_S5", "5V_S5 enabled")))
        if "S5_ON_Here" in s:
            out.append((OK, self.tr("дежурные шины S5 в норме", "чергові шини S5 у нормі", "S5 standby rails OK")))
        if "RSMRST_High_Here" in s:
            self.set("rsmrst", OK)
            out.append((OK, self.tr("RSMRST отпущен — APU получил дежурку", "RSMRST відпущено — APU отримав чергове живлення", "RSMRST released — APU has standby power")))

        if "VW PLTRST_L deasserted" in s:
            self.t_vw = self.t
            d = (self.t - self.t_s0) if (self.t is not None and self.t_s0 is not None) else None
            if d is not None and d > REF_S0_TO_VW * 1.4:
                self.set("vwrst", WARN, self.tr(f"через {d:.1f} с (эталон {REF_S0_TO_VW:.1f})", f"через {d:.1f} с (еталон {REF_S0_TO_VW:.1f})", f"after {d:.1f} s (reference {REF_S0_TO_VW:.1f})"))
                out.append((WARN, self.tr("PLTRST позже эталона: долгая тренировка памяти", "PLTRST пізніше за еталон: довге тренування пам'яті", "PLTRST later than reference: long memory training")))
            else:
                self.set("vwrst", OK, self.tr(f"через {d:.1f} с после S0", f"через {d:.1f} с після S0", f"{d:.1f} s after S0") if d is not None else "")
                out.append((OK, self.tr("APU прошёл PSP/ABL, x86 стартует", "APU пройшов PSP/ABL, x86 стартує", "APU passed PSP/ABL, x86 starts")))
        if "Pin PLTRST_L deasserted" in s:
            self.warm_done = True
            self.set("warm", OK)
            out.append((OK, self.tr("тёплый сброс платформы (норма для AMD)", "тепле скидання платформи (норма для AMD)", "platform warm reset (normal for AMD)")))

        # EC опитує «пульс» APU — надійно відрізняє «APU мовчить» від «APU завис»
        if "Heartbeat Can't Read" in s or "Can't get APU status" in s:
            txt = self.tr("APU не отвечает — EC не может его опросить (нет питания APU или связи)",
                          "APU не відповідає — EC не може його опитати (немає живлення APU або зв'язку)",
                          "APU not answering — EC can't poll it (no APU power or comms)")
            out.append((ERR, txt)); self.events.append((ERR, txt))
            if self.stages["vwrst"][0] is None:
                self.set("vwrst", ERR, txt)
        elif "Heartbeat don't change" in s:
            txt = self.tr("APU завис — пульс замер (питание есть, но стоит)",
                          "APU завис — пульс завмер (живлення є, але стоїть)",
                          "APU hung — heartbeat frozen (powered but stuck)")
            out.append((ERR, txt)); self.events.append((ERR, txt))
        elif "Heartbeat Running" in s:
            out.append((OK, self.tr("APU живой — пульс идёт", "APU живий — пульс іде", "APU alive — heartbeat running")))
        if "APU PMFW Stop" in s or "APU PMFW no changed" in s:
            txt = self.tr("у APU встало управление питанием (PMFW не работает)",
                          "в APU стало керування живленням (PMFW не працює)",
                          "APU power management stopped (PMFW not running)")
            out.append((ERR, txt)); self.events.append((ERR, txt))

        m = self.P80.search(s)
        if m:
            lo, hi = int(m.group(1), 16), int(m.group(2), 16)
            v, lvl, txt = self.decode_post(lo, hi)
            self.last_post = (v, txt)
            out.append((lvl, f"0x{v:04X} {txt}"))
            if lvl == ERR:
                self.events.append((ERR, f"0x{v:04X} {txt}"))
            if hi == 0xE0 and v not in POST_ERR:
                self.set("abl", OK)
            if hi == 0x00 and lo in AGESA_TP and AGESA_TP[lo][0] == "mem":
                self.set("abl", OK)
            if v in POST_ERR and hi in (0xE0, 0xA1):
                self.set("abl", ERR, txt)
            if v in (0x0280, 0x0283):
                self.set("bios2" if self.warm_done else "bios1", OK)
            if v in (0x0252, 0x024D) and self.warm_done:
                self.set("bios2", OK)
            if v in (0x0217, 0x021D):
                self.set("video", OK)
            if v == 0x021C:
                self.set("video", ERR, txt)
            if v in (0x021A, 0x021B):
                self.set("usb", OK, self.tr("найдены", "знайдено", "found"))
            if v == 0x02F9:
                self.set("boot", WARN, self.tr("SSD не виден", "SSD не видно", "SSD not detected"))
            if v in (0x02FB, 0xA52C):
                self.set("boot", OK, self.tr("загрузчик запущен", "завантажувач запущено", "bootloader started"))
            if v == 0x02A7:
                self.set("boot", OK, self.tr("загрузчик запущен", "завантажувач запущено", "bootloader started"))
                self.set("os", OK, "ACPI enable")
                if self.stages["usb"][0] is None:
                    self.set("usb", WARN, self.tr("не видно (нет платы контроллера?)", "не видно (немає плати контролера?)", "not detected (controller board missing?)"))

        if re.search(r"KS (disable|dPsable)", s) and self.stages["os"][0] == OK:
            out.append((OK, self.tr("ядро Linux работает с i8042", "ядро Linux працює з i8042", "Linux kernel talks to i8042")))

        if not out:
            return PLAIN, ""
        rank = {PLAIN: 0, INFO: 1, OK: 2, WARN: 3, ERR: 4}
        lvl = max((o[0] for o in out), key=lambda x: rank[x])
        return lvl, " · ".join(o[1] for o in out if o[1])

    # ---- перевірка зависань: elapsed — секунд без нових рядків (живий режим)
    def check_hang(self, elapsed, final=False):
        """Повертає (рівень, підказку) або None. final=True — кінець файлу.
        «Досить тиші» = або elapsed секунд (живий режим), або багато heartbeat-рядків
        поспіль (файл, де bat:-рядки без міток часу). Короткий лог вироком не вважаємо."""
        tail = self.tr("лог обрывается", "лог обривається", "log ends") if final else self.tr("нет новых строк", "немає нових рядків", "no new lines")
        hb = getattr(self, "hb_idle", 0)

        def enough(timeout):
            return elapsed > timeout or hb > HB_LIMIT
        lvl_hang = ERR   # спрацьовує лише коли тиші справді достатньо

        if self.phase is not None and enough(LIVE_SEQ_TIMEOUT):
            hint = self.seq_hint()
            key = {"G3->S5": "rsmrst" if self.stages["rsmrst"][0] is None else "s5", "S5->S3": "s3", "S3->S0": "s0"}[self.phase]
            txt = self.tr(f"секвенсор встал: {self.phase}, P_Seq {self.step}", f"секвенсор зупинився: {self.phase}, P_Seq {self.step}", f"sequencer stopped: {self.phase}, P_Seq {self.step}")
            if hint:
                txt += self.tr(f". EC ждёт (предп.): {hint}", f". EC чекає (припущ.): {hint}", f". EC waits for (assumed): {hint}")
            self.set(key, lvl_hang, txt, force=True)
            return lvl_hang, f"{tail}: {txt}"
        if self.phase is None and self.state in ("S5", "S3") and self.stages["s0"][0] is None \
                and enough(LIVE_SEQ_TIMEOUT):
            if self.state == "S5":
                txt = self.tr("стоит в S5: APU не снимает SLP_S5/SLP_S4 (G11) — проверьте дежурку APU, RSMRST, кнопку PWR_BTN (J5)",
                              "стоїть у S5: APU не знімає SLP_S5/SLP_S4 (G11) — перевірте чергове живлення APU, RSMRST, кнопку PWR_BTN (J5)", "stuck in S5: APU does not release SLP_S5/SLP_S4 (G11) — check APU standby power, RSMRST, PWR_BTN (J5)")
                key = "s3"
            else:
                txt = self.tr("стоит в S3: APU не снимает SLP_S3 (B10)", "стоїть у S3: APU не знімає SLP_S3 (B10)", "stuck in S3: APU does not release SLP_S3 (B10)")
                key = "s0"
            self.set(key, lvl_hang, txt, force=True)
            return lvl_hang, f"{tail}: {txt}"
        if self.state == "S0" and self.t_vw is None:
            after_s0 = (self.t - self.t_s0) if (self.t is not None and self.t_s0 is not None) else 0.0
            # мітка часу «@сек» дає реальний відлік і на heartbeat-рядках без таймера EC
            if self.t_wall is not None and self.t_s0_wall is not None:
                after_s0 = max(after_s0, self.t_wall - self.t_s0_wall)
            past = after_s0 > LIVE_PSP_TIMEOUT or enough(LIVE_PSP_TIMEOUT)
            if past:
                txt = self.tr("APU не стартует: нет PLTRST (PSP / память / SPI-BIOS)",
                              "APU не стартує: немає PLTRST (PSP / пам'ять / SPI-BIOS)", "APU not starting: no PLTRST (PSP / memory / SPI-BIOS)")
                if after_s0 > 1:
                    txt += self.tr(f" — {after_s0:.0f} с после S0 (эталон {REF_S0_TO_VW:.0f})",
                                   f" — {after_s0:.0f} с після S0 (еталон {REF_S0_TO_VW:.0f})",
                                   f" — {after_s0:.0f}s after S0 (reference {REF_S0_TO_VW:.0f})")
                self.set("vwrst", ERR, txt, force=True)
                return ERR, f"{tail}: {txt}"
            if final:   # лог обірвано раніше, ніж здорова плата зазвичай знімає PLTRST (~18 с після S0)
                txt = self.tr("лог короткий — снимите ≥60 с после S0",
                              "лог короткий — зніміть ≥60 с після S0",
                              "log too short — capture >=60s after S0")
                self.set("vwrst", INFO, txt, force=True)
                return INFO, f"{tail}: {txt}"
        if self.t_vw is not None and self.stages["os"][0] is None and self.stages["boot"][0] != WARN \
                and enough(LIVE_BIOS_TIMEOUT):
            last = f"0x{self.last_post[0]:04X} {self.last_post[1]}" if self.last_post else "—"
            txt = self.tr(f"BIOS встал на коде {last}", f"BIOS зупинився на коді {last}", f"BIOS stopped at code {last}")
            for k in ("abl", "bios2", "video", "boot", "os"):
                if self.stages[k][0] is None:
                    self.set(k, lvl_hang, txt, force=True)
                    break
            return lvl_hang, f"{tail}: {txt}"
        return None

    def timing(self):
        """key -> (очікуваний час, відхилення, поза допуском)."""
        res = {}
        g = self.stages["g3s5"][2] if self.stages["g3s5"][0] else None
        for key, ru, uk, en, ref_abs, ref_rel, tol in STAGES:
            lvl, _, t = self.stages[key]
            exp = None
            if ref_rel is not None and g is not None:
                exp = g + ref_rel
            elif ref_abs is not None:
                exp = ref_abs
            dev = (t - exp) if (exp is not None and t is not None and lvl == OK) else None
            res[key] = (exp, dev, bool(tol and dev is not None and abs(dev) > tol))
        return res

    def verdict(self):
        lv = [v[0] for v in self.stages.values()]
        if any(v[2] for v in self.timing().values()):
            lv.append(WARN)
        if ERR in lv:
            return ERR
        if self.stages["os"][0] == OK:
            return WARN if WARN in lv else OK
        return WARN if WARN in lv else INFO



# ===================================================== LCD (IT5570) binary profile

LCD_SIGNALS=[("ACIN#",1,0,True),("VDDQ_PWRGD",4,1,False),("NBSWON#",1,3,True),("SUS_ON",2,4,False),
("SLP_S3#",6,6,True),("RUN_ON",7,0,False),("S5_ON",6,2,False),("R_SYSPWROK",9,6,False),
("VR_ON",8,3,False),("EC_RTC_RST",8,5,False),("ALL_SYS_PWRGD",8,4,False),("SLP_S4#",8,0,True),
("R_RSMRST#_EC",2,3,True),("PLTRST#",3,4,True),("R_PCH_PWROK",3,5,False)]
LCD_EVENTS={1:"BOOT",2:"STATE_BEGIN",3:"STEP_ADVANCE",5:"STATE_COMMIT",6:"POST",7:"GPIO_CHANGE",8:"DROP"}
# очікувана довжина кадру за типом події (0x17=знімок, 0x08=POST/DROP) — для валідації
LCD_EVENT_LEN={1:0x17,2:0x17,3:0x17,5:0x17,7:0x17,6:0x08,8:0x08}

# (key, ru, uk, en, expected_sec, tol)
# expected_sec — ЕТАЛОН від старту секвенсора (перший state 0x50: подача живлення/автостарт
# без АКБ або кнопка), з лога робочої плати на патченій прошивці (M11900/F7A0133).
# tol скрізь None: час залежить від стану BIOS/NVRAM (чиста NVRAM → 2–3 проходи тренування,
# довша тиша — норма). Час показуємо як орієнтир, але НЕ вважаємо відхиленням.
# Єдиний часовий критерій несправності — «немає POST довше 60 с після S0» (нижче).
LCD_STAGES=[
 ("ec",     "Старт EC",                "Старт EC",                 "EC start",            None, None),
 ("seq",    "Секвенсор питания (50)",  "Секвенсор живлення (50)",  "Power sequencer (50)",None,None),
 ("s5",     "S5_ON дежурные шины",     "S5_ON чергові шини",       "S5_ON standby rails", 1.1, None),
 ("s0",     "S0 (state 10)",           "S0 (стан 10)",             "S0 (state 10)",       1.5, None),
 ("apu",    "APU стартовал (POST E292)","APU стартував (POST E292)","APU started (POST E292)",16.3,None),
 ("pltrst", "PLTRST# снят",            "PLTRST# знято",            "PLTRST# released",    17.1, None),
 ("mem",    "Тренировка памяти",       "Тренування пам'яті",       "Memory training",     16.3, None),
 ("bios",   "BIOS (Insyde)",           "BIOS (Insyde)",            "BIOS (Insyde)",       None, None),
 ("logo",   "Логотип (0217/021D)",     "Логотип (0217/021D)",      "Logo (0217/021D)",    34.2, None),
 ("bootldr","Загрузчик (02FB)",        "Завантажувач (02FB)",      "Bootloader (02FB)",   34.6, None),
 ("os",     "ОС (ACPI, 02A7)",         "ОС (ACPI, 02A7)",          "OS (ACPI, 02A7)",     37.3, None),
]
LCD_KEYS=[s[0] for s in LCD_STAGES]
LCD_PSP_TIMEOUT=60.0   # несправність — лише якщо немає POST довше 60 с після S0

# Еталонні рівні робочої плати під час запуску (виведено з робочого лога).
# Семантика «Факт»: чи сигнал ХОЧ РАЗ досяг очікуваного рівня за весь запуск
# (хвіст після вимкнення кнопкою та імпульси скидання ігноруються).
# expected: 1 або 0.  Третє поле — категорія:
# Звірено автором прошивки по 19 завантаженнях/217 знімках (I/J читаються достовірно):
#   "chk"  — надійний сигнал: якщо не досяг expected → відхилення (червоне).
#   "batt" — SLP_S4#/GPI0 = наявність АКБ (0=є, 1=нема). Статус, не вердикт.
#   "disp" — R_SYSPWROK/GPJ6 = шлейф екрана (0=підключено, 1=нема). Статус, не вердикт.
#   "board"— VR_ON/EC_RTC_RST: рівень залежить від конкретної плати → лише показ.
#   "info" — ACIN#: з зарядкою скаче 1/0, для вердикту непридатний.
LCD_EXPECT = {
 "ACIN#":        (None, "info"),
 "VDDQ_PWRGD":   (1, "chk"),
 "NBSWON#":      (1, "chk"),
 "SUS_ON":       (1, "chk"),
 "SLP_S3#":      (1, "chk"),
 "RUN_ON":       (1, "chk"),
 "S5_ON":        (1, "chk"),
 "R_SYSPWROK":   (None, "disp"),
 "VR_ON":        (None, "board"),
 "EC_RTC_RST":   (None, "board"),
 "ALL_SYS_PWRGD":(1, "chk"),
 "SLP_S4#":      (None, "batt"),
 "R_RSMRST#_EC": (1, "chk"),
 "PLTRST#":      (1, "chk"),
 "R_PCH_PWROK":  (1, "chk"),
}
# Етап, до якого сигнал мусить піднятися. Відхилення (червоне) показуємо лише
# якщо цей етап РЕАЛЬНО пройдено (OK) — інакше «ще рано» (короткий лог не вирок).
# Ранні рейли → до S0; PLTRST# → лише коли APU реально видав POST.
LCD_SIG_GATE = {
 "VDDQ_PWRGD":"s0","NBSWON#":"s0","SUS_ON":"s0","SLP_S3#":"s0","RUN_ON":"s0",
 "S5_ON":"s5","R_RSMRST#_EC":"s0","R_PCH_PWROK":"s0","ALL_SYS_PWRGD":"s0","PLTRST#":"apu",
}
# Що перевіряти, коли сигнал не вийшов на очікуваний рівень  (ru, uk, en)
LCD_SIG_CHECK = {
 "ACIN#":        ("Нет AC: зарядка, USB-C порт, CHG-контроллер (bq2571x), линия ACOK",
                  "Нема AC: зарядка, USB-C порт, CHG-контролер (bq2571x), лінія ACOK",
                  "No AC: charger, USB-C port, charge IC (bq2571x), ACOK line"),
 "VDDQ_PWRGD":   ("Нет PG VDDQ памяти: регулятор VDDQ, цепь питания DRAM",
                  "Нема PG VDDQ пам'яті: регулятор VDDQ, живлення DRAM",
                  "DRAM VDDQ not good: VDDQ regulator, memory power"),
 "NBSWON#":      ("Кнопка питания залипла/замкнута: линия NBSWON#, сама кнопка",
                  "Кнопка живлення залипла/замкнута: лінія NBSWON#, сама кнопка",
                  "Power button stuck/shorted: NBSWON# line, button"),
 "SUS_ON":       ("Не включилась SUS-шина: enable SUS, PMIC",
                  "Не ввімкнулась SUS-шина: enable SUS, PMIC",
                  "SUS rail not enabled: SUS enable, PMIC"),
 "SLP_S3#":      ("Завис в S3: APU/FCH не выходит из сна, линия SLP_S3#",
                  "Завис у S3: APU/FCH не виходить зі сну, лінія SLP_S3#",
                  "Stuck in S3: APU/FCH not leaving sleep, SLP_S3# line"),
 "RUN_ON":       ("Нет основной RUN-шины: регулятор RUN, enable от EC",
                  "Нема основної RUN-шини: регулятор RUN, enable від EC",
                  "Main RUN rail off: RUN regulator, EC enable"),
 "S5_ON":        ("Нет дежурной S5-шины: 3V3_S5 / 5V_S5",
                  "Нема чергової S5-шини: 3V3_S5 / 5V_S5",
                  "Standby S5 rail off: 3V3_S5 / 5V_S5"),
 "R_SYSPWROK":   ("SYSPWROK не поднялся: цепь PWROK к APU (сверить бит в трассе)",
                  "SYSPWROK не піднявся: ланцюг PWROK до APU (звірити біт у трасі)",
                  "SYSPWROK not asserted: PWROK chain to APU (verify trace bit)"),
 "VR_ON":        ("Не включился VR ядра APU: enable SoC VRM, VR-контроллер",
                  "Не ввімкнувся VR ядра APU: enable SoC VRM, VR-контролер",
                  "APU core VR not enabled: SoC VRM enable, VR controller"),
 "EC_RTC_RST":   ("RTC в сбросе: RTC-питание, батарейка/суперкап, кварц RTC",
                  "RTC у скиданні: RTC-живлення, батарейка/суперкап, кварц RTC",
                  "RTC held in reset: RTC rail, coin/supercap, RTC crystal"),
 "ALL_SYS_PWRGD":("Один из PG системы не ОК: пройти всю цепочку power-good по рейлам",
                  "Один із PG системи не ОК: пройти весь ланцюг power-good по рейлах",
                  "A system PG failed: walk the whole power-good rail chain"),
 "SLP_S4#":      ("Завис в S4: линия SLP_S4# (сверить бит в трассе)",
                  "Завис у S4: лінія SLP_S4# (звірити біт у трасі)",
                  "Stuck in S4: SLP_S4# line (verify trace bit)"),
 "R_RSMRST#_EC": ("Resume-reset удерживается: цепь RSMRST#, EC",
                  "Resume-reset утримується: ланцюг RSMRST#, EC",
                  "Resume reset held: RSMRST# path, EC"),
 "PLTRST#":      ("APU не снял PLTRST#: питание/тактирование APU, реболл/замена APU",
                  "APU не зняв PLTRST#: живлення/тактування APU, реболл/заміна APU",
                  "APU not releasing PLTRST#: APU power/clock, reball/replace APU"),
 "R_PCH_PWROK":  ("FCH power-ok не выставлен: рейлы FCH",
                  "FCH power-ok не виставлений: рейли FCH",
                  "FCH power-ok not asserted: FCH rails"),
}

class LcdDecoder:
    """Інкрементальний розбір кадрів LCD. Магія A5 5A, далі версія:
    v2 (0x02) — len-байт задає розмір (8 або 23) + мітка часу EC;
    v1 (0x01) — фіксовані 19 байт, без часу. Сміття на початку пропускається."""
    def __init__(self): self.buf=bytearray()
    def feed(self,data):
        self.buf.extend(data); out=[]
        i=0
        while i+5<=len(self.buf):
            b=self.buf
            if b[i]==0xA5 and b[i+1]==0x5A and b[i+2]==0x02:
                L=b[i+3]; total=L+5
                if i+total>len(b): break
                if L in (8,0x17):
                    fr=b[i:i+total]; x=0
                    for v in fr[2:4+L]: x^=v
                    # XOR + довжина мусить відповідати типу події (інакше це огризок)
                    exp_len=LCD_EVENT_LEN.get(fr[5])
                    if x==fr[4+L] and (exp_len is None or exp_len==L):
                        out.append(self._parse2(fr)); i+=total; continue
                i+=1
            elif b[i]==0xA5 and b[i+1]==0x5A and b[i+2]==0x01:
                if i+19>len(b): break
                fr=b[i:i+19]; x=0
                for v in fr[2:18]: x^=v
                if x==fr[18]:
                    out.append(self._parse1(fr)); i+=19; continue
                i+=1
            else: i+=1
        del self.buf[:i]
        # огризок: якщо наступний кадр має той самий seq — перший відкидаємо
        # (лише v2, де seq реальний; у v1 len==16 і seq завжди 0 — не чіпаємо)
        if len(out)>1:
            out=[f for k,f in enumerate(out)
                 if k==len(out)-1 or f.get("len")==16
                 or f.get("seq")!=out[k+1].get("seq")]
        return out
    @staticmethod
    def _parse2(fr):
        L=fr[3]
        r={"len":L,"seq":fr[4],"event_id":fr[5],"event":LCD_EVENTS.get(fr[5],f"EV{fr[5]:02X}"),
           "ms":struct.unpack_from("<I",fr,6)[0],"raw":bytes(fr)}
        if L>=0x17:
            r.update(state=fr[10],step=fr[11],post80=fr[12],post81=fr[13],
                     gpio=list(fr[14:24]),tail=list(fr[24:27]))
        else:
            r.update(state=None,step=None,post80=fr[10],post81=fr[11],gpio=None,tail=None)
        return r
    @staticmethod
    def _parse1(fr):   # v1: magic(3) event state step p80 p81 gpio[10] xor — без часу
        return {"len":16,"seq":0,"event_id":fr[3],"event":LCD_EVENTS.get(fr[3],f"EV{fr[3]:02X}"),
                "ms":0,"state":fr[4],"step":fr[5],"post80":fr[6],"post81":fr[7],
                "gpio":list(fr[8:18]),"tail":None,"raw":bytes(fr)}

def sig_levels(gpio):
    return {n:(gpio[idx]>>bit)&1 for n,idx,bit,al in LCD_SIGNALS}

# Порядок і підписи для таблиці рівнів. Звірено з boardview Дека (IT5570):
#   «SLP_S4#» = GPI0/ADC0 (пін G10) = BAT_ID → наявність АКБ;
#   «VR_ON»   = VR_READY (пін E5);  «R_SYSPWROK» = GPJ6 (пін F2) → шлейф екрана.
# Підпис батареї/екрана ставиться в signal_rows.
LCD_SIG_DISPLAY = [
    ("ACIN#", "ACIN#"), ("VR_ON", "VR_READY"), ("NBSWON#", "NBSWON#"), ("SUS_ON", "SUS_ON"),
    ("S5_ON", "S5_ON"), ("SLP_S4#", "SLP_S4#"), ("SLP_S3#", "SLP_S3#"), ("RUN_ON", "RUN_ON"),
    ("VDDQ_PWRGD", "VDDQ_PWRGD"), ("ALL_SYS_PWRGD", "ALL_SYS_PWRGD"), ("R_PCH_PWROK", "PCH_PWROK"),
    ("R_RSMRST#_EC", "RSMRST#"), ("PLTRST#", "PLTRST#"), ("R_SYSPWROK", "SYSPWROK"), ("EC_RTC_RST", "RTC_RST"),
]

class LcdAnalyzer:
    STAGES=LCD_STAGES
    def __init__(self,lang="uk"): self.lang=lang; self.reset()
    def reset(self):
        self.stages={k:[None,"",None] for k in LCD_KEYS}
        self.t=0.0; self.t_s0=None; self.t_seq=None; self.last_post=None
        self.state=None; self.step=None; self.events=[]; self.posts_seen=0
        self.levels=None
        # для кожного сигналу: чи досяг він очікуваного рівня хоч раз за запуск
        self.sig_reached={n:False for n,_ in LCD_EXPECT.items()}
    def tr(self,ru,uk,en=None): return L(self.lang,ru,uk,en)
    def set(self,key,level,text="",t=None,force=False):
        cur=self.stages[key]; rank={None:0,OK:1,WARN:2,ERR:3}
        if cur[0]==level and cur[2] is not None:
            if text: cur[1]=text
            return
        if force or cur[0] is None or rank[level]>rank.get(cur[0],0):
            self.stages[key]=[level,text,t if t is not None else self.t]
    def decode_post(self,lo,hi):
        v=(hi<<8)|lo; i={"ru":0,"uk":1,"en":2}[self.lang]
        if v in POST_ERR: return v,ERR,POST_ERR[v][i]
        if v in POST:
            lvl=WARN if v==0x02F9 else OK; return v,lvl,POST[v][i]
        if lo in AGESA_TP and hi in (0x00,0x0C,0x14,0x1B,0x5D,0x0D,0x65,0xE0,0xA0,0xA1):
            cat,name=AGESA_TP[lo]; return v,OK,AGESA_CAT[cat][i]+": "+name
        mod=MODULES.get(hi)
        if mod: return v,PLAIN,mod+self.tr(": код не расшифрован",": код не розшифровано",": code not decoded")
        return v,PLAIN,self.tr("код не расшифрован","код не розшифровано","code not decoded")
    def feed_frame(self,fr):
        self.t=fr["ms"]/1000.0
        out=[]
        self.set("ec",OK,"",t=self.t) if self.stages["ec"][0] is None else None
        if fr["state"] is not None:
            self.state=fr["state"]; self.step=fr["step"]
            g=sig_levels(fr["gpio"]); self.levels=g
            for n,(exp,_sus) in LCD_EXPECT.items():
                if g.get(n)==exp: self.sig_reached[n]=True
            if fr["state"]==0x50:
                if self.t_seq is None: self.t_seq=self.t   # старт секвенсора = база часу
                self.set("seq",OK,self.tr("идёт","йде","running"))
            if g["S5_ON"]: self.set("s5",OK)
            if fr["state"]==0x10 and self.t_s0 is None:
                self.t_s0=self.t; self.set("s0",OK,"",t=self.t)
                out.append((OK,self.tr("достигнут S0","досягнуто S0","reached S0")))
            if g["PLTRST#"]:
                if self.stages["pltrst"][0] is None:
                    out.append((OK,self.tr("PLTRST# снят — x86 пошёл","PLTRST# знято — x86 пішов","PLTRST# released — x86 running")))
                self.set("pltrst",OK,"",t=self.t)
                # PLTRST# знято = APU вийшов зі скидання. Надійніше за POST (E292 губиться в пачці).
                if self.t_s0 is not None and self.stages["apu"][0] is None:
                    self.set("apu",OK,self.tr("APU стартовал (PLTRST#)","APU стартував (PLTRST#)","APU started (PLTRST#)"),t=self.t)
        lo,hi=fr["post80"],fr["post81"]
        if (lo or hi) and fr["event_id"]!=8:   # 8=DROP: lo/hi = лічильники втрат, не POST
            v,lvl,txt=self.decode_post(lo,hi)
            self.last_post=(v,txt); self.posts_seen+=1
            if self.t_s0 is not None and self.stages["apu"][0] is None:
                self.set("apu",OK,self.tr("первый POST","перший POST","first POST"),t=self.t)
            if lvl==ERR: self.events.append((ERR,f"0x{v:04X} {txt}"))
            if hi in (0xE0,0xA5,0xA9,0xAA,0xAC,0xAD,0xAF) or (lo in AGESA_TP and hi in(0x00,0x0C,0x14,0x1B,0x5D,0x0D,0x65)):
                self.set("mem",OK)
            if v in (0x0280,0x0283): self.set("bios",OK)
            if v in (0x0217,0x021D): self.set("logo",OK)
            if v==0x02FB: self.set("bootldr",OK,self.tr("загрузчик","завантажувач","bootloader"))
            if v==0x02A7: self.set("os",OK,"ACPI enable")
            if v==0x02F9: self.set("bootldr",WARN,self.tr("SSD не виден","SSD не видно","SSD not detected"))
            out.append((lvl,f"0x{v:04X} {txt}"))
        lvl=ERR if any(e[0]==ERR for e in out) else (OK if out else PLAIN)
        label=f"{fr['event']} st={fr['state']:02X} sp={fr['step']:02X}" if fr["state"] is not None else f"{fr['event']} POST={hi:02X}{lo:02X}"
        return lvl," · ".join(x[1] for x in out if x[1]), label
    def timing(self):
        # Час рахуємо від старту секвенсора (t_seq). tol скрізь None → ніколи не червоним.
        res={}
        for key,ru,uk,en,exp,tol in LCD_STAGES:
            lvl,_,t=self.stages[key]
            if key=="ec":
                meas=None
            elif t is not None and self.t_seq is not None:
                meas=t-self.t_seq
            else:
                meas=t
            dev=(meas-exp) if (exp is not None and meas is not None and lvl==OK) else None
            res[key]=(exp,meas,dev,bool(tol and dev is not None and abs(dev)>tol))
        return res
    def check_hang(self,elapsed,final=False):
        # Несправність — лише якщо немає POST довше 60 с ПІСЛЯ S0 (тиша до ~16 с — норма).
        tail=self.tr("лог обрывается","лог обривається","log ends") if final else self.tr("нет новых кадров","немає нових кадрів","no new frames")
        after_s0=(self.t-self.t_s0) if (self.t is not None and self.t_s0 is not None) else 0.0
        past=max(after_s0,elapsed)>LCD_PSP_TIMEOUT
        if self.state==0x50 and self.t_s0 is None and (past or (final and elapsed>LCD_PSP_TIMEOUT)):
            lvl=WARN if final else ERR
            txt=self.tr(f"секвенсор встал на шаге {self.step:02X}",f"секвенсор зупинився на кроці {self.step:02X}",f"sequencer stuck at step {self.step:02X}")
            self.set("s0",lvl,txt,force=True); return lvl,f"{tail}: {txt}"
        if self.t_s0 is not None and self.stages["apu"][0] is None:
            if past:
                txt=self.tr("APU не стартует: PSP / память / SPI-BIOS",
                            "APU не стартує: PSP / пам'ять / SPI-BIOS",
                            "APU not starting: PSP / memory / SPI-BIOS")
                self.set("apu",ERR,txt,force=True); return ERR,f"{tail}: {txt}"
            if final:
                txt=self.tr("лог короткий — снимите ≥60 с после S0",
                            "лог короткий — зніміть ≥60 с після S0",
                            "log too short — capture >=60s after S0")
                self.set("apu",INFO,txt,force=True); return INFO,f"{tail}: {txt}"
        if self.stages["apu"][0]==OK and self.stages["os"][0] is None and (past or (final and after_s0>LCD_PSP_TIMEOUT)):
            lvl=WARN if final else ERR
            last=f"0x{self.last_post[0]:04X}" if self.last_post else "—"
            txt=self.tr(f"BIOS встал на коде {last}",f"BIOS зупинився на коді {last}",f"BIOS stopped at {last}")
            for k in ("mem","bios","logo","bootldr","os"):
                if self.stages[k][0] is None: self.set(k,lvl,txt,force=True); break
            return lvl,f"{tail}: {txt}"
        return None
    def verdict(self):
        lv=[v[0] for v in self.stages.values()]
        if any(v[2] for v in self.timing().values()): lv.append(WARN)
        if self.signal_devs(): lv.append(ERR)
        if ERR in lv: return ERR
        if self.stages["os"][0]==OK: return WARN if WARN in lv else OK
        return WARN if WARN in lv else INFO

    def signal_rows(self):
        """Повертає (label, exp, fact_level, status, note) для кожного сигналу.
        status: OK | ERR | INFO(suspect/немає даних).  fact: 0/1/None."""
        i={"ru":0,"uk":1,"en":2}[self.lang]
        rows=[]; have=self.levels is not None
        for key,label in LCD_SIG_DISPLAY:
            exp,cat=LCD_EXPECT[key]
            cur=self.levels.get(key) if have else None
            reached=self.sig_reached.get(key,False)
            if cat=="batt":                       # біт «SLP_S4#» = GPI0/ADC0 (пін G10) = BAT_ID: 0=АКБ є, 1=нема
                label=self.tr("АКБ (BAT_ID)","АКБ (BAT_ID)","Battery (BAT_ID)"); st=INFO
                note="" if cur is None else (self.tr("подключена","підключена","connected") if cur==0
                                             else self.tr("не подключена","не підключена","absent"))
            elif cat=="disp":                     # R_SYSPWROK/GPJ6: 0=екран є, 1=нема
                label=self.tr("Экран","Екран","Display"); st=INFO
                note="" if cur is None else (self.tr("подключён","підключений","connected") if cur==0
                                             else self.tr("не подключён","не підключений","not connected"))
            elif cat=="board":                    # VR_ON / RTC_RST — залежить від плати
                st=INFO; note=self.tr("зависит от платы","залежить від плати","board-specific")
            elif cat=="info":                     # ACIN#
                st=INFO; note=self.tr("зависит от питания (не вердикт)",
                                      "залежить від живлення (не вердикт)",
                                      "depends on power source (not a verdict)")
            elif not have:
                st=INFO; note=""
            elif reached:
                st=OK; note=""
            else:
                gate=LCD_SIG_GATE.get(key)
                gate_ok=(gate is None) or (self.stages.get(gate,[None])[0]==OK)
                if gate_ok:
                    st=ERR; note=LCD_SIG_CHECK[key][i]
                else:
                    st=INFO; note=self.tr("ещё рано / нет данных","ще рано / немає даних","not yet / no data")
            rows.append((label,exp,cur,st,note))
        return rows

    def signal_devs(self):
        return [r for r in self.signal_rows() if r[3]==ERR]


# ======================================================================== GUI
COL = {OK: "#2ecc71", WARN: "#f1c40f", ERR: "#ff5252", INFO: "#8ab4f8", PLAIN: "#9aa3ad"}
BG = "#0e1116"


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = self._cfg_load()
        self.lang = self.cfg.get("lang", "uk")
        self.mode = "oled"            # oled (текст) або lcd (двійкові кадри), обидва 115200
        self.an = Analyzer(self.lang)
        self.ref_an = None            # аналізатор еталонного лога (для порівняння)
        self.ref_name = None
        self.ref_blob = None
        self.ref_builtin = False      # True = завантажено вбудований еталон (не користувацький)
        self.lcd_dec = None
        self.q = queue.Queue()
        self.ser = None
        self.reader = None
        self.running = False
        self.last_rx = None
        self.raw = []                 # OLED: рядки тексту; LCD: не використовується
        self.raw_t = []               # OLED: мітка часу (сек від першого рядка) на кожен рядок raw
        self.t0_wall = None           # час приходу першого рядка живого захвату
        self.raw_bytes = bytearray()  # LCD: сирі байти для повторного розбору
        self.hang_reported = None
        self._bulk = False            # під час масового розбору пропускаємо перемальовку щокадру
        root.title(f"{APP_NAME} — Steam Deck OLED / LCD — {APP_COPY}")
        root.geometry("1480x800")
        try:  # іконка вікна — той самий icon.ico, що й у .exe
            ico = resource_path("icon.ico")
            if os.path.exists(ico):
                root.iconbitmap(default=ico)
        except Exception:
            pass
        root.minsize(980, 560)
        self.build()
        self._load_builtin_ref()      # вбудований еталон під стартовий режим (OLED)
        self.render_stages()
        self.refresh_ports()
        self.root.after(50, self.poll)
        self.root.after(500, self.tick)

    # ------------------------------------------------------------ налаштування
    @staticmethod
    def _cfg_path():
        return os.path.join(os.path.expanduser("~"), ".repairfix_uart.json")

    def _cfg_load(self):
        try:
            import json
            with open(self._cfg_path(), encoding="utf-8") as f:
                d = json.load(f)
                return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _cfg_save(self, **kv):
        try:
            import json
            self.cfg.update(kv)
            with open(self._cfg_path(), "w", encoding="utf-8") as f:
                json.dump(self.cfg, f)
        except Exception:
            pass

    # ------------------------------------------------------------ побудова UI
    def t(self, k):
        return UI[self.lang][k]

    def tr(self, ru, uk, en):
        return {"ru": ru, "uk": uk, "en": en}[self.lang]

    def _build_logtext(self, parent):
        """Текстова панель лога (у вкладці): Text + скроли + теги кольорів."""
        fr = ttk.Frame(parent)
        t = tk.Text(fr, bg=BG, fg="#d6dbe1", insertbackground="#fff", wrap="none",
                    font=("Consolas", 10), undo=False)
        ys = ttk.Scrollbar(fr, orient="vertical", command=t.yview)
        xs = ttk.Scrollbar(fr, orient="horizontal", command=t.xview)
        t.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        t.grid(row=0, column=0, sticky="nsew"); ys.grid(row=0, column=1, sticky="ns"); xs.grid(row=1, column=0, sticky="ew")
        fr.rowconfigure(0, weight=1); fr.columnconfigure(0, weight=1)
        for k, c in COL.items():
            t.tag_configure(k, foreground=c)
            t.tag_configure(k + "_d", foreground=c, font=("Segoe UI", 9, "italic"))
        t.tag_configure("ts", foreground="#5b6470")
        t.configure(state="disabled")
        return t

    def build(self):
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("Treeview", rowheight=24, font=("Segoe UI", 10))
        st.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        st.configure("Stage.Treeview", rowheight=24, font=("Segoe UI", 10))  # висота рядка підлаштовується під перенос

        top = ttk.Frame(self.root, padding=(8, 6))
        top.pack(fill="x")
        self.lb_port = ttk.Label(top); self.lb_port.pack(side="left")
        self.cb_port = ttk.Combobox(top, width=28, state="readonly"); self.cb_port.pack(side="left", padx=4)
        self.bt_ref = ttk.Button(top, command=self.refresh_ports); self.bt_ref.pack(side="left")
        self.cb_mode = ttk.Combobox(top, width=5, state="readonly", values=["OLED", "LCD"])
        self.cb_mode.set("OLED"); self.cb_mode.pack(side="left", padx=(12, 0))
        self.cb_mode.bind("<<ComboboxSelected>>", self.on_mode)
        self.lb_baud = ttk.Label(top); self.lb_baud.pack(side="left", padx=(12, 0))
        self.cb_baud = ttk.Combobox(top, width=8, values=["115200", "57600", "38400", "19200", "9600", "230400", "460800", "921600"])
        self.cb_baud.set("115200"); self.cb_baud.pack(side="left", padx=4)
        self.bt_conn = ttk.Button(top, command=self.toggle); self.bt_conn.pack(side="left", padx=(8, 0))
        self.bt_wire = ttk.Button(top, command=self.show_wiring); self.bt_wire.pack(side="left", padx=(4, 0))
        self.bt_fw = ttk.Button(top, command=self.open_firmware)  # lazнапаковується лише в режимі LCD
        if self.mode == "lcd":
            self.bt_fw.pack(side="left", padx=(4, 0))
        ttk.Separator(top, orient="vertical").pack(side="left", fill="y", padx=10)
        self.bt_open = ttk.Button(top, command=self.open_file); self.bt_open.pack(side="left")
        self.bt_eta = ttk.Button(top, command=self.load_reference); self.bt_eta.pack(side="left", padx=4)
        self.bt_cmp = ttk.Button(top, command=self.compare_with_ref); self.bt_cmp.pack(side="left")
        self.bt_save = ttk.Button(top, command=self.save_file); self.bt_save.pack(side="left", padx=4)
        self.bt_clear = ttk.Button(top, command=self.clear); self.bt_clear.pack(side="left", padx=4)
        self.cb_lang = ttk.Combobox(top, width=4, state="readonly", values=["UA", "RU", "EN"])
        self.cb_lang.set({"ru": "RU", "en": "EN"}.get(self.lang, "UA"))   # відновлена мова
        self.cb_lang.pack(side="right")
        self.cb_lang.bind("<<ComboboxSelected>>", self.change_lang)
        self.lb_lang = ttk.Label(top); self.lb_lang.pack(side="right", padx=4)

        self.verdict = tk.Label(self.root, anchor="w", padx=10, pady=6, font=("Segoe UI", 12, "bold"), fg="#111")
        self.verdict.pack(fill="x")

        pw = ttk.PanedWindow(self.root, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=(4, 0))

        left = ttk.Frame(pw)
        self.lognb = ttk.Notebook(left)
        self.lognb.pack(fill="both", expand=True)
        self.txt = self._build_logtext(self.lognb)     # поточний лог
        self.lognb.add(self.txt.master, text="Лог")
        self.rtxt = self._build_logtext(self.lognb)    # еталонний лог
        self.lognb.add(self.rtxt.master, text="Еталон")
        pw.add(left, weight=3)

        right = ttk.Frame(pw)
        # таблиця етапів + вертикальна прокрутка
        self.tree_wrap = ttk.Frame(right)
        self.tree = ttk.Treeview(self.tree_wrap, columns=("st", "t", "ref", "dev"), show="tree headings", height=11, style="Stage.Treeview")
        self.tree.column("#0", width=205, stretch=False)
        self.tree.column("st", width=250, stretch=True)
        self.tree.column("t", width=70, anchor="e", stretch=False)
        self.tree.column("ref", width=85, anchor="e", stretch=False)
        self.tree.column("dev", width=60, anchor="e", stretch=False)
        for k, c in COL.items():
            self.tree.tag_configure(k, background={OK: "#d8f5e3", WARN: "#fff3c4", ERR: "#ffd9d9", INFO: "#e6eefc", PLAIN: "#f2f3f5"}[k])
        self.tree_sb = ttk.Scrollbar(self.tree_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.tree_sb.set)
        self.tree.pack(side="left", fill="both", expand=True); self.tree_sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self.on_stage_hint)

        # таблиця рівнів сигналів: очікується / факт / що перевірити (лише LCD) + прокрутка
        self.sig_head = tk.Label(right, anchor="w", font=("Segoe UI", 10, "bold"), fg="#111")
        self.sig_wrap = ttk.Frame(right)
        self.sigtree = ttk.Treeview(self.sig_wrap, columns=("exp", "fact", "note"), show="tree headings", height=15)
        self.sigtree.column("#0", width=150, stretch=False)
        self.sigtree.column("exp", width=70, anchor="center", stretch=False)
        self.sigtree.column("fact", width=60, anchor="center", stretch=False)
        self.sigtree.column("note", width=270, stretch=True)
        for k, c in COL.items():
            self.sigtree.tag_configure(k, background={OK: "#d8f5e3", WARN: "#fff3c4", ERR: "#ffd9d9", INFO: "#eef2f7", PLAIN: "#f2f3f5"}[k])
        self.sig_sb = ttk.Scrollbar(self.sig_wrap, orient="vertical", command=self.sigtree.yview)
        self.sigtree.configure(yscrollcommand=self.sig_sb.set)
        self.sigtree.pack(side="left", fill="both", expand=True); self.sig_sb.pack(side="right", fill="y")
        self._layout_right()
        pw.add(right, weight=3)

        bottom = ttk.Frame(self.root)
        bottom.pack(fill="x")
        self.status = ttk.Label(bottom, anchor="w", padding=(10, 4))
        self.status.pack(side="left", fill="x", expand=True)
        link = tk.Label(bottom, text=APP_COPY, fg="#0a5cff", cursor="hand2", padx=10, font=("Segoe UI", 9, "underline"))
        link.pack(side="right")
        link.bind("<Button-1>", lambda e: webbrowser.open(APP_SITE))
        ttk.Label(bottom, text=f"v{APP_VER}", foreground="#7a828c",
                  font=("Segoe UI", 9)).pack(side="right", padx=(0, 4))
        self.root.title(f"{APP_NAME} v{APP_VER} — {APP_COPY}")
        self.apply_lang()

    def apply_lang(self):
        self.an.lang = self.lang
        self.lb_port.configure(text=self.t("port")); self.lb_baud.configure(text=self.t("baud"))
        self.bt_ref.configure(text=self.t("refresh")); self.bt_wire.configure(text=self.t("wiring"))
        self.bt_fw.configure(text=self.t("firmware"))
        self.sig_head.configure(text=self.t("signals_title"))
        self.sigtree.heading("#0", text={"ru": "Сигнал", "uk": "Сигнал", "en": "Signal"}[self.lang])
        self.sigtree.heading("exp", text=self.t("col_exp")); self.sigtree.heading("fact", text=self.t("col_fact"))
        self.sigtree.heading("note", text=self.t("col_note"))
        self.bt_conn.configure(text=self.t("disconnect") if self.running else self.t("connect"))
        self.bt_open.configure(text=self.t("open")); self.bt_save.configure(text=self.t("save"))
        self.bt_eta.configure(text=self.t("load_ref")); self.bt_cmp.configure(text=self.t("compare"))
        self.bt_clear.configure(text=self.t("clear")); self.lb_lang.configure(text=self.t("lang"))
        self.lognb.tab(0, text=self.t("tab_log"))
        # вкладка: ім'я файлу лише для користувацького еталона, інакше локалізоване «Еталон»
        self.lognb.tab(1, text=(self.ref_name if (self.ref_an is not None and not self.ref_builtin) else self.t("tab_ref")))
        self.tree.heading("#0", text=self.t("stage")); self.tree.heading("st", text=self.t("status"))
        self.tree.heading("t", text=self.t("time"))
        self.tree.heading("ref", text=(self.t("tab_ref") if self.ref_an else self.t("ref")))
        self.tree.heading("dev", text=self.t("dev"))
        self.render_stages()

    def change_lang(self, _=None):
        self.lang = {"RU": "ru", "EN": "en"}.get(self.cb_lang.get(), "uk")
        self.an.lang = self.lang
        self._cfg_save(lang=self.lang)                  # запам'ятати мову між запусками
        if getattr(self, "ref_blob", None):             # перерозбір еталона новою мовою
            self._render_ref()
            if self.ref_builtin:
                self.ref_name = self._builtin_ref_name()  # локалізувати назву вбудованого
        self.apply_lang()
        if self.running:
            return
        if self.mode == "lcd" and self.raw_bytes:      # перерозбір кадрів новою мовою
            blob = bytes(self.raw_bytes)
            self.clear()
            self._bulk = True
            try:
                dec = LcdDecoder()
                for fr in dec.feed(blob):
                    self.add_frame(fr, live=False)
            finally:
                self._bulk = False
            self.finish_file()
        elif self.raw:                                 # перерозбір тексту новою мовою
            lines = list(zip(self.raw, self.raw_t)) if self.raw_t else [(ln, None) for ln in self.raw]
            self.clear(keep_raw=False)
            self._bulk = True
            try:
                for ln, t in lines:
                    self.add_line(ln, live=False, wt=t)
            finally:
                self._bulk = False
            self.finish_file()

    def load_reference(self):
        """Завантажити еталонний лог для порівняння (вкладка «Еталон» + колонки етапів)."""
        import tkinter.filedialog as fd
        path = fd.askopenfilename(title=self.t("load_ref"),
                                  filetypes=[("Logs", "*.bin *.txt *.log"), ("All files", "*.*")])
        if not path:
            return
        try:
            blob = open(path, "rb").read()
        except Exception:
            return
        self.ref_blob = blob
        self.ref_name = os.path.basename(path)
        self.ref_builtin = False      # користувацький еталон має пріоритет
        self._render_ref()
        self.lognb.tab(1, text=self.ref_name)
        self.lognb.select(1)
        self.status.configure(text=self.t("tab_ref") + ": " + self.ref_name)
        self.apply_lang()

    def _builtin_ref_name(self):
        if self.mode == "lcd":
            return self.tr("эталон LCD (полная загрузка)", "еталон LCD (повна загрузка)", "LCD reference (full boot)")
        return self.tr("эталон OLED (полная загрузка)", "еталон OLED (повна загрузка)", "OLED reference (full boot)")

    def _load_builtin_ref(self):
        """Підвантажити вбудований еталон для поточного режиму (OLED/LCD)."""
        try:
            import reference_log as rl
            import base64
            data = rl.REF_LCD if self.mode == "lcd" else rl.REF_OLED
            self.ref_blob = base64.b64decode("".join(data))
            self.ref_name = self._builtin_ref_name()   # локалізована назва
            self.ref_builtin = True
            self._render_ref()
            self.lognb.tab(1, text=self.t("tab_ref"))  # у вкладці — локалізоване «Еталон»
        except Exception:
            pass

    def compare_with_ref(self):
        """Порівняти поточний лог з еталоном і показати КРИТИЧНІ відмінності (не час)."""
        cur, ref = self.an, self.ref_an
        tr = self.tr
        if ref is None or type(ref) is not type(cur):
            self._compare_popup([(INFO, tr("Загрузите эталон того же типа (OLED/LCD).",
                                           "Завантажте еталон того самого типу (OLED/LCD).",
                                           "Load a reference of the same type (OLED/LCD)."))])
            return
        order = [s[0] for s in cur.STAGES]
        nm = {s[0]: {"ru": s[1], "uk": s[2], "en": s[3]}[self.lang] for s in cur.STAGES}

        # ---- OLED: порівняння за реальними рядками-віхами лога ----
        if type(cur) is Analyzer:
            cur_lines = list(self.raw)
            try:
                ref_lines = self.ref_blob.decode("utf-8", "replace").splitlines()
            except Exception:
                ref_lines = []
            def present(lines):
                return {i for i, (rx, _) in enumerate(OLED_MILE) if any(re.search(rx, l) for l in lines)}
            cp, rp = present(cur_lines), present(ref_lines)
            cmax = max(cp) if cp else -1
            missing = next((i for i in range(cmax + 1, len(OLED_MILE)) if i in rp), None)
            pnums = [int(m.group(1)) for l in cur_lines for m in [re.search(r"P_Seq (\d+)", l)] if m]
            last_pseq = pnums[-1] if pnums else None
            looped = sum(1 for l in cur_lines if "reset-pin power-on" in l) > 1
            stop = OLED_MILE[cmax][1] if cmax >= 0 else tr("старт EC", "старт EC", "EC start")
            pseq_txt = f" (P_Seq {last_pseq})" if last_pseq is not None else ""
            reb = f' → {tr("перезапуск (reset-pin)","перезапуск (reset-pin)","reboot (reset-pin)")}' if looped else ""
            rep = [(PLAIN, f'{tr("Текущий лог остановился на","Поточний лог зупинився на","Current log stopped at")} «{stop}»{pseq_txt}{reb}')]
            if missing is not None:
                exp = OLED_MILE[missing][1]
                rep.append((PLAIN, f'{tr("Ожидался шаг (эталон)","Очікувався крок (еталон)","Expected step (reference)")}: «{exp}»'))
                rep.append((PLAIN, ""))
                verr = next((cur.stages[k][1] for k in order if cur.stages[k][0] == ERR and cur.stages[k][1]), None)
                if looped:
                    why = tr("плата перезапускается, до этого шага не доходит",
                             "плата перезапускається, до цього кроку не доходить",
                             "board reboots before reaching this step")
                elif cur.stages.get("vwrst", [None])[0] == INFO:
                    why = tr("лог короткий — снимите ≥60 с после S0",
                             "лог короткий — зніміть ≥60 с після S0",
                             "log too short — capture ≥60s after S0")
                elif verr:
                    why = verr
                else:
                    why = tr("этап не наступил, лог обрывается раньше",
                             "етап не настав, лог обривається раніше",
                             "step did not occur, log ends earlier")
                rep.append((ERR, f'⛔ {tr("Не выполнен","Не виконано","Not done")}: «{exp}» — {why}'))
            else:
                rep.append((OK, tr("Расхождений с эталоном нет — дошёл так же далеко.",
                                   "Розбіжностей з еталоном немає — дійшов так само далеко.",
                                   "No divergence — reached as far as the reference.")))
            ctx = []
            for key in ("panel", "battery"):
                if ref.stages.get(key, [None])[0] == OK and cur.stages.get(key, [None])[0] in (WARN, INFO):
                    ctx.append((INFO, f'{nm.get(key,key)}: {tr("эталон","еталон","ref")} OK, '
                                      f'{tr("текущий","поточний","current")} «{cur.stages[key][1]}» '
                                      f'({tr("стенд, не поломка","стенд, не поломка","bench, not a fault")})'))
            if ctx:
                rep += [(PLAIN, ""), (PLAIN, tr("Контекст (не поломка платы):","Контекст (не поломка плати):","Context (not a board fault):"))] + ctx
            self._compare_popup(rep)
            return

        # ---- LCD: порівняння за декодованими подіями кадрів (стадії) ----
        def present(a):
            return {i for i, k in enumerate(order) if a.stages[k][0] is not None}
        cp, rp = present(cur), present(ref)
        cmax = max(cp) if cp else -1
        missing = next((i for i in range(cmax + 1, len(order)) if i in rp), None)
        # перезапуск: кілька BOOT-кадрів (event_id==1) у поточному
        looped = False
        try:
            looped = sum(1 for fr in LcdDecoder().feed(bytes(self.raw_bytes)) if fr.get("event_id") == 1) > 1
        except Exception:
            pass
        stop = nm.get(order[cmax], "—") if cmax >= 0 else tr("старт", "старт", "start")
        reb = f' → {tr("перезапуск (BOOT)","перезапуск (BOOT)","reboot (BOOT)")}' if looped else ""
        rep = [(PLAIN, f'{tr("Текущий лог остановился на","Поточний лог зупинився на","Current log stopped at")} «{stop}»{reb}')]
        if missing is not None:
            exp = nm.get(order[missing], "—")
            rep.append((PLAIN, f'{tr("Ожидался шаг (эталон)","Очікувався крок (еталон)","Expected step (reference)")}: «{exp}»'))
            rep.append((PLAIN, ""))
            verr = next((cur.stages[k][1] for k in order if cur.stages[k][0] == ERR and cur.stages[k][1]), None)
            if looped:
                why = tr("плата перезапускается, до этого шага не доходит",
                         "плата перезапускається, до цього кроку не доходить",
                         "board reboots before reaching this step")
            elif verr:
                why = verr
            else:
                why = tr("шаг не наступил, лог обрывается раньше",
                         "крок не настав, лог обривається раніше",
                         "step did not occur, log ends earlier")
            rep.append((ERR, f'⛔ {tr("Не выполнен","Не виконано","Not done")}: «{exp}» — {why}'))
        else:
            rep.append((OK, tr("Расхождений с эталоном нет — дошёл так же далеко.",
                               "Розбіжностей з еталоном немає — дійшов так само далеко.",
                               "No divergence — reached as far as the reference.")))
        # надійні сигнали, що не вийшли на рівень (реальні несправності LCD)
        for r in (cur.signal_devs() if hasattr(cur, "signal_devs") else []):
            rep.append((ERR, f'⛔ {r[0]}: {r[4]}'))
        # контекст: АКБ / екран (різні умови стенда — не поломка)
        ctx = []
        if hasattr(cur, "signal_rows"):
            cr = {x[0]: x for x in cur.signal_rows()}
            rr = {x[0]: x for x in ref.signal_rows()}
            for key in (tr("АКБ","АКБ","Battery"), tr("Экран","Екран","Display")):
                if key in cr and key in rr and cr[key][2] != rr[key][2]:
                    ctx.append((INFO, f'{key}: {tr("эталон","еталон","ref")} «{rr[key][4]}», {tr("текущий","поточний","current")} «{cr[key][4]}»'))
        if ctx:
            rep += [(PLAIN, ""), (PLAIN, tr("Контекст (не поломка платы):","Контекст (не поломка плати):","Context (not a board fault):"))] + ctx
        self._compare_popup(rep)

    def _compare_popup(self, rows):
        win = tk.Toplevel(self.root)
        win.title(self.t("compare")); win.geometry("640x420"); win.transient(self.root)
        t = tk.Text(win, wrap="word", font=("Segoe UI", 11), padx=12, pady=10,
                    bg="#ffffff", relief="flat")
        for k, c in {OK: "#1a7f37", WARN: "#8a5a00", ERR: "#b42318", INFO: "#0a5cff", PLAIN: "#111"}.items():
            t.tag_configure(k, foreground=c)
        t.tag_configure("b", font=("Segoe UI", 11, "bold"))
        for lvl, text in rows:
            t.insert("end", text + "\n", (lvl,) + (("b",) if lvl in (ERR, OK) else ()))
        t.configure(state="disabled")
        t.pack(fill="both", expand=True)

    def _render_ref(self):
        """Розібрати збережений еталонний лог у вкладку «Еталон» поточною мовою."""
        blob = getattr(self, "ref_blob", None)
        if not blob:
            return
        is_lcd = (b"\xa5\x5a\x02" in blob[:512]) or (b"\xa5\x5a\x01" in blob[:512])
        self.rtxt.configure(state="normal"); self.rtxt.delete("1.0", "end")
        if is_lcd:
            ra = LcdAnalyzer(self.lang)
            for fr in LcdDecoder().feed(blob):
                lvl, dec, label = ra.feed_frame(fr)
                self.rtxt.insert("end", f"[{fr['ms']/1000:8.3f}] {label}", lvl)
                if dec:
                    self.rtxt.insert("end", "   ← " + dec, lvl + "_d")
                self.rtxt.insert("end", "\n")
            ra.check_hang(0, final=True)
        else:
            ra = Analyzer(self.lang)
            for ln in blob.decode("utf-8", "replace").splitlines():
                if not ln.strip():
                    continue
                lvl, dec = ra.feed(ln)
                self.rtxt.insert("end", ln, lvl)
                if dec:
                    self.rtxt.insert("end", "   ← " + dec, lvl + "_d")
                self.rtxt.insert("end", "\n")
        self.rtxt.configure(state="disabled")
        self.ref_an = ra
        try:
            self.tree.heading("ref", text=self.t("tab_ref"))   # «Еталон» замість «Очікувано»
        except Exception:
            pass

    # ------------------------------------------------------------ схема підключення
    def _scroll_body(self, parent):
        """Створює прокручуваний контейнер усередині вкладки й повертає внутрішній фрейм."""
        cv = tk.Canvas(parent, highlightthickness=0)
        sb = ttk.Scrollbar(parent, orient="vertical", command=cv.yview)
        inner = ttk.Frame(cv)
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.create_window((0, 0), window=inner, anchor="nw")
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        cv.bind("<Enter>", lambda e: cv.bind_all("<MouseWheel>",
                lambda ev: cv.yview_scroll(int(-ev.delta / 120), "units")))
        cv.bind("<Leave>", lambda e: cv.unbind_all("<MouseWheel>"))
        return inner

    def on_stage_hint(self, event):
        iid = self.tree.identify_row(event.y)
        if iid and iid in HINTS:
            self.show_hint(iid)

    def show_hint(self, key):
        items = HINTS.get(key) or []
        win = tk.Toplevel(self.root)
        win.title(self.tr("Точки замера", "Точки замеру", "Probe points") + " — " + key)
        win.geometry("880x660")
        hd = hint_dir()
        files = [(os.path.join(hd, fn) if hd else fn, cap) for fn, cap in items]
        existing = [(p, cap) for p, cap in files if os.path.isfile(p)]
        if not existing:
            names = "\n  ".join(fn for fn, _ in items)
            tk.Label(win, justify="left", padx=14, pady=14, font=("Segoe UI", 10),
                     text=self.tr(
                         "Нет фото точек замера для этого этапа.\nПоложите файлы в папку hints/ рядом с программой:\n  ",
                         "Немає фото точок замера для цього етапу.\nПокладіть файли в папку hints/ поряд з програмою:\n  ",
                         "No probe-point photos for this stage.\nPut the files in a hints/ folder next to the program:\n  ") + names
                     ).pack(fill="both", expand=True)
            return
        cv = tk.Canvas(win, highlightthickness=0)
        sb = ttk.Scrollbar(win, orient="vertical", command=cv.yview)
        inner = ttk.Frame(cv)
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.create_window((0, 0), window=inner, anchor="nw")
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True); sb.pack(side="right", fill="y")
        cv.bind("<Enter>", lambda e: cv.bind_all("<MouseWheel>",
                lambda ev: cv.yview_scroll(int(-ev.delta / 120), "units")))
        cv.bind("<Leave>", lambda e: cv.unbind_all("<MouseWheel>"))
        self._hint_imgs = []
        for p, cap in existing:
            cap = self.tr(*cap) if isinstance(cap, (tuple, list)) else cap
            tk.Label(inner, text="● " + cap, anchor="w", font=("Segoe UI", 10, "bold"),
                     padx=10).pack(fill="x", pady=(10, 2))
            try:
                img = tk.PhotoImage(file=p)
            except Exception as e:
                tk.Label(inner, text=f"({os.path.basename(p)}: {e})", fg="#a00", padx=10).pack(fill="x")
                continue
            while img.width() > 840:          # зменшити дуже великі фото
                img = img.subsample(2)
            self._hint_imgs.append(img)
            tk.Label(inner, image=img, padx=10).pack(anchor="w", pady=(0, 8))

    def show_wiring(self):
        try:
            import wiring_images as wi
        except ImportError:
            wi = None
        win = tk.Toplevel(self.root)
        win.title(self.t("wiring_title"))
        win.geometry("720x820")
        win.transient(self.root)
        tk.Label(win, text=self.t("wiring_text"), justify="left", anchor="w", wraplength=690,
                 font=("Segoe UI", 10), padx=12, pady=10).pack(fill="x")
        self._wire_imgs = []
        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        def add_tab(title, attr, note_key, note_color, note_bold=False):
            frame = ttk.Frame(nb)
            body = self._scroll_body(frame)
            if wi is not None and getattr(wi, attr, None):
                img = tk.PhotoImage(data="".join(getattr(wi, attr))); self._wire_imgs.append(img)
                tk.Label(body, image=img).pack(padx=6, pady=6)
            font = ("Segoe UI", 10, "bold") if note_bold else ("Segoe UI", 9)
            tk.Label(body, text=self.t(note_key), anchor="w", justify="left", wraplength=660,
                     font=font, fg=note_color, padx=6, pady=6).pack(fill="x")
            nb.add(frame, text=title)

        add_tab("OLED", "OLED", "oled_note", "#111", note_bold=True)
        add_tab("LCD (rev F)", "LCD", "lcd_note", "#8a5a00")
        if wi is not None and getattr(wi, "LCD_C1", None):
            add_tab("LCD (rev C1)", "LCD_C1", "lcd_c1_note", "#8a5a00")
        nb.select(1 if self.mode == "lcd" else 0)

    # ------------------------------------------------------------ порт
    def refresh_ports(self):
        if serial is None:
            self.cb_port["values"] = []
            return
        ports = [f"{p.device} — {p.description}" for p in serial.tools.list_ports.comports()]
        self.cb_port["values"] = ports
        if ports and not self.cb_port.get():
            self.cb_port.set(ports[0])

    def set_mode(self, mode):
        """Перемкнути OLED (текст) / LCD (двійкові кадри v2.3). Обидва 115200."""
        if mode == self.mode:
            return
        if self.running:
            self.stop()
        self.mode = mode
        self.an = LcdAnalyzer(self.lang) if mode == "lcd" else Analyzer(self.lang)
        self.lcd_dec = LcdDecoder() if mode == "lcd" else None
        self.cb_mode.set("LCD" if mode == "lcd" else "OLED")
        self.cb_baud.set("115200")   # LCD v2.3 і OLED — обидва 115200
        self.root.title(f"{APP_NAME} v{APP_VER} — Steam Deck {'LCD' if mode=='lcd' else 'OLED'} — {APP_COPY}")
        if mode == "lcd":
            self.bt_fw.pack(side="left", padx=(4, 0), after=self.bt_wire)
        else:
            self.bt_fw.pack_forget()
        if self.ref_blob is None or self.ref_builtin:   # вбудований еталон під режим
            self._load_builtin_ref()
        self._layout_right()
        self.clear()

    def _layout_right(self):
        """OLED — таблиця етапів на всю висоту; LCD — 11 етапів + таблиця сигналів знизу.
        Обидві таблиці з вертикальною прокруткою, коли рядки не вміщаються."""
        self.tree_wrap.pack_forget(); self.sig_head.pack_forget(); self.sig_wrap.pack_forget()
        if self.mode == "lcd":
            self.tree_wrap.pack(fill="x")
            self.sig_head.pack(fill="x", pady=(6, 0))
            self.sig_wrap.pack(fill="both", expand=True)
        else:
            self.tree_wrap.pack(fill="both", expand=True)

    def on_mode(self, _=None):
        self.set_mode("lcd" if self.cb_mode.get() == "LCD" else "oled")

    def open_firmware(self):
        webbrowser.open(FW_URL)

    def toggle(self):
        if self.running:
            self.stop()
        else:
            self.start()

    def start(self):
        if serial is None:
            messagebox.showerror(APP_NAME, self.t("no_serial")); return
        sel = self.cb_port.get()
        if not sel:
            messagebox.showwarning(APP_NAME, self.t("no_port")); return
        port = sel.split(" — ")[0]
        try:
            baud = int(self.cb_baud.get())
            self.ser = serial.Serial(port, baud, timeout=0.2)
        except Exception as e:
            messagebox.showerror(APP_NAME, self.t("open_fail").format(p=port, e=e)); return
        self.clear()
        self.running = True
        self.last_rx = time.time()
        self.reader = threading.Thread(target=self.read_loop, daemon=True)
        self.reader.start()
        self.bt_conn.configure(text=self.t("disconnect"))
        self.status.configure(text=self.t("connected").format(p=port, b=baud))

    def stop(self):
        self.running = False
        try:
            if self.ser:
                self.ser.close()
        except Exception:
            pass
        self.ser = None
        self.bt_conn.configure(text=self.t("connect"))
        self.status.configure(text=self.t("disconnected"))

    def read_loop(self):
        buf = b""
        while self.running:
            try:
                chunk = self.ser.read(256)
            except Exception as e:
                self.q.put(("__err__", str(e))); break
            if not chunk:
                continue
            if self.mode == "lcd":
                for fr in self.lcd_dec.feed(chunk):
                    self.q.put(("frame", fr))
                continue
            buf += chunk
            while b"\n" in buf:
                ln, buf = buf.split(b"\n", 1)
                self.q.put(("line", ln.decode("latin-1")))

    def poll(self):
        got = False
        self._bulk = True                 # зливаємо чергу без перемальовки щокадру
        try:
            while True:
                kind, val = self.q.get_nowait()
                got = True
                if kind == "line":
                    # періодичний статус АКБ не рахуємо як «рух» запуску
                    if not re.match(r"\s*(bat:\d|charge_request)", val):
                        self.last_rx = time.time()
                    self.add_line(val, live=True)
                elif kind == "frame":
                    self.last_rx = time.time()
                    self.add_frame(val, live=True)
                else:
                    self.stop(); self.status.configure(text=val)
        except queue.Empty:
            pass
        finally:
            self._bulk = False
        if got:                           # одна перемальовка на весь пакет
            self.txt.see("end")
            self.render_stages()
        self.root.after(50, self.poll)

    def tick(self):
        if self.running and self.last_rx:
            sil = time.time() - self.last_rx          # секунд тиші від останньої активності
            r = self.an.check_hang(sil)
            if r and r != self.hang_reported:
                self.hang_reported = r
                self.write_note(*r)
                self.render_stages()
            elif not self.hang_reported and sil >= 2:  # живий лічильник тиші у статусі
                self.status.configure(text=self.tr(f"тишина: {sil:.0f} с",
                                                   f"тиша: {sil:.0f} с",
                                                   f"silence: {sil:.0f} s"))
        self.root.after(500, self.tick)

    # ------------------------------------------------------------ лог
    def add_line(self, ln, live, wt=None):
        ln = ln.rstrip("\r")
        if not ln.strip():
            return
        if wt is None:   # мітка «@сек » може бути вшита у збережений рядок
            m = re.match(r"@(\d+(?:\.\d+)?)\s(.*)", ln)
            if m:
                wt = float(m.group(1)); ln = m.group(2)
        if live:
            if self.t0_wall is None:
                self.t0_wall = time.time()
            wt = time.time() - self.t0_wall
        self.raw.append(ln)
        self.raw_t.append(wt)
        lvl, dec = self.an.feed(ln, wt)
        self.hang_reported = None
        self.txt.configure(state="normal")
        if live:
            stamp = datetime.datetime.now().strftime("%H:%M:%S ")
        elif wt is not None:
            stamp = f"+{wt:7.1f}s "
        else:
            stamp = ""
        if stamp:
            self.txt.insert("end", stamp, "ts")
        self.txt.insert("end", ln, lvl)
        if dec:
            self.txt.insert("end", "   ← " + dec, lvl + "_d")
        self.txt.insert("end", "\n")
        self.txt.configure(state="disabled")
        if not self._bulk:                 # під час масового розбору не перемальовуємо щокадру
            self.txt.see("end")
            self.render_stages()

    def add_frame(self, fr, live):
        self.raw_bytes += fr["raw"]
        lvl, dec, label = self.an.feed_frame(fr)
        self.hang_reported = None
        self.txt.configure(state="normal")
        stamp = datetime.datetime.now().strftime("%H:%M:%S ") if live else ""
        if stamp:
            self.txt.insert("end", stamp, "ts")
        self.txt.insert("end", f"[{fr['ms']/1000:8.3f}] {label}", lvl)
        if dec:
            self.txt.insert("end", "   ← " + dec, lvl + "_d")
        self.txt.insert("end", "\n")
        self.txt.configure(state="disabled")
        if not self._bulk:
            self.txt.see("end")
            self.render_stages()

    def write_note(self, lvl, text):
        self.txt.configure(state="normal")
        self.txt.insert("end", "▶ " + text + "\n", lvl)
        self.txt.configure(state="disabled")
        self.txt.see("end")
        self.status.configure(text=self.t("hint") + " " + text)

    def render_stages(self):
        self.tree.delete(*self.tree.get_children())
        tm = self.an.timing()
        # порівняння з еталонним логом (той самий тип аналізатора)
        rtm = self.ref_an.timing() if (self.ref_an is not None and type(self.ref_an) is type(self.an)) else None
        maxlines = 1
        for s in self.an.STAGES:
            key, ru, uk, en = s[0], s[1], s[2], s[3]
            lvl, text, t = self.an.stages[key]
            tv = tm[key]
            if len(tv) == 4:
                exp, meas, dev, bad = tv          # LCD: час від старту секвенсора
            else:
                exp, dev, bad = tv; meas = t      # OLED
            name = {"ru": ru, "uk": uk, "en": en}[self.lang]
            st = text or {OK: "OK", WARN: self.t("not_seen"), ERR: "!"}.get(lvl, self.t("wait"))
            tag = lvl or PLAIN
            if bad:
                tag = WARN
                st = f"{st} · {self.t('slow')} {dev:+.2f} {self.t('sec')}"
            # колонки «еталон» і «Δ»: від завантаженого лога, якщо він є, інакше вбудований еталон
            if rtm is not None:
                rtv = rtm.get(key)
                r_meas = rtv[1] if (rtv and len(rtv) == 4) else (self.ref_an.stages[key][2] if key in self.ref_an.stages else None)
                ref_val = r_meas
                dev_val = (meas - r_meas) if (meas is not None and r_meas is not None) else None
            else:
                ref_val = exp
                dev_val = dev
            st, n = self._wrap_cell(st, 52, max_lines=2)   # не більше 2 рядків на клітинку
            maxlines = max(maxlines, n)
            disp = name + ("   📷" if key in HINTS else "")
            self.tree.insert("", "end", iid=key, text=disp, values=(
                st,
                f"{meas:.3f}" if (meas is not None and lvl) else "",
                f"{ref_val:.2f}" if ref_val is not None else "",
                f"{dev_val:+.3f}" if dev_val is not None else ""), tags=(tag,))
        ttk.Style().configure("Stage.Treeview", rowheight=24 if maxlines == 1 else 18 * maxlines + 8)
        v = self.an.verdict()
        msg = {OK: "verdict_ok", WARN: "verdict_warn", ERR: "verdict_err", INFO: "verdict_run"}[v]
        bg = {OK: "#d8f5e3", WARN: "#fff3c4", ERR: "#ffd9d9", INFO: "#e6eefc"}[v]
        self.verdict.configure(text=self.t(msg), bg=bg)
        self.update_sigtree()

    @staticmethod
    def _wrap_cell(s, width, max_lines=2):
        """Переносить довгий текст (через \\n), не більше max_lines рядків — щоб один
        довгий блок не розтягував висоту всіх рядків таблиці. Повертає (текст, к-сть)."""
        if not s:
            return s, 1
        lines = []
        for part in s.split("\n"):
            lines += textwrap.wrap(part, width=width) or [""]
        if len(lines) > max_lines:           # зайве — в останній рядок із «…»
            lines = lines[:max_lines]
            lines[-1] = lines[-1][:width - 1].rstrip() + "…"
        return "\n".join(lines), len(lines)

    def update_sigtree(self):
        if self.mode != "lcd" or not hasattr(self.an, "signal_rows"):
            return
        self.sigtree.delete(*self.sigtree.get_children())
        for label, exp, cur, st, note in self.an.signal_rows():
            if st == OK:
                fact = str(exp)                       # досяг очікуваного рівня
            elif st == ERR:
                fact = str(1 - exp)                   # застряг на протилежному → відхилення
            else:
                fact = "—" if cur is None else str(cur)
            mark = {OK: "✓", ERR: "✗ " + self.t("slow"), INFO: "?"}.get(st, "")
            shown = note if note else mark
            exp_s = "—" if exp is None else str(exp)
            self.sigtree.insert("", "end", text=label,
                                values=(exp_s, fact, shown), tags=(st,))


    def open_file(self):
        fn = filedialog.askopenfilename(filetypes=[("Log / RAW", "*.txt *.log *.bin"), ("*", "*.*")])
        if fn:
            self.load_path(fn)

    def load_path(self, fn):
        if self.running:
            self.stop()
        with open(fn, "rb") as f:
            blob = f.read()
        head = blob[:512]
        is_lcd = b"\xa5\x5a\x02" in head or b"\xa5\x5a\x01" in head   # магія може йти після сміття
        if is_lcd:                            # двійковий лог LCD
            self.set_mode("lcd")
            self.clear()
            self._bulk = True
            try:
                dec = LcdDecoder()
                for fr in dec.feed(blob):
                    self.add_frame(fr, live=False)
            finally:
                self._bulk = False
            self.finish_file()
            self.status.configure(text=self.t("file_loaded").format(f=fn))
            return
        self.set_mode("oled")
        try:
            data = blob.decode("utf-8")
        except UnicodeDecodeError:
            data = blob.decode("latin-1")
        self.clear()
        self._bulk = True
        try:
            for ln in data.splitlines():
                self.add_line(ln, live=False)
        finally:
            self._bulk = False
        self.finish_file()
        self.status.configure(text=self.t("file_loaded").format(f=fn))

    def finish_file(self):
        el = 0
        tw, te = getattr(self.an, "t_wall", None), getattr(self.an, "t_wall_event", None)
        if tw is not None and te is not None:
            el = tw - te          # реальна тиша від останньої події — для вироку офлайн
        r = self.an.check_hang(el, final=True)
        if r:
            self.write_note(*r)
        self.render_stages()
        self.txt.see("end")

    def save_file(self):
        if self.mode == "lcd":
            fn = filedialog.asksaveasfilename(defaultextension=".bin",
                                              initialfile=datetime.datetime.now().strftime("deck_lcd_%Y%m%d_%H%M%S.bin"))
            if not fn:
                return
            with open(fn, "wb") as f:
                f.write(bytes(self.raw_bytes))
            self.status.configure(text=self.t("saved").format(f=fn))
            return
        fn = filedialog.asksaveasfilename(defaultextension=".txt",
                                          initialfile=datetime.datetime.now().strftime("deck_uart_%Y%m%d_%H%M%S.txt"))
        if not fn:
            return
        with open(fn, "w", encoding="utf-8") as f:
            out = []
            for i, ln in enumerate(self.raw):
                t = self.raw_t[i] if i < len(self.raw_t) else None
                out.append(f"@{t:.3f} {ln}" if t is not None else ln)
            f.write("\n".join(out) + "\n")
        self.status.configure(text=self.t("saved").format(f=fn))

    def clear(self, keep_raw=False):
        self.an.reset()
        if self.lcd_dec is not None:
            self.lcd_dec = LcdDecoder()
        self.t0_wall = None
        if not keep_raw:
            self.raw = []
            self.raw_t = []
            self.raw_bytes = bytearray()
        self.txt.configure(state="normal"); self.txt.delete("1.0", "end"); self.txt.configure(state="disabled")
        self.render_stages()


def resource_path(name):
    """Файл поруч зі скриптом або всередині .exe (PyInstaller --add-data)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.argv[0] if getattr(sys, "frozen", False) else __file__)))
    return os.path.join(base, name)


def main():
    root = tk.Tk()
    app = App(root)
    if len(sys.argv) > 1:  # файл логу можна перетягнути на .exe
        root.after(200, lambda: app.load_path(sys.argv[1]))
    root.mainloop()


if __name__ == "__main__":
    main()
