"""The setup guide: for every source, what it adds, what the person does step by step (with minutes and the exact
values to paste), what the agent checks, and the known pitfalls. One text for both readers: the agent runs
`python3 -m mealth guide <source>`, the person sees the same steps on the Connect page.

Checked against the vendors' pages on 2026-12-06. Field labels on vendor forms come from the vendors' docs where they
publish them, otherwise from several setup guides; the agent still compares them with the screen the person sees.
"""
from __future__ import annotations

ORDER = ("apple_health", "oura", "garmin", "withings", "whoop", "pulse", "food")


def _t(ru: str, en: str) -> dict:
    return {"ru": ru, "en": en}


def values(config) -> dict:
    port, callback = config.data.get("port", 8780), config.data.get("callback_port", 8781)
    return {
        "redirect": f"http://localhost:{callback}/callback",
        "redirect_https": f"https://localhost:{callback}/callback",
        "home": f"http://localhost:{port}/",
        "privacy": f"http://localhost:{port}/privacy",
        "project": str(config.root),
    }


def sources(config) -> dict:
    v = values(config)
    cd = f'cd "{v["project"]}" && '
    result = {
        "apple_health": {
            "name": "Apple Health",
            "devices": _t("iPhone, Apple Watch и всё, что пишет в «Здоровье»: Oura, Renpho, Withings, Garmin, Zepp…",
                          "iPhone, Apple Watch and everything that writes to Health: Oura, Renpho, Withings, Garmin, Zepp…"),
            "adds": _t("Годы истории сразу, без ключей и сайтов разработчика. Свежесть — как у последнего экспорта.",
                       "Years of history at once, no keys or developer sites. As fresh as the last export."),
            "needs": _t("iPhone.", "An iPhone."),
            "steps": [
                {"who": "person", "minutes": 2,
                 "do": _t("На iPhone: «Здоровье» → фото профиля → пролистай вниз до раздела «Конфиденциальность» → «Приложения» → приложение кольца или весов → «Включить все». Так для каждого устройства.",
                          "On the iPhone: Health → profile picture → scroll down to Privacy → Apps → the ring's or scale's app → Turn On All. Repeat for each device."),
                 "why": _t("Без этого в экспорте не будет данных устройства.", "Otherwise the export has no data from that device.")},
                {"who": "person", "minutes": 1, "wait_minutes": 5,
                 "wait": _t("iPhone готовит файл 1–10 минут. Пока ждёшь: если Мак и iPhone на разных Apple ID, на Маке Пункт управления → AirDrop → «Для всех на 10 минут».",
                            "the iPhone prepares the file for 1–10 minutes. Meanwhile, if the Mac and iPhone use different Apple IDs: on the Mac, Control Center → AirDrop → Everyone for 10 minutes."),
                 "do": _t("«Здоровье» → фото профиля → последняя кнопка на странице, экспорт всех данных (Export All Health Data) → подтверди экспорт. Не закрывай «Здоровье», пока не появится меню «Поделиться».",
                          "Health → profile picture → last button Export All Health Data → Export. Keep Health open until the Share sheet appears."),
                 "why": _t("Это и есть файл со всей историей.", "This is the file with the whole history.")},
                {"who": "person", "minutes": 2,
                 "do": _t("В меню «Поделиться» выбери AirDrop → свой Мак. Файл придёт в «Загрузки».",
                          "In the Share sheet choose AirDrop → your Mac. The file lands in Downloads."),
                 "why": _t("Файл весит сотни мегабайт: AirDrop быстрее почты и мессенджеров.",
                           "The file is hundreds of megabytes: AirDrop is faster than mail or messengers.")},
                {"who": "agent", "minutes": 3,
                 "do": _t("Агент: import-apple --find, затем import-apple <файл>; проверяет счёт, источники и даты и просит тебя сверить три карточки на странице с приложениями устройств.",
                          "Agent: import-apple --find, then import-apple <file>; checks counts, sources and dates, and asks you to compare three cards on the page with the devices' apps."),
                 "check": "python3 -m mealth import-apple --find"},
            ],
            "pitfalls": [
                _t("Экспорт большой (100 МБ – 2 ГБ) и долгий; на старом iPhone — до 10–15 минут.", "The export is big (100 MB – 2 GB) and slow; up to 10–15 minutes on an older iPhone."),
                _t("AirDrop не видит Мак → оба устройства рядом, Wi‑Fi и Bluetooth включены; на Маке: Пункт управления → AirDrop → «Для всех на 10 минут».",
                   "AirDrop does not see the Mac → keep both close with Wi‑Fi and Bluetooth on; on the Mac: Control Center → AirDrop → Everyone for 10 minutes."),
                _t("Запасной путь — «Сохранить в Файлы» → iCloud Drive. Но тогда файл пройдёт через iCloud: только с согласия человека, а после импорта его стоит удалить из iCloud.",
                   "Fallback: Save to Files → iCloud Drive. The file then passes through iCloud: only with the person's consent, and delete it from iCloud after the import."),
                _t("Файл в iCloud Drive может быть ещё не скачан на Мак: import-apple сам его докачает.", "A file in iCloud Drive may not be downloaded to the Mac yet: import-apple downloads it."),
                _t("На iPhone не по-английски файлы называются иначе (например «экспорт.zip»): импорт находит данные по содержимому.",
                   "On an iPhone in another language the files have other names: the import finds the data by its content."),
                _t("Экспорт — снимок. Для свежих данных без повторного экспорта подключают API устройства.", "The export is a snapshot. For fresh data without re-exporting, connect the device's API."),
                _t("Oura пишет в «Здоровье», только если это включено в приложении Oura: меню ☰ → Settings → Data sharing: Apple Health → Connect to Health. Туда идут сон со стадиями, пульс, шаги; HRV за ночь и готовность — только через API Oura.",
                   "Oura writes to Health only if the Oura app allows it: menu ☰ → Settings → Data sharing: Apple Health → Connect to Health. Sleep with stages, heart rate and steps go there; night HRV and readiness only through the Oura API."),
                _t("Весы Withings пишут в «Здоровье» из приложения Withings: профиль → шестерёнка → Export health data to Apple Health. Аккаунтам, созданным после 13 октября 2026 года, для этого нужна подписка Withings+ — тогда бесплатный путь — API Withings.",
                   "Withings scales write to Health from the Withings app: Profile → gear → Export health data to Apple Health. Accounts created after 13 October 2026 need Withings+ for that — then the free path is the Withings API."),
            ],
        },
        "oura": {
            "name": "Oura",
            "devices": _t("Кольцо Oura (Gen 3, Ring 4)", "Oura Ring (Gen 3, Ring 4)"),
            "adds": _t("Готовность, оценка сна, HRV за ночь, отклонение температуры и свежие данные каждый день — в Apple Health этого нет.",
                       "Readiness, sleep score, night HRV, temperature deviation and fresh data every day — not in Apple Health."),
            "needs": _t("Активная подписка Oura Membership (для Gen 3 и Ring 4 без неё API не отдаёт данные).",
                        "An active Oura Membership (without it the API gives no data for Gen 3 and Ring 4)."),
            "steps": [
                {"who": "person", "minutes": 2, "url": "https://developer.ouraring.com/",
                 "do": _t("Открой портал разработчика Oura → «Sign In» аккаунтом кольца (Oura пришлёт код на почту).", "Open the Oura Developer Portal → Sign In with your ring's account (Oura emails a code)."),
                 "why": _t("Своё «приложение» даёт ключи только для твоих данных.", "Your own app gives keys to your data only.")},
                {"who": "person", "minutes": 3,
                 "do": _t("Создай новое приложение и заполни поля значениями ниже (каких полей нет — пропусти). Права (scopes): отметь daily, heartrate и spo2 — MEALTH просит все три, лишнее потом можно снять на экране согласия. Прими соглашение Oura API → создай.",
                          "Create a new application and fill the fields with the values below (skip any the form lacks). Scopes: tick daily, heartrate and spo2 — MEALTH asks for all three; you can untick some on the consent screen later. Accept the Oura API agreement → create."),
                 "copy": [("Display Name", "MEALTH"), ("Description", "Personal dashboard on my own Mac"),
                          ("Website", v["home"]), ("Privacy Policy", v["privacy"]), ("Terms of Service", v["privacy"]),
                          ("Redirect URI", v["redirect"]), ("Scopes", "daily heartrate spo2")],
                 "why": _t("Адрес возврата должен совпасть буква в букву, иначе Oura откажет.", "The redirect address must match exactly or Oura refuses.")},
                {"who": "person", "minutes": 2,
                 "do": _t("Открой созданное приложение: там Client ID и Client Secret. В Терминале выполни команду ниже, вставь их (секрет при вводе не виден), в браузере нажми «Allow».",
                          "Open the new application: it shows Client ID and Client Secret. In Terminal run the command below, paste them (the secret stays hidden), press Allow in the browser."),
                 "copy": [("Terminal", cd + "python3 -m mealth connect oura")],
                 "why": _t("Секрет идёт сразу в Связку ключей, не в чат.", "The secret goes straight to the Keychain, not to the chat.")},
                {"who": "agent", "minutes": 1, "do": _t("Команда connect сама загружает 90 дней. Агент проверяет счёт и даты и просит сверить три карточки на странице с приложением Oura.",
                                                        "The connect command loads 90 days itself. Agent checks counts and dates and asks you to compare three cards on the page with the Oura app."),
                 "check": "python3 -m mealth status"},
            ],
            "pitfalls": [
                _t("Нет подписки → API отвечает 403. Проверь в приложении Oura: профиль → Membership.", "No membership → the API answers 403. Check in the Oura app: profile → Membership."),
                _t("Форма не принимает http://localhost → впиши " + v["redirect_https"] + " и подключай с --paste --redirect " + v["redirect_https"] + ": после Allow скопируй адрес страницы с ошибкой в Терминал.",
                   "The form refuses http://localhost → enter " + v["redirect_https"] + " and connect with --paste --redirect " + v["redirect_https"] + ": after Allow copy the error page's address into Terminal."),
                _t("Если на форме отмечено меньше прав, чем просит MEALTH, Oura откажет. Отметь daily, heartrate, spo2.", "If the form enables fewer scopes than MEALTH asks for, Oura refuses. Enable daily, heartrate, spo2."),
                _t("На экране согласия можно снять галочки — MEALTH тогда просто пропустит эти данные.", "You can untick scopes on the consent screen — MEALTH then skips that data."),
                _t("Сон появляется в API после того, как ты открыл приложение Oura утром.", "Sleep reaches the API after you open the Oura app in the morning."),
                _t("Старый кабинет cloud.ouraring.com/oauth/applications — только для правки старых приложений; новые создаются на developer.ouraring.com. Подписи полей новой формы Oura не публикует.",
                   "The old cloud.ouraring.com/oauth/applications only edits old apps; new ones are created at developer.ouraring.com. Oura does not publish the new form's field labels."),
                _t("Если Oura уже пишет сон в «Здоровье», API нужен ради готовности, оценки сна и HRV за ночь.", "If Oura already writes sleep to Health, the API is for readiness, sleep score and night HRV."),
            ],
        },
        "garmin": {
            "name": "Garmin",
            "devices": _t("Часы Garmin, весы Garmin Index", "Garmin watches, Garmin Index scale"),
            "adds": _t("Шаги, сон, стресс, Body Battery, HRV, VO₂ max и вес прямо из Garmin Connect, без экспорта.",
                       "Steps, sleep, stress, Body Battery, HRV, VO₂ max and weight straight from Garmin Connect, no export."),
            "needs": _t("Аккаунт Garmin Connect. Personal API открыт частным лицам с октября 2026 года; ключ — только для себя.",
                        "A Garmin Connect account. The Personal API is open to individuals since October 2026; the key is for yourself only."),
            "steps": [
                {"who": "person", "minutes": 2, "url": "https://connect.garmin.com/app/settings/personalApiToken",
                 "do": _t("Открой ссылку (Garmin Connect в браузере → настройки → Personal API Key) → «Create Key» → прими условия → срок 1 год → «Create». Ключ показывают один раз — скопируй его сразу.",
                          "Garmin Connect on the web → Profile & Account → Settings → Personal API Key → Create Key → accept the terms → expiry 1 year → Create. The key is shown once."),
                 "why": _t("Год — чтобы не пересоздавать ключ каждый месяц.", "A year, so you don't recreate the key every month.")},
                {"who": "person", "minutes": 1, "do": _t("В Терминале выполни команду ниже и вставь ключ (он не виден при вводе).",
                                                         "In Terminal run the command below and paste the key (hidden while typing)."),
                 "copy": [("Terminal", cd + "python3 -m mealth connect garmin")]},
                {"who": "agent", "minutes": 5, "do": _t("Агент смотрит настоящие ответы Garmin и сам пишет сопоставление полей, потом загружает 30 дней.",
                                                        "Agent looks at Garmin's real replies, writes the field mapping, then loads 30 days."),
                 "check": "python3 -m mealth garmin inspect daily-summaries"},
            ],
            "pitfalls": [
                _t("Ключ виден только при создании: потерял — удали и создай новый.", "The key is shown only once: lost it — delete and create a new one."),
                _t("Ключ истекает (30 дней – 1 год); Garmin пишет на почту за неделю. Потом — новый ключ и connect garmin.", "The key expires (30 days – 1 year); Garmin emails a week before. Then a new key and connect garmin."),
                _t("Ключ нельзя отдавать сервисам и другим людям — это запрещают условия Garmin.", "Never give the key to services or other people — Garmin's terms forbid it."),
                _t("Названия полей в ответах Garmin агент не угадывает, а читает из настоящего ответа.", "The agent does not guess Garmin's field names, it reads them from a real reply."),
            ],
        },
        "withings": {
            "name": "Withings",
            "devices": _t("Весы Withings (Body, Body+, Body Comp, Body Scan…)", "Withings scales (Body, Body+, Body Comp, Body Scan…)"),
            "adds": _t("Каждое взвешивание и состав тела через минуту после взвешивания, без экспорта.",
                       "Every weigh-in and body composition a minute after you step off, no export."),
            "needs": _t("Аккаунт Withings.", "A Withings account."),
            "steps": [
                {"who": "person", "minutes": 1, "url": "https://developer.withings.com/dashboard/",
                 "do": _t("Открой кабинет разработчика Withings и войди своим аккаунтом Withings.", "Open the Withings developer dashboard and sign in with your Withings account.")},
                {"who": "person", "minutes": 3,
                 "do": _t("«Create an application» → «Public API integration» → заполни поля значениями ниже, логотип не нужен → сохрани.",
                          "Create an application → Public API integration → fill the fields with the values below, no logo needed → save."),
                 "copy": [("Application name", "MEALTH"), ("Description", "Personal dashboard on my own Mac"),
                          ("Callback URL", v["redirect"])]},
                {"who": "person", "minutes": 2,
                 "do": _t("Скопируй Client ID и Secret со страницы приложения. В Терминале выполни команду ниже, вставь их, нажми «Allow».",
                          "Copy Client ID and Secret from the app page. In Terminal run the command below, paste them, press Allow."),
                 "copy": [("Terminal", cd + "python3 -m mealth connect withings")]},
                {"who": "agent", "minutes": 1, "do": _t("Команда connect сама загружает год взвешиваний. Агент проверяет счёт и даты и просит сверить три карточки на странице с приложением Withings.",
                                                        "The connect command loads a year of weigh-ins itself. Agent checks counts and dates and asks you to compare three cards on the page with the Withings app."),
                 "check": "python3 -m mealth status"},
            ],
            "pitfalls": [
                _t("Код после «Allow» живёт 30 секунд: подключай сразу, не отвлекаясь.", "The code after Allow lives 30 seconds: connect right away."),
                _t("Форма требует https → впиши " + v["redirect_https"] + " и подключай с --paste --redirect " + v["redirect_https"] + ", вставляя адрес страницы сразу.",
                   "The form insists on https → enter " + v["redirect_https"] + " and connect with --paste --redirect " + v["redirect_https"] + ", pasting the page address at once."),
                _t("Если весы уже пишут в Apple Health, API нужен только ради свежести без экспорта.", "If the scale already writes to Apple Health, the API only adds freshness without exports."),
                _t("Аккаунтам Withings, созданным после 13 октября 2026 года, передача в «Здоровье» нужна с Withings+; API Withings для своих данных — без подписки.",
                   "Withings accounts created after 13 October 2026 need Withings+ to send data to Health; the Withings API for your own data needs none."),
            ],
        },
        "whoop": {
            "name": "WHOOP",
            "devices": _t("Браслет WHOOP", "WHOOP strap"),
            "adds": _t("Восстановление, нагрузка (strain), сон и HRV из WHOOP каждый день; живой пульс по Bluetooth.",
                       "Recovery, strain, sleep and HRV from WHOOP every day; live pulse over Bluetooth."),
            "needs": _t("Аккаунт WHOOP с активной подпиской.", "A WHOOP account with an active membership."),
            "steps": [
                {"who": "person", "minutes": 2, "url": "https://developer-dashboard.whoop.com/",
                 "do": _t("Войди в WHOOP Developer Dashboard своим аккаунтом WHOOP. Он сначала попросит создать команду (Team): любое имя → «Create Team».",
                          "Sign in to the WHOOP Developer Dashboard with your WHOOP account. It first asks for a Team: any name → Create Team.")},
                {"who": "person", "minutes": 3, "url": "https://developer-dashboard.whoop.com/apps/create",
                 "do": _t("Создай приложение: поля — значения ниже, отметь все права из списка → «Create».",
                          "Create an app: fields — the values below, tick every scope in the list → Create."),
                 "copy": [("Name", "MEALTH"), ("Privacy Policy", v["privacy"]), ("Redirect URL", v["redirect"]),
                          ("Scopes", "read:recovery read:sleep read:cycles read:workout read:body_measurement offline")]},
                {"who": "person", "minutes": 2,
                 "do": _t("Скопируй Client ID и Client Secret. В Терминале выполни команду ниже, вставь их, нажми «Allow».",
                          "Copy Client ID and Client Secret. In Terminal run the command below, paste them, press Allow."),
                 "copy": [("Terminal", cd + "python3 -m mealth connect whoop")]},
                {"who": "agent", "minutes": 1, "do": _t("Команда connect сама загружает 90 дней. Агент проверяет счёт и даты и просит сверить три карточки на странице с приложением WHOOP.",
                                                        "The connect command loads 90 days itself. Agent checks counts and dates and asks you to compare three cards on the page with the WHOOP app."),
                 "check": "python3 -m mealth status"},
            ],
            "pitfalls": [
                _t("Без права offline WHOOP не выдаёт refresh-токен, и подключение отвалится через час.", "Without the offline scope WHOOP gives no refresh token and the connection dies within an hour."),
                _t("WHOOP меняет refresh-токен при каждом обновлении; MEALTH обновляет его только когда Мак полностью проснулся.", "WHOOP rotates the refresh token on every refresh; MEALTH refreshes only when the Mac is fully awake."),
                _t("Новое приложение работает в режиме Sandbox (до 10 человек) — для себя этого хватает, заявку подавать не нужно.", "A new app runs in Sandbox (up to 10 members) — enough for yourself, no review request needed."),
                _t("В документации WHOOP примеры адреса возврата только https:// и whoop://, но приложение с http://localhost в конце 2026 года работало. Если форма откажет — впиши " + v["redirect_https"] + " и подключай с --paste --redirect " + v["redirect_https"] + ".",
                   "WHOOP's docs show only https:// and whoop:// redirect examples, yet an app with http://localhost worked in late 2026. If the form refuses, enter " + v["redirect_https"] + " and connect with --paste --redirect " + v["redirect_https"] + "."),
            ],
        },
        "pulse": {
            "name": _t("Живой пульс", "Live pulse"),
            "devices": _t("Нагрудные датчики (Polar, Garmin HRM, Wahoo), WHOOP в режиме Heart Rate Broadcast", "Chest straps (Polar, Garmin HRM, Wahoo), WHOOP in Heart Rate Broadcast"),
            "adds": _t("Пульс на странице в реальном времени, с бьющимся сердцем.", "Your pulse on the page in real time, with a beating heart."),
            "needs": _t("Датчик со стандартной трансляцией пульса по Bluetooth и Xcode Command Line Tools. Oura и Apple Watch так не умеют.",
                        "A sensor with standard Bluetooth heart-rate broadcast and Xcode Command Line Tools. Oura and Apple Watch don't do this."),
            "steps": [
                {"who": "person", "minutes": 1, "do": _t("Включи трансляцию: WHOOP — в приложении WHOOP, «Heart Rate Broadcast»; нагрудный датчик — просто надень.",
                                                         "Turn on broadcast: WHOOP — Heart Rate Broadcast in the WHOOP app; a chest strap — just put it on.")},
                {"who": "agent", "minutes": 2, "do": _t("Агент собирает и ставит маленькое фоновое приложение «MEALTH Pulse».", "Agent builds and installs the small background app MEALTH Pulse."),
                 "check": "scripts/pulse/install_pulse_receiver.sh <project> [name]"},
                {"who": "person", "minutes": 1, "do": _t("macOS спросит, можно ли «MEALTH Pulse» использовать Bluetooth → «Разрешить».",
                                                         "macOS asks whether MEALTH Pulse may use Bluetooth → Allow.")},
            ],
            "pitfalls": [
                _t("Нет swiftc → `xcode-select --install`, окно установки, 5–15 минут загрузки.", "No swiftc → `xcode-select --install`, an install dialog, 5–15 minutes of download."),
                _t("Пропустил вопрос про Bluetooth → Системные настройки → Конфиденциальность и безопасность → Bluetooth → включи MEALTH Pulse.",
                   "Missed the Bluetooth question → System Settings → Privacy & Security → Bluetooth → turn on MEALTH Pulse."),
                _t("Приложение собирается на этом Маке, поэтому Gatekeeper его не блокирует; копию с другого Мака не переносить — пересобрать.",
                   "The app is built on this Mac, so Gatekeeper does not block it; don't copy a build from another Mac — rebuild."),
                _t("Каждая пересборка меняет подпись: macOS спросит про Bluetooth снова.", "Every rebuild changes the signature: macOS asks about Bluetooth again."),
                _t("Датчик держит одно-два подключения: закрой другие приложения, которые к нему подключены.", "A strap keeps one or two connections: close other apps connected to it."),
            ],
        },
        "food": {
            "name": _t("Дневник еды", "Food diary"),
            "devices": _t("Приложение питания, чат с AI или заметки", "A nutrition app, an AI chat or notes"),
            "adds": _t("Сколько съедено; вместе с весами — сколько тело тратит на самом деле.", "What you ate; with a scale — what your body really spends."),
            "needs": _t("Итог дня: калории (и по желанию белок).", "A day's total: calories (and protein if you like)."),
            "steps": [
                {"who": "person", "minutes": 1, "do": _t("Назови агенту итог дня или включи в приложении питания запись в «Здоровье».",
                                                         "Tell the agent the day's total, or let your nutrition app write to Health.")},
                {"who": "agent", "minutes": 1, "do": _t("Агент записывает итог с источником.", "Agent records the total with its source."),
                 "check": "python3 -m mealth food add --day <YYYY-MM-DD> --kcal <N> --source \"<diary>\""},
            ],
            "pitfalls": [
                _t("Итог, названный до конца дня, помечается «день не закончен» и не идёт в баланс.", "A total stated before the day ends is marked 'day not over' and stays out of the balance."),
                _t("Баланс энергии включается после 7 полных дней дневника и 6 дней взвешиваний с долей жира.", "The energy balance starts after 7 complete diary days and 6 weigh-in days with body fat."),
            ],
        },
    }
    for source in result.values():  # the person's time is the sum of their own steps, never a separate guess
        source["person_minutes"] = sum(step["minutes"] for step in source["steps"] if step["who"] == "person")
        source["wait_minutes"] = sum(step.get("wait_minutes", 0) for step in source["steps"])
    return result


MAC_PITFALLS = [
    _t("Нет python3 → macOS предложит поставить Command Line Tools: «Установить», 5–15 минут.", "No python3 → macOS offers the Command Line Tools: Install, 5–15 minutes."),
    _t("Порты 8780/8781 заняты другой программой → агент выбирает свободные и пишет их в mealth.json до создания приложений у производителей.",
       "Ports 8780/8781 taken by another program → the agent picks free ones and writes them to mealth.json before any vendor app is created."),
    _t("Часовой пояс Мака не совпадает с тем, где человек живёт → сутки считаются по поясу из mealth.json.", "The Mac's time zone differs from where the person lives → days follow the zone in mealth.json."),
    _t("Секреты вводит только человек в своём Терминале: агент не может и не должен их видеть.", "Only the person types secrets, in their own Terminal: the agent cannot and must not see them."),
    _t("Мак спит → фоновое обновление пропускает раз и пробует снова через 15 минут.", "The Mac sleeps → the background sync skips and retries in 15 minutes."),
]


def text(item, language: str) -> str:
    return item.get(language, item.get("en", "")) if isinstance(item, dict) else str(item)


def person_time(source: dict, language: str) -> str:
    """'Person's time: ~6 min of actions + ~5 min waiting': the two are never added into one promise."""
    ru = language == "ru"
    line = ("Время человека: ~" if ru else "Person's time: ~") + f"{source['person_minutes']} " + ("мин действий" if ru else "min of actions")
    if source.get("wait_minutes"):
        line += f" + ~{source['wait_minutes']} " + ("мин ожидания" if ru else "min waiting")
    return line


def describe(config, name: str | None = None, language: str | None = None) -> str:
    """Plain text for the agent: steps with 'Step i of n · ~m min', the values to paste and the pitfalls."""
    language = language or config.language
    every = sources(config)
    names = [name] if name else list(ORDER)
    lines = []
    for key in names:
        source = every[key]
        steps = source["steps"]
        lines += [f"## {text(source['name'], language)} ({key})",
                  ("Даёт: " if language == "ru" else "Adds: ") + text(source["adds"], language),
                  ("Нужно: " if language == "ru" else "Needs: ") + text(source["needs"], language),
                  person_time(source, language), ""]
        for index, step in enumerate(steps, 1):
            who = {"person": "человек" if language == "ru" else "person", "agent": "агент" if language == "ru" else "agent"}[step["who"]]
            lines.append(f"{'Шаг' if language == 'ru' else 'Step'} {index}/{len(steps)} · ~{step['minutes']} {'мин' if language == 'ru' else 'min'} · {who}: "
                         + text(step["do"], language))
            if step.get("why"):
                lines.append("   " + ("Зачем: " if language == "ru" else "Why: ") + text(step["why"], language))
            if step.get("wait"):
                lines.append("   " + ("Ждать: " if language == "ru" else "Wait: ") + text(step["wait"], language))
            if step.get("url"):
                lines.append("   " + step["url"])
            for label, value in step.get("copy", []):
                lines.append(f"   {label}: {value}")
            if step.get("check"):
                lines.append("   $ " + step["check"])
        lines.append("Подводные камни:" if language == "ru" else "Pitfalls:")
        lines += ["- " + text(item, language) for item in source["pitfalls"]]
        lines.append("")
    if not name:
        lines.append("Мак:" if language == "ru" else "Mac:")
        lines += ["- " + text(item, language) for item in MAC_PITFALLS]
    return "\n".join(lines)


def for_page(config, language: str) -> dict:
    """The same guide, localized, for the Connect page."""
    page = {}
    for key, source in sources(config).items():
        page[key] = {
            "name": text(source["name"], language), "devices": text(source["devices"], language),
            "adds": text(source["adds"], language), "needs": text(source["needs"], language),
            "person_minutes": source["person_minutes"], "wait_minutes": source["wait_minutes"],
            "steps": [{"who": step["who"], "minutes": step["minutes"], "do": text(step["do"], language),
                       "why": text(step.get("why", ""), language), "wait": text(step.get("wait", ""), language),
                       "url": step.get("url"), "copy": [{"label": label, "value": value} for label, value in step.get("copy", [])]}
                      for step in source["steps"]],
            "pitfalls": [text(item, language) for item in source["pitfalls"]],
        }
    return page
