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
APP_VER = "1.7.8"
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
    0x0201: ('Insyde SEC: включение CPU, переход в защищённый режим', 'Insyde SEC: увімкнення CPU, перехід у захищений режим', 'Insyde SEC: CPU power on and switch to Protected mode'),
    0x0202: ('Insyde SEC: перед патчем микрокода', 'Insyde SEC: перед патчем мікрокоду', 'Insyde SEC: Patching CPU microcode'),
    0x0203: ('Insyde SEC: Cache as RAM', 'Insyde SEC: Cache as RAM', 'Insyde SEC: Setup Cache as RAM'),
    0x0204: ('Insyde SEC: PCIE MMIO Base Address initial', 'Insyde SEC: PCIE MMIO Base Address initial', 'Insyde SEC: PCIE MMIO Base Address initial'),
    0x0205: ('Insyde SEC: CPU Generic MSR initial', 'Insyde SEC: CPU Generic MSR initial', 'Insyde SEC: CPU Generic MSR initial'),
    0x0206: ('Insyde SEC: Setup CPU speed', 'Insyde SEC: Setup CPU speed', 'Insyde SEC: Setup CPU speed'),
    0x0207: ('Insyde SEC: Cache as RAM test', 'Insyde SEC: Cache as RAM test', 'Insyde SEC: Cache as RAM test'),
    0x0208: ('Insyde SEC: Tune CPU frequency ratio to maximum level', 'Insyde SEC: Tune CPU frequency ratio to maximum level', 'Insyde SEC: Tune CPU frequency ratio to maximum level'),
    0x0209: ('Insyde SEC: кеш BIOS ROM, конец SEC', 'Insyde SEC: кеш BIOS ROM, кінець SEC', 'Insyde SEC: BIOS ROM cache, end of SEC'),
    0x020A: ('Insyde SEC: вход в Boot Firmware Volume', 'Insyde SEC: вхід у Boot Firmware Volume', 'Insyde SEC: Enter Boot Firmware Volume'),
    0x0210: ('Insyde BDS: вход в BDS', 'Insyde BDS: вхід у BDS', 'Insyde BDS: Enter BDS entry'),
    0x0211: ('Insyde BDS: сервис горячих клавиш', 'Insyde BDS: сервіс гарячих клавіш', 'Insyde BDS: hotkey service'),
    0x0212: ('Insyde BDS: инициализация ASF', 'Insyde BDS: ініціалізація ASF', 'Insyde BDS: ASF Initial'),
    0x0213: ('Insyde BDS: перечисление PCI', 'Insyde BDS: перелічення PCI', 'Insyde BDS: PCI enumeration'),
    0x0214: ('Insyde BDS: ресурсы PCI назначены', 'Insyde BDS: ресурси PCI призначено', 'Insyde BDS: PCI resource assign complete'),
    0x0215: ('Insyde BDS: перечисление PCI завершено', 'Insyde BDS: перелічення PCI завершено', 'Insyde BDS: PCI enumeration complete'),
    0x0216: ('Insyde BDS: клавиатурный контроллер', 'Insyde BDS: клавіатурний контролер', 'Insyde BDS: keyboard controller'),
    0x0217: ('Insyde BDS: видео (дисплей)', 'Insyde BDS: відео (дисплей)', 'Insyde BDS: video (display)'),
    0x0218: ('Insyde BDS: вывод ошибок', 'Insyde BDS: вивід помилок', 'Insyde BDS: error output device'),
    0x0219: ('Insyde BDS: USB-контроллер', 'Insyde BDS: USB-контролер', 'Insyde BDS: USB host controller initial'),
    0x021A: ('Insyde BDS: USB-шина', 'Insyde BDS: USB-шина', 'Insyde BDS: USB bus'),
    0x021B: ('Insyde BDS: USB-устройства', 'Insyde BDS: USB-пристрої', 'Insyde BDS: USB devices'),
    0x021D: ('Insyde BDS: логотип', 'Insyde BDS: логотип', 'Insyde BDS: logo'),
    0x021E: ('Insyde BDS: IDE-контроллер', 'Insyde BDS: IDE-контролер', 'Insyde BDS: IDE controller initial'),
    0x021F: ('Insyde BDS: SATA-контроллер', 'Insyde BDS: SATA-контролер', 'Insyde BDS: SATA controller initial'),
    0x0220: ('Insyde BDS: контроллер SIO (EC)', 'Insyde BDS: контролер SIO (EC)', 'Insyde BDS: SIO controller (EC)'),
    0x0221: ('Insyde BDS: ISA BUS driver initial', 'Insyde BDS: ISA BUS driver initial', 'Insyde BDS: ISA BUS driver initial'),
    0x0222: ('Insyde BDS: Floppy device initial', 'Insyde BDS: Floppy device initial', 'Insyde BDS: Floppy device initial'),
    0x0223: ('Insyde BDS: Serial device initial', 'Insyde BDS: Serial device initial', 'Insyde BDS: Serial device initial'),
    0x0224: ('Insyde BDS: IDE device initial', 'Insyde BDS: IDE device initial', 'Insyde BDS: IDE device initial'),
    0x0225: ('Insyde BDS: AHCI-устройства', 'Insyde BDS: AHCI-пристрої', 'Insyde BDS: AHCI device initial'),
    0x0226: ('Insyde BDS: запуск option ROM', 'Insyde BDS: запуск option ROM', 'Insyde BDS: Dispatch option ROMs'),
    0x0227: ('Insyde BDS: список загрузочных устройств', 'Insyde BDS: список завантажувальних пристроїв', 'Insyde BDS: boot device list'),
    0x0228: ('Insyde BDS: конец выбора загрузки', 'Insyde BDS: кінець вибору завантаження', 'Insyde BDS: End of boot selection'),
    0x0229: ('Insyde BDS: вход в BIOS Setup', 'Insyde BDS: вхід у BIOS Setup', 'Insyde BDS: Enter Setup Menu'),
    0x022A: ('Insyde BDS: вход в Boot Manager', 'Insyde BDS: вхід у Boot Manager', 'Insyde BDS: Enter Boot manager'),
    0x022B: ('Insyde BDS: попытка загрузки ОС', 'Insyde BDS: спроба завантаження ОС', 'Insyde BDS: Try to boot system to OS'),
    0x022C: ('Insyde BDS: Shadow Misc Option ROM', 'Insyde BDS: Shadow Misc Option ROM', 'Insyde BDS: Shadow Misc Option ROM'),
    0x022D: ('Insyde BDS: сохранение данных для S3', 'Insyde BDS: збереження даних для S3', 'Insyde BDS: Save S3 resume required data in RAM'),
    0x022E: ('Insyde BDS: Ready to Boot — последняя настройка чипсета перед ОС', 'Insyde BDS: Ready to Boot — останнє налаштування чипсета перед ОС', 'Insyde BDS: Last Chipset initial before boot to OS'),
    0x022F: ('Insyde BDS: Start to boot Legacy OS', 'Insyde BDS: Start to boot Legacy OS', 'Insyde BDS: Start to boot Legacy OS'),
    0x0230: ('Insyde BDS: запуск UEFI-ОС', 'Insyde BDS: запуск UEFI-ОС', 'Insyde BDS: Start to boot UEFI OS'),
    0x0231: ('Insyde BDS: Prepare to Boot to Legacy OS', 'Insyde BDS: Prepare to Boot to Legacy OS', 'Insyde BDS: Prepare to Boot to Legacy OS'),
    0x0232: ('Insyde BDS: Exit Boot Services', 'Insyde BDS: Exit Boot Services', 'Insyde BDS: Send END of POST Message to ME via HECI'),
    0x0233: ('Insyde BDS: Last Chipset initial before boot to Legacy OS.', 'Insyde BDS: Last Chipset initial before boot to Legacy OS.', 'Insyde BDS: Last Chipset initial before boot to Legacy OS.'),
    0x0234: ('Insyde BDS: Ready to Boot Legacy OS.', 'Insyde BDS: Ready to Boot Legacy OS.', 'Insyde BDS: Ready to Boot Legacy OS.'),
    0x0235: ('Insyde BDS: Fast recovery start flash', 'Insyde BDS: Fast recovery start flash', 'Insyde BDS: Fast recovery start flash'),
    0x0236: ('Insyde BDS: SD-контроллер (SDHC)', 'Insyde BDS: SD-контролер (SDHC)', 'Insyde BDS: SDHC device initial'),
    0x0237: ('Insyde BDS: Ata Legacy device initial', 'Insyde BDS: Ata Legacy device initial', 'Insyde BDS: Ata Legacy device initial'),
    0x0238: ('Insyde BDS: SD Legacy device initial', 'Insyde BDS: SD Legacy device initial', 'Insyde BDS: SD Legacy device initial'),
    0x0239: ('Insyde BDS: вход в интерфейс прошивки', 'Insyde BDS: вхід в інтерфейс прошивки', 'Insyde BDS: Enter firmware UI'),
    0x023A: ('Insyde BDS: восстановление загрузочных записей (платформа)', 'Insyde BDS: відновлення завантажувальних записів (платформа)', 'Insyde BDS: Perform Platform-Defined boot option recovery'),
    0x023B: ('Insyde BDS: восстановление загрузочных записей (ОС)', 'Insyde BDS: відновлення завантажувальних записів (ОС)', 'Insyde BDS: Perform OS-Defined boot option recovery'),
    0x023C: ('Insyde BDS: подготовка системы (sysprep)', 'Insyde BDS: підготовка системи (sysprep)', 'Insyde BDS: Perform system preparation applications'),
    0x0240: ('Insyde DXE: TPM в DXE', 'Insyde DXE: TPM у DXE', 'Insyde DXE: TPM initial in DXE'),
    0x0241: ('Insyde DXE: SPI южного моста', 'Insyde DXE: SPI південного моста', 'Insyde DXE: South bridge SPI initial'),
    0x0242: ('Insyde DXE: сервис сброса (CF9)', 'Insyde DXE: сервіс скидання (CF9)', 'Insyde DXE: Setup Reset service, DXE_CF9Reset'),
    0x0243: ('Insyde DXE: South bridge Serial GPIO initial, DXE_SB_SerialGPIO_INIT', 'Insyde DXE: South bridge Serial GPIO initial, DXE_SB_SerialGPIO_INIT', 'Insyde DXE: South bridge Serial GPIO initial, DXE_SB_SerialGPIO_INIT'),
    0x0244: ('Insyde DXE: SMM Access', 'Insyde DXE: SMM Access', 'Insyde DXE: SMM Access'),
    0x0245: ('Insyde DXE: средняя инициализация северного моста', 'Insyde DXE: середня ініціалізація північного моста', 'Insyde DXE: North bridge Middle initial'),
    0x0246: ('Insyde DXE: Super I/O DXE initial', 'Insyde DXE: Super I/O DXE initial', 'Insyde DXE: Super I/O DXE initial'),
    0x0247: ('Insyde DXE: Setup Legacy Region service, DXE_LegacyRegion', 'Insyde DXE: Setup Legacy Region service, DXE_LegacyRegion', 'Insyde DXE: Setup Legacy Region service, DXE_LegacyRegion'),
    0x0248: ('Insyde DXE: средняя инициализация южного моста', 'Insyde DXE: середня ініціалізація південного моста', 'Insyde DXE: South Bridge Middle Initial'),
    0x0249: ('Insyde DXE: определение флеш-памяти', "Insyde DXE: визначення флеш-пам'яті", 'Insyde DXE: Identify Flash device'),
    0x024A: ('Insyde DXE: проверка Fault Tolerant Write', 'Insyde DXE: перевірка Fault Tolerant Write', 'Insyde DXE: Fault Tolerant Write verification'),
    0x024B: ('Insyde DXE: Variable Service (NVRAM)', 'Insyde DXE: Variable Service (NVRAM)', 'Insyde DXE: Variable Service Initial'),
    0x024D: ('Insyde DXE: MTC', 'Insyde DXE: MTC', 'Insyde DXE: MTC'),
    0x024E: ('Insyde DXE: средняя инициализация CPU', 'Insyde DXE: середня ініціалізація CPU', 'Insyde DXE: CPU Middle Initial'),
    0x024F: ('Insyde DXE: многоядерная инициализация', 'Insyde DXE: багатоядерна ініціалізація', 'Insyde DXE: Multi-processor Middle Initial'),
    0x0250: ('Insyde DXE: SMBus', 'Insyde DXE: SMBus', 'Insyde DXE: SMBUS Driver Initial'),
    0x0251: ('Insyde DXE: 8259', 'Insyde DXE: 8259', 'Insyde DXE: 8259'),
    0x0252: ('Insyde DXE: инициализация RTC', 'Insyde DXE: ініціалізація RTC', 'Insyde DXE: RTC init'),
    0x0253: ('Insyde DXE: SATA Controller early initial / [ASL_ENTER_S3] - Prepare to enter S3', 'Insyde DXE: SATA Controller early initial / [ASL_ENTER_S3] - Prepare to enter S3', 'Insyde DXE: SATA Controller early initial / [ASL_ENTER_S3] - Prepare to enter S3'),
    0x0254: ('Insyde DXE: Setup SMM Control service, DXE_SMMControler_INIT / [ASL_ENTER_S4] - Prepare to enter S4', 'Insyde DXE: Setup SMM Control service, DXE_SMMControler_INIT / [ASL_ENTER_S4] - Prepare to enter S4', 'Insyde DXE: Setup SMM Control service, DXE_SMMControler_INIT / [ASL_ENTER_S4] - Prepare to enter S4'),
    0x0255: ('Insyde DXE: Setup Legacy Interruput service, DXE_LegacyInterrupt / [ASL_ENTER_S5] - Prepare to enter S5', 'Insyde DXE: Setup Legacy Interruput service, DXE_LegacyInterrupt / [ASL_ENTER_S5] - Prepare to enter S5', 'Insyde DXE: Setup Legacy Interruput service, DXE_LegacyInterrupt / [ASL_ENTER_S5] - Prepare to enter S5'),
    0x0256: ('Insyde DXE: перенос SMM BASE', 'Insyde DXE: перенесення SMM BASE', 'Insyde DXE: Relocate SMM BASE'),
    0x0257: ('Insyde DXE: тест SMI', 'Insyde DXE: тест SMI', 'Insyde DXE: SMI test'),
    0x0258: ('Insyde DXE: VTD Initial', 'Insyde DXE: VTD Initial', 'Insyde DXE: VTD Initial'),
    0x0259: ('Insyde DXE: Legacy BIOS', 'Insyde DXE: Legacy BIOS', 'Insyde DXE: Legacy BIOS'),
    0x025A: ('Insyde DXE: Legacy interrupt function initial', 'Insyde DXE: Legacy interrupt function initial', 'Insyde DXE: Legacy interrupt function initial'),
    0x025B: ('Insyde DXE: таблицы ACPI', 'Insyde DXE: таблиці ACPI', 'Insyde DXE: ACPI Table Initial'),
    0x025C: ('Insyde DXE: SMM-диспетчер южного моста', 'Insyde DXE: SMM-диспетчер південного моста', 'Insyde DXE: Setup SB SMM Dispatcher service, DXE_SB_Dispatch'),
    0x025D: ('Insyde DXE: Setup SB IOTRAP Service', 'Insyde DXE: Setup SB IOTRAP Service', 'Insyde DXE: Setup SB IOTRAP Service'),
    0x025E: ('Insyde DXE: Build AMT Table', 'Insyde DXE: Build AMT Table', 'Insyde DXE: Build AMT Table'),
    0x025F: ('Insyde DXE: PPM', 'Insyde DXE: PPM', 'Insyde DXE: PPM Initial'),
    0x0260: ('Insyde DXE: HECIDRV Initial', 'Insyde DXE: HECIDRV Initial', 'Insyde DXE: HECIDRV Initial'),
    0x0261: ('Insyde DXE: очистка хранилища переменных', 'Insyde DXE: очищення сховища змінних', 'Insyde DXE: Variable store garbage collection and reclaim operation'),
    0x0270: ('Insyde PEI: Super I/O initial', 'Insyde PEI: Super I/O initial', 'Insyde PEI: Super I/O initial'),
    0x0271: ('Insyde PEI: ранняя инициализация CPU', 'Insyde PEI: рання ініціалізація CPU', 'Insyde PEI: CPU Early Initial'),
    0x0272: ('Insyde PEI: ранняя многоядерная инициализация', 'Insyde PEI: рання багатоядерна ініціалізація', 'Insyde PEI: Multi-processor Early initial'),
    0x0273: ('Insyde PEI: HyperTransport initial', 'Insyde PEI: HyperTransport initial', 'Insyde PEI: HyperTransport initial'),
    0x0274: ('Insyde PEI: PCIe MMIO BAR', 'Insyde PEI: PCIe MMIO BAR', 'Insyde PEI: PCIE MMIO BAR Initial'),
    0x0275: ('Insyde PEI: ранняя инициализация северного моста', 'Insyde PEI: рання ініціалізація північного моста', 'Insyde PEI: North Bridge Early Initial'),
    0x0276: ('Insyde PEI: ранняя инициализация южного моста', 'Insyde PEI: рання ініціалізація південного моста', 'Insyde PEI: South Bridge Early Initial'),
    0x0277: ('Insyde PEI: тренировка PCIe', 'Insyde PEI: тренування PCIe', 'Insyde PEI: PCIE Training'),
    0x0278: ('Insyde PEI: TPM', 'Insyde PEI: TPM', 'Insyde PEI: TPM Initial'),
    0x0279: ('Insyde PEI: SMBUS Early Initial', 'Insyde PEI: SMBUS Early Initial', 'Insyde PEI: SMBUS Early Initial'),
    0x027A: ('Insyde PEI: Clock Generator Initial', 'Insyde PEI: Clock Generator Initial', 'Insyde PEI: Clock Generator Initial'),
    0x027B: ('Insyde PEI: Internal Graphic device early initial, PEI_IGDOpRegion', 'Insyde PEI: Internal Graphic device early initial, PEI_IGDOpRegion', 'Insyde PEI: Internal Graphic device early initial, PEI_IGDOpRegion'),
    0x027C: ('Insyde PEI: HECI Initial', 'Insyde PEI: HECI Initial', 'Insyde PEI: HECI Initial'),
    0x027D: ('Insyde PEI: Watchdog timer initial', 'Insyde PEI: Watchdog timer initial', 'Insyde PEI: Watchdog timer initial'),
    0x027E: ('Insyde PEI: инициализация памяти', "Insyde PEI: ініціалізація пам'яті", 'Insyde PEI: Memory Initial for Normal boot.'),
    0x027F: ('Insyde PEI: инициализация памяти для восстановления', "Insyde PEI: ініціалізація пам'яті для відновлення", 'Insyde PEI: Memory Initial for Crisis Recovery'),
    0x0280: ('Insyde PEI: тест памяти', "Insyde PEI: тест пам'яті", 'Insyde PEI: memory test'),
    0x0281: ('Insyde PEI: TXT function early initial', 'Insyde PEI: TXT function early initial', 'Insyde PEI: TXT function early initial'),
    0x0282: ('Insyde PEI: переход на работу с памятью', "Insyde PEI: перехід на роботу з пам'яттю", 'Insyde PEI: Start to use Memory'),
    0x0283: ('Insyde PEI: кеширование памяти', "Insyde PEI: кешування пам'яті", 'Insyde PEI: memory cache setup'),
    0x0284: ('Insyde PEI: режим восстановления', 'Insyde PEI: режим відновлення', 'Insyde PEI: Recovery device initial'),
    0x0285: ('Insyde PEI: найден образ восстановления', 'Insyde PEI: знайдено образ відновлення', 'Insyde PEI: Found Recovery image'),
    0x0287: ('Insyde PEI: образ восстановления загружен', 'Insyde PEI: образ відновлення завантажено', 'Insyde PEI: Load Recovery Image complete'),
    0x0288: ('Insyde PEI: прошивка BIOS из образа восстановления', 'Insyde PEI: прошивка BIOS з образу відновлення', 'Insyde PEI: Start Flash BIOS with Recovery image'),
    0x0289: ('Insyde PEI: загрузка образа BIOS в ОЗУ', 'Insyde PEI: завантаження образу BIOS в ОЗП', 'Insyde PEI: Loading BIOS image to RAM'),
    0x028A: ('Insyde PEI: загрузка ядра DXE', 'Insyde PEI: завантаження ядра DXE', 'Insyde PEI: Loading DXE core'),
    0x028B: ('Insyde PEI: вход в ядро DXE', 'Insyde PEI: вхід у ядро DXE', 'Insyde PEI: Enter DXE core'),
    0x028C: ('Insyde PEI: iFFS Transition Start', 'Insyde PEI: iFFS Transition Start', 'Insyde PEI: iFFS Transition Start'),
    0x028D: ('Insyde PEI: iFFS Transition End', 'Insyde PEI: iFFS Transition End', 'Insyde PEI: iFFS Transition End'),
    0x02A0: ('Insyde SMM: Identify Flash device in SMM', 'Insyde SMM: Identify Flash device in SMM', 'Insyde SMM: Identify Flash device in SMM'),
    0x02A1: ('Insyde SMM: Enter S1', 'Insyde SMM: Enter S1', 'Insyde SMM: Enter S1'),
    0x02A2: ('Insyde SMM: инициализация SMM', 'Insyde SMM: ініціалізація SMM', 'Insyde SMM: SMM service initial'),
    0x02A3: ('Insyde SMM: вход в S3', 'Insyde SMM: вхід у S3', 'Insyde SMM: Enter S3'),
    0x02A4: ('Insyde SMM: вход в S4', 'Insyde SMM: вхід у S4', 'Insyde SMM: Enter S4'),
    0x02A5: ('Insyde SMM: вход в S5 (выключение)', 'Insyde SMM: вхід у S5 (вимкнення)', 'Insyde SMM: Enter S5'),
    0x02A6: ('Insyde SMM: ОС вызвала включение ACPI', 'Insyde SMM: ОС викликала увімкнення ACPI', 'Insyde SMM: OS call ACPI enable function'),
    0x02A7: ('Insyde SMM: ОС включила ACPI', 'Insyde SMM: ОС увімкнула ACPI', 'Insyde SMM: OS enabled ACPI'),
    0x02A8: ('Insyde SMM: ОС вызвала отключение ACPI', 'Insyde SMM: ОС викликала вимкнення ACPI', 'Insyde SMM: OS call ACPI disable function'),
    0x02A9: ('Insyde SMM: ACPI отключён', 'Insyde SMM: ACPI вимкнено', 'Insyde SMM: ACPI disable function complete'),
    0x02C0: ('Insyde S3: память при выходе из S3', "Insyde S3: пам'ять при виході з S3", 'Insyde S3: Memory initial for S3 resume'),
    0x02C1: ('Insyde S3: Get S3 resume required data from memory', 'Insyde S3: Get S3 resume required data from memory', 'Insyde S3: Get S3 resume required data from memory'),
    0x02C2: ('Insyde S3: Start to use memory during S3 resume', 'Insyde S3: Start to use memory during S3 resume', 'Insyde S3: Start to use memory during S3 resume'),
    0x02C3: ('Insyde S3: Set cache for physical memory during S3 resume', 'Insyde S3: Set cache for physical memory during S3 resume', 'Insyde S3: Set cache for physical memory during S3 resume'),
    0x02C4: ('Insyde S3: Start to restore system configuration', 'Insyde S3: Start to restore system configuration', 'Insyde S3: Start to restore system configuration'),
    0x02C5: ('Insyde S3: Restore system configuration stage 1', 'Insyde S3: Restore system configuration stage 1', 'Insyde S3: Restore system configuration stage 1'),
    0x02C6: ('Insyde S3: Restore system configuration stage 2', 'Insyde S3: Restore system configuration stage 2', 'Insyde S3: Restore system configuration stage 2'),
    0x02C7: ('Insyde S3: Relocate SMM BASE during S3 resume', 'Insyde S3: Relocate SMM BASE during S3 resume', 'Insyde S3: Relocate SMM BASE during S3 resume'),
    0x02C8: ('Insyde S3: Multi-processor initial during S3 resume', 'Insyde S3: Multi-processor initial during S3 resume', 'Insyde S3: Multi-processor initial during S3 resume'),
    0x02C9: ('Insyde S3: Start to restore system configuration in SMM', 'Insyde S3: Start to restore system configuration in SMM', 'Insyde S3: Start to restore system configuration in SMM'),
    0x02CA: ('Insyde S3: Restore system configuration in SMM complete', 'Insyde S3: Restore system configuration in SMM complete', 'Insyde S3: Restore system configuration in SMM complete'),
    0x02CB: ('Insyde S3: возврат в ОС из S3', 'Insyde S3: повернення в ОС з S3', 'Insyde S3: Back to OS'),
    0x02E1: ('Insyde ACPI: System wakeup from S1', 'Insyde ACPI: System wakeup from S1', 'Insyde ACPI: System wakeup from S1'),
    0x02E3: ('Insyde ACPI: пробуждение из S3', 'Insyde ACPI: пробудження з S3', 'Insyde ACPI: System wakeup from S3'),
    0x02E4: ('Insyde ACPI: пробуждение из S4', 'Insyde ACPI: пробудження з S4', 'Insyde ACPI: System wakeup from S4'),
    0x02E5: ('Insyde ACPI: пробуждение из S5', 'Insyde ACPI: пробудження з S5', 'Insyde ACPI: System wakeup from S5'),
    0x02F9: ('Insyde: НЕТ ЗАГРУЗОЧНОГО УСТРОЙСТВА', 'Insyde: НЕМАЄ ЗАВАНТАЖУВАЛЬНОГО ПРИСТРОЮ', 'Insyde: NO BOOT DEVICE'),
    0x02FB: ('Insyde: запуск UEFI-загрузчика', 'Insyde: запуск UEFI-завантажувача', 'Insyde: UEFI bootloader start'),
    0x02FD: ('Insyde BDS: Legacy 16 boot entry', 'Insyde BDS: Legacy 16 boot entry', 'Insyde BDS: Legacy 16 boot entry'),
    0x02FE: ('Insyde BDS: Try to Boot with INT 19', 'Insyde BDS: Try to Boot with INT 19', 'Insyde BDS: Try to Boot with INT 19'),
    0xA001: ('AMD: Universal ACPI — вход', 'AMD: Universal ACPI — вхід', 'AMD: Universal ACPI entry'),
    0xA002: ('AMD: выход из модуля ACPI', 'AMD: вихід із модуля ACPI', 'AMD: ACPI module exit'),
    0xA003: ('AMD: Universal ACPI abort', 'AMD: Universal ACPI abort', 'AMD: Universal ACPI abort'),
    0xA004: ('AMD: SMBIOS — вход', 'AMD: SMBIOS — вхід', 'AMD: Universal SMBIOS entry'),
    0xA005: ('AMD: SMBIOS — выход', 'AMD: SMBIOS — вихід', 'AMD: Universal SMBIOS exit'),
    0xA006: ('AMD: Universal SMBIOS abort', 'AMD: Universal SMBIOS abort', 'AMD: Universal SMBIOS abort'),
    0xA101: ('AMD AGESA: Memory structure initialization (Public interface)', 'AMD AGESA: Memory structure initialization (Public interface)', 'AMD AGESA: Memory structure initialization (Public interface)'),
    0xA102: ('AMD AGESA: SPD Data processing (Public interface)', 'AMD AGESA: SPD Data processing (Public interface)', 'AMD AGESA: SPD Data processing (Public interface)'),
    0xA103: ('AMD AGESA: Memory configuration (Public interface)', 'AMD AGESA: Memory configuration (Public interface)', 'AMD AGESA: Memory configuration (Public interface)'),
    0xA104: ('AMD AGESA: DRAM initialization', 'AMD AGESA: DRAM initialization', 'AMD AGESA: DRAM initialization'),
    0xA105: ('AMD AGESA: TpProcMemSPDChecking', 'AMD AGESA: TpProcMemSPDChecking', 'AMD AGESA: TpProcMemSPDChecking'),
    0xA106: ('AMD AGESA: TpProcMemModeChecking', 'AMD AGESA: TpProcMemModeChecking', 'AMD AGESA: TpProcMemModeChecking'),
    0xA107: ('AMD AGESA: Speed and TCL configuration', 'AMD AGESA: Speed and TCL configuration', 'AMD AGESA: Speed and TCL configuration'),
    0xA108: ('AMD AGESA: TpProcMemSpdTiming', 'AMD AGESA: TpProcMemSpdTiming', 'AMD AGESA: TpProcMemSpdTiming'),
    0xA109: ('AMD AGESA: TpProcMemDramMapping', 'AMD AGESA: TpProcMemDramMapping', 'AMD AGESA: TpProcMemDramMapping'),
    0xA10A: ('AMD AGESA: TpProcMemPlatformSpecificConfig', 'AMD AGESA: TpProcMemPlatformSpecificConfig', 'AMD AGESA: TpProcMemPlatformSpecificConfig'),
    0xA10B: ('AMD AGESA: TPProcMemPhyCompensation', 'AMD AGESA: TPProcMemPhyCompensation', 'AMD AGESA: TPProcMemPhyCompensation'),
    0xA10C: ('AMD AGESA: TpProcMemStartDcts', 'AMD AGESA: TpProcMemStartDcts', 'AMD AGESA: TpProcMemStartDcts'),
    0xA10D: ('AMD AGESA: (Public interface)', 'AMD AGESA: (Public interface)', 'AMD AGESA: (Public interface)'),
    0xA10E: ('AMD AGESA: TpProcMemPhyFenceTraining', 'AMD AGESA: TpProcMemPhyFenceTraining', 'AMD AGESA: TpProcMemPhyFenceTraining'),
    0xA10F: ('AMD AGESA: TpProcMemSynchronizeDcts', 'AMD AGESA: TpProcMemSynchronizeDcts', 'AMD AGESA: TpProcMemSynchronizeDcts'),
    0xA110: ('AMD AGESA: TpProcMemSystemMemoryMapping', 'AMD AGESA: TpProcMemSystemMemoryMapping', 'AMD AGESA: TpProcMemSystemMemoryMapping'),
    0xA111: ('AMD AGESA: TpProcMemMtrrConfiguration', 'AMD AGESA: TpProcMemMtrrConfiguration', 'AMD AGESA: TpProcMemMtrrConfiguration'),
    0xA112: ('AMD AGESA: TpProcMemDramTraining', 'AMD AGESA: TpProcMemDramTraining', 'AMD AGESA: TpProcMemDramTraining'),
    0xA113: ('AMD AGESA: (Public interface)', 'AMD AGESA: (Public interface)', 'AMD AGESA: (Public interface)'),
    0xA114: ('AMD AGESA: TpProcMemWriteLevelizationTraining', 'AMD AGESA: TpProcMemWriteLevelizationTraining', 'AMD AGESA: TpProcMemWriteLevelizationTraining'),
    0xA115: ('AMD AGESA: Below 800Mhz first pass start', 'AMD AGESA: Below 800Mhz first pass start', 'AMD AGESA: Below 800Mhz first pass start'),
    0xA116: ('AMD AGESA: Above 800Mhz second pass start', 'AMD AGESA: Above 800Mhz second pass start', 'AMD AGESA: Above 800Mhz second pass start'),
    0xA117: ('AMD AGESA: Target DIMM configured', 'AMD AGESA: Target DIMM configured', 'AMD AGESA: Target DIMM configured'),
    0xA118: ('AMD AGESA: Prepare DIMMS for WL', 'AMD AGESA: Prepare DIMMS for WL', 'AMD AGESA: Prepare DIMMS for WL'),
    0xA119: ('AMD AGESA: Configure DIMMS for WL', 'AMD AGESA: Configure DIMMS for WL', 'AMD AGESA: Configure DIMMS for WL'),
    0xA11A: ('AMD AGESA: TpProcMemReceiverEnableTraining', 'AMD AGESA: TpProcMemReceiverEnableTraining', 'AMD AGESA: TpProcMemReceiverEnableTraining'),
    0xA11B: ('AMD AGESA: Start sweep loop', 'AMD AGESA: Start sweep loop', 'AMD AGESA: Start sweep loop'),
    0xA11C: ('AMD AGESA: Set receiver Delay', 'AMD AGESA: Set receiver Delay', 'AMD AGESA: Set receiver Delay'),
    0xA11D: ('AMD AGESA: Write test pattern', 'AMD AGESA: Write test pattern', 'AMD AGESA: Write test pattern'),
    0xA11E: ('AMD AGESA: Read test pattern', 'AMD AGESA: Read test pattern', 'AMD AGESA: Read test pattern'),
    0xA11F: ('AMD AGESA: Compare test pattern', 'AMD AGESA: Compare test pattern', 'AMD AGESA: Compare test pattern'),
    0xA120: ('AMD AGESA: Calculate MaxRdLatency per channel', 'AMD AGESA: Calculate MaxRdLatency per channel', 'AMD AGESA: Calculate MaxRdLatency per channel'),
    0xA121: ('AMD AGESA: TpProcMemReceiveDqsTraining', 'AMD AGESA: TpProcMemReceiveDqsTraining', 'AMD AGESA: TpProcMemReceiveDqsTraining'),
    0xA122: ('AMD AGESA: Set Write Data delay', 'AMD AGESA: Set Write Data delay', 'AMD AGESA: Set Write Data delay'),
    0xA123: ('AMD AGESA: Write test pattern', 'AMD AGESA: Write test pattern', 'AMD AGESA: Write test pattern'),
    0xA124: ('AMD AGESA: Start read sweep', 'AMD AGESA: Start read sweep', 'AMD AGESA: Start read sweep'),
    0xA125: ('AMD AGESA: Set Receive DQS delay', 'AMD AGESA: Set Receive DQS delay', 'AMD AGESA: Set Receive DQS delay'),
    0xA126: ('AMD AGESA: Read Test pattern', 'AMD AGESA: Read Test pattern', 'AMD AGESA: Read Test pattern'),
    0xA127: ('AMD AGESA: Compare Test pattern', 'AMD AGESA: Compare Test pattern', 'AMD AGESA: Compare Test pattern'),
    0xA128: ('AMD AGESA: Update results', 'AMD AGESA: Update results', 'AMD AGESA: Update results'),
    0xA129: ('AMD AGESA: Start Find passing window', 'AMD AGESA: Start Find passing window', 'AMD AGESA: Start Find passing window'),
    0xA12A: ('AMD AGESA: TpProcMemTransmitDqsTraining', 'AMD AGESA: TpProcMemTransmitDqsTraining', 'AMD AGESA: TpProcMemTransmitDqsTraining'),
    0xA12B: ('AMD AGESA: Start write sweep', 'AMD AGESA: Start write sweep', 'AMD AGESA: Start write sweep'),
    0xA12C: ('AMD AGESA: Set Transmit DQ delay', 'AMD AGESA: Set Transmit DQ delay', 'AMD AGESA: Set Transmit DQ delay'),
    0xA12D: ('AMD AGESA: Write test pattern', 'AMD AGESA: Write test pattern', 'AMD AGESA: Write test pattern'),
    0xA12E: ('AMD AGESA: Read Test pattern', 'AMD AGESA: Read Test pattern', 'AMD AGESA: Read Test pattern'),
    0xA12F: ('AMD AGESA: Compare Test pattern', 'AMD AGESA: Compare Test pattern', 'AMD AGESA: Compare Test pattern'),
    0xA130: ('AMD AGESA: Update results', 'AMD AGESA: Update results', 'AMD AGESA: Update results'),
    0xA131: ('AMD AGESA: Start Find passing window', 'AMD AGESA: Start Find passing window', 'AMD AGESA: Start Find passing window'),
    0xA132: ('AMD AGESA: TpProcMemMaxRdLatencyTraining', 'AMD AGESA: TpProcMemMaxRdLatencyTraining', 'AMD AGESA: TpProcMemMaxRdLatencyTraining'),
    0xA133: ('AMD AGESA: Start sweep', 'AMD AGESA: Start sweep', 'AMD AGESA: Start sweep'),
    0xA134: ('AMD AGESA: Set delay', 'AMD AGESA: Set delay', 'AMD AGESA: Set delay'),
    0xA135: ('AMD AGESA: Write test pattern', 'AMD AGESA: Write test pattern', 'AMD AGESA: Write test pattern'),
    0xA136: ('AMD AGESA: Read Test pattern', 'AMD AGESA: Read Test pattern', 'AMD AGESA: Read Test pattern'),
    0xA137: ('AMD AGESA: Compare Test pattern', 'AMD AGESA: Compare Test pattern', 'AMD AGESA: Compare Test pattern'),
    0xA138: ('AMD AGESA: Online Spare init', 'AMD AGESA: Online Spare init', 'AMD AGESA: Online Spare init'),
    0xA139: ('AMD AGESA: Bank Interleave Init', 'AMD AGESA: Bank Interleave Init', 'AMD AGESA: Bank Interleave Init'),
    0xA13A: ('AMD AGESA: Node Interleave Init', 'AMD AGESA: Node Interleave Init', 'AMD AGESA: Node Interleave Init'),
    0xA13B: ('AMD AGESA: Channel Interleave Init', 'AMD AGESA: Channel Interleave Init', 'AMD AGESA: Channel Interleave Init'),
    0xA13C: ('AMD AGESA: ECC initialization', 'AMD AGESA: ECC initialization', 'AMD AGESA: ECC initialization'),
    0xA13D: ('AMD AGESA: Platform Specific Init', 'AMD AGESA: Platform Specific Init', 'AMD AGESA: Platform Specific Init'),
    0xA13E: ('AMD AGESA: Before callout for "AgesaReadSpd"', 'AMD AGESA: Before callout for "AgesaReadSpd"', 'AMD AGESA: Before callout for "AgesaReadSpd"'),
    0xA13F: ('AMD AGESA: After callout for "AgesaReadSpd"', 'AMD AGESA: After callout for "AgesaReadSpd"', 'AMD AGESA: After callout for "AgesaReadSpd"'),
    0xA140: ('AMD AGESA: Before optional callout "AgesaHookBeforeDramInit"', 'AMD AGESA: Before optional callout "AgesaHookBeforeDramInit"', 'AMD AGESA: Before optional callout "AgesaHookBeforeDramInit"'),
    0xA141: ('AMD AGESA: After optional callout "AgesaHookBeforeDramInit"', 'AMD AGESA: After optional callout "AgesaHookBeforeDramInit"', 'AMD AGESA: After optional callout "AgesaHookBeforeDramInit"'),
    0xA142: ('AMD AGESA: Before optional callout "AgesaHookBeforeDQSTraining"', 'AMD AGESA: Before optional callout "AgesaHookBeforeDQSTraining"', 'AMD AGESA: Before optional callout "AgesaHookBeforeDQSTraining"'),
    0xA143: ('AMD AGESA: After optional callout "AgesaHookBeforeDQSTraining"', 'AMD AGESA: After optional callout "AgesaHookBeforeDQSTraining"', 'AMD AGESA: After optional callout "AgesaHookBeforeDQSTraining"'),
    0xA144: ('AMD AGESA: Before optional callout "AgesaHookBeforeDramInit"', 'AMD AGESA: Before optional callout "AgesaHookBeforeDramInit"', 'AMD AGESA: Before optional callout "AgesaHookBeforeDramInit"'),
    0xA145: ('AMD AGESA: After optional callout "AgesaHookBeforeDramInit"', 'AMD AGESA: After optional callout "AgesaHookBeforeDramInit"', 'AMD AGESA: After optional callout "AgesaHookBeforeDramInit"'),
    0xA146: ('AMD AGESA: After MemDataInit', 'AMD AGESA: After MemDataInit', 'AMD AGESA: After MemDataInit'),
    0xA147: ('AMD AGESA: Before InitializeMCT', 'AMD AGESA: Before InitializeMCT', 'AMD AGESA: Before InitializeMCT'),
    0xA148: ('AMD AGESA: Before LV DDR3', 'AMD AGESA: Before LV DDR3', 'AMD AGESA: Before LV DDR3'),
    0xA149: ('AMD AGESA: Before InitMCT', 'AMD AGESA: Before InitMCT', 'AMD AGESA: Before InitMCT'),
    0xA14A: ('AMD AGESA: Before OtherTiming', 'AMD AGESA: Before OtherTiming', 'AMD AGESA: Before OtherTiming'),
    0xA14B: ('AMD AGESA: Before UMAMemTyping', 'AMD AGESA: Before UMAMemTyping', 'AMD AGESA: Before UMAMemTyping'),
    0xA14C: ('AMD AGESA: Before SetDqsEccTmgs', 'AMD AGESA: Before SetDqsEccTmgs', 'AMD AGESA: Before SetDqsEccTmgs'),
    0xA14D: ('AMD AGESA: Before MemClr', 'AMD AGESA: Before MemClr', 'AMD AGESA: Before MemClr'),
    0xA14E: ('AMD AGESA: Before On DIMM Thermal', 'AMD AGESA: Before On DIMM Thermal', 'AMD AGESA: Before On DIMM Thermal'),
    0xA14F: ('AMD AGESA: Before DMI', 'AMD AGESA: Before DMI', 'AMD AGESA: Before DMI'),
    0xA150: ('AMD AGESA: End of memory code', 'AMD AGESA: End of memory code', 'AMD AGESA: End of memory code'),
    0xA151: ('AMD AGESA: Entry point S3Init', 'AMD AGESA: Entry point S3Init', 'AMD AGESA: Entry point S3Init'),
    0xA180: ('AMD AGESA: Sending MRS2', 'AMD AGESA: Sending MRS2', 'AMD AGESA: Sending MRS2'),
    0xA181: ('AMD AGESA: Sedding MRS3', 'AMD AGESA: Sedding MRS3', 'AMD AGESA: Sedding MRS3'),
    0xA182: ('AMD AGESA: Sending MRS1', 'AMD AGESA: Sending MRS1', 'AMD AGESA: Sending MRS1'),
    0xA183: ('AMD AGESA: Sending MRS0', 'AMD AGESA: Sending MRS0', 'AMD AGESA: Sending MRS0'),
    0xA184: ('AMD AGESA: Continuous Pattern Read', 'AMD AGESA: Continuous Pattern Read', 'AMD AGESA: Continuous Pattern Read'),
    0xA185: ('AMD AGESA: Continuous Pattern Write', 'AMD AGESA: Continuous Pattern Write', 'AMD AGESA: Continuous Pattern Write'),
    0xA186: ('AMD AGESA: Mem: 2d RdDqs Training begin', 'AMD AGESA: Mem: 2d RdDqs Training begin', 'AMD AGESA: Mem: 2d RdDqs Training begin'),
    0xA187: ('AMD AGESA: Mem: Before optional callout to platform BIOS to change External Vref during 2d Training', 'AMD AGESA: Mem: Before optional callout to platform BIOS to change External Vref during 2d Training', 'AMD AGESA: Mem: Before optional callout to platform BIOS to change External Vref during 2d Training'),
    0xA188: ('AMD AGESA: Mem: After optional callout to platform BIOS to change External Vref during 2d Training', 'AMD AGESA: Mem: After optional callout to platform BIOS to change External Vref during 2d Training', 'AMD AGESA: Mem: After optional callout to platform BIOS to change External Vref during 2d Training'),
    0xA189: ('AMD AGESA: Configure DCT For General use begin', 'AMD AGESA: Configure DCT For General use begin', 'AMD AGESA: Configure DCT For General use begin'),
    0xA18A: ('AMD AGESA: Configure DCT For training begin', 'AMD AGESA: Configure DCT For training begin', 'AMD AGESA: Configure DCT For training begin'),
    0xA18B: ('AMD AGESA: Configure DCT For Non-Explicit', 'AMD AGESA: Configure DCT For Non-Explicit', 'AMD AGESA: Configure DCT For Non-Explicit'),
    0xA18C: ('AMD AGESA: Configure to Sync channels', 'AMD AGESA: Configure to Sync channels', 'AMD AGESA: Configure to Sync channels'),
    0xA18D: ('AMD AGESA: Allocate C6 Storage', 'AMD AGESA: Allocate C6 Storage', 'AMD AGESA: Allocate C6 Storage'),
    0xA18E: ('AMD AGESA: Before LV DDR4', 'AMD AGESA: Before LV DDR4', 'AMD AGESA: Before LV DDR4'),
    0xA190: ('AMD AGESA: BR before AP launch', 'AMD AGESA: BR before AP launch', 'AMD AGESA: BR before AP launch'),
    0xA191: ('AMD AGESA: Install AP launched PPI', 'AMD AGESA: Install AP launched PPI', 'AMD AGESA: Install AP launched PPI'),
    0xA192: ('AMD AGESA: BR after AP launch', 'AMD AGESA: BR after AP launch', 'AMD AGESA: BR after AP launch'),
    0xA193: ('AMD AGESA: Before CPU PM', 'AMD AGESA: Before CPU PM', 'AMD AGESA: Before CPU PM'),
    0xA194: ('AMD AGESA: Enable IO Cstate', 'AMD AGESA: Enable IO Cstate', 'AMD AGESA: Enable IO Cstate'),
    0xA195: ('AMD AGESA: Enable C6', 'AMD AGESA: Enable C6', 'AMD AGESA: Enable C6'),
    0xA196: ('AMD AGESA: Install CCX PEI complete PPI', 'AMD AGESA: Install CCX PEI complete PPI', 'AMD AGESA: Install CCX PEI complete PPI'),
    0xA197: ('AMD AGESA: BR CPU memory done call back — вход', 'AMD AGESA: BR CPU memory done call back — вхід', 'AMD AGESA: BR CPU memory done call back entry'),
    0xA198: ('AMD AGESA: Before APM weights', 'AMD AGESA: Before APM weights', 'AMD AGESA: Before APM weights'),
    0xA199: ('AMD AGESA: After APM weights', 'AMD AGESA: After APM weights', 'AMD AGESA: After APM weights'),
    0xA19A: ('AMD AGESA: BR CPU memory done call back end', 'AMD AGESA: BR CPU memory done call back end', 'AMD AGESA: BR CPU memory done call back end'),
    0xA19B: ('AMD AGESA: BR Init Mid — вход', 'AMD AGESA: BR Init Mid — вхід', 'AMD AGESA: BR Init Mid entry'),
    0xA19C: ('AMD AGESA: BR enable APM', 'AMD AGESA: BR enable APM', 'AMD AGESA: BR enable APM'),
    0xA19D: ('AMD AGESA: BR Init Mid install protocol', 'AMD AGESA: BR Init Mid install protocol', 'AMD AGESA: BR Init Mid install protocol'),
    0xA19E: ('AMD AGESA: BR Init Mid end', 'AMD AGESA: BR Init Mid end', 'AMD AGESA: BR Init Mid end'),
    0xA19F: ('AMD AGESA: BR Init Late — вход', 'AMD AGESA: BR Init Late — вхід', 'AMD AGESA: BR Init Late entry'),
    0xA1A0: ('AMD AGESA: BR Init Late install protocol', 'AMD AGESA: BR Init Late install protocol', 'AMD AGESA: BR Init Late install protocol'),
    0xA1A1: ('AMD AGESA: BR Init Late end', 'AMD AGESA: BR Init Late end', 'AMD AGESA: BR Init Late end'),
    0xA1A2: ('AMD AGESA: BR DXE install complete protocol', 'AMD AGESA: BR DXE install complete protocol', 'AMD AGESA: BR DXE install complete protocol'),
    0xA1A3: ('AMD AGESA: UNB install complete PPI', 'AMD AGESA: UNB install complete PPI', 'AMD AGESA: UNB install complete PPI'),
    0xA1A4: ('AMD AGESA: UNB AfterApLaunch callback — вход', 'AMD AGESA: UNB AfterApLaunch callback — вхід', 'AMD AGESA: UNB AfterApLaunch callback entry'),
    0xA1A5: ('AMD AGESA: UNB AfterApLaunch callback end', 'AMD AGESA: UNB AfterApLaunch callback end', 'AMD AGESA: UNB AfterApLaunch callback end'),
    0xA1EC: ('AMD AGESA: Before the S3 save code calls out to allocate a buffer', 'AMD AGESA: Before the S3 save code calls out to allocate a buffer', 'AMD AGESA: Before the S3 save code calls out to allocate a buffer'),
    0xA1ED: ('AMD AGESA: After the S3 save code calls out to allocate a buffer', 'AMD AGESA: After the S3 save code calls out to allocate a buffer', 'AMD AGESA: After the S3 save code calls out to allocate a buffer'),
    0xA1EE: ('AMD AGESA: Before the memory S3 save code calls out to allocate a buffer', 'AMD AGESA: Before the memory S3 save code calls out to allocate a buffer', 'AMD AGESA: Before the memory S3 save code calls out to allocate a buffer'),
    0xA1EF: ('AMD AGESA: After the memory S3 save code calls out to allocate a buffer', 'AMD AGESA: After the memory S3 save code calls out to allocate a buffer', 'AMD AGESA: After the memory S3 save code calls out to allocate a buffer'),
    0xA1F0: ('AMD AGESA: Before the memory code calls out to locate a buffer', 'AMD AGESA: Before the memory code calls out to locate a buffer', 'AMD AGESA: Before the memory code calls out to locate a buffer'),
    0xA1F1: ('AMD AGESA: After the memory code calls out to locate a buffer', 'AMD AGESA: After the memory code calls out to locate a buffer', 'AMD AGESA: After the memory code calls out to locate a buffer'),
    0xA1F2: ('AMD AGESA: Before the memory code calls out to locate a buffer', 'AMD AGESA: Before the memory code calls out to locate a buffer', 'AMD AGESA: Before the memory code calls out to locate a buffer'),
    0xA1F3: ('AMD AGESA: After the memory code calls out to locate a buffer', 'AMD AGESA: After the memory code calls out to locate a buffer', 'AMD AGESA: After the memory code calls out to locate a buffer'),
    0xA1F4: ('AMD AGESA: Before the memory code calls out to locate a buffer', 'AMD AGESA: Before the memory code calls out to locate a buffer', 'AMD AGESA: Before the memory code calls out to locate a buffer'),
    0xA1F5: ('AMD AGESA: After the memory code calls out to locate a buffer', 'AMD AGESA: After the memory code calls out to locate a buffer', 'AMD AGESA: After the memory code calls out to locate a buffer'),
    0xA1F6: ('AMD AGESA: Before the memory code calls out to locate a buffer', 'AMD AGESA: Before the memory code calls out to locate a buffer', 'AMD AGESA: Before the memory code calls out to locate a buffer'),
    0xA1F7: ('AMD AGESA: After the memory code calls out to locate a buffer', 'AMD AGESA: After the memory code calls out to locate a buffer', 'AMD AGESA: After the memory code calls out to locate a buffer'),
    0xA501: ('AMD PSP: PspPeiV1 — вход', 'AMD PSP: PspPeiV1 — вхід', 'AMD PSP: PspPeiV1 entry'),
    0xA502: ('AMD PSP: PspPeiV1 — выход', 'AMD PSP: PspPeiV1 — вихід', 'AMD PSP: PspPeiV1 exit'),
    0xA503: ('AMD PSP: MemoryDiscoveredPpiCallback — вход', 'AMD PSP: MemoryDiscoveredPpiCallback — вхід', 'AMD PSP: MemoryDiscoveredPpiCallback entry'),
    0xA504: ('AMD PSP: MemoryDiscoveredPpiCallback — выход', 'AMD PSP: MemoryDiscoveredPpiCallback — вихід', 'AMD PSP: MemoryDiscoveredPpiCallback exit'),
    0xA507: ('AMD PSP: PspDxeV1 — вход', 'AMD PSP: PspDxeV1 — вхід', 'AMD PSP: PspDxeV1 entry'),
    0xA508: ('AMD PSP: PspDxeV1 — выход', 'AMD PSP: PspDxeV1 — вихід', 'AMD PSP: PspDxeV1 exit'),
    0xA50A: ('AMD PSP: PspDxeV1 PspPciEnumerationCompleteCallBack — вход', 'AMD PSP: PspDxeV1 PspPciEnumerationCompleteCallBack — вхід', 'AMD PSP: PspDxeV1 PspPciEnumerationCompleteCallBack entry'),
    0xA50B: ('AMD PSP: PspDxeV1 PspPciEnumerationCompleteCallBack — выход', 'AMD PSP: PspDxeV1 PspPciEnumerationCompleteCallBack — вихід', 'AMD PSP: PspDxeV1 PspPciEnumerationCompleteCallBack exit'),
    0xA50C: ('AMD PSP: PspDxeV1 ready to boot — вход', 'AMD PSP: PspDxeV1 ready to boot — вхід', 'AMD PSP: PspDxeV1 ready to boot entry'),
    0xA50D: ('AMD PSP: PspDxeV1 ready to boot — выход', 'AMD PSP: PspDxeV1 ready to boot — вихід', 'AMD PSP: PspDxeV1 ready to boot exit'),
    0xA50E: ('AMD PSP: PspSmmV1 — вход', 'AMD PSP: PspSmmV1 — вхід', 'AMD PSP: PspSmmV1 entry'),
    0xA50F: ('AMD PSP: PspSmmV1 — выход', 'AMD PSP: PspSmmV1 — вихід', 'AMD PSP: PspSmmV1 exit'),
    0xA510: ('AMD PSP: PspSmmV1 SwSmiCallBack entry, build the S3 save area for resume', 'AMD PSP: PspSmmV1 SwSmiCallBack entry, build the S3 save area for resume', 'AMD PSP: PspSmmV1 SwSmiCallBack entry, build the S3 save area for resume'),
    0xA511: ('AMD PSP: PspSmmV1 SwSmiCallBack exit, build the S3 save area for resume', 'AMD PSP: PspSmmV1 SwSmiCallBack exit, build the S3 save area for resume', 'AMD PSP: PspSmmV1 SwSmiCallBack exit, build the S3 save area for resume'),
    0xA512: ('AMD PSP: PspSmmV1 BspSmmResumeVector — вход', 'AMD PSP: PspSmmV1 BspSmmResumeVector — вхід', 'AMD PSP: PspSmmV1 BspSmmResumeVector entry'),
    0xA513: ('AMD PSP: PspSmmV1 BspSmmResumeVector — выход', 'AMD PSP: PspSmmV1 BspSmmResumeVector — вихід', 'AMD PSP: PspSmmV1 BspSmmResumeVector exit'),
    0xA514: ('AMD PSP: PspSmmV1 ApSmmResumeVectorentry', 'AMD PSP: PspSmmV1 ApSmmResumeVectorentry', 'AMD PSP: PspSmmV1 ApSmmResumeVectorentry'),
    0xA515: ('AMD PSP: PspSmmV1 ApSmmResumeVector — выход', 'AMD PSP: PspSmmV1 ApSmmResumeVector — вихід', 'AMD PSP: PspSmmV1 ApSmmResumeVector exit'),
    0xA516: ('AMD PSP: PspP2CmboxV1 — вход', 'AMD PSP: PspP2CmboxV1 — вхід', 'AMD PSP: PspP2CmboxV1 entry'),
    0xA517: ('AMD PSP: PspP2CmboxV1 — выход', 'AMD PSP: PspP2CmboxV1 — вихід', 'AMD PSP: PspP2CmboxV1 exit'),
    0xA521: ('AMD PSP: PspPeiV2 — вход', 'AMD PSP: PspPeiV2 — вхід', 'AMD PSP: PspPeiV2 entry'),
    0xA522: ('AMD PSP: PspPeiV2 — выход', 'AMD PSP: PspPeiV2 — вихід', 'AMD PSP: PspPeiV2 exit'),
    0xA523: ('AMD PSP: PspDxeV2 — вход', 'AMD PSP: PspDxeV2 — вхід', 'AMD PSP: PspDxeV2 entry'),
    0xA524: ('AMD PSP: PspDxeV2 — выход', 'AMD PSP: PspDxeV2 — вихід', 'AMD PSP: PspDxeV2 exit'),
    0xA525: ('AMD PSP: PspDxeV2 PspMpServiceCallBack — вход', 'AMD PSP: PspDxeV2 PspMpServiceCallBack — вхід', 'AMD PSP: PspDxeV2 PspMpServiceCallBack entry'),
    0xA526: ('AMD PSP: PspDxeV2 PspMpServiceCallBack — выход', 'AMD PSP: PspDxeV2 PspMpServiceCallBack — вихід', 'AMD PSP: PspDxeV2 PspMpServiceCallBack exit'),
    0xA527: ('AMD PSP: PspDxeV2 FlashAccCallBack — вход', 'AMD PSP: PspDxeV2 FlashAccCallBack — вхід', 'AMD PSP: PspDxeV2 FlashAccCallBack entry'),
    0xA528: ('AMD PSP: PspDxeV2 FlashAccCallBack — выход', 'AMD PSP: PspDxeV2 FlashAccCallBack — вихід', 'AMD PSP: PspDxeV2 FlashAccCallBack exit'),
    0xA529: ('AMD PSP: PspDxeV2 ready to boot — вход', 'AMD PSP: PspDxeV2 ready to boot — вхід', 'AMD PSP: PspDxeV2 ready to boot entry'),
    0xA52A: ('AMD PSP: PspDxeV2 ready to boot — выход', 'AMD PSP: PspDxeV2 ready to boot — вихід', 'AMD PSP: PspDxeV2 ready to boot exit'),
    0xA52B: ('AMD PSP: PspDxeV2 exit boot serivce — вход', 'AMD PSP: PspDxeV2 exit boot serivce — вхід', 'AMD PSP: PspDxeV2 exit boot serivce entry'),
    0xA52C: ('AMD PSP: выход из Boot Services → ОС', 'AMD PSP: вихід із Boot Services → ОС', 'AMD PSP: ExitBootServices → OS'),
    0xA52D: ('AMD PSP: PspSmmV2 — вход', 'AMD PSP: PspSmmV2 — вхід', 'AMD PSP: PspSmmV2 entry'),
    0xA52E: ('AMD PSP: PspSmmV2 — выход', 'AMD PSP: PspSmmV2 — вихід', 'AMD PSP: PspSmmV2 exit'),
    0xA52F: ('AMD PSP: PspSmmV2 SwSmiCallBack entry, build the S3 save area for resume', 'AMD PSP: PspSmmV2 SwSmiCallBack entry, build the S3 save area for resume', 'AMD PSP: PspSmmV2 SwSmiCallBack entry, build the S3 save area for resume'),
    0xA530: ('AMD PSP: PspSmmV2 SwSmiCallBack exit, build the S3 save area for resume', 'AMD PSP: PspSmmV2 SwSmiCallBack exit, build the S3 save area for resume', 'AMD PSP: PspSmmV2 SwSmiCallBack exit, build the S3 save area for resume'),
    0xA531: ('AMD PSP: PspSmmV2 BspSmmResumeVector — вход', 'AMD PSP: PspSmmV2 BspSmmResumeVector — вхід', 'AMD PSP: PspSmmV2 BspSmmResumeVector entry'),
    0xA532: ('AMD PSP: PspSmmV2 BspSmmResumeVector — выход', 'AMD PSP: PspSmmV2 BspSmmResumeVector — вихід', 'AMD PSP: PspSmmV2 BspSmmResumeVector exit'),
    0xA533: ('AMD PSP: PspSmmV2 ApSmmResumeVector — вход', 'AMD PSP: PspSmmV2 ApSmmResumeVector — вхід', 'AMD PSP: PspSmmV2 ApSmmResumeVector entry'),
    0xA534: ('AMD PSP: PspSmmV2 ApSmmResumeVector — выход', 'AMD PSP: PspSmmV2 ApSmmResumeVector — вихід', 'AMD PSP: PspSmmV2 ApSmmResumeVector exit'),
    0xA535: ('AMD PSP: PspP2CmboxV2 — вход', 'AMD PSP: PspP2CmboxV2 — вхід', 'AMD PSP: PspP2CmboxV2 entry'),
    0xA536: ('AMD PSP: PspP2CmboxV2 — выход', 'AMD PSP: PspP2CmboxV2 — вихід', 'AMD PSP: PspP2CmboxV2 exit'),
    0xA539: ('AMD PSP: PspDxeV2 ApcbAccCallBack — вход', 'AMD PSP: PspDxeV2 ApcbAccCallBack — вхід', 'AMD PSP: PspDxeV2 ApcbAccCallBack entry'),
    0xA53A: ('AMD PSP: PspDxeV2 ApcbAccCallBack — выход', 'AMD PSP: PspDxeV2 ApcbAccCallBack — вихід', 'AMD PSP: PspDxeV2 ApcbAccCallBack exit'),
    0xA540: ('AMD PSP: PspfTpmPei — вход', 'AMD PSP: PspfTpmPei — вхід', 'AMD PSP: PspfTpmPei entry'),
    0xA541: ('AMD PSP: PspfTpmPei — выход', 'AMD PSP: PspfTpmPei — вихід', 'AMD PSP: PspfTpmPei exit'),
    0xA542: ('AMD PSP: PspfTpmPei memory callback — вход', 'AMD PSP: PspfTpmPei memory callback — вхід', 'AMD PSP: PspfTpmPei memory callback entry'),
    0xA543: ('AMD PSP: PspfTpmPei memory callback — выход', 'AMD PSP: PspfTpmPei memory callback — вихід', 'AMD PSP: PspfTpmPei memory callback exit'),
    0xA544: ('AMD PSP: PspfTpmDxe — вход', 'AMD PSP: PspfTpmDxe — вхід', 'AMD PSP: PspfTpmDxe entry'),
    0xA545: ('AMD PSP: fTPM DXE', 'AMD PSP: fTPM DXE', 'AMD PSP: fTPM DXE'),
    0xA546: ('AMD PSP: PspdTpmPei — вход', 'AMD PSP: PspdTpmPei — вхід', 'AMD PSP: PspdTpmPei entry'),
    0xA547: ('AMD PSP: PspdTpmPei — выход', 'AMD PSP: PspdTpmPei — вихід', 'AMD PSP: PspdTpmPei exit'),
    0xA548: ('AMD PSP: HspfTpmPei — вход', 'AMD PSP: HspfTpmPei — вхід', 'AMD PSP: HspfTpmPei entry'),
    0xA549: ('AMD PSP: HspfTpmPei — выход', 'AMD PSP: HspfTpmPei — вихід', 'AMD PSP: HspfTpmPei exit'),
    0xA54A: ('AMD PSP: HspfTpmPei Initialize — вход', 'AMD PSP: HspfTpmPei Initialize — вхід', 'AMD PSP: HspfTpmPei Initialize Entry'),
    0xA54B: ('AMD PSP: HspfTpmPei Initialize — выход', 'AMD PSP: HspfTpmPei Initialize — вихід', 'AMD PSP: HspfTpmPei Initialize Exit'),
    0xA54C: ('AMD PSP: HspfTpmDxe — вход', 'AMD PSP: HspfTpmDxe — вхід', 'AMD PSP: HspfTpmDxe entry'),
    0xA54D: ('AMD PSP: HspfTpmDxe — выход', 'AMD PSP: HspfTpmDxe — вихід', 'AMD PSP: HspfTpmDxe exit'),
    0xA560: ('AMD PSP: PspIntrusionDetectionPei — вход', 'AMD PSP: PspIntrusionDetectionPei — вхід', 'AMD PSP: PspIntrusionDetectionPei Entry'),
    0xA561: ('AMD PSP: PspIntrusionDetectionPei — выход', 'AMD PSP: PspIntrusionDetectionPei — вихід', 'AMD PSP: PspIntrusionDetectionPei Exit'),
    0xA562: ('AMD PSP: PspIntrusionDetectionDxe — вход', 'AMD PSP: PspIntrusionDetectionDxe — вхід', 'AMD PSP: PspIntrusionDetectionDxe Entry'),
    0xA563: ('AMD PSP: PspIntrusionDetectionDxe — выход', 'AMD PSP: PspIntrusionDetectionDxe — вихід', 'AMD PSP: PspIntrusionDetectionDxe Exit'),
    0xA564: ('AMD PSP: Psp DoIntrusionDetectionAction in Dxe', 'AMD PSP: Psp DoIntrusionDetectionAction in Dxe', 'AMD PSP: Psp DoIntrusionDetectionAction in Dxe'),
    0xA565: ('AMD PSP: Psp IntrusionDetection Clear Tpm', 'AMD PSP: Psp IntrusionDetection Clear Tpm', 'AMD PSP: Psp IntrusionDetection Clear Tpm'),
    0xA566: ('AMD PSP: PspIntrusionDetectionSmm — вход', 'AMD PSP: PspIntrusionDetectionSmm — вхід', 'AMD PSP: PspIntrusionDetectionSmm Entry'),
    0xA567: ('AMD PSP: PspIntrusionDetectionSmm — выход', 'AMD PSP: PspIntrusionDetectionSmm — вихід', 'AMD PSP: PspIntrusionDetectionSmm Exit'),
    0xA568: ('AMD PSP: Psp IntrusionDetectionSmiCallback', 'AMD PSP: Psp IntrusionDetectionSmiCallback', 'AMD PSP: Psp IntrusionDetectionSmiCallback'),
    0xA569: ('AMD PSP: Psp DoIntrusionDetectionAction in Smm', 'AMD PSP: Psp DoIntrusionDetectionAction in Smm', 'AMD PSP: Psp DoIntrusionDetectionAction in Smm'),
    0xA570: ('AMD PSP: Psp has got Async Cmd from the mailbox', 'AMD PSP: Psp has got Async Cmd from the mailbox', 'AMD PSP: Psp has got Async Cmd from the mailbox'),
    0xA591: ('AMD PSP: PspP2Cmbox Command SpiGetAttrib Handling — вход', 'AMD PSP: PspP2Cmbox Command SpiGetAttrib Handling — вхід', 'AMD PSP: PspP2Cmbox Command SpiGetAttrib Handling entry'),
    0xA592: ('AMD PSP: PspP2Cmbox Command SpiSetAttrib Handling — вход', 'AMD PSP: PspP2Cmbox Command SpiSetAttrib Handling — вхід', 'AMD PSP: PspP2Cmbox Command SpiSetAttrib Handling entry'),
    0xA593: ('AMD PSP: PspP2Cmbox Command SpiGetBlockSize Handling — вход', 'AMD PSP: PspP2Cmbox Command SpiGetBlockSize Handling — вхід', 'AMD PSP: PspP2Cmbox Command SpiGetBlockSize Handling entry'),
    0xA594: ('AMD PSP: PspP2Cmbox Command SpiReadFV Handling — вход', 'AMD PSP: PspP2Cmbox Command SpiReadFV Handling — вхід', 'AMD PSP: PspP2Cmbox Command SpiReadFV Handling entry'),
    0xA595: ('AMD PSP: PspP2Cmbox Command SpiWriteFV Handling — вход', 'AMD PSP: PspP2Cmbox Command SpiWriteFV Handling — вхід', 'AMD PSP: PspP2Cmbox Command SpiWriteFV Handling entry'),
    0xA596: ('AMD PSP: PspP2Cmbox Command SpiEraseFV Handling — вход', 'AMD PSP: PspP2Cmbox Command SpiEraseFV Handling — вхід', 'AMD PSP: PspP2Cmbox Command SpiEraseFV Handling entry'),
    0xA598: ('AMD PSP: PspP2Cmbox Command MboxPspCmdRpmcIncMc — вход', 'AMD PSP: PspP2Cmbox Command MboxPspCmdRpmcIncMc — вхід', 'AMD PSP: PspP2Cmbox Command MboxPspCmdRpmcIncMc entry'),
    0xA599: ('AMD PSP: PspP2Cmbox Command TpMboxPspCmdRpmcReqMc — вход', 'AMD PSP: PspP2Cmbox Command TpMboxPspCmdRpmcReqMc — вхід', 'AMD PSP: PspP2Cmbox Command TpMboxPspCmdRpmcReqMc entry'),
    0xA59A: ('AMD PSP: PspP2Cmbox Command TpMboxPspCmdArsStatus — вход', 'AMD PSP: PspP2Cmbox Command TpMboxPspCmdArsStatus — вхід', 'AMD PSP: PspP2Cmbox Command TpMboxPspCmdArsStatus entry'),
    0xA59B: ('AMD PSP: PspP2Cmbox Command TpMboxPspCmdAsyncCmdDone — вход', 'AMD PSP: PspP2Cmbox Command TpMboxPspCmdAsyncCmdDone — вхід', 'AMD PSP: PspP2Cmbox Command TpMboxPspCmdAsyncCmdDone entry'),
    0xA59E: ('AMD PSP: мейлбокс', 'AMD PSP: мейлбокс', 'AMD PSP: mailbox'),
    0xA5B0: ('AMD PSP: PSP C2P mailbox entry base [0xA5BX | Cmd]', 'AMD PSP: PSP C2P mailbox entry base [0xA5BX | Cmd]', 'AMD PSP: PSP C2P mailbox entry base [0xA5BX | Cmd]'),
    0xA5B1: ('AMD PSP: отправка команды C2P MboxBiosCmdDramInfo', 'AMD PSP: надсилання команди C2P MboxBiosCmdDramInfo', 'AMD PSP: Before send C2P command MboxBiosCmdDramInfo'),
    0xA5B2: ('AMD PSP: отправка команды C2P MboxBiosCmdSmmInfo', 'AMD PSP: надсилання команди C2P MboxBiosCmdSmmInfo', 'AMD PSP: Before send C2P command MboxBiosCmdSmmInfo'),
    0xA5B3: ('AMD PSP: отправка команды C2P MboxBiosCmdSleep', 'AMD PSP: надсилання команди C2P MboxBiosCmdSleep', 'AMD PSP: Before send C2P command MboxBiosCmdSleep SxInfo'),
    0xA5B4: ('AMD PSP: отправка команды C2P MboxBiosCmdRsmInfo', 'AMD PSP: надсилання команди C2P MboxBiosCmdRsmInfo', 'AMD PSP: Before send C2P command MboxBiosCmdRsmInfo'),
    0xA5B5: ('AMD PSP: отправка команды C2P MboxBiosCmdQueryCap', 'AMD PSP: надсилання команди C2P MboxBiosCmdQueryCap', 'AMD PSP: Before send C2P command MboxBiosCmdQueryCap'),
    0xA5B6: ('AMD PSP: отправка команды C2P MboxBiosCmdBootDone', 'AMD PSP: надсилання команди C2P MboxBiosCmdBootDone', 'AMD PSP: Before send C2P command MboxBiosCmdBootDone'),
    0xA5B7: ('AMD PSP: отправка команды C2P MboxBiosCmdClearS3Sts', 'AMD PSP: надсилання команди C2P MboxBiosCmdClearS3Sts', 'AMD PSP: Before send C2P command MboxBiosCmdClearS3Sts'),
    0xA5B8: ('AMD PSP: отправка команды C2P MboxBiosCmdS3DataInfo', 'AMD PSP: надсилання команди C2P MboxBiosCmdS3DataInfo', 'AMD PSP: Before send C2P command MboxBiosCmdS3DataInfo'),
    0xA5B9: ('AMD PSP: отправка команды C2P MboxBiosCmdNop', 'AMD PSP: надсилання команди C2P MboxBiosCmdNop', 'AMD PSP: Before send C2P command MboxBiosCmdNop'),
    0xA5C4: ('AMD PSP: отправка команды C2P MboxBiosCmdHSTIQuery', 'AMD PSP: надсилання команди C2P MboxBiosCmdHSTIQuery', 'AMD PSP: Before send C2P command MboxBiosCmdHSTIQuery'),
    0xA5C7: ('AMD PSP: отправка команды C2P MboxBiosCmdClrSmmLock', 'AMD PSP: надсилання команди C2P MboxBiosCmdClrSmmLock', 'AMD PSP: Before send C2P command MboxBiosCmdClrSmmLock'),
    0xA5C8: ('AMD PSP: отправка команды C2P MboxBiosCmdPcieInfo', 'AMD PSP: надсилання команди C2P MboxBiosCmdPcieInfo', 'AMD PSP: Before send C2P command MboxBiosCmdPcieInfo'),
    0xA5C9: ('AMD PSP: отправка команды C2P MboxBiosCmdGetVersion', 'AMD PSP: надсилання команди C2P MboxBiosCmdGetVersion', 'AMD PSP: Before send C2P command MboxBiosCmdGetVersion'),
    0xA5D0: ('AMD PSP: PSP C2P mailbox exit base [0xA5DX | Cmd]', 'AMD PSP: PSP C2P mailbox exit base [0xA5DX | Cmd]', 'AMD PSP: PSP C2P mailbox exit base [0xA5DX | Cmd]'),
    0xA5D1: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdDramInfo', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdDramInfo', 'AMD PSP: Wait C2P command MboxBiosCmdDramInfo finished'),
    0xA5D2: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdSmmInfo', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdSmmInfo', 'AMD PSP: Wait C2P command MboxBiosCmdSmmInfo finished'),
    0xA5D3: ('AMD PSP: Wait C2P command MboxBiosCmdSleep SxInfo finished', 'AMD PSP: Wait C2P command MboxBiosCmdSleep SxInfo finished', 'AMD PSP: Wait C2P command MboxBiosCmdSleep SxInfo finished'),
    0xA5D4: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdRsmInfo', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdRsmInfo', 'AMD PSP: Wait C2P command MboxBiosCmdRsmInfo finished'),
    0xA5D5: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdQueryCap', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdQueryCap', 'AMD PSP: Wait C2P command MboxBiosCmdQueryCap finished'),
    0xA5D6: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdBootDone', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdBootDone', 'AMD PSP: Wait C2P command MboxBiosCmdBootDone finished'),
    0xA5D7: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdClearS3Sts', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdClearS3Sts', 'AMD PSP: Wait C2P command MboxBiosCmdClearS3Sts finished'),
    0xA5D8: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdS3DataInfo', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdS3DataInfo', 'AMD PSP: Wait C2P command MboxBiosCmdS3DataInfo finished'),
    0xA5D9: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdNop', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdNop', 'AMD PSP: Wait C2P command MboxBiosCmdNop finished'),
    0xA5E4: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdHSTIQuery', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdHSTIQuery', 'AMD PSP: Wait C2P command MboxBiosCmdHSTIQuery finished'),
    0xA5E9: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdGetVersion', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdGetVersion', 'AMD PSP: Wait C2P command MboxBiosCmdGetVersion finished'),
    0xA5F0: ('AMD PSP: команда fTPM', 'AMD PSP: команда fTPM', 'AMD PSP: fTPM command'),
    0xA5F1: ('AMD PSP: PspfTpm send TPM command — выход', 'AMD PSP: PspfTpm send TPM command — вихід', 'AMD PSP: PspfTpm send TPM command exit'),
    0xA5F2: ('AMD PSP: PspfTpm receive TPM command — вход', 'AMD PSP: PspfTpm receive TPM command — вхід', 'AMD PSP: PspfTpm receive TPM command entry'),
    0xA5F3: ('AMD PSP: ответ fTPM', 'AMD PSP: відповідь fTPM', 'AMD PSP: fTPM response'),
    0xA5F4: ('AMD PSP: HspfTpm send TPM command — вход', 'AMD PSP: HspfTpm send TPM command — вхід', 'AMD PSP: HspfTpm send TPM command entry'),
    0xA5F5: ('AMD PSP: HspfTpm send TPM command — выход', 'AMD PSP: HspfTpm send TPM command — вихід', 'AMD PSP: HspfTpm send TPM command exit'),
    0xA5F6: ('AMD PSP: HspfTpm receive TPM command — вход', 'AMD PSP: HspfTpm receive TPM command — вхід', 'AMD PSP: HspfTpm receive TPM command entry'),
    0xA5F7: ('AMD PSP: HspfTpm receive TPM command — выход', 'AMD PSP: HspfTpm receive TPM command — вихід', 'AMD PSP: HspfTpm receive TPM command exit'),
    0xA600: ('AMD PSP: C2P command done', 'AMD PSP: C2P command done', 'AMD PSP: C2P command done'),
    0xA601: ('AMD PSP: отправка команды C2P MboxBiosCmdDramInfo', 'AMD PSP: надсилання команди C2P MboxBiosCmdDramInfo', 'AMD PSP: Before send C2P command MboxBiosCmdDramInfo'),
    0xA602: ('AMD PSP: отправка команды C2P MboxBiosCmdSmmInfo', 'AMD PSP: надсилання команди C2P MboxBiosCmdSmmInfo', 'AMD PSP: Before send C2P command MboxBiosCmdSmmInfo'),
    0xA603: ('AMD PSP: отправка команды C2P MboxBiosCmdSxInfo', 'AMD PSP: надсилання команди C2P MboxBiosCmdSxInfo', 'AMD PSP: Before send C2P command MboxBiosCmdSxInfo'),
    0xA604: ('AMD PSP: отправка команды C2P MboxBiosCmdRsmInfo', 'AMD PSP: надсилання команди C2P MboxBiosCmdRsmInfo', 'AMD PSP: Before send C2P command MboxBiosCmdRsmInfo'),
    0xA605: ('AMD PSP: отправка команды C2P MboxBiosCmdFtpmQuery', 'AMD PSP: надсилання команди C2P MboxBiosCmdFtpmQuery', 'AMD PSP: Before send C2P command MboxBiosCmdFtpmQuery'),
    0xA606: ('AMD PSP: отправка команды C2P MboxBiosCmdBootDone', 'AMD PSP: надсилання команди C2P MboxBiosCmdBootDone', 'AMD PSP: Before send C2P command MboxBiosCmdBootDone'),
    0xA607: ('AMD PSP: отправка команды C2P MboxBiosCmdClearS3Sts', 'AMD PSP: надсилання команди C2P MboxBiosCmdClearS3Sts', 'AMD PSP: Before send C2P command MboxBiosCmdClearS3Sts'),
    0xA608: ('AMD PSP: отправка команды C2P MboxBiosS3DataInfo', 'AMD PSP: надсилання команди C2P MboxBiosS3DataInfo', 'AMD PSP: Before send C2P command MboxBiosS3DataInfo'),
    0xA609: ('AMD PSP: отправка команды C2P MboxBiosCmdNop', 'AMD PSP: надсилання команди C2P MboxBiosCmdNop', 'AMD PSP: Before send C2P command MboxBiosCmdNop'),
    0xA614: ('AMD PSP: отправка команды C2P MboxBiosCmdHSTIQuery', 'AMD PSP: надсилання команди C2P MboxBiosCmdHSTIQuery', 'AMD PSP: Before send C2P command MboxBiosCmdHSTIQuery'),
    0xA619: ('AMD PSP: отправка команды C2P MboxBiosCmdGetVersion', 'AMD PSP: надсилання команди C2P MboxBiosCmdGetVersion', 'AMD PSP: Before send C2P command MboxBiosCmdGetVersion'),
    0xA61B: ('AMD PSP: отправка команды C2P MboxBiosCmdLockDFReg', 'AMD PSP: надсилання команди C2P MboxBiosCmdLockDFReg', 'AMD PSP: Before send C2P command MboxBiosCmdLockDFReg'),
    0xA61C: ('AMD PSP: отправка команды C2P MboxBiosCmdClrSmmLock', 'AMD PSP: надсилання команди C2P MboxBiosCmdClrSmmLock', 'AMD PSP: Before send C2P command MboxBiosCmdClrSmmLock'),
    0xA61D: ('AMD PSP: отправка команды C2P MboxBiosCmdSetApCsBase', 'AMD PSP: надсилання команди C2P MboxBiosCmdSetApCsBase', 'AMD PSP: Before send C2P command MboxBiosCmdSetApCsBase'),
    0xA61E: ('AMD PSP: отправка команды C2P MboxBiosCmdKvmInfo', 'AMD PSP: надсилання команди C2P MboxBiosCmdKvmInfo', 'AMD PSP: Before send C2P command MboxBiosCmdKvmInfo'),
    0xA61F: ('AMD PSP: отправка команды C2P MboxBiosCmdLockSpi', 'AMD PSP: надсилання команди C2P MboxBiosCmdLockSpi', 'AMD PSP: Before send C2P command MboxBiosCmdLockSpi'),
    0xA620: ('AMD PSP: отправка команды C2P MboxBiosCmdScreenOnGpio', 'AMD PSP: надсилання команди C2P MboxBiosCmdScreenOnGpio', 'AMD PSP: Before send C2P command MboxBiosCmdScreenOnGpio'),
    0xA621: ('AMD PSP: отправка команды C2P MboxBiosCmdSpiOpWhiteList', 'AMD PSP: надсилання команди C2P MboxBiosCmdSpiOpWhiteList', 'AMD PSP: Before send C2P command MboxBiosCmdSpiOpWhiteList'),
    0xA622: ('AMD PSP: отправка команды C2P MboxBiosCmdRasEinj', 'AMD PSP: надсилання команди C2P MboxBiosCmdRasEinj', 'AMD PSP: Before send C2P command MboxBiosCmdRasEinj'),
    0xA624: ('AMD PSP: отправка команды C2P MboxBiosCmdStartArs', 'AMD PSP: надсилання команди C2P MboxBiosCmdStartArs', 'AMD PSP: Before send C2P command MboxBiosCmdStartArs'),
    0xA625: ('AMD PSP: отправка команды C2P MboxBiosCmdStopArs', 'AMD PSP: надсилання команди C2P MboxBiosCmdStopArs', 'AMD PSP: Before send C2P command MboxBiosCmdStopArs'),
    0xA626: ('AMD PSP: отправка команды C2P MboxBiosCmdSetBootPartitionId', 'AMD PSP: надсилання команди C2P MboxBiosCmdSetBootPartitionId', 'AMD PSP: Before send C2P command MboxBiosCmdSetBootPartitionId'),
    0xA627: ('AMD PSP: отправка команды C2P MboxBiosCmdPspCapsQuery', 'AMD PSP: надсилання команди C2P MboxBiosCmdPspCapsQuery', 'AMD PSP: Before send C2P command MboxBiosCmdPspCapsQuery'),
    0xA628: ('AMD PSP: отправка команды C2P MboxBiosCmdArmorEnterSmmOnlyMode', 'AMD PSP: надсилання команди C2P MboxBiosCmdArmorEnterSmmOnlyMode', 'AMD PSP: Before send C2P command MboxBiosCmdArmorEnterSmmOnlyMode'),
    0xA629: ('AMD PSP: отправка команды C2P MboxBiosCmdArmorEnforceWhitelist', 'AMD PSP: надсилання команди C2P MboxBiosCmdArmorEnforceWhitelist', 'AMD PSP: Before send C2P command MboxBiosCmdArmorEnforceWhitelist'),
    0xA62A: ('AMD PSP: отправка команды C2P MboxBiosCmdArmorExecuteSpiCommand', 'AMD PSP: надсилання команди C2P MboxBiosCmdArmorExecuteSpiCommand', 'AMD PSP: Before send C2P command MboxBiosCmdArmorExecuteSpiCommand'),
    0xA62B: ('AMD PSP: отправка команды C2P MboxBiosCmdArmorSwitchCsMode', 'AMD PSP: надсилання команди C2P MboxBiosCmdArmorSwitchCsMode', 'AMD PSP: Before send C2P command MboxBiosCmdArmorSwitchCsMode'),
    0xA62C: ('AMD PSP: отправка команды C2P MboxBiosCmdDrtmInfoId', 'AMD PSP: надсилання команди C2P MboxBiosCmdDrtmInfoId', 'AMD PSP: Before send C2P command MboxBiosCmdDrtmInfoId'),
    0xA62D: ('AMD PSP: отправка команды C2P MboxBiosCmdLaterSplFuse', 'AMD PSP: надсилання команди C2P MboxBiosCmdLaterSplFuse', 'AMD PSP: Before send C2P command MboxBiosCmdLaterSplFuse'),
    0xA62E: ('AMD PSP: отправка команды C2P MboxBiosCmdDtpmInfo', 'AMD PSP: надсилання команди C2P MboxBiosCmdDtpmInfo', 'AMD PSP: Before send C2P command MboxBiosCmdDtpmInfo'),
    0xA62F: ('AMD PSP: отправка команды C2P MboxBiosCmdValidateManOsSignature', 'AMD PSP: надсилання команди C2P MboxBiosCmdValidateManOsSignature', 'AMD PSP: Before send C2P command MboxBiosCmdValidateManOsSignature'),
    0xA630: ('AMD PSP: отправка команды C2P MboxBiosCmdLockFCHReg', 'AMD PSP: надсилання команди C2P MboxBiosCmdLockFCHReg', 'AMD PSP: Before send C2P command MboxBiosCmdLockFCHReg'),
    0xA631: ('AMD PSP: отправка команды C2P MboxBiosCmdPostDrtmInfoQuery', 'AMD PSP: надсилання команди C2P MboxBiosCmdPostDrtmInfoQuery', 'AMD PSP: Before send C2P command MboxBiosCmdPostDrtmInfoQuery'),
    0xA634: ('AMD PSP: отправка команды C2P MboxBiosCmdSignValidateHmacDataPreSmm', 'AMD PSP: надсилання команди C2P MboxBiosCmdSignValidateHmacDataPreSmm', 'AMD PSP: Before send C2P command MboxBiosCmdSignValidateHmacDataPreSmm'),
    0xA635: ('AMD PSP: отправка команды C2P MboxBiosCmdSignValidateHmacDataSmm', 'AMD PSP: надсилання команди C2P MboxBiosCmdSignValidateHmacDataSmm', 'AMD PSP: Before send C2P command MboxBiosCmdSignValidateHmacDataSmm'),
    0xA636: ('AMD PSP: отправка команды C2P MboxBiosCmdGetBootPartitionId', 'AMD PSP: надсилання команди C2P MboxBiosCmdGetBootPartitionId', 'AMD PSP: Before send C2P command MboxBiosCmdGetBootPartitionId'),
    0xA639: ('AMD PSP: отправка команды C2P MboxBiosCmdSetRpmcAddress', 'AMD PSP: надсилання команди C2P MboxBiosCmdSetRpmcAddress', 'AMD PSP: Before send C2P command MboxBiosCmdSetRpmcAddress'),
    0xA63A: ('AMD PSP: отправка команды C2P MboxBiosCmdSetGpioFencing', 'AMD PSP: надсилання команди C2P MboxBiosCmdSetGpioFencing', 'AMD PSP: Before send C2P command MboxBiosCmdSetGpioFencing'),
    0xA63F: ('AMD PSP: отправка команды C2P MboxBiosCmdSendIvrsAcpiTable', 'AMD PSP: надсилання команди C2P MboxBiosCmdSendIvrsAcpiTable', 'AMD PSP: Before send C2P command MboxBiosCmdSendIvrsAcpiTable'),
    0xA640: ('AMD PSP: отправка команды C2P MboxBiosCmdTa', 'AMD PSP: надсилання команди C2P MboxBiosCmdTa', 'AMD PSP: Before send C2P command MboxBiosCmdTa'),
    0xA641: ('AMD PSP: отправка команды C2P MboxBiosCmdAcpiRasEinj', 'AMD PSP: надсилання команди C2P MboxBiosCmdAcpiRasEinj', 'AMD PSP: Before send C2P command MboxBiosCmdAcpiRasEinj'),
    0xA642: ('AMD PSP: отправка команды C2P MboxBiosCmdQueryTCGLog', 'AMD PSP: надсилання команди C2P MboxBiosCmdQueryTCGLog', 'AMD PSP: Before send C2P command MboxBiosCmdQueryTCGLog'),
    0xA647: ('AMD PSP: отправка команды C2P MboxBiosCmdQuerySplFuse', 'AMD PSP: надсилання команди C2P MboxBiosCmdQuerySplFuse', 'AMD PSP: Before send C2P command MboxBiosCmdQuerySplFuse'),
    0xA649: ('AMD PSP: отправка команды C2P MboxBiosCmdManageabilityCfg', 'AMD PSP: надсилання команди C2P MboxBiosCmdManageabilityCfg', 'AMD PSP: Before send C2P command MboxBiosCmdManageabilityCfg'),
    0xA64A: ('AMD PSP: отправка команды C2P MboxBiosCmdDisablePsb', 'AMD PSP: надсилання команди C2P MboxBiosCmdDisablePsb', 'AMD PSP: Before send C2P command MboxBiosCmdDisablePsb'),
    0xA64B: ('AMD PSP: отправка команды C2P MboxBiosCmdUsbConfig', 'AMD PSP: надсилання команди C2P MboxBiosCmdUsbConfig', 'AMD PSP: Before send C2P command MboxBiosCmdUsbConfig'),
    0xA64D: ('AMD PSP: отправка команды C2P MboxBiosCmdMpmPciAccess', 'AMD PSP: надсилання команди C2P MboxBiosCmdMpmPciAccess', 'AMD PSP: Before send C2P command MboxBiosCmdMpmPciAccess'),
    0xA64F: ('AMD PSP: отправка команды C2P MboxBiosCmdStbVerbosity', 'AMD PSP: надсилання команди C2P MboxBiosCmdStbVerbosity', 'AMD PSP: Before send C2P command MboxBiosCmdStbVerbosity'),
    0xA650: ('AMD PSP: отправка команды C2P MboxBiosCmdArmorEnterSmmOnlyMode2', 'AMD PSP: надсилання команди C2P MboxBiosCmdArmorEnterSmmOnlyMode2', 'AMD PSP: Before send C2P command MboxBiosCmdArmorEnterSmmOnlyMode2'),
    0xA651: ('AMD PSP: отправка команды C2P MboxBiosCmdArmorSpiTransaction', 'AMD PSP: надсилання команди C2P MboxBiosCmdArmorSpiTransaction', 'AMD PSP: Before send C2P command MboxBiosCmdArmorSpiTransaction'),
    0xA652: ('AMD PSP: отправка команды C2P MboxBiosCmdDeferredPsbFuse', 'AMD PSP: надсилання команди C2P MboxBiosCmdDeferredPsbFuse', 'AMD PSP: Before send C2P command MboxBiosCmdDeferredPsbFuse'),
    0xA653: ('AMD PSP: отправка команды C2P MboxBiosCmdLoadWlanFw', 'AMD PSP: надсилання команди C2P MboxBiosCmdLoadWlanFw', 'AMD PSP: Before send C2P command MboxBiosCmdLoadWlanFw'),
    0xA654: ('AMD PSP: отправка команды C2P MboxBiosCmdQuerySplValue', 'AMD PSP: надсилання команди C2P MboxBiosCmdQuerySplValue', 'AMD PSP: Before send C2P command MboxBiosCmdQuerySplValue'),
    0xA680: ('AMD PSP: PSP C2P mailbox exit base [0xA680 | Cmd]', 'AMD PSP: PSP C2P mailbox exit base [0xA680 | Cmd]', 'AMD PSP: PSP C2P mailbox exit base [0xA680 | Cmd]'),
    0xA681: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdDramInfo', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdDramInfo', 'AMD PSP: Wait C2P command MboxBiosCmdDramInfo finished'),
    0xA682: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdSmmInfo', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdSmmInfo', 'AMD PSP: Wait C2P command MboxBiosCmdSmmInfo finished'),
    0xA683: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdSxInfo', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdSxInfo', 'AMD PSP: Wait C2P command MboxBiosCmdSxInfo finished'),
    0xA684: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdRsmInfo', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdRsmInfo', 'AMD PSP: Wait C2P command MboxBiosCmdRsmInfo finished'),
    0xA685: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdFtpmQuery', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdFtpmQuery', 'AMD PSP: Wait C2P command MboxBiosCmdFtpmQuery finished'),
    0xA686: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdBootDone', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdBootDone', 'AMD PSP: Wait C2P command MboxBiosCmdBootDone finished'),
    0xA687: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdClearS3Sts', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdClearS3Sts', 'AMD PSP: Wait C2P command MboxBiosCmdClearS3Sts finished'),
    0xA688: ('AMD PSP: ожидание выполнения команды C2P MboxBiosS3DataInfo', 'AMD PSP: очікування виконання команди C2P MboxBiosS3DataInfo', 'AMD PSP: Wait C2P command MboxBiosS3DataInfo finished'),
    0xA689: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdNop', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdNop', 'AMD PSP: Wait C2P command MboxBiosCmdNop finished'),
    0xA694: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdHSTIQuery', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdHSTIQuery', 'AMD PSP: Wait C2P command MboxBiosCmdHSTIQuery finished'),
    0xA699: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdGetVersion', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdGetVersion', 'AMD PSP: Wait C2P command MboxBiosCmdGetVersion finished'),
    0xA69B: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdLockDFReg', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdLockDFReg', 'AMD PSP: Wait C2P command MboxBiosCmdLockDFReg finished'),
    0xA69C: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdClrSmmLock', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdClrSmmLock', 'AMD PSP: Wait C2P command MboxBiosCmdClrSmmLock finished'),
    0xA69D: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdSetApCsBase', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdSetApCsBase', 'AMD PSP: Wait C2P command MboxBiosCmdSetApCsBase finished'),
    0xA69E: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdKvmInfo', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdKvmInfo', 'AMD PSP: Wait C2P command MboxBiosCmdKvmInfo finished'),
    0xA69F: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdLockSpi', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdLockSpi', 'AMD PSP: Wait C2P command MboxBiosCmdLockSpi finished'),
    0xA6A0: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdScreenOnGpio', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdScreenOnGpio', 'AMD PSP: Wait C2P command MboxBiosCmdScreenOnGpio finished'),
    0xA6A1: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdSpiOpWhiteList', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdSpiOpWhiteList', 'AMD PSP: Wait C2P command MboxBiosCmdSpiOpWhiteList finished'),
    0xA6A2: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdRasEinj', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdRasEinj', 'AMD PSP: Wait C2P command MboxBiosCmdRasEinj finished'),
    0xA6A4: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdStartArs', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdStartArs', 'AMD PSP: Wait C2P command MboxBiosCmdStartArs finished'),
    0xA6A5: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdStopArs', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdStopArs', 'AMD PSP: Wait C2P command MboxBiosCmdStopArs finished'),
    0xA6A6: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdSetBootPartitionId', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdSetBootPartitionId', 'AMD PSP: Wait C2P command MboxBiosCmdSetBootPartitionId finished'),
    0xA6A7: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdPspCapsQuery', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdPspCapsQuery', 'AMD PSP: Wait C2P command MboxBiosCmdPspCapsQuery finished'),
    0xA6A8: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdArmorEnterSmmOnlyMode', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdArmorEnterSmmOnlyMode', 'AMD PSP: Wait C2P command MboxBiosCmdArmorEnterSmmOnlyMode finished'),
    0xA6A9: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdArmorEnforceWhitelist', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdArmorEnforceWhitelist', 'AMD PSP: Wait C2P command MboxBiosCmdArmorEnforceWhitelist finished'),
    0xA6AA: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdArmorExecuteSpiCommand', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdArmorExecuteSpiCommand', 'AMD PSP: Wait C2P command MboxBiosCmdArmorExecuteSpiCommand finished'),
    0xA6AB: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdArmorSwitchCsMode', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdArmorSwitchCsMode', 'AMD PSP: Wait C2P command MboxBiosCmdArmorSwitchCsMode finished'),
    0xA6AC: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdDrtmInfoId', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdDrtmInfoId', 'AMD PSP: Wait C2P command MboxBiosCmdDrtmInfoId finished'),
    0xA6AD: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdLaterSplFuse', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdLaterSplFuse', 'AMD PSP: Wait C2P command MboxBiosCmdLaterSplFuse finished'),
    0xA6AE: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdDtpmInfo', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdDtpmInfo', 'AMD PSP: Wait C2P command MboxBiosCmdDtpmInfo finished'),
    0xA6AF: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdValidateManOsSignature', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdValidateManOsSignature', 'AMD PSP: Wait C2P command MboxBiosCmdValidateManOsSignature finished'),
    0xA6B0: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdLockFCHReg', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdLockFCHReg', 'AMD PSP: Wait C2P command MboxBiosCmdLockFCHReg finished'),
    0xA6B1: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdPostDrtmInfoQuery', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdPostDrtmInfoQuery', 'AMD PSP: Wait C2P command MboxBiosCmdPostDrtmInfoQuery finished'),
    0xA6B4: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdSignValidateHmacDataPreSmm', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdSignValidateHmacDataPreSmm', 'AMD PSP: Wait C2P command MboxBiosCmdSignValidateHmacDataPreSmm finished'),
    0xA6B5: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdSignValidateHmacDataSmm', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdSignValidateHmacDataSmm', 'AMD PSP: Wait C2P command MboxBiosCmdSignValidateHmacDataSmm finished'),
    0xA6B6: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdGetBootPartitionId', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdGetBootPartitionId', 'AMD PSP: Wait C2P command MboxBiosCmdGetBootPartitionId finished'),
    0xA6B9: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdSetRpmcAddress', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdSetRpmcAddress', 'AMD PSP: Wait C2P command MboxBiosCmdSetRpmcAddress finished'),
    0xA6BA: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdSetGpioFencing', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdSetGpioFencing', 'AMD PSP: Wait C2P command MboxBiosCmdSetGpioFencing finished'),
    0xA6BF: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdSendIvrsAcpiTable', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdSendIvrsAcpiTable', 'AMD PSP: Wait C2P command MboxBiosCmdSendIvrsAcpiTable finished'),
    0xA6C0: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdTa', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdTa', 'AMD PSP: Wait C2P command MboxBiosCmdTa finished'),
    0xA6C1: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdAcpiRasEinj', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdAcpiRasEinj', 'AMD PSP: Wait C2P command MboxBiosCmdAcpiRasEinj finished'),
    0xA6C2: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdQueryTCGLog', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdQueryTCGLog', 'AMD PSP: Wait C2P command MboxBiosCmdQueryTCGLog finished'),
    0xA6C7: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdQuerySplFuse', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdQuerySplFuse', 'AMD PSP: Wait C2P command MboxBiosCmdQuerySplFuse finished'),
    0xA6C9: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdManageabilityCfg', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdManageabilityCfg', 'AMD PSP: Wait C2P command MboxBiosCmdManageabilityCfg finished'),
    0xA6CA: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdDisablePsb', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdDisablePsb', 'AMD PSP: Wait C2P command MboxBiosCmdDisablePsb finished'),
    0xA6CB: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdUsbConfig', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdUsbConfig', 'AMD PSP: Wait C2P command MboxBiosCmdUsbConfig finished'),
    0xA6CD: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdMpmPciAccess', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdMpmPciAccess', 'AMD PSP: Wait C2P command MboxBiosCmdMpmPciAccess finished'),
    0xA6CF: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdStbVerbosity', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdStbVerbosity', 'AMD PSP: Wait C2P command MboxBiosCmdStbVerbosity finished'),
    0xA6D0: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdArmorEnterSmmOnlyMode2', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdArmorEnterSmmOnlyMode2', 'AMD PSP: Wait C2P command MboxBiosCmdArmorEnterSmmOnlyMode2 finished'),
    0xA6D1: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdArmorSpiTransaction', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdArmorSpiTransaction', 'AMD PSP: Wait C2P command MboxBiosCmdArmorSpiTransaction finished'),
    0xA6D2: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdDeferredPsbFuse', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdDeferredPsbFuse', 'AMD PSP: Wait C2P command MboxBiosCmdDeferredPsbFuse finished'),
    0xA6D3: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdLoadWlanFw', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdLoadWlanFw', 'AMD PSP: Wait C2P command MboxBiosCmdLoadWlanFw finished'),
    0xA6D4: ('AMD PSP: ожидание выполнения команды C2P MboxBiosCmdQuerySplValue', 'AMD PSP: очікування виконання команди C2P MboxBiosCmdQuerySplValue', 'AMD PSP: Wait C2P command MboxBiosCmdQuerySplValue finished'),
    0xA700: ('AMD MPM/USB4: MpmPei Driver — вход', 'AMD MPM/USB4: MpmPei Driver — вхід', 'AMD MPM/USB4: MpmPei Driver entry'),
    0xA701: ('AMD MPM/USB4: MpmPei Driver — выход', 'AMD MPM/USB4: MpmPei Driver — вихід', 'AMD MPM/USB4: MpmPei Driver exit'),
    0xA702: ('AMD MPM/USB4: MpmDxe Driver — вход', 'AMD MPM/USB4: MpmDxe Driver — вхід', 'AMD MPM/USB4: MpmDxe Driver entry'),
    0xA703: ('AMD MPM/USB4: MpmDxe Driver — выход', 'AMD MPM/USB4: MpmDxe Driver — вихід', 'AMD MPM/USB4: MpmDxe Driver exit'),
    0xA704: ('AMD MPM/USB4: MPM RTB event — вход', 'AMD MPM/USB4: MPM RTB event — вхід', 'AMD MPM/USB4: MPM RTB event entry'),
    0xA705: ('AMD MPM/USB4: MPM RTB event — выход', 'AMD MPM/USB4: MPM RTB event — вихід', 'AMD MPM/USB4: MPM RTB event exit'),
    0xA706: ('AMD MPM/USB4: Mpm SerialIo — вход', 'AMD MPM/USB4: Mpm SerialIo — вхід', 'AMD MPM/USB4: Mpm SerialIo Entry'),
    0xA707: ('AMD MPM/USB4: Mpm SerialIo — выход', 'AMD MPM/USB4: Mpm SerialIo — вихід', 'AMD MPM/USB4: Mpm SerialIo Exit'),
    0xA708: ('AMD MPM/USB4: TpMpmMoselleDxe Driver — вход', 'AMD MPM/USB4: TpMpmMoselleDxe Driver — вхід', 'AMD MPM/USB4: TpMpmMoselleDxe Driver Entry'),
    0xA709: ('AMD MPM/USB4: TpMpmMoselleDxe Driver — выход', 'AMD MPM/USB4: TpMpmMoselleDxe Driver — вихід', 'AMD MPM/USB4: TpMpmMoselleDxe Driver Exit'),
    0xA780: ('AMD MPM/USB4: Usb4Pei Driver — вход', 'AMD MPM/USB4: Usb4Pei Driver — вхід', 'AMD MPM/USB4: Usb4Pei Driver entry'),
    0xA781: ('AMD MPM/USB4: Usb4Pei Driver — выход', 'AMD MPM/USB4: Usb4Pei Driver — вихід', 'AMD MPM/USB4: Usb4Pei Driver exit'),
    0xA782: ('AMD MPM/USB4: Usb4Pei MemoryDicoverPpiCallback — вход', 'AMD MPM/USB4: Usb4Pei MemoryDicoverPpiCallback — вхід', 'AMD MPM/USB4: Usb4Pei MemoryDicoverPpiCallback entry'),
    0xA783: ('AMD MPM/USB4: Usb4Pei MemoryDicoverPpiCallback — выход', 'AMD MPM/USB4: Usb4Pei MemoryDicoverPpiCallback — вихід', 'AMD MPM/USB4: Usb4Pei MemoryDicoverPpiCallback exit'),
    0xA784: ('AMD MPM/USB4: Usb4Dxe Driver — вход', 'AMD MPM/USB4: Usb4Dxe Driver — вхід', 'AMD MPM/USB4: Usb4Dxe Driver entry'),
    0xA785: ('AMD MPM/USB4: Usb4Dxe Driver — выход', 'AMD MPM/USB4: Usb4Dxe Driver — вихід', 'AMD MPM/USB4: Usb4Dxe Driver exit'),
    0xA900: ('AMD NBIO: AmdNbioBase PEIM driver — вход', 'AMD NBIO: AmdNbioBase PEIM driver — вхід', 'AMD NBIO: AmdNbioBase PEIM driver entry'),
    0xA901: ('AMD NBIO: AmdNbioBase PEIM driver — выход', 'AMD NBIO: AmdNbioBase PEIM driver — вихід', 'AMD NBIO: AmdNbioBase PEIM driver exit'),
    0xA902: ('AMD NBIO: AmdNbioBase DXE driver — вход', 'AMD NBIO: AmdNbioBase DXE driver — вхід', 'AMD NBIO: AmdNbioBase DXE driver entry'),
    0xA903: ('AMD NBIO: AmdNbioBase DXE driver — выход', 'AMD NBIO: AmdNbioBase DXE driver — вихід', 'AMD NBIO: AmdNbioBase DXE driver exit'),
    0xA904: ('AMD NBIO: AmdNbioPcie PEIM driver — вход', 'AMD NBIO: AmdNbioPcie PEIM driver — вхід', 'AMD NBIO: AmdNbioPcie PEIM driver entry'),
    0xA905: ('AMD NBIO: AmdNbioPcie PEIM driver — выход', 'AMD NBIO: AmdNbioPcie PEIM driver — вихід', 'AMD NBIO: AmdNbioPcie PEIM driver exit'),
    0xA906: ('AMD NBIO: AmdNbioPcie DXE driver — вход', 'AMD NBIO: AmdNbioPcie DXE driver — вхід', 'AMD NBIO: AmdNbioPcie DXE driver entry'),
    0xA907: ('AMD NBIO: AmdNbioPcie DXE driver — выход', 'AMD NBIO: AmdNbioPcie DXE driver — вихід', 'AMD NBIO: AmdNbioPcie DXE driver exit'),
    0xA908: ('AMD NBIO: AmdNbioGfx PEIM driver — вход', 'AMD NBIO: AmdNbioGfx PEIM driver — вхід', 'AMD NBIO: AmdNbioGfx PEIM driver entry'),
    0xA909: ('AMD NBIO: AmdNbioGfx PEIM driver — выход', 'AMD NBIO: AmdNbioGfx PEIM driver — вихід', 'AMD NBIO: AmdNbioGfx PEIM driver exit'),
    0xA90A: ('AMD NBIO: AmdNbioGfx DXE driver — вход', 'AMD NBIO: AmdNbioGfx DXE driver — вхід', 'AMD NBIO: AmdNbioGfx DXE driver entry'),
    0xA90B: ('AMD NBIO: AmdNbioGfx DXE driver — выход', 'AMD NBIO: AmdNbioGfx DXE driver — вихід', 'AMD NBIO: AmdNbioGfx DXE driver exit'),
    0xA90C: ('AMD NBIO: AmdNbioIommu DXE driver — вход', 'AMD NBIO: AmdNbioIommu DXE driver — вхід', 'AMD NBIO: AmdNbioIommu DXE driver entry'),
    0xA90D: ('AMD NBIO: AmdNbioIommu DXE driver — выход', 'AMD NBIO: AmdNbioIommu DXE driver — вихід', 'AMD NBIO: AmdNbioIommu DXE driver exit'),
    0xA90E: ('AMD NBIO: AmdNbioALIB DXE driver — вход', 'AMD NBIO: AmdNbioALIB DXE driver — вхід', 'AMD NBIO: AmdNbioALIB DXE driver entry'),
    0xA90F: ('AMD NBIO: AmdNbioALIB DXE driver — выход', 'AMD NBIO: AmdNbioALIB DXE driver — вихід', 'AMD NBIO: AmdNbioALIB DXE driver exit'),
    0xA910: ('AMD NBIO: AmdSmuV8 PEIM driver — вход', 'AMD NBIO: AmdSmuV8 PEIM driver — вхід', 'AMD NBIO: AmdSmuV8 PEIM driver entry'),
    0xA911: ('AMD NBIO: AmdSmuV8 PEIM driver — выход', 'AMD NBIO: AmdSmuV8 PEIM driver — вихід', 'AMD NBIO: AmdSmuV8 PEIM driver exit'),
    0xA912: ('AMD NBIO: AmdSmuV8 DXE driver — вход', 'AMD NBIO: AmdSmuV8 DXE driver — вхід', 'AMD NBIO: AmdSmuV8 DXE driver entry'),
    0xA913: ('AMD NBIO: AmdSmuV8 DXE driver — выход', 'AMD NBIO: AmdSmuV8 DXE driver — вихід', 'AMD NBIO: AmdSmuV8 DXE driver exit'),
    0xA914: ('AMD NBIO: старт SMU', 'AMD NBIO: старт SMU', 'AMD NBIO: SMU start'),
    0xA915: ('AMD NBIO: выход SMU', 'AMD NBIO: вихід SMU', 'AMD NBIO: SMU exit'),
    0xA916: ('AMD NBIO: AmdSmuV9 DXE driver — вход', 'AMD NBIO: AmdSmuV9 DXE driver — вхід', 'AMD NBIO: AmdSmuV9 DXE driver entry'),
    0xA917: ('AMD NBIO: AmdSmuV9 DXE driver — выход', 'AMD NBIO: AmdSmuV9 DXE driver — вихід', 'AMD NBIO: AmdSmuV9 DXE driver exit'),
    0xA918: ('AMD NBIO: AmdSmuV10 PEIM driver — вход', 'AMD NBIO: AmdSmuV10 PEIM driver — вхід', 'AMD NBIO: AmdSmuV10 PEIM driver entry'),
    0xA919: ('AMD NBIO: AmdSmuV10 PEIM driver — выход', 'AMD NBIO: AmdSmuV10 PEIM driver — вихід', 'AMD NBIO: AmdSmuV10 PEIM driver exit'),
    0xA91A: ('AMD NBIO: AmdSmuV10 DXE driver — вход', 'AMD NBIO: AmdSmuV10 DXE driver — вхід', 'AMD NBIO: AmdSmuV10 DXE driver entry'),
    0xA91B: ('AMD NBIO: AmdSmuV10 DXE driver — выход', 'AMD NBIO: AmdSmuV10 DXE driver — вихід', 'AMD NBIO: AmdSmuV10 DXE driver exit'),
    0xA920: ('AMD NBIO: AmdNbioIommu PEIM driver — вход', 'AMD NBIO: AmdNbioIommu PEIM driver — вхід', 'AMD NBIO: AmdNbioIommu PEIM driver entry'),
    0xA921: ('AMD NBIO: IOMMU', 'AMD NBIO: IOMMU', 'AMD NBIO: IOMMU'),
    0xA922: ('AMD NBIO: APCB DXE — вход', 'AMD NBIO: APCB DXE — вхід', 'AMD NBIO: APCB DXE Entry'),
    0xA923: ('AMD NBIO: APCB DXE', 'AMD NBIO: APCB DXE', 'AMD NBIO: APCB DXE'),
    0xA924: ('AMD NBIO: APCB SMM — вход', 'AMD NBIO: APCB SMM — вхід', 'AMD NBIO: APCB SMM Entry'),
    0xA925: ('AMD NBIO: APCB SMM — выход', 'AMD NBIO: APCB SMM — вихід', 'AMD NBIO: APCB SMM Exit'),
    0xA930: ('AMD NBIO: Early — выход', 'AMD NBIO: Early — вихід', 'AMD NBIO: Early Exit'),
    0xA931: ('AMD NBIO: Early — выход', 'AMD NBIO: Early — вихід', 'AMD NBIO: Early Exit'),
    0xA932: ('AMD NBIO: Early Training is completed', 'AMD NBIO: Early Training is completed', 'AMD NBIO: Early Training is completed'),
    0xA950: ('AMD NBIO: NbioTopologyConfigureCallback — вход', 'AMD NBIO: NbioTopologyConfigureCallback — вхід', 'AMD NBIO: NbioTopologyConfigureCallback entry'),
    0xA951: ('AMD NBIO: NbioTopologyConfigureCallback — выход', 'AMD NBIO: NbioTopologyConfigureCallback — вихід', 'AMD NBIO: NbioTopologyConfigureCallback exit'),
    0xA952: ('AMD NBIO: MemoryConfigDoneCallbackPpi — вход', 'AMD NBIO: MemoryConfigDoneCallbackPpi — вхід', 'AMD NBIO: MemoryConfigDoneCallbackPpi entry'),
    0xA953: ('AMD NBIO: MemoryConfigDoneCallbackPpi — выход', 'AMD NBIO: MemoryConfigDoneCallbackPpi — вихід', 'AMD NBIO: MemoryConfigDoneCallbackPpi exit'),
    0xA954: ('AMD NBIO: DxioInitializationCallbackPpi — вход', 'AMD NBIO: DxioInitializationCallbackPpi — вхід', 'AMD NBIO: DxioInitializationCallbackPpi entry'),
    0xA955: ('AMD NBIO: линии PCIe (DXIO)', 'AMD NBIO: лінії PCIe (DXIO)', 'AMD NBIO: PCIe lanes (DXIO)'),
    0xA956: ('AMD NBIO: DispatchSmuV9Callback — вход', 'AMD NBIO: DispatchSmuV9Callback — вхід', 'AMD NBIO: DispatchSmuV9Callback entry'),
    0xA957: ('AMD NBIO: DispatchSmuV9Callback — выход', 'AMD NBIO: DispatchSmuV9Callback — вихід', 'AMD NBIO: DispatchSmuV9Callback exit'),
    0xA958: ('AMD NBIO: DispatchSmuV10Callback — вход', 'AMD NBIO: DispatchSmuV10Callback — вхід', 'AMD NBIO: DispatchSmuV10Callback entry'),
    0xA959: ('AMD NBIO: DispatchSmuV10Callback — выход', 'AMD NBIO: DispatchSmuV10Callback — вихід', 'AMD NBIO: DispatchSmuV10Callback exit'),
    0xA95A: ('AMD NBIO: AmdPcieMiscInit Event — вход', 'AMD NBIO: AmdPcieMiscInit Event — вхід', 'AMD NBIO: AmdPcieMiscInit Event entry'),
    0xA95B: ('AMD NBIO: AmdPcieMiscInit Event — выход', 'AMD NBIO: AmdPcieMiscInit Event — вихід', 'AMD NBIO: AmdPcieMiscInit Event exit'),
    0xA95C: ('AMD NBIO: NbioBaseHookReadyToBoot Event — вход', 'AMD NBIO: NbioBaseHookReadyToBoot Event — вхід', 'AMD NBIO: NbioBaseHookReadyToBoot Event entry'),
    0xA95D: ('AMD NBIO: NbioBaseHookReadyToBoot Event — выход', 'AMD NBIO: NbioBaseHookReadyToBoot Event — вихід', 'AMD NBIO: NbioBaseHookReadyToBoot Event exit'),
    0xA95E: ('AMD NBIO: NbioBaseHookPciIO Event — вход', 'AMD NBIO: NbioBaseHookPciIO Event — вхід', 'AMD NBIO: NbioBaseHookPciIO Event entry'),
    0xA95F: ('AMD NBIO: NbioBaseHookPciIO Event — выход', 'AMD NBIO: NbioBaseHookPciIO Event — вихід', 'AMD NBIO: NbioBaseHookPciIO Event exit'),
    0xA960: ('AMD NBIO: DispatchSmuV13Callback — вход', 'AMD NBIO: DispatchSmuV13Callback — вхід', 'AMD NBIO: DispatchSmuV13Callback entry'),
    0xA961: ('AMD NBIO: DispatchSmuV13Callback — выход', 'AMD NBIO: DispatchSmuV13Callback — вихід', 'AMD NBIO: DispatchSmuV13Callback exit'),
    0xA970: ('AMD NBIO: GnbEarlyInterfaceCZ — вход', 'AMD NBIO: GnbEarlyInterfaceCZ — вхід', 'AMD NBIO: GnbEarlyInterfaceCZ entry'),
    0xA971: ('AMD NBIO: GnbEarlyInterfaceCZ — выход', 'AMD NBIO: GnbEarlyInterfaceCZ — вихід', 'AMD NBIO: GnbEarlyInterfaceCZ exit'),
    0xA972: ('AMD NBIO: PcieConfigurationInit — вход', 'AMD NBIO: PcieConfigurationInit — вхід', 'AMD NBIO: PcieConfigurationInit entry'),
    0xA973: ('AMD NBIO: PcieConfigurationInit — выход', 'AMD NBIO: PcieConfigurationInit — вихід', 'AMD NBIO: PcieConfigurationInit exit'),
    0xA974: ('AMD NBIO: GnbEarlierInterfaceCZ — вход', 'AMD NBIO: GnbEarlierInterfaceCZ — вхід', 'AMD NBIO: GnbEarlierInterfaceCZ entry'),
    0xA975: ('AMD NBIO: GnbEarlierInterfaceCZ — выход', 'AMD NBIO: GnbEarlierInterfaceCZ — вихід', 'AMD NBIO: GnbEarlierInterfaceCZ exit'),
    0xA976: ('AMD NBIO: PcieEarlyInterfaceCZ — вход', 'AMD NBIO: PcieEarlyInterfaceCZ — вхід', 'AMD NBIO: PcieEarlyInterfaceCZ entry'),
    0xA977: ('AMD NBIO: PcieEarlyInterfaceCZ — выход', 'AMD NBIO: PcieEarlyInterfaceCZ — вихід', 'AMD NBIO: PcieEarlyInterfaceCZ exit'),
    0xA978: ('AMD NBIO: PciePostEarlyInterfaceCZ — вход', 'AMD NBIO: PciePostEarlyInterfaceCZ — вхід', 'AMD NBIO: PciePostEarlyInterfaceCZ entry'),
    0xA979: ('AMD NBIO: PciePostEarlyInterfaceCZ — выход', 'AMD NBIO: PciePostEarlyInterfaceCZ — вихід', 'AMD NBIO: PciePostEarlyInterfaceCZ exit'),
    0xA97A: ('AMD NBIO: GfxConfigPostInterfaceCZ — вход', 'AMD NBIO: GfxConfigPostInterfaceCZ — вхід', 'AMD NBIO: GfxConfigPostInterfaceCZ entry'),
    0xA97B: ('AMD NBIO: GfxConfigPostInterfaceCZ — выход', 'AMD NBIO: GfxConfigPostInterfaceCZ — вихід', 'AMD NBIO: GfxConfigPostInterfaceCZ exit'),
    0xA97C: ('AMD NBIO: GfxPostInterfaceCZ — вход', 'AMD NBIO: GfxPostInterfaceCZ — вхід', 'AMD NBIO: GfxPostInterfaceCZ entry'),
    0xA97D: ('AMD NBIO: GfxPostInterfaceCZ — выход', 'AMD NBIO: GfxPostInterfaceCZ — вихід', 'AMD NBIO: GfxPostInterfaceCZ exit'),
    0xA97E: ('AMD NBIO: GnbPostInterfaceCZ — вход', 'AMD NBIO: GnbPostInterfaceCZ — вхід', 'AMD NBIO: GnbPostInterfaceCZ entry'),
    0xA97F: ('AMD NBIO: GnbPostInterfaceCZ — выход', 'AMD NBIO: GnbPostInterfaceCZ — вихід', 'AMD NBIO: GnbPostInterfaceCZ exit'),
    0xA980: ('AMD NBIO: PciePostInterfaceCZ — вход', 'AMD NBIO: PciePostInterfaceCZ — вхід', 'AMD NBIO: PciePostInterfaceCZ entry'),
    0xA981: ('AMD NBIO: PciePostInterfaceCZ — выход', 'AMD NBIO: PciePostInterfaceCZ — вихід', 'AMD NBIO: PciePostInterfaceCZ exit'),
    0xA982: ('AMD NBIO: GnbEnvInterfaceCZ — вход', 'AMD NBIO: GnbEnvInterfaceCZ — вхід', 'AMD NBIO: GnbEnvInterfaceCZ entry'),
    0xA983: ('AMD NBIO: GnbEnvInterfaceCZ — выход', 'AMD NBIO: GnbEnvInterfaceCZ — вихід', 'AMD NBIO: GnbEnvInterfaceCZ exit'),
    0xA984: ('AMD NBIO: GfxConfigEnvInterface — вход', 'AMD NBIO: GfxConfigEnvInterface — вхід', 'AMD NBIO: GfxConfigEnvInterface entry'),
    0xA985: ('AMD NBIO: GfxConfigEnvInterface — выход', 'AMD NBIO: GfxConfigEnvInterface — вихід', 'AMD NBIO: GfxConfigEnvInterface exit'),
    0xA986: ('AMD NBIO: GfxEnvInterfaceCZ — вход', 'AMD NBIO: GfxEnvInterfaceCZ — вхід', 'AMD NBIO: GfxEnvInterfaceCZ entry'),
    0xA987: ('AMD NBIO: GfxEnvInterfaceCZ — выход', 'AMD NBIO: GfxEnvInterfaceCZ — вихід', 'AMD NBIO: GfxEnvInterfaceCZ exit'),
    0xA988: ('AMD NBIO: GfxMidInterfaceCZ — вход', 'AMD NBIO: GfxMidInterfaceCZ — вхід', 'AMD NBIO: GfxMidInterfaceCZ entry'),
    0xA989: ('AMD NBIO: GfxMidInterfaceCZ — выход', 'AMD NBIO: GfxMidInterfaceCZ — вихід', 'AMD NBIO: GfxMidInterfaceCZ exit'),
    0xA98A: ('AMD NBIO: GfxIntInfoTableInterfaceCZ — вход', 'AMD NBIO: GfxIntInfoTableInterfaceCZ — вхід', 'AMD NBIO: GfxIntInfoTableInterfaceCZ entry'),
    0xA98B: ('AMD NBIO: GfxIntInfoTableInterfaceCZ — выход', 'AMD NBIO: GfxIntInfoTableInterfaceCZ — вихід', 'AMD NBIO: GfxIntInfoTableInterfaceCZ exit'),
    0xA98C: ('AMD NBIO: PcieMidInterfaceCZ — вход', 'AMD NBIO: PcieMidInterfaceCZ — вхід', 'AMD NBIO: PcieMidInterfaceCZ entry'),
    0xA98D: ('AMD NBIO: PcieMidInterfaceCZ — выход', 'AMD NBIO: PcieMidInterfaceCZ — вихід', 'AMD NBIO: PcieMidInterfaceCZ exit'),
    0xA98E: ('AMD NBIO: GnbMidInterfaceCZ — вход', 'AMD NBIO: GnbMidInterfaceCZ — вхід', 'AMD NBIO: GnbMidInterfaceCZ entry'),
    0xA98F: ('AMD NBIO: GnbMidInterfaceCZ — выход', 'AMD NBIO: GnbMidInterfaceCZ — вихід', 'AMD NBIO: GnbMidInterfaceCZ exit'),
    0xA990: ('AMD NBIO: GnbSmuMidInterfaceCZ — вход', 'AMD NBIO: GnbSmuMidInterfaceCZ — вхід', 'AMD NBIO: GnbSmuMidInterfaceCZ entry'),
    0xA991: ('AMD NBIO: GnbSmuMidInterfaceCZ — выход', 'AMD NBIO: GnbSmuMidInterfaceCZ — вихід', 'AMD NBIO: GnbSmuMidInterfaceCZ exit'),
    0xA992: ('AMD NBIO: InvokeAmdInitLate — вход', 'AMD NBIO: InvokeAmdInitLate — вхід', 'AMD NBIO: InvokeAmdInitLate entry'),
    0xA993: ('AMD NBIO: InvokeAmdInitLate — выход', 'AMD NBIO: InvokeAmdInitLate — вихід', 'AMD NBIO: InvokeAmdInitLate exit'),
    0xA994: ('AMD NBIO: GnbSmuServiceRequestV8 — вход', 'AMD NBIO: GnbSmuServiceRequestV8 — вхід', 'AMD NBIO: GnbSmuServiceRequestV8 entry'),
    0xA995: ('AMD NBIO: GnbSmuServiceRequestV8 — выход', 'AMD NBIO: GnbSmuServiceRequestV8 — вихід', 'AMD NBIO: GnbSmuServiceRequestV8 exit'),
    0xA996: ('AMD NBIO: AmdNbioIoapic PEIM driver — вход', 'AMD NBIO: AmdNbioIoapic PEIM driver — вхід', 'AMD NBIO: AmdNbioIoapic PEIM driver entry'),
    0xA997: ('AMD NBIO: AmdNbioIoapic PEIM driver — выход', 'AMD NBIO: AmdNbioIoapic PEIM driver — вихід', 'AMD NBIO: AmdNbioIoapic PEIM driver exit'),
    0xAA00: ('AMD SMU: SmuMessageID', 'AMD SMU: SmuMessageID', 'AMD SMU: SmuMessageID'),
    0xABC1: ('AMD ABL: тест-пойнт ABL L0 №001', 'AMD ABL: тест-пойнт ABL L0 №001', 'AMD ABL: ABL L0 Test Point 001'),
    0xABC2: ('AMD ABL: тест-пойнт ABL L0 №002', 'AMD ABL: тест-пойнт ABL L0 №002', 'AMD ABL: ABL L0 Test Point 002'),
    0xABC3: ('AMD ABL: тест-пойнт ABL L0 №003', 'AMD ABL: тест-пойнт ABL L0 №003', 'AMD ABL: ABL L0 Test Point 003'),
    0xABC4: ('AMD ABL: тест-пойнт ABL L0 №004', 'AMD ABL: тест-пойнт ABL L0 №004', 'AMD ABL: ABL L0 Test Point 004'),
    0xABC5: ('AMD ABL: тест-пойнт ABL L0 №005', 'AMD ABL: тест-пойнт ABL L0 №005', 'AMD ABL: ABL L0 Test Point 005'),
    0xABC6: ('AMD ABL: тест-пойнт ABL L0 №006', 'AMD ABL: тест-пойнт ABL L0 №006', 'AMD ABL: ABL L0 Test Point 006'),
    0xABC7: ('AMD ABL: тест-пойнт ABL L0 №007', 'AMD ABL: тест-пойнт ABL L0 №007', 'AMD ABL: ABL L0 Test Point 007'),
    0xABC8: ('AMD ABL: тест-пойнт ABL L0 №008', 'AMD ABL: тест-пойнт ABL L0 №008', 'AMD ABL: ABL L0 Test Point 008'),
    0xABC9: ('AMD ABL: тест-пойнт ABL L0 №009', 'AMD ABL: тест-пойнт ABL L0 №009', 'AMD ABL: ABL L0 Test Point 009'),
    0xABCA: ('AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: ABL L0 Test Point 00A'),
    0xABCB: ('AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: ABL L0 Test Point 00B'),
    0xABCC: ('AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: ABL L0 Test Point 00C'),
    0xABCD: ('AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: ABL L0 Test Point 00D'),
    0xABCE: ('AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: ABL L0 Test Point 00E'),
    0xABCF: ('AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: тест-пойнт ABL L0 №00', 'AMD ABL: ABL L0 Test Point 00F'),
    0xABE1: ('AMD ABL: тест-пойнт ABL L15 №001', 'AMD ABL: тест-пойнт ABL L15 №001', 'AMD ABL: ABL L15 Test Point 001'),
    0xABE2: ('AMD ABL: тест-пойнт ABL L15 №002', 'AMD ABL: тест-пойнт ABL L15 №002', 'AMD ABL: ABL L15 Test Point 002'),
    0xABE3: ('AMD ABL: тест-пойнт ABL L15 №003', 'AMD ABL: тест-пойнт ABL L15 №003', 'AMD ABL: ABL L15 Test Point 003'),
    0xABE4: ('AMD ABL: тест-пойнт ABL L15 №004', 'AMD ABL: тест-пойнт ABL L15 №004', 'AMD ABL: ABL L15 Test Point 004'),
    0xABE5: ('AMD ABL: тест-пойнт ABL L15 №005', 'AMD ABL: тест-пойнт ABL L15 №005', 'AMD ABL: ABL L15 Test Point 005'),
    0xABE6: ('AMD ABL: тест-пойнт ABL L15 №006', 'AMD ABL: тест-пойнт ABL L15 №006', 'AMD ABL: ABL L15 Test Point 006'),
    0xABE7: ('AMD ABL: тест-пойнт ABL L15 №007', 'AMD ABL: тест-пойнт ABL L15 №007', 'AMD ABL: ABL L15 Test Point 007'),
    0xABE8: ('AMD ABL: тест-пойнт ABL L15 №008', 'AMD ABL: тест-пойнт ABL L15 №008', 'AMD ABL: ABL L15 Test Point 008'),
    0xABE9: ('AMD ABL: тест-пойнт ABL L15 №009', 'AMD ABL: тест-пойнт ABL L15 №009', 'AMD ABL: ABL L15 Test Point 009'),
    0xABEA: ('AMD ABL: тест-пойнт ABL L15 №010', 'AMD ABL: тест-пойнт ABL L15 №010', 'AMD ABL: ABL L15 Test Point 010'),
    0xABEB: ('AMD ABL: тест-пойнт ABL L15 №011', 'AMD ABL: тест-пойнт ABL L15 №011', 'AMD ABL: ABL L15 Test Point 011'),
    0xABEC: ('AMD ABL: тест-пойнт ABL L15 №012', 'AMD ABL: тест-пойнт ABL L15 №012', 'AMD ABL: ABL L15 Test Point 012'),
    0xABED: ('AMD ABL: тест-пойнт ABL L15 №013', 'AMD ABL: тест-пойнт ABL L15 №013', 'AMD ABL: ABL L15 Test Point 013'),
    0xABEE: ('AMD ABL: тест-пойнт ABL L15 №014', 'AMD ABL: тест-пойнт ABL L15 №014', 'AMD ABL: ABL L15 Test Point 014'),
    0xABEF: ('AMD ABL: тест-пойнт ABL L15 №015', 'AMD ABL: тест-пойнт ABL L15 №015', 'AMD ABL: ABL L15 Test Point 015'),
    0xABF0: ('AMD ABL: тест-пойнт ABL L15 №016', 'AMD ABL: тест-пойнт ABL L15 №016', 'AMD ABL: ABL L15 Test Point 016'),
    0xABF1: ('AMD ABL: тест-пойнт ABL L15 №017', 'AMD ABL: тест-пойнт ABL L15 №017', 'AMD ABL: ABL L15 Test Point 017'),
    0xABF2: ('AMD ABL: тест-пойнт ABL L15 №018', 'AMD ABL: тест-пойнт ABL L15 №018', 'AMD ABL: ABL L15 Test Point 018'),
    0xABF3: ('AMD ABL: тест-пойнт ABL L15 №019', 'AMD ABL: тест-пойнт ABL L15 №019', 'AMD ABL: ABL L15 Test Point 019'),
    0xABF4: ('AMD ABL: тест-пойнт ABL L15 №020', 'AMD ABL: тест-пойнт ABL L15 №020', 'AMD ABL: ABL L15 Test Point 020'),
    0xAC10: ('AMD CCX: IDS IDS_HOOK_CCX_AFTER_AP_LAUNC H', 'AMD CCX: IDS IDS_HOOK_CCX_AFTER_AP_LAUNC H', 'AMD CCX: IDS IDS_HOOK_CCX_AFTER_AP_LAUNC H'),
    0xAC50: ('AMD CCX: PEI — вход', 'AMD CCX: PEI — вхід', 'AMD CCX: PEI entry'),
    0xAC51: ('AMD CCX: downcore — вход', 'AMD CCX: downcore — вхід', 'AMD CCX: downcore entry'),
    0xAC55: ('AMD CCX: DXE — вход', 'AMD CCX: DXE — вхід', 'AMD CCX: DXE entry'),
    0xAC56: ('AMD CCX: MP service callback — вход', 'AMD CCX: MP service callback — вхід', 'AMD CCX: MP service callback entry'),
    0xAC57: ('AMD CCX: Read To Boot callback — вход', 'AMD CCX: Read To Boot callback — вхід', 'AMD CCX: Read To Boot callback entry'),
    0xAC58: ('AMD CCX: oc service callback — вход', 'AMD CCX: oc service callback — вхід', 'AMD CCX: oc service callback entry'),
    0xAC5D: ('AMD CCX: SMM — вход', 'AMD CCX: SMM — вхід', 'AMD CCX: SMM entry'),
    0xAC70: ('AMD CCX: запуск ядер (AP) для S3', 'AMD CCX: запуск ядер (AP) для S3', 'AMD CCX: PEI start to launch APs for S3'),
    0xAC71: ('AMD CCX: PEI end of launching APs for S3', 'AMD CCX: PEI end of launching APs for S3', 'AMD CCX: PEI end of launching APs for S3'),
    0xAC90: ('AMD CCX: start to launch AP', 'AMD CCX: start to launch AP', 'AMD CCX: start to launch AP'),
    0xAC91: ('AMD CCX: launch AP is ended', 'AMD CCX: launch AP is ended', 'AMD CCX: launch AP is ended'),
    0xAC92: ('AMD CCX: launch AP abort', 'AMD CCX: launch AP abort', 'AMD CCX: launch AP abort'),
    0xAC93: ('AMD CCX: MP service abort', 'AMD CCX: MP service abort', 'AMD CCX: MP service abort'),
    0xAC94: ('AMD CCX: cac weights', 'AMD CCX: cac weights', 'AMD CCX: cac weights'),
    0xAC95: ('AMD CCX: before install CcxDone', 'AMD CCX: before install CcxDone', 'AMD CCX: before install CcxDone'),
    0xAC96: ('AMD CCX: after install CcxDone', 'AMD CCX: after install CcxDone', 'AMD CCX: after install CcxDone'),
    0xAC97: ('AMD CCX: loaded microcode', 'AMD CCX: loaded microcode', 'AMD CCX: loaded microcode'),
    0xAC98: ('AMD CCX: creating AP restore region', 'AMD CCX: creating AP restore region', 'AMD CCX: creating AP restore region'),
    0xAC99: ('AMD CCX: wait for ap sync flag', 'AMD CCX: wait for ap sync flag', 'AMD CCX: wait for ap sync flag'),
    0xACA0: ('AMD CCX: entering AP launchtread', 'AMD CCX: entering AP launchtread', 'AMD CCX: entering AP launchtread'),
    0xACA1: ('AMD CCX: writing to thread enable register', 'AMD CCX: writing to thread enable register', 'AMD CCX: writing to thread enable register'),
    0xACA2: ('AMD CCX: finish starting all threads', 'AMD CCX: finish starting all threads', 'AMD CCX: finish starting all threads'),
    0xACE0: ('AMD CCX: PEI — выход', 'AMD CCX: PEI — вихід', 'AMD CCX: PEI exit'),
    0xACE1: ('AMD CCX: downcore — выход', 'AMD CCX: downcore — вихід', 'AMD CCX: downcore exit'),
    0xACE5: ('AMD CCX: DXE — выход', 'AMD CCX: DXE — вихід', 'AMD CCX: DXE exit'),
    0xACE6: ('AMD CCX: MP service callback — выход', 'AMD CCX: MP service callback — вихід', 'AMD CCX: MP service callback exit'),
    0xACE7: ('AMD CCX: Read To Boot callback — выход', 'AMD CCX: Read To Boot callback — вихід', 'AMD CCX: Read To Boot callback exit'),
    0xACE8: ('AMD CCX: OC service callback — выход', 'AMD CCX: OC service callback — вихід', 'AMD CCX: OC service callback exit'),
    0xACED: ('AMD CCX: SMM exit Module', 'AMD CCX: SMM exit Module', 'AMD CCX: SMM exit Module'),
    0xAD50: ('AMD DF: PEI — вход', 'AMD DF: PEI — вхід', 'AMD DF: PEI entry'),
    0xAD55: ('AMD DF: DXE — вход', 'AMD DF: DXE — вхід', 'AMD DF: DXE entry'),
    0xAD56: ('AMD DF: Ready to Boot — вход', 'AMD DF: Ready to Boot — вхід', 'AMD DF: Ready to Boot entry'),
    0xAD57: ('AMD DF: NbioSmuServicesPpiCallback — вход', 'AMD DF: NbioSmuServicesPpiCallback — вхід', 'AMD DF: NbioSmuServicesPpiCallback entry'),
    0xAD58: ('AMD DF: NbioSmuServicesProtocolCallbackentry', 'AMD DF: NbioSmuServicesProtocolCallbackentry', 'AMD DF: NbioSmuServicesProtocolCallbackentry'),
    0xAD59: ('AMD DF: SMM — вход', 'AMD DF: SMM — вхід', 'AMD DF: SMM entry'),
    0xAD60: ('AMD DF: FabricPciEnumerationCompleteCallBack — вход', 'AMD DF: FabricPciEnumerationCompleteCallBack — вхід', 'AMD DF: FabricPciEnumerationCompleteCallBack entry'),
    0xADE0: ('AMD DF: PEI — выход', 'AMD DF: PEI — вихід', 'AMD DF: PEI exit'),
    0xADE5: ('AMD DF: DXE exit ToDfReadyToBootExit', 'AMD DF: DXE exit ToDfReadyToBootExit', 'AMD DF: DXE exit ToDfReadyToBootExit'),
    0xADE6: ('AMD DF: Ready to Boot — выход', 'AMD DF: Ready to Boot — вихід', 'AMD DF: Ready to Boot exit'),
    0xADE7: ('AMD DF: NbioSmuServicesPpiCallback — выход', 'AMD DF: NbioSmuServicesPpiCallback — вихід', 'AMD DF: NbioSmuServicesPpiCallback exit'),
    0xADE8: ('AMD DF: NbioSmuServicesProtocolCallback — выход', 'AMD DF: NbioSmuServicesProtocolCallback — вихід', 'AMD DF: NbioSmuServicesProtocolCallback exit'),
    0xADE9: ('AMD DF: SMM — выход', 'AMD DF: SMM — вихід', 'AMD DF: SMM exit'),
    0xADEA: ('AMD DF: FabricPciEnumerationCompleteCallBack — выход', 'AMD DF: FabricPciEnumerationCompleteCallBack — вихід', 'AMD DF: FabricPciEnumerationCompleteCallBack exit'),
    0xAF01: ('AMD FCH: InitReset dispatch point', 'AMD FCH: InitReset dispatch point', 'AMD FCH: InitReset dispatch point'),
    0xAF06: ('AMD FCH: InitEnv dispatch point', 'AMD FCH: InitEnv dispatch point', 'AMD FCH: InitEnv dispatch point'),
    0xAF07: ('AMD FCH: InitMid dispatch point', 'AMD FCH: InitMid dispatch point', 'AMD FCH: InitMid dispatch point'),
    0xAF08: ('AMD FCH: InitLate dispatch point', 'AMD FCH: InitLate dispatch point', 'AMD FCH: InitLate dispatch point'),
    0xAF0B: ('AMD FCH: InitS3Early dispatch point', 'AMD FCH: InitS3Early dispatch point', 'AMD FCH: InitS3Early dispatch point'),
    0xAF0C: ('AMD FCH: InitS3Late dispatch point', 'AMD FCH: InitS3Late dispatch point', 'AMD FCH: InitS3Late dispatch point'),
    0xAF0D: ('AMD FCH: InitS3Early dispatch finished', 'AMD FCH: InitS3Early dispatch finished', 'AMD FCH: InitS3Early dispatch finished'),
    0xAF0E: ('AMD FCH: InitS3Late dispatch finished', 'AMD FCH: InitS3Late dispatch finished', 'AMD FCH: InitS3Late dispatch finished'),
    0xAF10: ('AMD FCH: Pei — вход', 'AMD FCH: Pei — вхід', 'AMD FCH: Pei Entry'),
    0xAF11: ('AMD FCH: Pei — выход', 'AMD FCH: Pei — вихід', 'AMD FCH: Pei Exit'),
    0xAF12: ('AMD FCH: MultiFch Pei — вход', 'AMD FCH: MultiFch Pei — вхід', 'AMD FCH: MultiFch Pei Entry'),
    0xAF13: ('AMD FCH: MultiFch Pei — выход', 'AMD FCH: MultiFch Pei — вихід', 'AMD FCH: MultiFch Pei Exit'),
    0xAF14: ('AMD FCH: Dxe — вход', 'AMD FCH: Dxe — вхід', 'AMD FCH: Dxe Entry'),
    0xAF15: ('AMD FCH: выход DXE', 'AMD FCH: вихід DXE', 'AMD FCH: DXE exit'),
    0xAF16: ('AMD FCH: MultiFch Dxe — вход', 'AMD FCH: MultiFch Dxe — вхід', 'AMD FCH: MultiFch Dxe Entry'),
    0xAF17: ('AMD FCH: MultiFch Dxe — выход', 'AMD FCH: MultiFch Dxe — вихід', 'AMD FCH: MultiFch Dxe Exit'),
    0xAF18: ('AMD FCH: Smm — вход', 'AMD FCH: Smm — вхід', 'AMD FCH: Smm Entry'),
    0xAF19: ('AMD FCH: Smm — выход', 'AMD FCH: Smm — вихід', 'AMD FCH: Smm Exit'),
    0xAF20: ('AMD FCH: Smm Dispatcher — вход', 'AMD FCH: Smm Dispatcher — вхід', 'AMD FCH: Smm Dispatcher Entry'),
    0xAF21: ('AMD FCH: Smm Dispatcher — выход', 'AMD FCH: Smm Dispatcher — вихід', 'AMD FCH: Smm Dispatcher Exit'),
    0xAF40: ('AMD FCH: InitReset HwAcpi', 'AMD FCH: InitReset HwAcpi', 'AMD FCH: InitReset HwAcpi'),
    0xAF41: ('AMD FCH: InitReset AB Link', 'AMD FCH: InitReset AB Link', 'AMD FCH: InitReset AB Link'),
    0xAF42: ('AMD FCH: InitReset LPC', 'AMD FCH: InitReset LPC', 'AMD FCH: InitReset LPC'),
    0xAF43: ('AMD FCH: InitReset SPI', 'AMD FCH: InitReset SPI', 'AMD FCH: InitReset SPI'),
    0xAF44: ('AMD FCH: InitReset eSPI', 'AMD FCH: InitReset eSPI', 'AMD FCH: InitReset eSPI'),
    0xAF45: ('AMD FCH: InitReset SD', 'AMD FCH: InitReset SD', 'AMD FCH: InitReset SD'),
    0xAF46: ('AMD FCH: InitReset eMMC', 'AMD FCH: InitReset eMMC', 'AMD FCH: InitReset eMMC'),
    0xAF47: ('AMD FCH: InitReset SATA', 'AMD FCH: InitReset SATA', 'AMD FCH: InitReset SATA'),
    0xAF48: ('AMD FCH: InitReset USB', 'AMD FCH: InitReset USB', 'AMD FCH: InitReset USB'),
    0xAF49: ('AMD FCH: InitReset xGbE', 'AMD FCH: InitReset xGbE', 'AMD FCH: InitReset xGbE'),
    0xAF4A: ('AMD FCH: InitReset USB Ready', 'AMD FCH: InitReset USB Ready', 'AMD FCH: InitReset USB Ready'),
    0xAF4B: ('AMD FCH: InitReset USB4 Ready', 'AMD FCH: InitReset USB4 Ready', 'AMD FCH: InitReset USB4 Ready'),
    0xAF4E: ('AMD FCH: InitReset USB4', 'AMD FCH: InitReset USB4', 'AMD FCH: InitReset USB4'),
    0xAF4F: ('AMD FCH: InitReset HwAcpiP', 'AMD FCH: InitReset HwAcpiP', 'AMD FCH: InitReset HwAcpiP'),
    0xAF50: ('AMD FCH: InitEnv HwAcpi', 'AMD FCH: InitEnv HwAcpi', 'AMD FCH: InitEnv HwAcpi'),
    0xAF51: ('AMD FCH: InitEnv AB Link', 'AMD FCH: InitEnv AB Link', 'AMD FCH: InitEnv AB Link'),
    0xAF52: ('AMD FCH: InitEnv LPC', 'AMD FCH: InitEnv LPC', 'AMD FCH: InitEnv LPC'),
    0xAF53: ('AMD FCH: InitEnv SPI', 'AMD FCH: InitEnv SPI', 'AMD FCH: InitEnv SPI'),
    0xAF54: ('AMD FCH: InitEnv eSPI', 'AMD FCH: InitEnv eSPI', 'AMD FCH: InitEnv eSPI'),
    0xAF55: ('AMD FCH: InitEnv SD', 'AMD FCH: InitEnv SD', 'AMD FCH: InitEnv SD'),
    0xAF56: ('AMD FCH: InitEnv eMMC', 'AMD FCH: InitEnv eMMC', 'AMD FCH: InitEnv eMMC'),
    0xAF57: ('AMD FCH: InitEnv SATA', 'AMD FCH: InitEnv SATA', 'AMD FCH: InitEnv SATA'),
    0xAF58: ('AMD FCH: InitEnv USB', 'AMD FCH: InitEnv USB', 'AMD FCH: InitEnv USB'),
    0xAF59: ('AMD FCH: InitEnv xGbE', 'AMD FCH: InitEnv xGbE', 'AMD FCH: InitEnv xGbE'),
    0xAF5E: ('AMD FCH: InitEnv USB4', 'AMD FCH: InitEnv USB4', 'AMD FCH: InitEnv USB4'),
    0xAF5F: ('AMD FCH: InitEnv HwAcpiP', 'AMD FCH: InitEnv HwAcpiP', 'AMD FCH: InitEnv HwAcpiP'),
    0xAF60: ('AMD FCH: InitMid HwAcpi', 'AMD FCH: InitMid HwAcpi', 'AMD FCH: InitMid HwAcpi'),
    0xAF61: ('AMD FCH: InitMid AB Link', 'AMD FCH: InitMid AB Link', 'AMD FCH: InitMid AB Link'),
    0xAF62: ('AMD FCH: InitMid LPC', 'AMD FCH: InitMid LPC', 'AMD FCH: InitMid LPC'),
    0xAF63: ('AMD FCH: InitMid SPI', 'AMD FCH: InitMid SPI', 'AMD FCH: InitMid SPI'),
    0xAF64: ('AMD FCH: InitMid eSPI', 'AMD FCH: InitMid eSPI', 'AMD FCH: InitMid eSPI'),
    0xAF65: ('AMD FCH: InitMid SD', 'AMD FCH: InitMid SD', 'AMD FCH: InitMid SD'),
    0xAF66: ('AMD FCH: InitMid eMMC', 'AMD FCH: InitMid eMMC', 'AMD FCH: InitMid eMMC'),
    0xAF67: ('AMD FCH: InitMid SATA', 'AMD FCH: InitMid SATA', 'AMD FCH: InitMid SATA'),
    0xAF68: ('AMD FCH: InitMid USB', 'AMD FCH: InitMid USB', 'AMD FCH: InitMid USB'),
    0xAF69: ('AMD FCH: InitMid xGbE', 'AMD FCH: InitMid xGbE', 'AMD FCH: InitMid xGbE'),
    0xAF6E: ('AMD FCH: InitMid USB4', 'AMD FCH: InitMid USB4', 'AMD FCH: InitMid USB4'),
    0xAF70: ('AMD FCH: InitLate HwAcpi', 'AMD FCH: InitLate HwAcpi', 'AMD FCH: InitLate HwAcpi'),
    0xAF71: ('AMD FCH: InitLate AB Link', 'AMD FCH: InitLate AB Link', 'AMD FCH: InitLate AB Link'),
    0xAF72: ('AMD FCH: InitLate LPC', 'AMD FCH: InitLate LPC', 'AMD FCH: InitLate LPC'),
    0xAF73: ('AMD FCH: InitLate SPI', 'AMD FCH: InitLate SPI', 'AMD FCH: InitLate SPI'),
    0xAF74: ('AMD FCH: InitLate eSPI', 'AMD FCH: InitLate eSPI', 'AMD FCH: InitLate eSPI'),
    0xAF75: ('AMD FCH: InitLate SD', 'AMD FCH: InitLate SD', 'AMD FCH: InitLate SD'),
    0xAF76: ('AMD FCH: InitLate eMMC', 'AMD FCH: InitLate eMMC', 'AMD FCH: InitLate eMMC'),
    0xAF77: ('AMD FCH: InitLate SATA', 'AMD FCH: InitLate SATA', 'AMD FCH: InitLate SATA'),
    0xAF78: ('AMD FCH: InitLate USB', 'AMD FCH: InitLate USB', 'AMD FCH: InitLate USB'),
    0xAF79: ('AMD FCH: InitLate xGbE', 'AMD FCH: InitLate xGbE', 'AMD FCH: InitLate xGbE'),
    0xAF7A: ('AMD FCH: PT load FW — вход', 'AMD FCH: PT load FW — вхід', 'AMD FCH: PT load FW Entry'),
    0xAF7B: ('AMD FCH: PT load FW — выход', 'AMD FCH: PT load FW — вихід', 'AMD FCH: PT load FW Exit'),
    0xAF7C: ('AMD FCH: PT_Plus load FW — вход', 'AMD FCH: PT_Plus load FW — вхід', 'AMD FCH: PT_Plus load FW Entry'),
    0xAF7D: ('AMD FCH: PT_Plus load FW — выход', 'AMD FCH: PT_Plus load FW — вихід', 'AMD FCH: PT_Plus load FW Exit'),
    0xAF7E: ('AMD FCH: InitLate USB4', 'AMD FCH: InitLate USB4', 'AMD FCH: InitLate USB4'),
    0xAF7F: ('AMD FCH: PT Start to load FW', 'AMD FCH: PT Start to load FW', 'AMD FCH: PT Start to load FW'),
    0xAF80: ('AMD FCH: Device Enter D x Status 0xB000AFxx [4:0]:device ID; [6:5] 0:D0 3:D3; [7]', 'AMD FCH: Device Enter D x Status 0xB000AFxx [4:0]:device ID; [6:5] 0:D0 3:D3; [7]', 'AMD FCH: Device Enter D x Status 0xB000AFxx [4:0]:device ID; [6:5] 0:D0 3:D3; [7]'),
    0xAF81: ('AMD FCH: PT load FW Delay 1 sec', 'AMD FCH: PT load FW Delay 1 sec', 'AMD FCH: PT load FW Delay 1 sec'),
    0xAF82: ('AMD FCH: PT load FW Delay 2 sec', 'AMD FCH: PT load FW Delay 2 sec', 'AMD FCH: PT load FW Delay 2 sec'),
    0xAF83: ('AMD FCH: PT load FW Delay 3 sec', 'AMD FCH: PT load FW Delay 3 sec', 'AMD FCH: PT load FW Delay 3 sec'),
    0xAF84: ('AMD FCH: PT load FW Delay 4 sec', 'AMD FCH: PT load FW Delay 4 sec', 'AMD FCH: PT load FW Delay 4 sec'),
    0xAF85: ('AMD FCH: PT load FW Delay 5 sec', 'AMD FCH: PT load FW Delay 5 sec', 'AMD FCH: PT load FW Delay 5 sec'),
    0xAF86: ('AMD FCH: PT load FW Delay 6 sec', 'AMD FCH: PT load FW Delay 6 sec', 'AMD FCH: PT load FW Delay 6 sec'),
    0xAF87: ('AMD FCH: PT load FW Delay 7 sec', 'AMD FCH: PT load FW Delay 7 sec', 'AMD FCH: PT load FW Delay 7 sec'),
    0xAF88: ('AMD FCH: PT load FW Delay 8 sec', 'AMD FCH: PT load FW Delay 8 sec', 'AMD FCH: PT load FW Delay 8 sec'),
    0xAF89: ('AMD FCH: PT load FW Delay 9 sec', 'AMD FCH: PT load FW Delay 9 sec', 'AMD FCH: PT load FW Delay 9 sec'),
    0xAF8A: ('AMD FCH: PT load FW Delay 10 sec', 'AMD FCH: PT load FW Delay 10 sec', 'AMD FCH: PT load FW Delay 10 sec'),
    0xAF8B: ('AMD FCH: Secondary PT Start to load FW', 'AMD FCH: Secondary PT Start to load FW', 'AMD FCH: Secondary PT Start to load FW'),
    0xAFB0: ('AMD FCH: Bixby Pei — вход', 'AMD FCH: Bixby Pei — вхід', 'AMD FCH: Bixby Pei Entry'),
    0xAFB1: ('AMD FCH: Bixby Pei — выход', 'AMD FCH: Bixby Pei — вихід', 'AMD FCH: Bixby Pei Exit'),
    0xAFB2: ('AMD FCH: Bixby Dxe — вход', 'AMD FCH: Bixby Dxe — вхід', 'AMD FCH: Bixby Dxe Entry'),
    0xAFB3: ('AMD FCH: Bixby Dxe — выход', 'AMD FCH: Bixby Dxe — вихід', 'AMD FCH: Bixby Dxe Exit'),
    0xAFB4: ('AMD FCH: Bixby Smm — вход', 'AMD FCH: Bixby Smm — вхід', 'AMD FCH: Bixby Smm Entry'),
    0xAFB5: ('AMD FCH: Bixby Smm — выход', 'AMD FCH: Bixby Smm — вихід', 'AMD FCH: Bixby Smm Exit'),
    0xAFB6: ('AMD FCH: Bixby InitReset dispatch point', 'AMD FCH: Bixby InitReset dispatch point', 'AMD FCH: Bixby InitReset dispatch point'),
    0xAFB7: ('AMD FCH: Bixby InitMid dispatch point', 'AMD FCH: Bixby InitMid dispatch point', 'AMD FCH: Bixby InitMid dispatch point'),
    0xAFB8: ('AMD FCH: Bixby InitEnv dispatch point', 'AMD FCH: Bixby InitEnv dispatch point', 'AMD FCH: Bixby InitEnv dispatch point'),
    0xAFB9: ('AMD FCH: Bixby InitLate dispatch point', 'AMD FCH: Bixby InitLate dispatch point', 'AMD FCH: Bixby InitLate dispatch point'),
    0xAFBA: ('AMD FCH: Bixby InitS3Early dispatch point', 'AMD FCH: Bixby InitS3Early dispatch point', 'AMD FCH: Bixby InitS3Early dispatch point'),
    0xAFBB: ('AMD FCH: Bixby InitS3Late dispatch point', 'AMD FCH: Bixby InitS3Late dispatch point', 'AMD FCH: Bixby InitS3Late dispatch point'),
    0xAFBC: ('AMD FCH: Bixby InitS3Early dispatch finished', 'AMD FCH: Bixby InitS3Early dispatch finished', 'AMD FCH: Bixby InitS3Early dispatch finished'),
    0xAFBD: ('AMD FCH: Bixby InitS3Late dispatch finished', 'AMD FCH: Bixby InitS3Late dispatch finished', 'AMD FCH: Bixby InitS3Late dispatch finished'),
    0xAFBE: ('AMD FCH: Bixby InitReset SATA — вход', 'AMD FCH: Bixby InitReset SATA — вхід', 'AMD FCH: Bixby InitReset SATA Entry'),
    0xAFBF: ('AMD FCH: Bixby InitReset SATA — выход', 'AMD FCH: Bixby InitReset SATA — вихід', 'AMD FCH: Bixby InitReset SATA Exit'),
    0xAFC0: ('AMD FCH: Bixby InitMid SATA — вход', 'AMD FCH: Bixby InitMid SATA — вхід', 'AMD FCH: Bixby InitMid SATA Entry'),
    0xAFC1: ('AMD FCH: Bixby InitMid SATA — выход', 'AMD FCH: Bixby InitMid SATA — вихід', 'AMD FCH: Bixby InitMid SATA Exit'),
    0xAFC2: ('AMD FCH: Bixby InitEnv SATA — вход', 'AMD FCH: Bixby InitEnv SATA — вхід', 'AMD FCH: Bixby InitEnv SATA Entry'),
    0xAFC3: ('AMD FCH: Bixby InitEnv SATA — выход', 'AMD FCH: Bixby InitEnv SATA — вихід', 'AMD FCH: Bixby InitEnv SATA Exit'),
    0xAFC4: ('AMD FCH: Bixby InitLate SATA — вход', 'AMD FCH: Bixby InitLate SATA — вхід', 'AMD FCH: Bixby InitLate SATA Entry'),
    0xAFC5: ('AMD FCH: Bixby InitLate SATA — выход', 'AMD FCH: Bixby InitLate SATA — вихід', 'AMD FCH: Bixby InitLate SATA Exit'),
    0xAFC6: ('AMD FCH: Bixby InitReset USB — вход', 'AMD FCH: Bixby InitReset USB — вхід', 'AMD FCH: Bixby InitReset USB Entry'),
    0xAFC7: ('AMD FCH: Bixby InitReset USB — выход', 'AMD FCH: Bixby InitReset USB — вихід', 'AMD FCH: Bixby InitReset USB Exit'),
    0xAFC8: ('AMD FCH: Bixby InitMid USB — вход', 'AMD FCH: Bixby InitMid USB — вхід', 'AMD FCH: Bixby InitMid USB Entry'),
    0xAFC9: ('AMD FCH: Bixby InitMid USB — выход', 'AMD FCH: Bixby InitMid USB — вихід', 'AMD FCH: Bixby InitMid USB Exit'),
    0xAFCA: ('AMD FCH: Bixby InitEnv USB — вход', 'AMD FCH: Bixby InitEnv USB — вхід', 'AMD FCH: Bixby InitEnv USB Entry'),
    0xAFCB: ('AMD FCH: Bixby InitEnv USB — выход', 'AMD FCH: Bixby InitEnv USB — вихід', 'AMD FCH: Bixby InitEnv USB Exit'),
    0xAFCC: ('AMD FCH: Bixby InitLate USB — вход', 'AMD FCH: Bixby InitLate USB — вхід', 'AMD FCH: Bixby InitLate USB Entry'),
    0xAFCD: ('AMD FCH: Bixby InitLate USB — выход', 'AMD FCH: Bixby InitLate USB — вихід', 'AMD FCH: Bixby InitLate USB Exit'),
    0xAFCE: ('AMD FCH: Bixby InitEnv HwAcpiP', 'AMD FCH: Bixby InitEnv HwAcpiP', 'AMD FCH: Bixby InitEnv HwAcpiP'),
    0xAFCF: ('AMD FCH: Bixby InitReset HwAcpiP', 'AMD FCH: Bixby InitReset HwAcpiP', 'AMD FCH: Bixby InitReset HwAcpiP'),
    0xAFFF: ('AMD FCH: End of TP range for FCH', 'AMD FCH: End of TP range for FCH', 'AMD FCH: End of TP range for FCH'),
    0xB1C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 1 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 1 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 1 Warning'),
    0xB2C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 2 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 2 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 2 Warning'),
    0xB3C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 3 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 3 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 3 Warning'),
    0xB4C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 4 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 4 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 4 Warning'),
    0xB5C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 5 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 5 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 5 Warning'),
    0xB6C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 6 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 6 Warning', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 6 Warning'),
    0xBAAC: ('AMD ABL: Memory Overclock RRW Text', 'AMD ABL: Memory Overclock RRW Text', 'AMD ABL: Memory Overclock RRW Text'),
    0xE000: ('AMD ABL: Entry used for range testing for @b Processor related TPs', 'AMD ABL: Entry used for range testing for @b Processor related TPs', 'AMD ABL: Entry used for range testing for @b Processor related TPs'),
    0xE001: ('AMD ABL: структуры памяти', "AMD ABL: структури пам'яті", 'AMD ABL: memory structures'),
    0xE002: ('AMD ABL: SPD: обработка данных', 'AMD ABL: SPD: обробка даних', 'AMD ABL: SPD data processing'),
    0xE003: ('AMD ABL: конфигурация памяти, фаза 1', "AMD ABL: конфігурація пам'яті, фаза 1", 'AMD ABL: memory configuration, phase 1'),
    0xE004: ('AMD ABL: DRAM initialization', 'AMD ABL: DRAM initialization', 'AMD ABL: DRAM initialization'),
    0xE005: ('AMD ABL: проверка SPD', 'AMD ABL: перевірка SPD', 'AMD ABL: SPD checking'),
    0xE006: ('AMD ABL: ProcMemModeChecking', 'AMD ABL: ProcMemModeChecking', 'AMD ABL: ProcMemModeChecking'),
    0xE007: ('AMD ABL: Speed and TCL configuration', 'AMD ABL: Speed and TCL configuration', 'AMD ABL: Speed and TCL configuration'),
    0xE008: ('AMD ABL: ProcMemSpdTiming', 'AMD ABL: ProcMemSpdTiming', 'AMD ABL: ProcMemSpdTiming'),
    0xE009: ('AMD ABL: ProcMemDramMapping', 'AMD ABL: ProcMemDramMapping', 'AMD ABL: ProcMemDramMapping'),
    0xE00A: ('AMD ABL: ProcMemPlatformSpecificConfig', 'AMD ABL: ProcMemPlatformSpecificConfig', 'AMD ABL: ProcMemPlatformSpecificConfig'),
    0xE00B: ('AMD ABL: ProcMemPhyCompensation', 'AMD ABL: ProcMemPhyCompensation', 'AMD ABL: ProcMemPhyCompensation'),
    0xE00C: ('AMD ABL: ProcMemStartDcts', 'AMD ABL: ProcMemStartDcts', 'AMD ABL: ProcMemStartDcts'),
    0xE00D: ('AMD ABL: ProcMemBeforeDramInit (Public interface)', 'AMD ABL: ProcMemBeforeDramInit (Public interface)', 'AMD ABL: ProcMemBeforeDramInit (Public interface)'),
    0xE00E: ('AMD ABL: ProcMemPhyFenceTraining', 'AMD ABL: ProcMemPhyFenceTraining', 'AMD ABL: ProcMemPhyFenceTraining'),
    0xE00F: ('AMD ABL: ProcMemSynchronizeDcts', 'AMD ABL: ProcMemSynchronizeDcts', 'AMD ABL: ProcMemSynchronizeDcts'),
    0xE010: ('AMD ABL: ProcMemSystemMemory Mapping', 'AMD ABL: ProcMemSystemMemory Mapping', 'AMD ABL: ProcMemSystemMemory Mapping'),
    0xE011: ('AMD ABL: ProcMemMtrrConfiguration', 'AMD ABL: ProcMemMtrrConfiguration', 'AMD ABL: ProcMemMtrrConfiguration'),
    0xE012: ('AMD ABL: ProcMemDramTraining', 'AMD ABL: ProcMemDramTraining', 'AMD ABL: ProcMemDramTraining'),
    0xE013: ('AMD ABL: ProcMemBefore AnyTraining(Publicinterface)', 'AMD ABL: ProcMemBefore AnyTraining(Publicinterface)', 'AMD ABL: ProcMemBefore AnyTraining(Publicinterface)'),
    0xE014: ('AMD ABL: PMU, до загрузки прошивки (тренировка)', 'AMD ABL: PMU, до завантаження прошивки (тренування)', 'AMD ABL: PMU, before firmware load (training)'),
    0xE015: ('AMD ABL: PMU, после загрузки прошивки', 'AMD ABL: PMU, після завантаження прошивки', 'AMD ABL: PMU, after firmware load'),
    0xE016: ('AMD ABL: ABL Mem - PMU Populate SRAM Timing', 'AMD ABL: ABL Mem - PMU Populate SRAM Timing', 'AMD ABL: ABL Mem - PMU Populate SRAM Timing'),
    0xE017: ('AMD ABL: ABL Mem - PMU Populate SRAM Config', 'AMD ABL: ABL Mem - PMU Populate SRAM Config', 'AMD ABL: ABL Mem - PMU Populate SRAM Config'),
    0xE018: ('AMD ABL: ABL Mem - PMU Write SRAM Msg Block', 'AMD ABL: ABL Mem - PMU Write SRAM Msg Block', 'AMD ABL: ABL Mem - PMU Write SRAM Msg Block'),
    0xE019: ('AMD ABL: ABL Mem - Wait for Phy Cal Complete', 'AMD ABL: ABL Mem - Wait for Phy Cal Complete', 'AMD ABL: ABL Mem - Wait for Phy Cal Complete'),
    0xE01A: ('AMD ABL: ABL Mem - Phy Cal Complete', 'AMD ABL: ABL Mem - Phy Cal Complete', 'AMD ABL: ABL Mem - Phy Cal Complete'),
    0xE01B: ('AMD ABL: ABL Mem - PMU Start', 'AMD ABL: ABL Mem - PMU Start', 'AMD ABL: ABL Mem - PMU Start'),
    0xE01C: ('AMD ABL: ABL Mem - PMU Started', 'AMD ABL: ABL Mem - PMU Started', 'AMD ABL: ABL Mem - PMU Started'),
    0xE01D: ('AMD ABL: ABL Mem - PMU Waiting for Complete', 'AMD ABL: ABL Mem - PMU Waiting for Complete', 'AMD ABL: ABL Mem - PMU Waiting for Complete'),
    0xE01E: ('AMD ABL: ABL Mem - PMU Stage Dec Init', 'AMD ABL: ABL Mem - PMU Stage Dec Init', 'AMD ABL: ABL Mem - PMU Stage Dec Init'),
    0xE01F: ('AMD ABL: ABL Mem - PMU Stage Training Wr Lvl', 'AMD ABL: ABL Mem - PMU Stage Training Wr Lvl', 'AMD ABL: ABL Mem - PMU Stage Training Wr Lvl'),
    0xE020: ('AMD ABL: ABL Mem - PMU Stage Training Rx En', 'AMD ABL: ABL Mem - PMU Stage Training Rx En', 'AMD ABL: ABL Mem - PMU Stage Training Rx En'),
    0xE021: ('AMD ABL: ABL Mem - PMU Stage Training Rd Dqs', 'AMD ABL: ABL Mem - PMU Stage Training Rd Dqs', 'AMD ABL: ABL Mem - PMU Stage Training Rd Dqs'),
    0xE022: ('AMD ABL: ABL Mem - PMU Stage Traning Rd 2D', 'AMD ABL: ABL Mem - PMU Stage Traning Rd 2D', 'AMD ABL: ABL Mem - PMU Stage Traning Rd 2D'),
    0xE023: ('AMD ABL: ABL Mem - PMU Stage Training Wr 2D', 'AMD ABL: ABL Mem - PMU Stage Training Wr 2D', 'AMD ABL: ABL Mem - PMU Stage Training Wr 2D'),
    0xE024: ('AMD ABL: ABL Mem - PMU Queue Empty', 'AMD ABL: ABL Mem - PMU Queue Empty', 'AMD ABL: ABL Mem - PMU Queue Empty'),
    0xE025: ('AMD ABL: ABL Mem - PMU US message Start', 'AMD ABL: ABL Mem - PMU US message Start', 'AMD ABL: ABL Mem - PMU US message Start'),
    0xE026: ('AMD ABL: ABL Mem - PMU US message End', 'AMD ABL: ABL Mem - PMU US message End', 'AMD ABL: ABL Mem - PMU US message End'),
    0xE027: ('AMD ABL: ABL Mem - PMU Complete', 'AMD ABL: ABL Mem - PMU Complete', 'AMD ABL: ABL Mem - PMU Complete'),
    0xE028: ('AMD ABL: ABL Mem - PMU - After PMU Training', 'AMD ABL: ABL Mem - PMU - After PMU Training', 'AMD ABL: ABL Mem - PMU - After PMU Training'),
    0xE029: ('AMD ABL: ABL Mem - PMU - Before Disable PMU', 'AMD ABL: ABL Mem - PMU - Before Disable PMU', 'AMD ABL: ABL Mem - PMU - Before Disable PMU'),
    0xE02A: ('AMD ABL: ABL Mem - Transmit Dqs Training', 'AMD ABL: ABL Mem - Transmit Dqs Training', 'AMD ABL: ABL Mem - Transmit Dqs Training'),
    0xE02B: ('AMD ABL: ABL Mem - Start write sweep', 'AMD ABL: ABL Mem - Start write sweep', 'AMD ABL: ABL Mem - Start write sweep'),
    0xE02C: ('AMD ABL: ABL Mem - Set Transmit DQ delay', 'AMD ABL: ABL Mem - Set Transmit DQ delay', 'AMD ABL: ABL Mem - Set Transmit DQ delay'),
    0xE02D: ('AMD ABL: ABL Mem - Write test pattern', 'AMD ABL: ABL Mem - Write test pattern', 'AMD ABL: ABL Mem - Write test pattern'),
    0xE02E: ('AMD ABL: ABL Mem - Read Test pattern', 'AMD ABL: ABL Mem - Read Test pattern', 'AMD ABL: ABL Mem - Read Test pattern'),
    0xE02F: ('AMD ABL: ABL Mem - Compare Test pattern', 'AMD ABL: ABL Mem - Compare Test pattern', 'AMD ABL: ABL Mem - Compare Test pattern'),
    0xE030: ('AMD ABL: ABL Mem - Update results', 'AMD ABL: ABL Mem - Update results', 'AMD ABL: ABL Mem - Update results'),
    0xE031: ('AMD ABL: ABL Mem - Start Find passing window', 'AMD ABL: ABL Mem - Start Find passing window', 'AMD ABL: ABL Mem - Start Find passing window'),
    0xE032: ('AMD ABL: ABL Mem - ProcMemMaxRdLatencyTraining', 'AMD ABL: ABL Mem - ProcMemMaxRdLatencyTraining', 'AMD ABL: ABL Mem - ProcMemMaxRdLatencyTraining'),
    0xE033: ('AMD ABL: ABL Mem - Start sweep', 'AMD ABL: ABL Mem - Start sweep', 'AMD ABL: ABL Mem - Start sweep'),
    0xE034: ('AMD ABL: ABL Mem - Set delay', 'AMD ABL: ABL Mem - Set delay', 'AMD ABL: ABL Mem - Set delay'),
    0xE035: ('AMD ABL: ABL Mem - Write test pattern', 'AMD ABL: ABL Mem - Write test pattern', 'AMD ABL: ABL Mem - Write test pattern'),
    0xE036: ('AMD ABL: ABL Mem - Read Test pattern', 'AMD ABL: ABL Mem - Read Test pattern', 'AMD ABL: ABL Mem - Read Test pattern'),
    0xE037: ('AMD ABL: ABL Mem - Compare Test pattern', 'AMD ABL: ABL Mem - Compare Test pattern', 'AMD ABL: ABL Mem - Compare Test pattern'),
    0xE038: ('AMD ABL: ABL Mem - Online Spare init', 'AMD ABL: ABL Mem - Online Spare init', 'AMD ABL: ABL Mem - Online Spare init'),
    0xE039: ('AMD ABL: ABL Mem - Chip select', 'AMD ABL: ABL Mem - Chip select', 'AMD ABL: ABL Mem - Chip select'),
    0xE03A: ('AMD ABL: ABL Mem - Node Interleave', 'AMD ABL: ABL Mem - Node Interleave', 'AMD ABL: ABL Mem - Node Interleave'),
    0xE03B: ('AMD ABL: ABL Mem - Channel', 'AMD ABL: ABL Mem - Channel', 'AMD ABL: ABL Mem - Channel'),
    0xE03C: ('AMD ABL: ABL Mem - ECC initialization', 'AMD ABL: ABL Mem - ECC initialization', 'AMD ABL: ABL Mem - ECC initialization'),
    0xE03D: ('AMD ABL: ABL Mem - Platform Specific', 'AMD ABL: ABL Mem - Platform Specific', 'AMD ABL: ABL Mem - Platform Specific'),
    0xE03E: ('AMD ABL: перед вызовом платформенного кода (callout)', 'AMD ABL: перед викликом коду платформи (callout)', 'AMD ABL: before platform callout'),
    0xE03F: ('AMD ABL: после вызова платформенного кода (callout)', 'AMD ABL: після виклику коду платформи (callout)', 'AMD ABL: after platform callout'),
    0xE040: ('AMD ABL: ABL Mem - Before optional callout "AgesaHookBeforeDramInit"', 'AMD ABL: ABL Mem - Before optional callout "AgesaHookBeforeDramInit"', 'AMD ABL: ABL Mem - Before optional callout "AgesaHookBeforeDramInit"'),
    0xE041: ('AMD ABL: ABL Mem - After ramInit optional callout "AgesaHookBeforeDramInit"', 'AMD ABL: ABL Mem - After ramInit optional callout "AgesaHookBeforeDramInit"', 'AMD ABL: ABL Mem - After ramInit optional callout "AgesaHookBeforeDramInit"'),
    0xE042: ('AMD ABL: ABL Mem - Before optional callout "AgesaHookBefore DQSTraining"', 'AMD ABL: ABL Mem - Before optional callout "AgesaHookBefore DQSTraining"', 'AMD ABL: ABL Mem - Before optional callout "AgesaHookBefore DQSTraining"'),
    0xE043: ('AMD ABL: ABL Mem - After optional callout "AgesaHookBeforeDQSTraining"', 'AMD ABL: ABL Mem - After optional callout "AgesaHookBeforeDQSTraining"', 'AMD ABL: ABL Mem - After optional callout "AgesaHookBeforeDQSTraining"'),
    0xE044: ('AMD ABL: ABL Mem - Before optional callout "AgesaHookBeforeDramInit"', 'AMD ABL: ABL Mem - Before optional callout "AgesaHookBeforeDramInit"', 'AMD ABL: ABL Mem - Before optional callout "AgesaHookBeforeDramInit"'),
    0xE045: ('AMD ABL: ABL Mem - After optional callout "AgesaHookBeforeDramInit"', 'AMD ABL: ABL Mem - After optional callout "AgesaHookBeforeDramInit"', 'AMD ABL: ABL Mem - After optional callout "AgesaHookBeforeDramInit"'),
    0xE046: ('AMD ABL: ABL Mem - After MemDataInit', 'AMD ABL: ABL Mem - After MemDataInit', 'AMD ABL: ABL Mem - After MemDataInit'),
    0xE047: ('AMD ABL: ABL Mem - Before InitializeMCT', 'AMD ABL: ABL Mem - Before InitializeMCT', 'AMD ABL: ABL Mem - Before InitializeMCT'),
    0xE048: ('AMD ABL: ABL Mem - Before LV DDR3', 'AMD ABL: ABL Mem - Before LV DDR3', 'AMD ABL: ABL Mem - Before LV DDR3'),
    0xE049: ('AMD ABL: ABL Mem - Before InitMCT', 'AMD ABL: ABL Mem - Before InitMCT', 'AMD ABL: ABL Mem - Before InitMCT'),
    0xE04A: ('AMD ABL: ABL Mem - Before OtherTiming', 'AMD ABL: ABL Mem - Before OtherTiming', 'AMD ABL: ABL Mem - Before OtherTiming'),
    0xE04B: ('AMD ABL: ABL Mem - Before UMAMemTyping', 'AMD ABL: ABL Mem - Before UMAMemTyping', 'AMD ABL: ABL Mem - Before UMAMemTyping'),
    0xE04C: ('AMD ABL: ABL Mem - Before SetDqsEccTmgs', 'AMD ABL: ABL Mem - Before SetDqsEccTmgs', 'AMD ABL: ABL Mem - Before SetDqsEccTmgs'),
    0xE04D: ('AMD ABL: ABL Mem - Before MemClr', 'AMD ABL: ABL Mem - Before MemClr', 'AMD ABL: ABL Mem - Before MemClr'),
    0xE04E: ('AMD ABL: ABL Mem - Before On DIMM Thermal', 'AMD ABL: ABL Mem - Before On DIMM Thermal', 'AMD ABL: ABL Mem - Before On DIMM Thermal'),
    0xE04F: ('AMD ABL: память: перед DMI', "AMD ABL: пам'ять: перед DMI", 'AMD ABL: memory: before DMI'),
    0xE050: ('AMD ABL: память: конец фазы 3', "AMD ABL: пам'ять: кінець фази 3", 'AMD ABL: memory: end of phase 3'),
    0xE051: ('AMD ABL: инициализация CPU после тренировки — вход', 'AMD ABL: ініціалізація CPU після тренування — вхід', 'AMD ABL: CPU init after training — entry'),
    0xE052: ('AMD ABL: инициализация CPU после тренировки — выход', 'AMD ABL: ініціалізація CPU після тренування — вихід', 'AMD ABL: CPU init after training — exit'),
    0xE053: ('AMD ABL: карта CCX в APOB — вход', 'AMD ABL: карта CCX в APOB — вхід', 'AMD ABL: APOB CCX map init — entry'),
    0xE054: ('AMD ABL: карта CCX в APOB — выход', 'AMD ABL: карта CCX в APOB — вихід', 'AMD ABL: APOB CCX map init — exit'),
    0xE055: ('AMD ABL: оптимизированная загрузка CPU — вход', 'AMD ABL: оптимізоване завантаження CPU — вхід', 'AMD ABL: CPU optimized boot init — entry'),
    0xE056: ('AMD ABL: оптимизированная загрузка CPU — выход', 'AMD ABL: оптимізоване завантаження CPU — вихід', 'AMD ABL: CPU optimized boot init — exit'),
    0xE057: ('AMD ABL: данные EDC в APOB — вход', 'AMD ABL: дані EDC в APOB — вхід', 'AMD ABL: APOB EDC info init — entry'),
    0xE058: ('AMD ABL: данные EDC в APOB — выход', 'AMD ABL: дані EDC в APOB — вихід', 'AMD ABL: APOB EDC info init — exit'),
    0xE059: ('AMD ABL: инициализация CPU после replay buffer — вход', 'AMD ABL: ініціалізація CPU після replay buffer — вхід', 'AMD ABL: CPU init after replay buffer — entry'),
    0xE05A: ('AMD ABL: инициализация CPU после replay buffer — выход', 'AMD ABL: ініціалізація CPU після replay buffer — вихід', 'AMD ABL: CPU init after replay buffer — exit'),
    0xE071: ('AMD ABL: ProcTopologyEntry', 'AMD ABL: ProcTopologyEntry', 'AMD ABL: ProcTopologyEntry'),
    0xE07C: ('AMD ABL: ProcTopologyDone', 'AMD ABL: ProcTopologyDone', 'AMD ABL: ProcTopologyDone'),
    0xE080: ('AMD ABL: ProcMemSendMRS2', 'AMD ABL: ProcMemSendMRS2', 'AMD ABL: ProcMemSendMRS2'),
    0xE081: ('AMD ABL: Sedding MRS3', 'AMD ABL: Sedding MRS3', 'AMD ABL: Sedding MRS3'),
    0xE082: ('AMD ABL: Sending MRS1', 'AMD ABL: Sending MRS1', 'AMD ABL: Sending MRS1'),
    0xE083: ('AMD ABL: Sending MRS0', 'AMD ABL: Sending MRS0', 'AMD ABL: Sending MRS0'),
    0xE084: ('AMD ABL: Continuous Pattern Read', 'AMD ABL: Continuous Pattern Read', 'AMD ABL: Continuous Pattern Read'),
    0xE085: ('AMD ABL: Continuous Pattern Write', 'AMD ABL: Continuous Pattern Write', 'AMD ABL: Continuous Pattern Write'),
    0xE086: ('AMD ABL: Mem: 2d RdDqs Training begin', 'AMD ABL: Mem: 2d RdDqs Training begin', 'AMD ABL: Mem: 2d RdDqs Training begin'),
    0xE087: ('AMD ABL: Mem: Before optional callout to platform BIOS to change External Vref during 2d Training', 'AMD ABL: Mem: Before optional callout to platform BIOS to change External Vref during 2d Training', 'AMD ABL: Mem: Before optional callout to platform BIOS to change External Vref during 2d Training'),
    0xE088: ('AMD ABL: Mem: After optional callout to platform BIOS to change External Vref during 2d Training', 'AMD ABL: Mem: After optional callout to platform BIOS to change External Vref during 2d Training', 'AMD ABL: Mem: After optional callout to platform BIOS to change External Vref during 2d Training'),
    0xE089: ('AMD ABL: Configure DCT For General use begin', 'AMD ABL: Configure DCT For General use begin', 'AMD ABL: Configure DCT For General use begin'),
    0xE08A: ('AMD ABL: Configure DCT For training begin', 'AMD ABL: Configure DCT For training begin', 'AMD ABL: Configure DCT For training begin'),
    0xE08B: ('AMD ABL: Configure DCT For NonExplicit', 'AMD ABL: Configure DCT For NonExplicit', 'AMD ABL: Configure DCT For NonExplicit'),
    0xE08C: ('AMD ABL: Configure to Sync channels', 'AMD ABL: Configure to Sync channels', 'AMD ABL: Configure to Sync channels'),
    0xE08D: ('AMD ABL: Allocate C6 Storage', 'AMD ABL: Allocate C6 Storage', 'AMD ABL: Allocate C6 Storage'),
    0xE08E: ('AMD ABL: Before LV DDR4', 'AMD ABL: Before LV DDR4', 'AMD ABL: Before LV DDR4'),
    0xE090: ('AMD ABL: ранний GNB', 'AMD ABL: ранній GNB', 'AMD ABL: early GNB'),
    0xE091: ('AMD ABL: ранний интерфейс GNB', 'AMD ABL: ранній інтерфейс GNB', 'AMD ABL: early GNB interface'),
    0xE099: ('AMD ABL: отладочный код GNB', 'AMD ABL: налагоджувальний код GNB', 'AMD ABL: GNB debug code'),
    0xE0B0: ('AMD ABL: Abl1Begin', 'AMD ABL: Abl1Begin', 'AMD ABL: Abl1Begin'),
    0xE0B1: ('AMD ABL: ABL 1: инициализация', 'AMD ABL: ABL 1: ініціалізація', 'AMD ABL: ABL 1: initialization'),
    0xE0B2: ('AMD ABL: ABL 1 DF Early', 'AMD ABL: ABL 1 DF Early', 'AMD ABL: ABL 1 DF Early'),
    0xE0B3: ('AMD ABL: ABL 1 DF Pre Training', 'AMD ABL: ABL 1 DF Pre Training', 'AMD ABL: ABL 1 DF Pre Training'),
    0xE0B4: ('AMD ABL: ABL 1: синхронизация', 'AMD ABL: ABL 1: синхронізація', 'AMD ABL: ABL 1: debug synchronization'),
    0xE0B7: ('AMD ABL: конец ABL 1', 'AMD ABL: кінець ABL 1', 'AMD ABL: end of ABL 1'),
    0xE0B8: ('AMD ABL: ABL 2 Begin', 'AMD ABL: ABL 2 Begin', 'AMD ABL: ABL 2 Begin'),
    0xE0B9: ('AMD ABL: ABL 2 Initialization', 'AMD ABL: ABL 2 Initialization', 'AMD ABL: ABL 2 Initialization'),
    0xE0BA: ('AMD ABL: ABL 2 After Training', 'AMD ABL: ABL 2 After Training', 'AMD ABL: ABL 2 After Training'),
    0xE0BB: ('AMD ABL: ABL 2: синхронизация', 'AMD ABL: ABL 2: синхронізація', 'AMD ABL: ABL 2: debug synchronization'),
    0xE0BE: ('AMD ABL: конец ABL 2', 'AMD ABL: кінець ABL 2', 'AMD ABL: end of ABL 2'),
    0xE0BF: ('AMD ABL: ABL 3 Begin', 'AMD ABL: ABL 3 Begin', 'AMD ABL: ABL 3 Begin'),
    0xE0C0: ('AMD ABL: ABL 3 Initialziation', 'AMD ABL: ABL 3 Initialziation', 'AMD ABL: ABL 3 Initialziation'),
    0xE0C1: ('AMD ABL: ABL 3: ключи UMC', 'AMD ABL: ABL 3: ключі UMC', 'AMD ABL: ABL 3: UMC keys'),
    0xE0C2: ('AMD ABL: ABL 3: финальная инициализация DF', 'AMD ABL: ABL 3: фінальна ініціалізація DF', 'AMD ABL: ABL 3: DF final initialization'),
    0xE0C3: ('AMD ABL: ABL 3 Execute Synchronization Function', 'AMD ABL: ABL 3 Execute Synchronization Function', 'AMD ABL: ABL 3 Execute Synchronization Function'),
    0xE0C4: ('AMD ABL: ABL 3: синхронизация', 'AMD ABL: ABL 3: синхронізація', 'AMD ABL: ABL 3: debug synchronization'),
    0xE0C7: ('AMD ABL: ABL 4 Initialiation - cold boot', 'AMD ABL: ABL 4 Initialiation - cold boot', 'AMD ABL: ABL 4 Initialiation - cold boot'),
    0xE0C8: ('AMD ABL: ABL 4: тест памяти (холодный старт)', "AMD ABL: ABL 4: тест пам'яті (холодний старт)", 'AMD ABL: ABL 4: memory test (cold boot)'),
    0xE0C9: ('AMD ABL: ABL 4: инициализация APOB (холодный старт)', 'AMD ABL: ABL 4: ініціалізація APOB (холодний старт)', 'AMD ABL: ABL 4: APOB initialization (cold boot)'),
    0xE0CA: ('AMD ABL: ABL 4: финальные настройки памяти', "AMD ABL: ABL 4: фінальні налаштування пам'яті", 'AMD ABL: ABL 4: finalize memory settings'),
    0xE0CB: ('AMD ABL: ABL 4 CPU Initialize Optimized Boot - cold boot', 'AMD ABL: ABL 4 CPU Initialize Optimized Boot - cold boot', 'AMD ABL: ABL 4 CPU Initialize Optimized Boot - cold boot'),
    0xE0CC: ('AMD ABL: ABL 4 Gmi Pcie Training - cold', 'AMD ABL: ABL 4 Gmi Pcie Training - cold', 'AMD ABL: ABL 4 Gmi Pcie Training - cold'),
    0xE0CD: ('AMD ABL: ABL 4: конец холодного старта', 'AMD ABL: ABL 4: кінець холодного старту', 'AMD ABL: ABL 4: cold boot end'),
    0xE0CE: ('AMD ABL: ABL 4 Initialization - Resume boot', 'AMD ABL: ABL 4 Initialization - Resume boot', 'AMD ABL: ABL 4 Initialization - Resume boot'),
    0xE0CF: ('AMD ABL: ABL 4 Resume End', 'AMD ABL: ABL 4 Resume End', 'AMD ABL: ABL 4 Resume End'),
    0xE0D0: ('AMD ABL: ABL 4 End Cold/Resume boot', 'AMD ABL: ABL 4 End Cold/Resume boot', 'AMD ABL: ABL 4 End Cold/Resume boot'),
    0xE0D1: ('AMD ABL: ABL 2: память', "AMD ABL: ABL 2: пам'ять", 'AMD ABL: ABL 2: memory'),
    0xE0D2: ('AMD ABL: ABL 3: память', "AMD ABL: ABL 3: пам'ять", 'AMD ABL: ABL 3: memory'),
    0xE0D3: ('AMD ABL: конец ABL 3', 'AMD ABL: кінець ABL 3', 'AMD ABL: end of ABL 3'),
    0xE0D4: ('AMD ABL: ABL 1: вход в работу с памятью', "AMD ABL: ABL 1: вхід у роботу з пам'яттю", 'AMD ABL: ABL 1: enter memory flow'),
    0xE0D5: ('AMD ABL: частота памяти', "AMD ABL: частота пам'яті", 'AMD ABL: memory flow: memory clock'),
    0xE0D6: ('AMD ABL: IfAmdReadEventLogEntry', 'AMD ABL: IfAmdReadEventLogEntry', 'AMD ABL: IfAmdReadEventLogEntry'),
    0xE0D7: ('AMD ABL: Exiting from AmdRead EventLog', 'AMD ABL: Exiting from AmdRead EventLog', 'AMD ABL: Exiting from AmdRead EventLog'),
    0xE0D8: ('AMD ABL: Entry to AmdGetApicId', 'AMD ABL: Entry to AmdGetApicId', 'AMD ABL: Entry to AmdGetApicId'),
    0xE0D9: ('AMD ABL: Exiting from AmdGetApicId', 'AMD ABL: Exiting from AmdGetApicId', 'AMD ABL: Exiting from AmdGetApicId'),
    0xE0DA: ('AMD ABL: Entry to AmdGetPciAddress', 'AMD ABL: Entry to AmdGetPciAddress', 'AMD ABL: Entry to AmdGetPciAddress'),
    0xE0DB: ('AMD ABL: Exiting from AmdGetPciAddress', 'AMD ABL: Exiting from AmdGetPciAddress', 'AMD ABL: Exiting from AmdGetPciAddress'),
    0xE0DC: ('AMD ABL: Entry to AmdIdentifyCore', 'AMD ABL: Entry to AmdIdentifyCore', 'AMD ABL: Entry to AmdIdentifyCore'),
    0xE0DD: ('AMD ABL: Exiting from AmdIdentify Core', 'AMD ABL: Exiting from AmdIdentify Core', 'AMD ABL: Exiting from AmdIdentify Core'),
    0xE0DE: ('AMD ABL: After IDS calls out to run code on', 'AMD ABL: After IDS calls out to run code on', 'AMD ABL: After IDS calls out to run code on'),
    0xE0DF: ('AMD ABL: After IDS calls out to run code on', 'AMD ABL: After IDS calls out to run code on', 'AMD ABL: After IDS calls out to run code on'),
    0xE0E0: ('AMD ABL: Before IDS calls out to get IDS data', 'AMD ABL: Before IDS calls out to get IDS data', 'AMD ABL: Before IDS calls out to get IDS data'),
    0xE0E1: ('AMD ABL: After IDS calls out to get IDS data', 'AMD ABL: After IDS calls out to get IDS data', 'AMD ABL: After IDS calls out to get IDS data'),
    0xE0E2: ('AMD ABL: Before the heap manager calls out to allocate a buffer', 'AMD ABL: Before the heap manager calls out to allocate a buffer', 'AMD ABL: Before the heap manager calls out to allocate a buffer'),
    0xE0E3: ('AMD ABL: After the heap manager calls out to allocate a buffer', 'AMD ABL: After the heap manager calls out to allocate a buffer', 'AMD ABL: After the heap manager calls out to allocate a buffer'),
    0xE0E4: ('AMD ABL: Before the heap manager calls out to deallocate a buffer', 'AMD ABL: Before the heap manager calls out to deallocate a buffer', 'AMD ABL: Before the heap manager calls out to deallocate a buffer'),
    0xE0E5: ('AMD ABL: After the heap manager calls out to deallocate a buffer', 'AMD ABL: After the heap manager calls out to deallocate a buffer', 'AMD ABL: After the heap manager calls out to deallocate a buffer'),
    0xE0E6: ('AMD ABL: Before the heap manager calls out to locate a buffer', 'AMD ABL: Before the heap manager calls out to locate a buffer', 'AMD ABL: Before the heap manager calls out to locate a buffer'),
    0xE0E7: ('AMD ABL: After the heap manager calls out to locate a buffer', 'AMD ABL: After the heap manager calls out to locate a buffer', 'AMD ABL: After the heap manager calls out to locate a buffer'),
    0xE0E8: ('AMD ABL: Memory flow P-State synchronization', 'AMD ABL: Memory flow P-State synchronization', 'AMD ABL: Memory flow P-State synchronization'),
    0xE0E9: ('AMD ABL: After the BSP calls out to run code on an AP', 'AMD ABL: After the BSP calls out to run code on an AP', 'AMD ABL: After the BSP calls out to run code on an AP'),
    0xE0EA: ('AMD ABL: Before the BSP calls out to run code on an AP', 'AMD ABL: Before the BSP calls out to run code on an AP', 'AMD ABL: Before the BSP calls out to run code on an AP'),
    0xE0EB: ('AMD ABL: After the BSP calls out to run code on an AP', 'AMD ABL: After the BSP calls out to run code on an AP', 'AMD ABL: After the BSP calls out to run code on an AP'),
    0xE0EC: ('AMD ABL: Before the S3 save code calls out to allocate a buffer', 'AMD ABL: Before the S3 save code calls out to allocate a buffer', 'AMD ABL: Before the S3 save code calls out to allocate a buffer'),
    0xE0ED: ('AMD ABL: After the S3 save code calls out to allocate a buffer', 'AMD ABL: After the S3 save code calls out to allocate a buffer', 'AMD ABL: After the S3 save code calls out to allocate a buffer'),
    0xE0EE: ('AMD ABL: Before the memory S3 save code calls out to allocate a buffer', 'AMD ABL: Before the memory S3 save code calls out to allocate a buffer', 'AMD ABL: Before the memory S3 save code calls out to allocate a buffer'),
    0xE0EF: ('AMD ABL: After the memory S3 save code calls out to allocate a buffer', 'AMD ABL: After the memory S3 save code calls out to allocate a buffer', 'AMD ABL: After the memory S3 save code calls out to allocate a buffer'),
    0xE0F0: ('AMD ABL: Before the memory code calls out to locate a buffer', 'AMD ABL: Before the memory code calls out to locate a buffer', 'AMD ABL: Before the memory code calls out to locate a buffer'),
    0xE0F1: ('AMD ABL: After the memory code calls out to locate a buffer', 'AMD ABL: After the memory code calls out to locate a buffer', 'AMD ABL: After the memory code calls out to locate a buffer'),
    0xE0F2: ('AMD ABL: Before the memory code calls out to locate a buffer', 'AMD ABL: Before the memory code calls out to locate a buffer', 'AMD ABL: Before the memory code calls out to locate a buffer'),
    0xE0F3: ('AMD ABL: After the memory code calls out to locate a buffer', 'AMD ABL: After the memory code calls out to locate a buffer', 'AMD ABL: After the memory code calls out to locate a buffer'),
    0xE0F4: ('AMD ABL: Before the memory code calls out to locate a buffer', 'AMD ABL: Before the memory code calls out to locate a buffer', 'AMD ABL: Before the memory code calls out to locate a buffer'),
    0xE0F5: ('AMD ABL: After the memory code calls out to locate a buffer', 'AMD ABL: After the memory code calls out to locate a buffer', 'AMD ABL: After the memory code calls out to locate a buffer'),
    0xE0F6: ('AMD ABL: Before the memory code calls out to locate a buffer', 'AMD ABL: Before the memory code calls out to locate a buffer', 'AMD ABL: Before the memory code calls out to locate a buffer'),
    0xE0F7: ('AMD ABL: After the memory code calls out to locate a buffer', 'AMD ABL: After the memory code calls out to locate a buffer', 'AMD ABL: After the memory code calls out to locate a buffer'),
    0xE0F8: ('AMD ABL: Ready to boot event', 'AMD ABL: Ready to boot event', 'AMD ABL: Ready to boot event'),
    0xE0FA: ('AMD ABL: память: конец фазы 1', "AMD ABL: пам'ять: кінець фази 1", 'AMD ABL: memory: end of phase 1'),
    0xE0FB: ('AMD ABL: End of phase 2 memory code', 'AMD ABL: End of phase 2 memory code', 'AMD ABL: End of phase 2 memory code'),
    0xE0FC: ('AMD ABL: Abl0Begin', 'AMD ABL: Abl0Begin', 'AMD ABL: Abl0Begin'),
    0xE0FD: ('AMD ABL: конец ABL 0', 'AMD ABL: кінець ABL 0', 'AMD ABL: end of ABL 0'),
    0xE100: ('AMD ABL: ABL 5 End', 'AMD ABL: ABL 5 End', 'AMD ABL: ABL 5 End'),
    0xE101: ('AMD ABL: ABL 5 Resume boot', 'AMD ABL: ABL 5 Resume boot', 'AMD ABL: ABL 5 Resume boot'),
    0xE102: ('AMD ABL: конец ABL 6', 'AMD ABL: кінець ABL 6', 'AMD ABL: end of ABL 6'),
    0xE103: ('AMD ABL: ABL 6 Initialization', 'AMD ABL: ABL 6 Initialization', 'AMD ABL: ABL 6 Initialization'),
    0xE104: ('AMD ABL: End of phase 1b memory code', 'AMD ABL: End of phase 1b memory code', 'AMD ABL: End of phase 1b memory code'),
    0xE105: ('AMD ABL: ABL 1b: инициализация памяти', "AMD ABL: ABL 1b: ініціалізація пам'яті", 'AMD ABL: ABL 1b: memory initialization'),
    0xE107: ('AMD ABL: ABL 1b Debug Synchronization Function', 'AMD ABL: ABL 1b Debug Synchronization Function', 'AMD ABL: ABL 1b Debug Synchronization Function'),
    0xE108: ('AMD ABL: ABL 4b: синхронизация', 'AMD ABL: ABL 4b: синхронізація', 'AMD ABL: ABL 4b: debug synchronization'),
    0xE109: ('AMD ABL: AblbBegin', 'AMD ABL: AblbBegin', 'AMD ABL: AblbBegin'),
    0xE10A: ('AMD ABL: Ab4bBegin', 'AMD ABL: Ab4bBegin', 'AMD ABL: Ab4bBegin'),
    0xE10C: ('AMD ABL: ABL 18 End', 'AMD ABL: ABL 18 End', 'AMD ABL: ABL 18 End'),
    0xE10D: ('AMD ABL: ABL 18 Resume boot', 'AMD ABL: ABL 18 Resume boot', 'AMD ABL: ABL 18 Resume boot'),
    0xE10E: ('AMD ABL: ABL 15 End', 'AMD ABL: ABL 15 End', 'AMD ABL: ABL 15 End'),
    0xE10F: ('AMD ABL: ABL 15 Initialization', 'AMD ABL: ABL 15 Initialization', 'AMD ABL: ABL 15 Initialization'),
    0xE110: ('AMD ABL: Before UMC based device initialization', 'AMD ABL: Before UMC based device initialization', 'AMD ABL: Before UMC based device initialization'),
    0xE111: ('AMD ABL: After UMC based device initialization', 'AMD ABL: After UMC based device initialization', 'AMD ABL: After UMC based device initialization'),
    0xE112: ('AMD ABL: CCX Downcore — вход', 'AMD ABL: CCX Downcore — вхід', 'AMD ABL: CCX Downcore Entry'),
    0xE113: ('AMD ABL: CCX Downcore — выход', 'AMD ABL: CCX Downcore — вихід', 'AMD ABL: CCX Downcore Exit'),
    0xE1C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization', 'AMD ABL: ABL 3 GMI/xGMI Initialization', 'AMD ABL: ABL 3 GMI/xGMI Initialization'),
    0xE2C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 2', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 2', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 2'),
    0xE311: ('AMD ABL: ABL Alert PMU Major Message captured', 'AMD ABL: ABL Alert PMU Major Message captured', 'AMD ABL: ABL Alert PMU Major Message captured'),
    0xE312: ('AMD ABL: ABL Alert PMU REsults Rx Timing captured', 'AMD ABL: ABL Alert PMU REsults Rx Timing captured', 'AMD ABL: ABL Alert PMU REsults Rx Timing captured'),
    0xE313: ('AMD ABL: ABL Alert PMU REsults Tx Timing captured', 'AMD ABL: ABL Alert PMU REsults Tx Timing captured', 'AMD ABL: ABL Alert PMU REsults Tx Timing captured'),
    0xE314: ('AMD ABL: ABL Alert PMU REsults Rx Vref captured', 'AMD ABL: ABL Alert PMU REsults Rx Vref captured', 'AMD ABL: ABL Alert PMU REsults Rx Vref captured'),
    0xE315: ('AMD ABL: ABL Alert PMU REsults Tx Vref captured', 'AMD ABL: ABL Alert PMU REsults Tx Vref captured', 'AMD ABL: ABL Alert PMU REsults Tx Vref captured'),
    0xE323: ('AMD ABL: MBIST памяти: тест RRW', "AMD ABL: MBIST пам'яті: тест RRW", 'AMD ABL: memory MBIST: RRW default test'),
    0xE324: ('AMD ABL: ABL Memory MBIST Interface test', 'AMD ABL: ABL Memory MBIST Interface test', 'AMD ABL: ABL Memory MBIST Interface test'),
    0xE325: ('AMD ABL: ABL Memory MBIST DataEye', 'AMD ABL: ABL Memory MBIST DataEye', 'AMD ABL: ABL Memory MBIST DataEye'),
    0xE326: ('AMD ABL: ABL Memory Post Package Repair', 'AMD ABL: ABL Memory Post Package Repair', 'AMD ABL: ABL Memory Post Package Repair'),
    0xE329: ('AMD ABL: Recoverable APCB Checksum Error', 'AMD ABL: Recoverable APCB Checksum Error', 'AMD ABL: Recoverable APCB Checksum Error'),
    0xE336: ('AMD ABL: ABL Memory Heal BIST Start', 'AMD ABL: ABL Memory Heal BIST Start', 'AMD ABL: ABL Memory Heal BIST Start'),
    0xE337: ('AMD ABL: ABL Memory Heal BIST End', 'AMD ABL: ABL Memory Heal BIST End', 'AMD ABL: ABL Memory Heal BIST End'),
    0xE338: ('AMD ABL: ABL Memory Heal BIST Write', 'AMD ABL: ABL Memory Heal BIST Write', 'AMD ABL: ABL Memory Heal BIST Write'),
    0xE339: ('AMD ABL: ABL Memory Heal BIST Read', 'AMD ABL: ABL Memory Heal BIST Read', 'AMD ABL: ABL Memory Heal BIST Read'),
    0xE33A: ('AMD ABL: ABL Memory Heal BIST Repair', 'AMD ABL: ABL Memory Heal BIST Repair', 'AMD ABL: ABL Memory Heal BIST Repair'),
    0xE33B: ('AMD ABL: Timeout at PMFW SwitchToMemoryTrainingState', 'AMD ABL: Timeout at PMFW SwitchToMemoryTrainingState', 'AMD ABL: Timeout at PMFW SwitchToMemoryTrainingState'),
    0xE33C: ('AMD ABL: DIMM with RCD Montage version B1 detected', 'AMD ABL: DIMM with RCD Montage version B1 detected', 'AMD ABL: DIMM with RCD Montage version B1 detected'),
    0xE33D: ('AMD ABL: ABL DDR PMU training complete', 'AMD ABL: ABL DDR PMU training complete', 'AMD ABL: ABL DDR PMU training complete'),
    0xE33E: ('AMD ABL: Timeout at PMFW SwitchToMemoryTrainingState', 'AMD ABL: Timeout at PMFW SwitchToMemoryTrainingState', 'AMD ABL: Timeout at PMFW SwitchToMemoryTrainingState'),
    0xE33F: ('AMD ABL: DIMM with TI PMIC revision 1.1 (XTPS) detected', 'AMD ABL: DIMM with TI PMIC revision 1.1 (XTPS) detected', 'AMD ABL: DIMM with TI PMIC revision 1.1 (XTPS) detected'),
    0xE340: ('AMD ABL: ABL DDR PMU training start', 'AMD ABL: ABL DDR PMU training start', 'AMD ABL: ABL DDR PMU training start'),
    0xE341: ('AMD ABL: ABL DDR PMU training for P-State Start', 'AMD ABL: ABL DDR PMU training for P-State Start', 'AMD ABL: ABL DDR PMU training for P-State Start'),
    0xE342: ('AMD ABL: ABL DDR PMU training for P-State End', 'AMD ABL: ABL DDR PMU training for P-State End', 'AMD ABL: ABL DDR PMU training for P-State End'),
    0xE344: ('AMD ABL: ABL DDR DIMM SPD Invalid Field Value', 'AMD ABL: ABL DDR DIMM SPD Invalid Field Value', 'AMD ABL: ABL DDR DIMM SPD Invalid Field Value'),
    0xE345: ('AMD ABL: ABL DDR CDimm/Socdimm module type detected', 'AMD ABL: ABL DDR CDimm/Socdimm module type detected', 'AMD ABL: ABL DDR CDimm/Socdimm module type detected'),
    0xE3C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 3', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 3', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 3'),
    0xE4C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 4', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 4', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 4'),
    0xE5C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 5', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 5', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 5'),
    0xE60B: ('AMD ABL: ABL Functions execute Before', 'AMD ABL: ABL Functions execute Before', 'AMD ABL: ABL Functions execute Before'),
    0xE60C: ('AMD ABL: выполнение функций ABL', 'AMD ABL: виконання функцій ABL', 'AMD ABL: ABL functions execute'),
    0xE6C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 6', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 6', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 6'),
    0xE7C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 7', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 7', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 7'),
    0xE8C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 8', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 8', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 8'),
    0xE9C0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 9', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 9', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 9'),
    0xEA00: ('AMD ABL: ABL Begin', 'AMD ABL: ABL Begin', 'AMD ABL: ABL Begin'),
    0xEA01: ('AMD ABL: ABL End', 'AMD ABL: ABL End', 'AMD ABL: ABL End'),
    0xEA10: ('AMD ABL: ABL Debug Synchronization', 'AMD ABL: ABL Debug Synchronization', 'AMD ABL: ABL Debug Synchronization'),
    0xEAC0: ('AMD ABL: ABL 3 GMI/xGMI Initialization Stage 10', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 10', 'AMD ABL: ABL 3 GMI/xGMI Initialization Stage 10'),
    0xEFFF: ('AMD ABL: EndAgesas 4.3.2 Agesa BIOS Post Code', 'AMD ABL: EndAgesas 4.3.2 Agesa BIOS Post Code', 'AMD ABL: EndAgesas 4.3.2 Agesa BIOS Post Code'),
}

POST_ERR = {
    0x021C: ('Insyde BDS: нет консоли (видео/клавиатура)', 'Insyde BDS: немає консолі (відео/клавіатура)', 'Insyde BDS: no console (video/keyboard)'),
    0x024C: ('Insyde DXE: ошибка Variable Service (NVRAM)', 'Insyde DXE: помилка Variable Service (NVRAM)', 'Insyde DXE: Variable Service error (NVRAM)'),
    0x0262: ('Insyde DXE: НЕПОДДЕРЖИВАЕМАЯ флеш-память', "Insyde DXE: НЕПІДТРИМУВАНА флеш-пам'ять", 'Insyde DXE: Do not support flash part (which is defined in SpiDevice.c)'),
    0x0263: ('Insyde DXE: НЕТ отказоустойчивости обновления BIOS', 'Insyde DXE: НЕМАЄ відмовостійкості оновлення BIOS', 'Insyde DXE: Platform does not comply with the BIOS update fault tolerance requirement.'),
    0x0286: ('Insyde PEI: образ восстановления не найден', 'Insyde PEI: образ відновлення не знайдено', 'Insyde PEI: recovery image not found'),
    0x028E: ('Insyde PEI: ОШИБКА BoardId', 'Insyde PEI: ПОМИЛКА BoardId', 'Insyde PEI: BoardId maybe not be declared in both [SkuIds] and SKUID_IDENTIFIER of Project.dsc'),
    0xA1F9: ('AMD: ОШИБКА тренировки памяти (PMU)', "AMD: ПОМИЛКА тренування пам'яті (PMU)", 'AMD: memory training ERROR (PMU)'),
    0xA537: ('AMD PSP: ОШИБКА — TpPspRecoverApcbFail', 'AMD PSP: ПОМИЛКА — TpPspRecoverApcbFail', 'AMD PSP: ERROR — TpPspRecoverApcbFail'),
    0xA53B: ('AMD PSP: ОШИБКА — Enable Rd Instruction Fail', 'AMD PSP: ПОМИЛКА — Enable Rd Instruction Fail', 'AMD PSP: ERROR — Enable Rd Instruction Fail'),
    0xA53C: ('AMD PSP: ОШИБКА — ScpcAutoEnablement failed due a variable with larger size detected', 'AMD PSP: ПОМИЛКА — ScpcAutoEnablement failed due a variable with larger size detected', 'AMD PSP: ERROR — ScpcAutoEnablement failed due a variable with larger size detected'),
    0xA53D: ('AMD PSP: ОШИБКА — ScpcAutoEnablement failed due SetVariable', 'AMD PSP: ПОМИЛКА — ScpcAutoEnablement failed due SetVariable', 'AMD PSP: ERROR — ScpcAutoEnablement failed due SetVariable'),
    0xA53E: ('AMD PSP: ОШИБКА — ScpcAutoEnablement failed due delete variable', 'AMD PSP: ПОМИЛКА — ScpcAutoEnablement failed due delete variable', 'AMD PSP: ERROR — ScpcAutoEnablement failed due delete variable'),
    0xA53F: ('AMD PSP: ОШИБКА — C2P mailbox status field return with error', 'AMD PSP: ПОМИЛКА — C2P mailbox status field return with error', 'AMD PSP: ERROR — C2P mailbox status field return with error'),
    0xA56E: ('AMD PSP: ОШИБКА — Psp Intrusion Event Logging Error', 'AMD PSP: ПОМИЛКА — Psp Intrusion Event Logging Error', 'AMD PSP: ERROR — Psp Intrusion Event Logging Error'),
    0xA56F: ('AMD PSP: ОШИБКА — Psp Intrusion Get Event Log Error', 'AMD PSP: ПОМИЛКА — Psp Intrusion Get Event Log Error', 'AMD PSP: ERROR — Psp Intrusion Get Event Log Error'),
    0xA59F: ('AMD PSP: ОШИБКА — PspP2Cmbox Command Handling Fail — выход', 'AMD PSP: ПОМИЛКА — PspP2Cmbox Command Handling Fail — вихід', 'AMD PSP: ERROR — PspP2Cmbox Command Handling Fail exit'),
    0xBAAB: ('AMD ABL: ОШИБКА — Memory Overclock recovery Fail', 'AMD ABL: ПОМИЛКА — Memory Overclock recovery Fail', 'AMD ABL: ERROR — Memory Overclock recovery Fail'),
    0xBAAD: ('AMD ABL: ОШИБКА — Memory Emulation Fail', 'AMD ABL: ПОМИЛКА — Memory Emulation Fail', 'AMD ABL: ERROR — Memory Emulation Fail'),
    0xE0B5: ('AMD ABL: ОШИБКА — ABL 1 Error Detected', 'AMD ABL: ПОМИЛКА — ABL 1 Error Detected', 'AMD ABL: ERROR — ABL 1 Error Detected'),
    0xE0B6: ('AMD ABL: ОШИБКА — ABL 1 Global memory error', 'AMD ABL: ПОМИЛКА — ABL 1 Global memory error', 'AMD ABL: ERROR — ABL 1 Global memory error'),
    0xE0BC: ('AMD ABL: ОШИБКА — ABL 2 Error detected', 'AMD ABL: ПОМИЛКА — ABL 2 Error detected', 'AMD ABL: ERROR — ABL 2 Error detected'),
    0xE0BD: ('AMD ABL: ОШИБКА — ABL 2 Global memory error', 'AMD ABL: ПОМИЛКА — ABL 2 Global memory error', 'AMD ABL: ERROR — ABL 2 Global memory error'),
    0xE0C5: ('AMD ABL: ОШИБКА — ABL 3 Error Detected', 'AMD ABL: ПОМИЛКА — ABL 3 Error Detected', 'AMD ABL: ERROR — ABL 3 Error Detected'),
    0xE0C6: ('AMD ABL: ОШИБКА — ABL 3 Global memroy error detected', 'AMD ABL: ПОМИЛКА — ABL 3 Global memroy error detected', 'AMD ABL: ERROR — ABL 3 Global memroy error detected'),
    0xE0F9: ('AMD ABL: ОШИБКА тренировки памяти (PMU)', "AMD ABL: ПОМИЛКА тренування пам'яті (PMU)", 'AMD ABL: memory training ERROR (PMU)'),
    0xE0FE: ('AMD ABL: ОШИБКА — Abl0 Begin with Fatal Mode', 'AMD ABL: ПОМИЛКА — Abl0 Begin with Fatal Mode', 'AMD ABL: ERROR — Abl0 Begin with Fatal Mode'),
    0xE0FF: ('AMD ABL: ОШИБКА — ABL 0 End with Fatal Mode', 'AMD ABL: ПОМИЛКА — ABL 0 End with Fatal Mode', 'AMD ABL: ERROR — ABL 0 End with Fatal Mode'),
    0xE106: ('AMD ABL: ОШИБКА — ABL 6 Global memroy error detected', 'AMD ABL: ПОМИЛКА — ABL 6 Global memroy error detected', 'AMD ABL: ERROR — ABL 6 Global memroy error detected'),
    0xE10B: ('AMD ABL: ОШИБКА — BSP encountered HMAC fail on APOB Header', 'AMD ABL: ПОМИЛКА — BSP encountered HMAC fail on APOB Header', 'AMD ABL: ERROR — BSP encountered HMAC fail on APOB Header'),
    0xE2A0: ('AMD ABL: ОШИБКА — ABL Eroor General ASSERT', 'AMD ABL: ПОМИЛКА — ABL Eroor General ASSERT', 'AMD ABL: ERROR — ABL Eroor General ASSERT'),
    0xE2A1: ('AMD ABL: ОШИБКА — Unknown Error', 'AMD ABL: ПОМИЛКА — Unknown Error', 'AMD ABL: ERROR — Unknown Error'),
    0xE2A3: ('AMD ABL: ОШИБКА ABL: Log Inig', 'AMD ABL: ПОМИЛКА ABL: Log Inig', 'AMD ABL: ERROR — ABL Error Log Inig Error'),
    0xE2A4: ('AMD ABL: ОШИБКА ABL: On DIMM thermal Heap allocation', 'AMD ABL: ПОМИЛКА ABL: On DIMM thermal Heap allocation', 'AMD ABL: ERROR — ABL Error for On DIMM thermal Heap allocation error'),
    0xE2A5: ('AMD ABL: ОШИБКА ABL: memory test', 'AMD ABL: ПОМИЛКА ABL: memory test', 'AMD ABL: ERROR — ABL Error for memory test error'),
    0xE2A6: ('AMD ABL: ОШИБКА ABL: while executing memory test', 'AMD ABL: ПОМИЛКА ABL: while executing memory test', 'AMD ABL: ERROR — ABL Error while executing memory test error'),
    0xE2A7: ('AMD ABL: ОШИБКА ABL: DDR Post Packge Repair Mem Auto Heap Alloc', 'AMD ABL: ПОМИЛКА ABL: DDR Post Packge Repair Mem Auto Heap Alloc', 'AMD ABL: ERROR — ABL Error DDR Post Packge Repair Mem Auto Heap Alloc error'),
    0xE2A8: ('AMD ABL: ОШИБКА ABL: DDR Post Package repair Apob Heap Alloc', 'AMD ABL: ПОМИЛКА ABL: DDR Post Package repair Apob Heap Alloc', 'AMD ABL: ERROR — ABL Error for DDR Post Package repair Apob Heap Alloc error'),
    0xE2A9: ('AMD ABL: ОШИБКА ABL: DDR Post Package Repair No PPR Table Heap Aloc', 'AMD ABL: ПОМИЛКА ABL: DDR Post Package Repair No PPR Table Heap Aloc', 'AMD ABL: ERROR — ABL Error for DDR Post Package Repair No PPR Table Heap Aloc error'),
    0xE2AA: ('AMD ABL: ОШИБКА ABL: Ecc Mem Auto Aloc Error', 'AMD ABL: ПОМИЛКА ABL: Ecc Mem Auto Aloc Error', 'AMD ABL: ERROR — ABL Error for Ecc Mem Auto Aloc Error error'),
    0xE2AB: ('AMD ABL: ОШИБКА ABL: Soc Scan Heap Aloc', 'AMD ABL: ПОМИЛКА ABL: Soc Scan Heap Aloc', 'AMD ABL: ERROR — ABL Error for Soc Scan Heap Aloc error'),
    0xE2AC: ('AMD ABL: ОШИБКА ABL: Soc Scan No Die', 'AMD ABL: ПОМИЛКА ABL: Soc Scan No Die', 'AMD ABL: ERROR — ABL Error for Soc Scan No Die error'),
    0xE2AD: ('AMD ABL: ОШИБКА ABL: Nb Tech Heap Aloc', 'AMD ABL: ПОМИЛКА ABL: Nb Tech Heap Aloc', 'AMD ABL: ERROR — ABL Error for Nb Tech Heap Aloc error'),
    0xE2AE: ('AMD ABL: ОШИБКА ABL: No Nb Constructor', 'AMD ABL: ПОМИЛКА ABL: No Nb Constructor', 'AMD ABL: ERROR — ABL Error for No Nb Constructor error'),
    0xE2AF: ('AMD ABL: ОШИБКА ABL: APCB recovery', 'AMD ABL: ПОМИЛКА ABL: APCB recovery', 'AMD ABL: ERROR — ABL Error for APCB recovery error'),
    0xE2B0: ('AMD ABL: ОШИБКА ABL: No Tech Constructor', 'AMD ABL: ПОМИЛКА ABL: No Tech Constructor', 'AMD ABL: ERROR — ABL Error for No Tech Constructor error'),
    0xE2B1: ('AMD ABL: ОШИБКА ABL: ABL1b Auto Alocation', 'AMD ABL: ПОМИЛКА ABL: ABL1b Auto Alocation', 'AMD ABL: ERROR — ABL Error for ABL1b Auto Alocation error'),
    0xE2B2: ('AMD ABL: ОШИБКА ABL: ABL1b No NB Constructor', 'AMD ABL: ПОМИЛКА ABL: ABL1b No NB Constructor', 'AMD ABL: ERROR — ABL Error for ABL1b No NB Constructor error'),
    0xE2B3: ('AMD ABL: ОШИБКА ABL: ABL2 No Nb Constructor', 'AMD ABL: ПОМИЛКА ABL: ABL2 No Nb Constructor', 'AMD ABL: ERROR — ABL Error for ABL2 No Nb Constructor error'),
    0xE2B4: ('AMD ABL: ОШИБКА ABL: ABL3 Auto Allocation', 'AMD ABL: ПОМИЛКА ABL: ABL3 Auto Allocation', 'AMD ABL: ERROR — ABL Error for ABL3 Auto Allocation error'),
    0xE2B5: ('AMD ABL: ОШИБКА ABL: ABL3 No Nb Constructor', 'AMD ABL: ПОМИЛКА ABL: ABL3 No Nb Constructor', 'AMD ABL: ERROR — ABL Error for ABL3 No Nb Constructor error'),
    0xE2B6: ('AMD ABL: ОШИБКА ABL: ABL1b General', 'AMD ABL: ПОМИЛКА ABL: ABL1b General', 'AMD ABL: ERROR — ABL Error for ABL1b General error'),
    0xE2B7: ('AMD ABL: ОШИБКА ABL: ABL2 General', 'AMD ABL: ПОМИЛКА ABL: ABL2 General', 'AMD ABL: ERROR — ABL Error for ABL2 General error'),
    0xE2B8: ('AMD ABL: ОШИБКА ABL: ABL3 General', 'AMD ABL: ПОМИЛКА ABL: ABL3 General', 'AMD ABL: ERROR — ABL Error for ABL3 General error'),
    0xE2B9: ('AMD ABL: ОШИБКА ABL: Get Target Speed', 'AMD ABL: ПОМИЛКА ABL: Get Target Speed', 'AMD ABL: ERROR — ABL Error for Get Target Speed error'),
    0xE2BA: ('AMD ABL: ОШИБКА ABL: Flow P1', 'AMD ABL: ПОМИЛКА ABL: Flow P1', 'AMD ABL: ERROR — ABL Error for Flow P1'),
    0xE2BB: ('AMD ABL: ОШИБКА ABL: No Valid Ddr4 Dimms', 'AMD ABL: ПОМИЛКА ABL: No Valid Ddr4 Dimms', 'AMD ABL: ERROR — ABL Error for No Valid Ddr4 Dimms error'),
    0xE2BC: ('AMD ABL: ОШИБКА ABL: No Dimm Present', 'AMD ABL: ПОМИЛКА ABL: No Dimm Present', 'AMD ABL: ERROR — ABL Error for No Dimm Present error'),
    0xE2BD: ('AMD ABL: ОШИБКА ABL: Flow P2 Family Supprot', 'AMD ABL: ПОМИЛКА ABL: Flow P2 Family Supprot', 'AMD ABL: ERROR — ABL Error for Flow P2 Family Supprot error'),
    0xE2BE: ('AMD ABL: ОШИБКА ABL: Heap Deallocation for PMU Sram Msg Block', 'AMD ABL: ПОМИЛКА ABL: Heap Deallocation for PMU Sram Msg Block', 'AMD ABL: ERROR — ABL Error for Heap Deallocation for PMU Sram Msg Block error'),
    0xE2BF: ('AMD ABL: ОШИБКА ABL: DDR Recovery', 'AMD ABL: ПОМИЛКА ABL: DDR Recovery', 'AMD ABL: ERROR — ABL Error for DDR Recovery error'),
    0xE2C1: ('AMD ABL: ОШИБКА ABL: On Die Thermal', 'AMD ABL: ПОМИЛКА ABL: On Die Thermal', 'AMD ABL: ERROR — ABL Error for On Die Thermal error'),
    0xE2C2: ('AMD ABL: ОШИБКА ABL: Heap Allocation For Dct Struct Amd Ch Def structure', 'AMD ABL: ПОМИЛКА ABL: Heap Allocation For Dct Struct Amd Ch Def structure', 'AMD ABL: ERROR — ABL Error for Heap Allocation For Dct Struct Amd Ch Def structure error'),
    0xE2C3: ('AMD ABL: ОШИБКА ABL: Heap Allocation for PMU SRAM Msg block', 'AMD ABL: ПОМИЛКА ABL: Heap Allocation for PMU SRAM Msg block', 'AMD ABL: ERROR — ABL Error for Heap Allocation for PMU SRAM Msg block error'),
    0xE2C4: ('AMD ABL: ОШИБКА ABL: Heap Phy PLL lock Flure', 'AMD ABL: ПОМИЛКА ABL: Heap Phy PLL lock Flure', 'AMD ABL: ERROR — ABL Error for Heap Phy PLL lock Flure error'),
    0xE2C5: ('AMD ABL: ОШИБКА ABL: Pmu Training', 'AMD ABL: ПОМИЛКА ABL: Pmu Training', 'AMD ABL: ERROR — ABL Error for Pmu Training error'),
    0xE2C6: ('AMD ABL: ОШИБКА ABL: Failure to Load or Verify PMU FW', 'AMD ABL: ПОМИЛКА ABL: Failure to Load or Verify PMU FW', 'AMD ABL: ERROR — ABL Error for Failure to Load or Verify PMU FW error'),
    0xE2C7: ('AMD ABL: ОШИБКА ABL: Allocate for PMU SRAM Msg Block No Init', 'AMD ABL: ПОМИЛКА ABL: Allocate for PMU SRAM Msg Block No Init', 'AMD ABL: ERROR — ABL Error for Allocate for PMU SRAM Msg Block No Init error'),
    0xE2C8: ('AMD ABL: ОШИБКА ABL: Failure BIOS PMU FW Mismatch AGESA PMU FW version', 'AMD ABL: ПОМИЛКА ABL: Failure BIOS PMU FW Mismatch AGESA PMU FW version', 'AMD ABL: ERROR — ABL Error for Failure BIOS PMU FW Mismatch AGESA PMU FW version error'),
    0xE2C9: ('AMD ABL: ОШИБКА ABL: Agesa memory test', 'AMD ABL: ПОМИЛКА ABL: Agesa memory test', 'AMD ABL: ERROR — ABL Error for Agesa memory test error'),
    0xE2CA: ('AMD ABL: ОШИБКА ABL: Deallocate for PMU SRAM Msg Block', 'AMD ABL: ПОМИЛКА ABL: Deallocate for PMU SRAM Msg Block', 'AMD ABL: ERROR — ABL Error for Deallocate for PMU SRAM Msg Block error'),
    0xE2CB: ('AMD ABL: ОШИБКА ABL: Module Type Mismatch RDIMM', 'AMD ABL: ПОМИЛКА ABL: Module Type Mismatch RDIMM', 'AMD ABL: ERROR — ABL Error for Module Type Mismatch RDIMM error'),
    0xE2CC: ('AMD ABL: ОШИБКА ABL: Module type Mismatch LRDIMM', 'AMD ABL: ПОМИЛКА ABL: Module type Mismatch LRDIMM', 'AMD ABL: ERROR — ABL Error for Module type Mismatch LRDIMM error'),
    0xE2CD: ('AMD ABL: ОШИБКА ABL: MEm Auto NVDIM', 'AMD ABL: ПОМИЛКА ABL: MEm Auto NVDIM', 'AMD ABL: ERROR — ABL Error for MEm Auto NVDIM error'),
    0xE2CE: ('AMD ABL: ОШИБКА ABL: Unknowm Responce', 'AMD ABL: ПОМИЛКА ABL: Unknowm Responce', 'AMD ABL: ERROR — ABL Error for Unknowm Responce error'),
    0xE2CF: ('AMD ABL: ОШИБКА ABL: Over Clock Error RRW Test Results', 'AMD ABL: ПОМИЛКА ABL: Over Clock Error RRW Test Results', 'AMD ABL: ERROR — ABL Error for Over Clock Error RRW Test Results Error'),
    0xE2D0: ('AMD ABL: ОШИБКА ABL: Over Clock Error PMU Training', 'AMD ABL: ПОМИЛКА ABL: Over Clock Error PMU Training', 'AMD ABL: ERROR — ABL Error for Over Clock Error PMU Training Error'),
    0xE2D1: ('AMD ABL: ОШИБКА ABL: ABL1 General', 'AMD ABL: ПОМИЛКА ABL: ABL1 General', 'AMD ABL: ERROR — ABL Error for ABL1 General Error'),
    0xE2D2: ('AMD ABL: ОШИБКА ABL: ABL2 General', 'AMD ABL: ПОМИЛКА ABL: ABL2 General', 'AMD ABL: ERROR — ABL Error for ABL2 General Error'),
    0xE2D3: ('AMD ABL: ОШИБКА ABL: ABL3 General', 'AMD ABL: ПОМИЛКА ABL: ABL3 General', 'AMD ABL: ERROR — ABL Error for ABL3 General Error'),
    0xE2D4: ('AMD ABL: ОШИБКА ABL: ABL4 General', 'AMD ABL: ПОМИЛКА ABL: ABL4 General', 'AMD ABL: ERROR — ABL Error for ABL4 General Error'),
    0xE2D5: ('AMD ABL: ОШИБКА ABL: over clock Mem Init', 'AMD ABL: ПОМИЛКА ABL: over clock Mem Init', 'AMD ABL: ERROR — ABL Error over clock Mem Init Error'),
    0xE2D6: ('AMD ABL: ОШИБКА ABL: over clock Mem Other', 'AMD ABL: ПОМИЛКА ABL: over clock Mem Other', 'AMD ABL: ERROR — ABL Error over clock Mem Other Error'),
    0xE2D7: ('AMD ABL: ОШИБКА ABL: ABL6 General', 'AMD ABL: ПОМИЛКА ABL: ABL6 General', 'AMD ABL: ERROR — ABL Error for ABL6 General Error'),
    0xE2D8: ('AMD ABL: ОШИБКА ABL: Event Log', 'AMD ABL: ПОМИЛКА ABL: Event Log', 'AMD ABL: ERROR — ABL Error Event Log Error'),
    0xE2D9: ('AMD ABL: ОШИБКА ABL: FATAL ABL1 Log', 'AMD ABL: ПОМИЛКА ABL: FATAL ABL1 Log', 'AMD ABL: ERROR — ABL Error FATAL ABL1 Log Error'),
    0xE2DA: ('AMD ABL: ОШИБКА ABL: FATAL ABL2 Log', 'AMD ABL: ПОМИЛКА ABL: FATAL ABL2 Log', 'AMD ABL: ERROR — ABL Error FATAL ABL2 Log Error'),
    0xE2DB: ('AMD ABL: ОШИБКА ABL: FATAL ABL3 Log', 'AMD ABL: ПОМИЛКА ABL: FATAL ABL3 Log', 'AMD ABL: ERROR — ABL Error FATAL ABL3 Log Error'),
    0xE2DC: ('AMD ABL: ОШИБКА ABL: FATAL ABL4 Log', 'AMD ABL: ПОМИЛКА ABL: FATAL ABL4 Log', 'AMD ABL: ERROR — ABL Error FATAL ABL4 Log Error'),
    0xE2DD: ('AMD ABL: ОШИБКА ABL: Slave Sync function execution', 'AMD ABL: ПОМИЛКА ABL: Slave Sync function execution', 'AMD ABL: ERROR — ABL Error Slave Sync function execution Error'),
    0xE2DE: ('AMD ABL: ОШИБКА ABL: Slave Sync communicaton with data set to master', 'AMD ABL: ПОМИЛКА ABL: Slave Sync communicaton with data set to master', 'AMD ABL: ERROR — ABL Error Slave Sync communicaton with data set to master Error'),
    0xE2DF: ('AMD ABL: ОШИБКА ABL: Slave broadcast communication from master to slave', 'AMD ABL: ПОМИЛКА ABL: Slave broadcast communication from master to slave', 'AMD ABL: ERROR — ABL Error Slave broadcast communication from master to slave Error'),
    0xE2E0: ('AMD ABL: ОШИБКА ABL: FATAL ABL6 Log', 'AMD ABL: ПОМИЛКА ABL: FATAL ABL6 Log', 'AMD ABL: ERROR — ABL Error FATAL ABL6 Log Error'),
    0xE2E1: ('AMD ABL: ОШИБКА ABL: Slave Offline', 'AMD ABL: ПОМИЛКА ABL: Slave Offline', 'AMD ABL: ERROR — ABL Error Slave Offline Error'),
    0xE2E2: ('AMD ABL: ОШИБКА ABL: Slave Informs Master Error Info', 'AMD ABL: ПОМИЛКА ABL: Slave Informs Master Error Info', 'AMD ABL: ERROR — ABL Error Slave Informs Master Error Info Error'),
    0xE2E3: ('AMD ABL: ОШИБКА ABL: Error Heap Locate for PMU SRAM Msg', 'AMD ABL: ПОМИЛКА ABL: Error Heap Locate for PMU SRAM Msg', 'AMD ABL: ERROR — ABL Error Error Heap Locate for PMU SRAM Msg'),
    0xE2E4: ('AMD ABL: ОШИБКА ABL: ABL2 Auto', 'AMD ABL: ПОМИЛКА ABL: ABL2 Auto', 'AMD ABL: ERROR — ABL Error ABL2 Auto Error'),
    0xE2E5: ('AMD ABL: ОШИБКА ABL: Flow P3 Family support', 'AMD ABL: ПОМИЛКА ABL: Flow P3 Family support', 'AMD ABL: ERROR — ABL Error Flow P3 Family support Error'),
    0xE2E7: ('AMD ABL: ОШИБКА ABL: Mix RDIMM & LRDIMM in a channel', 'AMD ABL: ПОМИЛКА ABL: Mix RDIMM & LRDIMM in a channel', 'AMD ABL: ERROR — ABL Error Mix RDIMM & LRDIMM in a channel'),
    0xE2E8: ('AMD ABL: ОШИБКА ABL: Memory Present on Disconnected Channel', 'AMD ABL: ПОМИЛКА ABL: Memory Present on Disconnected Channel', 'AMD ABL: ERROR — ABL Error Memory Present on Disconnected Channel'),
    0xE2EB: ('AMD ABL: ОШИБКА ABL: MBIST Heap Allocation', 'AMD ABL: ПОМИЛКА ABL: MBIST Heap Allocation', 'AMD ABL: ERROR — ABL Error MBIST Heap Allocation Error'),
    0xE2EC: ('AMD ABL: ОШИБКА ABL: MBIST Results', 'AMD ABL: ПОМИЛКА ABL: MBIST Results', 'AMD ABL: ERROR — ABL Error MBIST Results Error'),
    0xE2ED: ('AMD ABL: ОШИБКА ABL: NO Dimm Smcus Info', 'AMD ABL: ПОМИЛКА ABL: NO Dimm Smcus Info', 'AMD ABL: ERROR — ABL Error NO Dimm Smcus Info Error'),
    0xE2EE: ('AMD ABL: ОШИБКА ABL: Por Max Freq Table', 'AMD ABL: ПОМИЛКА ABL: Por Max Freq Table', 'AMD ABL: ERROR — ABL Error Por Max Freq Table Error'),
    0xE2EF: ('AMD ABL: ОШИБКА ABL: Error Unsupproted DIMM Config', 'AMD ABL: ПОМИЛКА ABL: Error Unsupproted DIMM Config', 'AMD ABL: ERROR — ABL Error Error Unsupproted DIMM Config Error'),
    0xE2F0: ('AMD ABL: ОШИБКА ABL: No Ps Table', 'AMD ABL: ПОМИЛКА ABL: No Ps Table', 'AMD ABL: ERROR — ABL Error No Ps Table Error'),
    0xE2F1: ('AMD ABL: ОШИБКА ABL: Cad Bus Timing Not Found', 'AMD ABL: ПОМИЛКА ABL: Cad Bus Timing Not Found', 'AMD ABL: ERROR — ABL Error Cad Bus Timing Not Found Error'),
    0xE2F2: ('AMD ABL: ОШИБКА ABL: Data Bus Timing Not Found', 'AMD ABL: ПОМИЛКА ABL: Data Bus Timing Not Found', 'AMD ABL: ERROR — ABL Error Data Bus Timing Not Found Error'),
    0xE2F3: ('AMD ABL: ОШИБКА ABL: LrDIMM IBT Not Found', 'AMD ABL: ПОМИЛКА ABL: LrDIMM IBT Not Found', 'AMD ABL: ERROR — ABL Error LrDIMM IBT Not Found Error'),
    0xE2F4: ('AMD ABL: ОШИБКА ABL: Unsupprote Dimm Config Max Freq Error', 'AMD ABL: ПОМИЛКА ABL: Unsupprote Dimm Config Max Freq Error', 'AMD ABL: ERROR — ABL Error Unsupprote Dimm Config Max Freq Error Error'),
    0xE2F5: ('AMD ABL: ОШИБКА ABL: Mr0 Not Found', 'AMD ABL: ПОМИЛКА ABL: Mr0 Not Found', 'AMD ABL: ERROR — ABL Error Mr0 Not Found Error'),
    0xE2F6: ('AMD ABL: ОШИБКА ABL: Obt Pattern Not found', 'AMD ABL: ПОМИЛКА ABL: Obt Pattern Not found', 'AMD ABL: ERROR — ABL Error Obt Pattern Not found Error'),
    0xE2F7: ('AMD ABL: ОШИБКА ABL: Rc10 Op Speed Not FOund', 'AMD ABL: ПОМИЛКА ABL: Rc10 Op Speed Not FOund', 'AMD ABL: ERROR — ABL Error Rc10 Op Speed Not FOund Error'),
    0xE2F8: ('AMD ABL: ОШИБКА ABL: Rc2 Ibt Not Found', 'AMD ABL: ПОМИЛКА ABL: Rc2 Ibt Not Found', 'AMD ABL: ERROR — ABL Error Rc2 Ibt Not Found Error'),
    0xE2F9: ('AMD ABL: ОШИБКА ABL: Rtt Not Found', 'AMD ABL: ПОМИЛКА ABL: Rtt Not Found', 'AMD ABL: ERROR — ABL Error Rtt Not Found Error'),
    0xE2FA: ('AMD ABL: ОШИБКА ABL: Checksum ReStrt Results', 'AMD ABL: ПОМИЛКА ABL: Checksum ReStrt Results', 'AMD ABL: ERROR — ABL Error Checksum ReStrt Results Error'),
    0xE2FB: ('AMD ABL: ОШИБКА ABL: No Chipselect Results', 'AMD ABL: ПОМИЛКА ABL: No Chipselect Results', 'AMD ABL: ERROR — ABL Error No Chipselect Results Error'),
    0xE2FC: ('AMD ABL: ОШИБКА ABL: No Common Cas Latency Results', 'AMD ABL: ПОМИЛКА ABL: No Common Cas Latency Results', 'AMD ABL: ERROR — ABL Error No Common Cas Latency Results Error'),
    0xE2FD: ('AMD ABL: ОШИБКА ABL: Cas Latecncy exceeds Taa Max', 'AMD ABL: ПОМИЛКА ABL: Cas Latecncy exceeds Taa Max', 'AMD ABL: ERROR — ABL Error Cas Latecncy exceeds Taa Max Error'),
    0xE2FE: ('AMD ABL: ОШИБКА ABL: Nvdimm Arm Missmatch Power Policy', 'AMD ABL: ПОМИЛКА ABL: Nvdimm Arm Missmatch Power Policy', 'AMD ABL: ERROR — ABL Error Nvdimm Arm Missmatch Power Policy Error'),
    0xE2FF: ('AMD ABL: ОШИБКА ABL: Nvdimm Arm Missmatch Power Source', 'AMD ABL: ПОМИЛКА ABL: Nvdimm Arm Missmatch Power Source', 'AMD ABL: ERROR — ABL Error Nvdimm Arm Missmatch Power Source Error'),
    0xE300: ('AMD ABL: ОШИБКА ABL: ABL 1 Mem Init', 'AMD ABL: ПОМИЛКА ABL: ABL 1 Mem Init', 'AMD ABL: ERROR — ABL Error ABL 1 Mem Init Error'),
    0xE301: ('AMD ABL: ОШИБКА ABL: ABL 2 Mem Init', 'AMD ABL: ПОМИЛКА ABL: ABL 2 Mem Init', 'AMD ABL: ERROR — ABL Error ABL 2 Mem Init Error'),
    0xE302: ('AMD ABL: ОШИБКА ABL: ABL 4 Mem Init', 'AMD ABL: ПОМИЛКА ABL: ABL 4 Mem Init', 'AMD ABL: ERROR — ABL Error ABL 4 Mem Init Error'),
    0xE303: ('AMD ABL: ОШИБКА ABL: ABL 6 Mem Init', 'AMD ABL: ПОМИЛКА ABL: ABL 6 Mem Init', 'AMD ABL: ERROR — ABL Error ABL 6 Mem Init Error'),
    0xE304: ('AMD ABL: ОШИБКА ABL: ABL 1 error repor', 'AMD ABL: ПОМИЛКА ABL: ABL 1 error repor', 'AMD ABL: ERROR — ABL Error ABL 1 error repor Error'),
    0xE305: ('AMD ABL: ОШИБКА ABL: ABL 2 error repor', 'AMD ABL: ПОМИЛКА ABL: ABL 2 error repor', 'AMD ABL: ERROR — ABL Error ABL 2 error repor Error'),
    0xE306: ('AMD ABL: ОШИБКА ABL: ABL 3 error repor', 'AMD ABL: ПОМИЛКА ABL: ABL 3 error repor', 'AMD ABL: ERROR — ABL Error ABL 3 error repor Error'),
    0xE307: ('AMD ABL: ОШИБКА ABL: ABL 4 error repor', 'AMD ABL: ПОМИЛКА ABL: ABL 4 error repor', 'AMD ABL: ERROR — ABL Error ABL 4 error repor Error'),
    0xE308: ('AMD ABL: ОШИБКА ABL: ABL 6 error repor', 'AMD ABL: ПОМИЛКА ABL: ABL 6 error repor', 'AMD ABL: ERROR — ABL Error ABL 6 error repor Error'),
    0xE309: ('AMD ABL: ОШИБКА ABL: ABL 7 error repor', 'AMD ABL: ПОМИЛКА ABL: ABL 7 error repor', 'AMD ABL: ERROR — ABL Error ABL 7 error repor Error'),
    0xE30A: ('AMD ABL: ОШИБКА ABL: message slave sync function execution', 'AMD ABL: ПОМИЛКА ABL: message slave sync function execution', 'AMD ABL: ERROR — ABL Error message slave sync function execution Error'),
    0xE30B: ('AMD ABL: ОШИБКА ABL: slave offline', 'AMD ABL: ПОМИЛКА ABL: slave offline', 'AMD ABL: ERROR — ABL Error slave offline Error'),
    0xE30C: ('AMD ABL: ОШИБКА ABL: Sync Master', 'AMD ABL: ПОМИЛКА ABL: Sync Master', 'AMD ABL: ERROR — ABL Error Sync Master Error'),
    0xE30D: ('AMD ABL: ОШИБКА ABL: Slave Informs Master Info Message', 'AMD ABL: ПОМИЛКА ABL: Slave Informs Master Info Message', 'AMD ABL: ERROR — ABL Error Slave Informs Master Info Message Error'),
    0xE30E: ('AMD ABL: ОШИБКА ABL: Mix specific vendor LRDIMM with other vendor LRDIMM in a channel', 'AMD ABL: ПОМИЛКА ABL: Mix specific vendor LRDIMM with other vendor LRDIMM in a channel', 'AMD ABL: ERROR — ABL Error Mix specific vendor LRDIMM with other vendor LRDIMM in a channel'),
    0xE30F: ('AMD ABL: ОШИБКА ABL: General Assert', 'AMD ABL: ПОМИЛКА ABL: General Assert', 'AMD ABL: ERROR — ABL Error General Assert Error'),
    0xE310: ('AMD ABL: ОШИБКА ABL: No Dimms On Any Channel in sysem', 'AMD ABL: ПОМИЛКА ABL: No Dimms On Any Channel in sysem', 'AMD ABL: ERROR — ABL Error No Dimms On Any Channel in sysem'),
    0xE316: ('AMD ABL: ОШИБКА ABL: No memory available in system', 'AMD ABL: ПОМИЛКА ABL: No memory available in system', 'AMD ABL: ERROR — ABL Error No memory available in system'),
    0xE320: ('AMD ABL: ОШИБКА ABL: Mixed Ecc and Non-Ecc DIMM in a channel', 'AMD ABL: ПОМИЛКА ABL: Mixed Ecc and Non-Ecc DIMM in a channel', 'AMD ABL: ERROR — ABL Error Mixed Ecc and Non-Ecc DIMM in a channel'),
    0xE321: ('AMD ABL: ОШИБКА ABL: Mixed 3DS and Non-3DS DIMM in a channel', 'AMD ABL: ПОМИЛКА ABL: Mixed 3DS and Non-3DS DIMM in a channel', 'AMD ABL: ERROR — ABL Error Mixed 3DS and Non-3DS DIMM in a channel'),
    0xE322: ('AMD ABL: ОШИБКА ABL: Mixed x4 and x8 DIMM in a channel', 'AMD ABL: ПОМИЛКА ABL: Mixed x4 and x8 DIMM in a channel', 'AMD ABL: ERROR — ABL Error Mixed x4 and x8 DIMM in a channel'),
    0xE327: ('AMD ABL: ОШИБКА ABL: S0i3 DF restore buffer', 'AMD ABL: ПОМИЛКА ABL: S0i3 DF restore buffer', 'AMD ABL: ERROR — ABL Error S0i3 DF restore buffer Error'),
    0xE328: ('AMD ABL: ОШИБКА ABL: CPU OPN Mismatch in case of Multi Socket population', 'AMD ABL: ПОМИЛКА ABL: CPU OPN Mismatch in case of Multi Socket population', 'AMD ABL: ERROR — ABL Error CPU OPN Mismatch in case of Multi Socket population'),
    0xE32A: ('AMD ABL: ОШИБКА — Fatal APCB Checksum Error', 'AMD ABL: ПОМИЛКА — Fatal APCB Checksum Error', 'AMD ABL: ERROR — Fatal APCB Checksum Error'),
    0xE32B: ('AMD ABL: ОШИБКА ABL: BIST Failure', 'AMD ABL: ПОМИЛКА ABL: BIST Failure', 'AMD ABL: ERROR — ABL Error BIST Failure'),
    0xE32C: ('AMD ABL: ОШИБКА ABL: DDR Type Mismatch DDR5', 'AMD ABL: ПОМИЛКА ABL: DDR Type Mismatch DDR5', 'AMD ABL: ERROR — ABL Error DDR Type Mismatch DDR5 Error'),
    0xE32D: ('AMD ABL: ОШИБКА ABL: Mix DIMM with different ECC bit size in a channel', 'AMD ABL: ПОМИЛКА ABL: Mix DIMM with different ECC bit size in a channel', 'AMD ABL: ERROR — ABL Error Mix DIMM with different ECC bit size in a channel'),
    0xE32E: ('AMD ABL: ОШИБКА ABL: No ability to recover I2C bus without power cycling the platform', 'AMD ABL: ПОМИЛКА ABL: No ability to recover I2C bus without power cycling the platform', 'AMD ABL: ERROR — ABL Error No ability to recover I2C bus without power cycling the platform'),
    0xE32F: ('AMD ABL: ОШИБКА ABL: I2C reset failure', 'AMD ABL: ПОМИЛКА ABL: I2C reset failure', 'AMD ABL: ERROR — ABL Error I2C reset failure'),
    0xE330: ('AMD ABL: ОШИБКА ABL: DDR Module Type Mismatch', 'AMD ABL: ПОМИЛКА ABL: DDR Module Type Mismatch', 'AMD ABL: ERROR — ABL Error DDR Module Type Mismatch'),
    0xE331: ('AMD ABL: ОШИБКА ABL: PMIC', 'AMD ABL: ПОМИЛКА ABL: PMIC', 'AMD ABL: ERROR — ABL Error PMIC Error'),
    0xE332: ('AMD ABL: ОШИБКА ABL: Incompatible OPN', 'AMD ABL: ПОМИЛКА ABL: Incompatible OPN', 'AMD ABL: ERROR — ABL Error Incompatible OPN'),
    0xE333: ('AMD ABL: ОШИБКА ABL: No ability to recover I3C bus without power cycling the platform', 'AMD ABL: ПОМИЛКА ABL: No ability to recover I3C bus without power cycling the platform', 'AMD ABL: ERROR — ABL Error No ability to recover I3C bus without power cycling the platform'),
    0xE334: ('AMD ABL: ОШИБКА ABL: I3C reset failure', 'AMD ABL: ПОМИЛКА ABL: I3C reset failure', 'AMD ABL: ERROR — ABL Error I3C reset failure'),
    0xE335: ('AMD ABL: ОШИБКА ABL: Absence of either or both AC-Power GPIO or WLAN GPIO Apcb Data', 'AMD ABL: ПОМИЛКА ABL: Absence of either or both AC-Power GPIO or WLAN GPIO Apcb Data', 'AMD ABL: ERROR — ABL Error Absence of either or both AC-Power GPIO or WLAN GPIO Apcb Data'),
    0xE343: ('AMD ABL: ОШИБКА — ABL DDR DIMM SPD verify CRC failure', 'AMD ABL: ПОМИЛКА — ABL DDR DIMM SPD verify CRC failure', 'AMD ABL: ERROR — ABL DDR DIMM SPD verify CRC failure'),
    0xEACB: ('AMD ABL: ОШИБКА — ABL Alert APCB Failed to Load', 'AMD ABL: ПОМИЛКА — ABL Alert APCB Failed to Load', 'AMD ABL: ERROR — ABL Alert APCB Failed to Load'),
    0xEBC0: ('AMD ABL: ОШИБКА ABL: RRW Test', 'AMD ABL: ПОМИЛКА ABL: RRW Test', 'AMD ABL: ERROR — ABL Error for RRW Test error'),
    0xF1C0: ('AMD ABL: ОШИБКА — ABL 3 GMI/xGMI Initialization Stage 2 Error', 'AMD ABL: ПОМИЛКА — ABL 3 GMI/xGMI Initialization Stage 2 Error', 'AMD ABL: ERROR — ABL 3 GMI/xGMI Initialization Stage 2 Error'),
    0xF2C0: ('AMD ABL: ОШИБКА — ABL 3 GMI/xGMI Initialization Stage 2 Error', 'AMD ABL: ПОМИЛКА — ABL 3 GMI/xGMI Initialization Stage 2 Error', 'AMD ABL: ERROR — ABL 3 GMI/xGMI Initialization Stage 2 Error'),
    0xF3C0: ('AMD ABL: ОШИБКА — ABL 3 GMI/xGMI Initialization Stage 3 Error', 'AMD ABL: ПОМИЛКА — ABL 3 GMI/xGMI Initialization Stage 3 Error', 'AMD ABL: ERROR — ABL 3 GMI/xGMI Initialization Stage 3 Error'),
    0xF4C0: ('AMD ABL: ОШИБКА — ABL 3 GMI/xGMI Initialization Stage 4 Error', 'AMD ABL: ПОМИЛКА — ABL 3 GMI/xGMI Initialization Stage 4 Error', 'AMD ABL: ERROR — ABL 3 GMI/xGMI Initialization Stage 4 Error'),
    0xF5C0: ('AMD ABL: ОШИБКА — ABL 3 GMI/xGMI Initialization Stage 5 Error', 'AMD ABL: ПОМИЛКА — ABL 3 GMI/xGMI Initialization Stage 5 Error', 'AMD ABL: ERROR — ABL 3 GMI/xGMI Initialization Stage 5 Error'),
    0xF6C0: ('AMD ABL: ОШИБКА — ABL 3 GMI/xGMI Initialization Stage 6 Error', 'AMD ABL: ПОМИЛКА — ABL 3 GMI/xGMI Initialization Stage 6 Error', 'AMD ABL: ERROR — ABL 3 GMI/xGMI Initialization Stage 6 Error'),
    0xF9C0: ('AMD ABL: ОШИБКА — ABL 3 GMI/xGMI Initialization Stage 9 Error', 'AMD ABL: ПОМИЛКА — ABL 3 GMI/xGMI Initialization Stage 9 Error', 'AMD ABL: ERROR — ABL 3 GMI/xGMI Initialization Stage 9 Error'),
    0xFAC0: ('AMD ABL: ОШИБКА — ABL 3 GMI/xGMI Initialization Stage 10 Error', 'AMD ABL: ПОМИЛКА — ABL 3 GMI/xGMI Initialization Stage 10 Error', 'AMD ABL: ERROR — ABL 3 GMI/xGMI Initialization Stage 10 Error'),
}

MODULES = {0xA0: 'AMD AGESA', 0xA1: 'AMD AGESA', 0xA5: 'AMD PSP', 0xA6: 'AMD PSP', 0xA7: 'AMD MPM/USB4', 0xA9: 'AMD NBIO', 0xAA: 'AMD NBIO', 0xAB: 'AMD ABL', 0xAC: 'AMD CCX', 0xAD: 'AMD DF', 0xAF: 'AMD FCH', 0xE0: 'AMD ABL', 0xE1: 'AMD ABL', 0xE2: 'AMD ABL', 0xE3: 'AMD ABL', 0xE6: 'AMD ABL', 0xEA: 'AMD ABL'}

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


# ---- Фаза «ОС працює»: після 0x02A7 (ОС увімкнула ACPI) у порт 80 пишуть ОС / EC / SMM,
# тому таблиці AGESA там дають хибні підписи. Поки ОС працює — підписуємо нейтрально (INFO).
# Якщо після ОС знову почався запуск (ABL / SEC / PLTRST / рестарт EC) — це перезапуск: WARN.
OS_BOOT_HI = {0xE0, 0xE1, 0xE2, 0xE3, 0xE6, 0xAB}  # ABL; плюс Insyde SEC 0201 / 0209


def is_boot_post(lo, hi):
    return hi in OS_BOOT_HI or (hi == 0x02 and lo in (0x01, 0x09))


OS_POST_TX = ("код после загрузки ОС (не ошибка)",
              "код після завантаження ОС (не помилка)",
              "code after the OS booted (not an error)")
OS_RESUME_TX = ("выход из сна (S3) — это не перезапуск",
                "вихід зі сну (S3) — це не перезапуск",
                "resume from sleep (S3) — not a restart")


def os_reboot_tx(n):
    return (f"консоль перезапустилась после загрузки ОС (#{n}). Если её не перезагружали и не выключали "
            f"вручную — это сбой: смотрите, что было перед перезапуском",
            f"консоль перезапустилася після завантаження ОС (#{n}). Якщо її не перезавантажували і не вимикали "
            f"вручну — це збій: дивіться, що було перед перезапуском",
            f"the console restarted after the OS booted (#{n}). If nobody rebooted or powered it off by hand, "
            f"this is a fault: check what came right before the restart")


class OsPhase:
    """Стан «ОС працює». Один екземпляр на аналізатор; скидається разом із ним."""

    def __init__(self):
        self.up = False      # після 0x02A7
        self.reboots = 0     # перезапусків після ОС (для висновку → WARN)

    def new_boot(self, sleeping=False):
        """Виклик на ознаці нового запуску. Повертає None | ('resume', tx) | ('reboot', tx)."""
        if not self.up:
            return None
        self.up = False
        if sleeping:
            return "resume", OS_RESUME_TX
        self.reboots += 1
        return "reboot", os_reboot_tx(self.reboots)

    def on_post(self, v):
        if v == 0x02A7:
            self.up = True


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
        self.osp = OsPhase()       # фаза «ОС працює» (коди після 0x02A7)

    def tr(self, ru, uk, en=None):
        return L(self.lang, ru, uk, en)

    def _os_newboot(self, out):
        """Новий запуск: якщо ОС уже працювала — це перезапуск (WARN) або вихід зі сну (INFO)."""
        r = self.osp.new_boot(sleeping=(self.state == "S3"))
        if not r:
            return
        kind, tx = r
        txt = self.tr(*tx)
        if kind == "reboot":
            out.append((WARN, txt)); self.events.append((WARN, txt))
        else:
            out.append((INFO, txt))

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
            self.osp.new_boot(sleeping=(self.state == "S3"))  # перезапуск EC після ОС уже ловить гілка нижче — лише гасимо прапор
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
                self._os_newboot(out)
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
            self._os_newboot(out)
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
            if is_boot_post(lo, hi):
                self._os_newboot(out)   # ознака нового запуску: якщо це після ОС — перезапуск
            if self.osp.up:
                # ОС працює: порт 80 пишуть ОС/EC/SMM — підписуємо нейтрально, без хибних ERR з таблиць
                v = (hi << 8) | lo
                txt = self.tr(*OS_POST_TX)
                self.last_post = (v, txt)
                out.append((INFO, f"0x{v:04X} {txt}"))
            else:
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
            self.osp.on_post(v)   # 0x02A7 вмикає режим «ОС працює»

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
        if self.osp.reboots > 0:
            lv.append(WARN)
        if ERR in lv:
            return ERR
        if self.stages["os"][0] == OK:
            return WARN if WARN in lv else OK
        return WARN if WARN in lv else INFO



# ===================================================== LCD (IT5570) binary profile

LCD_SIGNALS=[("ACIN#",1,0,True),("VDDQ_PWRGD",4,1,False),("NBSWON#",1,3,True),("SUS_ON",2,4,False),
("SLP_S3#",6,6,True),("RUN_ON",7,0,False),("S5_ON",6,2,False),("R_SYSPWROK",9,6,False),
("VR_ON",8,3,False),("EC_RTC_RST",8,5,False),("ALL_SYS_PWRGD",8,4,False),("BAT_ID",8,0,True),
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
 "BAT_ID":       (None, "batt"),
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
 "BAT_ID":       ("Нет связи с батареей: BAT_ID (G10 / ADC0), SMBus BAT_SMBC/BAT_SMBD, сам пакет",
                  "Немає зв'язку з батареєю: BAT_ID (G10 / ADC0), SMBus BAT_SMBC/BAT_SMBD, сам пакет",
                  "No battery link: BAT_ID (G10 / ADC0), SMBus BAT_SMBC/BAT_SMBD, the pack itself"),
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
    ("S5_ON", "S5_ON"), ("BAT_ID", "BAT_ID"), ("SLP_S3#", "SLP_S3#"), ("RUN_ON", "RUN_ON"),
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
        self.osp=OsPhase()          # фаза «ОС працює» (коди після 0x02A7)
        self._pltrst_prev=None      # попередній рівень PLTRST# (для детекції падіння)
    def tr(self,ru,uk,en=None): return L(self.lang,ru,uk,en)
    def _os_newboot(self,out):
        r=self.osp.new_boot(sleeping=False)   # сон на LCD по кадрах не відрізнити
        if not r: return
        kind,tx=r; txt=self.tr(*tx)
        if kind=="reboot": out.append((WARN,txt)); self.events.append((WARN,txt))
        else: out.append((INFO,txt))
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
        if lo in AGESA_TP and hi in (0x00,0x0C,0x14,0x1B,0x5D,0x0D,0x65):
            cat,name=AGESA_TP[lo]; return v,OK,AGESA_CAT[cat][i]+": "+name
        mod=MODULES.get(hi)
        if mod: return v,PLAIN,mod+self.tr(": код не расшифрован",": код не розшифровано",": code not decoded")
        return v,PLAIN,self.tr("код не расшифрован","код не розшифровано","code not decoded")
    def feed_frame(self,fr):
        self.t=fr["ms"]/1000.0
        out=[]
        self.set("ec",OK,"",t=self.t) if self.stages["ec"][0] is None else None
        if fr.get("event_id")==1:
            self._os_newboot(out)   # кадр BOOT = рестарт EC; якщо після ОС — перезапуск
        if fr["state"] is not None:
            self.state=fr["state"]; self.step=fr["step"]
            g=sig_levels(fr["gpio"]); self.levels=g
            for n,(exp,_sus) in LCD_EXPECT.items():
                if g.get(n)==exp: self.sig_reached[n]=True
            pr=g.get("PLTRST#")                       # падіння PLTRST# (1→0) після ОС = скидання = перезапуск
            if self._pltrst_prev==1 and pr==0: self._os_newboot(out)
            self._pltrst_prev=pr
            if fr["state"]==0x50:
                self._os_newboot(out)   # секвенсор пішов заново; якщо після ОС — перезапуск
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
            if is_boot_post(lo,hi):
                self._os_newboot(out)   # ознака нового запуску: якщо після ОС — перезапуск
            if self.osp.up:
                # ОС працює: порт 80 пишуть ОС/EC/SMM — підписуємо нейтрально, без хибних ERR
                v=(hi<<8)|lo; txt=self.tr(*OS_POST_TX)
                self.last_post=(v,txt); self.posts_seen+=1
                out.append((INFO,f"0x{v:04X} {txt}"))
            else:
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
            self.osp.on_post(v)   # 0x02A7 вмикає режим «ОС працює»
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
        if self.osp.reboots>0: lv.append(WARN)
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
        try:
            import hint_images as hi          # вбудовані фото (як wiring_images)
        except Exception:
            hi = None
        win = tk.Toplevel(self.root)
        win.title(self.tr("Точки замера", "Точки замеру", "Probe points") + " — " + key)
        win.geometry("880x660")
        imgs = getattr(hi, "HINT_IMAGES", {}) if hi is not None else {}
        if not items or not imgs:
            tk.Label(win, justify="left", padx=14, pady=14, font=("Segoe UI", 10),
                     text=self.tr("Нет фото для этого этапа.",
                                  "Немає фото для цього етапу.",
                                  "No photos for this stage.")).pack(fill="both", expand=True)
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
        for fn, cap in items:
            data = imgs.get(fn)
            if not data:
                continue
            cap = self.tr(*cap) if isinstance(cap, (tuple, list)) else cap
            tk.Label(inner, text="● " + cap, anchor="w", font=("Segoe UI", 10, "bold"),
                     padx=10).pack(fill="x", pady=(10, 2))
            img = tk.PhotoImage(data="".join(data) if isinstance(data, (tuple, list)) else data)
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
