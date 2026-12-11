"""Bot texts in Uzbek, Russian and English."""

from datetime import datetime

LANGS = ("uz", "ru", "en")
DEFAULT_LANG = "uz"
LANG_NAMES = {"uz": "🇺🇿 O'zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English"}
LLM_LANGUAGE = {"uz": "o'zbek", "ru": "rus", "en": "ingliz"}

CHOOSE_LANG = "🇺🇿 Tilni tanlang\n🇷🇺 Выберите язык\n🇬🇧 Choose language"

DEMO_NOTE = {
    "uz": "<i>ℹ️ Norasmiy demo-prototip: yozuvlar klinikaga yuborilmaydi. "
    "Rasmiy qabul: +998 55 515-11-11 yoki @vivameduzbot.</i>",
    "ru": "<i>ℹ️ Неофициальный демо-прототип: записи не передаются в клинику. "
    "Официальная запись: +998 55 515-11-11 или @vivameduzbot.</i>",
    "en": "<i>ℹ️ Unofficial demo prototype: bookings are not sent to the clinic. "
    "Official booking: +998 55 515-11-11 or @vivameduzbot.</i>",
}

TEXTS: dict[str, dict[str, str]] = {
    "welcome": {
        "uz": "Assalomu alaykum, {name}! 👋\n<b>{clinic}</b> Telegram botiga xush kelibsiz.",
        "ru": "Здравствуйте, {name}! 👋\nДобро пожаловать в Telegram-бот <b>{clinic}</b>.",
        "en": "Hello, {name}! 👋\nWelcome to the <b>{clinic}</b> Telegram bot.",
    },
    "lang_set": {"uz": "✅ Til: O'zbekcha", "ru": "✅ Язык: русский", "en": "✅ Language: English"},
    "ask_phone": {
        "uz": "Quyidagi tugmani bosing (📲 Telefon raqamimni yuborish) va telefon raqamingizni yuboring.",
        "ru": "Нажмите кнопку ниже (📲 Отправить мой номер), чтобы отправить номер телефона.",
        "en": "Tap the button below (📲 Share my phone number) to send your phone number.",
    },
    "btn_phone": {
        "uz": "📲 Telefon raqamimni yuborish",
        "ru": "📲 Отправить мой номер",
        "en": "📲 Share my phone number",
    },
    "btn_back": {"uz": "⬅️ Orqaga", "ru": "⬅️ Назад", "en": "⬅️ Back"},
    "not_your_contact": {
        "uz": "Iltimos, tugma orqali o'zingizning raqamingizni yuboring.",
        "ru": "Пожалуйста, отправьте свой номер с помощью кнопки.",
        "en": "Please send your own number using the button.",
    },
    "phone_saved": {
        "uz": "Rahmat! Raqamingiz saqlandi: {phone}\n\nQuyidagi menyudan kerakli bo'limni tanlang 👇",
        "ru": "Спасибо! Номер сохранён: {phone}\n\nВыберите нужный раздел в меню ниже 👇",
        "en": "Thank you! Your number is saved: {phone}\n\nChoose a section from the menu below 👇",
    },
    "main_menu": {"uz": "Asosiy menyu 👇", "ru": "Главное меню 👇", "en": "Main menu 👇"},
    # Main menu buttons
    "m_book": {"uz": "📅 Qabulga yozilish", "ru": "📅 Записаться на приём", "en": "📅 Book an appointment"},
    "m_services": {"uz": "🩺 Xizmatlar va narxlar", "ru": "🩺 Услуги и цены", "en": "🩺 Services and prices"},
    "m_directions": {"uz": "🏥 Yo'nalishlar", "ru": "🏥 Направления", "en": "🏥 Departments"},
    "m_mybookings": {"uz": "📋 Mening qabullarim", "ru": "📋 Мои записи", "en": "📋 My appointments"},
    "m_contacts": {"uz": "📍 Manzil va aloqa", "ru": "📍 Адрес и контакты", "en": "📍 Address and contacts"},
    "m_ask": {"uz": "🤖 Savol berish", "ru": "🤖 Задать вопрос", "en": "🤖 Ask a question"},
    "m_lang": {"uz": "🌐 Tilni o'zgartirish", "ru": "🌐 Сменить язык", "en": "🌐 Change language"},
    # Booking in the chat
    "choose_service": {
        "uz": "Qaysi xizmat kerak? 👇",
        "ru": "Какая услуга нужна? 👇",
        "en": "Which service do you need? 👇",
    },
    "btn_miniapp": {"uz": "📱 Mini App'da ochish", "ru": "📱 Открыть в Mini App", "en": "📱 Open in Mini App"},
    "choose_doctor": {"uz": "Shifokorni tanlang:", "ru": "Выберите врача:", "en": "Choose a doctor:"},
    "choose_day": {"uz": "Kunni tanlang:", "ru": "Выберите день:", "en": "Choose a day:"},
    "choose_time": {"uz": "Vaqtni tanlang:", "ru": "Выберите время:", "en": "Choose a time:"},
    "no_slots": {
        "uz": "Yaqin 7 kunda bo'sh vaqt yo'q. Iltimos, +998 55 515-11-11 ga qo'ng'iroq qiling.",
        "ru": "В ближайшие 7 дней свободного времени нет. Позвоните: +998 55 515-11-11.",
        "en": "No free time in the next 7 days. Please call +998 55 515-11-11.",
    },
    "need_phone": {
        "uz": "Qabulga yozilish uchun avval telefon raqamingizni yuboring 👇",
        "ru": "Чтобы записаться, сначала отправьте номер телефона 👇",
        "en": "To book, please send your phone number first 👇",
    },
    "confirm": {
        "uz": "Ma'lumotlarni tekshiring:\n\n🩺 {service}\n👨‍⚕️ {doctor}\n🗓 {day}, {time}\n💳 {price} so'm\n"
        "👤 {name}\n📞 {phone}",
        "ru": "Проверьте данные:\n\n🩺 {service}\n👨‍⚕️ {doctor}\n🗓 {day}, {time}\n💳 {price} сум\n👤 {name}\n📞 {phone}",
        "en": "Please check the details:\n\n🩺 {service}\n👨‍⚕️ {doctor}\n🗓 {day}, {time}\n💳 {price} UZS\n"
        "👤 {name}\n📞 {phone}",
    },
    "btn_confirm": {"uz": "✅ Tasdiqlash", "ru": "✅ Подтвердить", "en": "✅ Confirm"},
    "btn_cancel": {"uz": "❌ Bekor qilish", "ru": "❌ Отмена", "en": "❌ Cancel"},
    "flow_cancelled": {"uz": "Yozilish bekor qilindi.", "ru": "Запись отменена.", "en": "Booking cancelled."},
    "slot_taken": {
        "uz": "Bu vaqt band bo'lib qoldi. Boshqa vaqtni tanlang.",
        "ru": "Это время уже занято. Выберите другое.",
        "en": "This time was just taken. Please choose another.",
    },
    "confirmation": {
        "uz": "✅ <b>Qabulga yozildingiz!</b>\n\n🩺 {service}\n👨‍⚕️ {doctor}\n🗓 {date}, soat {time}\n💳 {price} so'm",
        "ru": "✅ <b>Вы записаны!</b>\n\n🩺 {service}\n👨‍⚕️ {doctor}\n🗓 {date}, в {time}\n💳 {price} сум",
        "en": "✅ <b>You are booked!</b>\n\n🩺 {service}\n👨‍⚕️ {doctor}\n🗓 {date} at {time}\n💳 {price} UZS",
    },
    # My appointments
    "my_empty": {
        "uz": "Sizda kelgusi qabul yo'q.",
        "ru": "У вас нет предстоящих записей.",
        "en": "You have no upcoming appointments.",
    },
    "my_list": {"uz": "Kelgusi qabullaringiz:", "ru": "Ваши предстоящие записи:", "en": "Your upcoming appointments:"},
    "btn_cancel_booking": {"uz": "❌ Bekor qilish: {when}", "ru": "❌ Отменить: {when}", "en": "❌ Cancel: {when}"},
    "booking_cancelled": {
        "uz": "❌ Qabul bekor qilindi: {when}",
        "ru": "❌ Запись отменена: {when}",
        "en": "❌ Appointment cancelled: {when}",
    },
    "cannot_cancel": {
        "uz": "Bu qabulni bekor qilib bo'lmaydi.",
        "ru": "Эту запись нельзя отменить.",
        "en": "This appointment can't be cancelled.",
    },
    # Information
    "services_title": {
        "uz": "🩺 <b>Xizmatlar va narxlar</b> (saytdagi eng kam narx):",
        "ru": "🩺 <b>Услуги и цены</b> (минимальная цена с сайта):",
        "en": "🩺 <b>Services and prices</b> (lowest price from the website):",
    },
    "services_footer": {
        "uz": "Boshqa xizmatlar narxi: +998 55 515-11-11 yoki vivamed.uz/uz/services",
        "ru": "Цены на другие услуги: +998 55 515-11-11 или vivamed.uz/ru/services",
        "en": "Other prices: +998 55 515-11-11 or vivamed.uz/en/services",
    },
    "directions": {
        "uz": "🏥 <b>VIVAMED yo'nalishlari</b>\n\n"
        "❤️ Kardiologiya va terapiya · Revmatologiya · Endokrinologiya\n"
        "👩 Ginekologiya · Urologiya\n"
        "👂 LOR (otorinolaringologiya) · Pulmonologiya\n"
        "🧠 Nevrologiya · Psixologiya\n"
        "👶 Pediatriya\n"
        "🔪 Jarrohlik · Laparoskopik operatsiyalar · Travmatologiya · Bariatriya · Onkologiya · Anesteziologiya\n"
        "🔬 UZI · MSKT · Laboratoriya · Gistologiya · EKG · Rentgen\n"
        "💆 Fizioterapiya · Massaj\n\n"
        "UZI, MSKT va LOR diagnostikasi 24/7 ishlaydi.",
        "ru": "🏥 <b>Направления VIVAMED</b>\n\n"
        "❤️ Кардиология и терапия · Ревматология · Эндокринология\n"
        "👩 Гинекология · Урология\n"
        "👂 ЛОР · Пульмонология\n"
        "🧠 Неврология · Психология\n"
        "👶 Педиатрия\n"
        "🔪 Хирургия · Лапароскопия · Травматология · Бариатрия · Онкология · Анестезиология\n"
        "🔬 УЗИ · МСКТ · Лаборатория · Гистология · ЭКГ · Рентген\n"
        "💆 Физиотерапия · Массаж\n\n"
        "УЗИ, МСКТ и ЛОР-диагностика работают 24/7.",
        "en": "🏥 <b>VIVAMED departments</b>\n\n"
        "❤️ Cardiology and therapy · Rheumatology · Endocrinology\n"
        "👩 Gynecology · Urology\n"
        "👂 ENT · Pulmonology\n"
        "🧠 Neurology · Psychology\n"
        "👶 Pediatrics\n"
        "🔪 Surgery · Laparoscopy · Traumatology · Bariatrics · Oncology · Anesthesiology\n"
        "🔬 Ultrasound · MSCT · Laboratory · Histology · ECG · X-ray\n"
        "💆 Physiotherapy · Massage\n\n"
        "Ultrasound, MSCT and ENT diagnostics work 24/7.",
    },
    "contacts": {
        "uz": "📍 <b>VIVAMED CENTER</b> — Sergeli (asosiy shifoxona)\n"
        "Toshkent sh., Sergeli t., Azim Umarov ko'chasi, 21\n\n"
        "🕐 24/7, call-markaz ham kecha-kunduz ishlaydi\n"
        "📞 +998 55 515-11-11\n✉️ info@vivamed.uz\n"
        "📢 t.me/Vivameduz · 📸 instagram.com/vivamed.uz",
        "ru": "📍 <b>VIVAMED CENTER</b> — Сергели (главная клиника)\n"
        "г. Ташкент, Сергелийский р-н, ул. Азима Умарова, 21\n\n"
        "🕐 24/7, колл-центр тоже круглосуточно\n"
        "📞 +998 55 515-11-11\n✉️ info@vivamed.uz\n"
        "📢 t.me/Vivameduz · 📸 instagram.com/vivamed.uz",
        "en": "📍 <b>VIVAMED CENTER</b> — Sergeli (main hospital)\n"
        "21 Azim Umarov street, Sergeli district, Tashkent\n\n"
        "🕐 24/7, the call centre works around the clock too\n"
        "📞 +998 55 515-11-11\n✉️ info@vivamed.uz\n"
        "📢 t.me/Vivameduz · 📸 instagram.com/vivamed.uz",
    },
    "btn_map": {"uz": "🗺 Yandex Xaritada ochish", "ru": "🗺 Открыть в Яндекс Картах", "en": "🗺 Open in Yandex Maps"},
    "btn_site": {"uz": "🌐 vivamed.uz", "ru": "🌐 vivamed.uz", "en": "🌐 vivamed.uz"},
    "ask": {
        "uz": "Savolingizni yozing ✍️\nMasalan: ish vaqti, narxlar, UZI yoki MSKT'ga tayyorgarlik, chek-ap. "
        "AI-yordamchi VIVAMED ma'lumotlari asosida javob beradi.",
        "ru": "Напишите ваш вопрос ✍️\nНапример: время работы, цены, подготовка к УЗИ или МСКТ, чек-ап. "
        "AI-ассистент ответит на основе информации VIVAMED.",
        "en": "Type your question ✍️\nFor example: opening hours, prices, ultrasound or MSCT preparation, check-ups. "
        "The AI assistant answers from VIVAMED's information.",
    },
}

MENU_KEYS = ("m_book", "m_services", "m_directions", "m_mybookings", "m_contacts", "m_ask", "m_lang")

WEEKDAYS = {
    "uz": ["Dush", "Sesh", "Chor", "Pay", "Juma", "Shan", "Yak"],
    "ru": ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"],
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
}
MONTHS = {
    "uz": [
        "yanvar",
        "fevral",
        "mart",
        "aprel",
        "may",
        "iyun",
        "iyul",
        "avgust",
        "sentabr",
        "oktabr",
        "noyabr",
        "dekabr",
    ],
    "ru": [
        "января",
        "февраля",
        "марта",
        "апреля",
        "мая",
        "июня",
        "июля",
        "августа",
        "сентября",
        "октября",
        "ноября",
        "декабря",
    ],
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
}

# Names of the seeded services and doctors (stored in Uzbek) in the other languages.
CATALOG = {
    "Kardiolog-revmatolog konsultatsiyasi": {
        "ru": "Консультация кардиоревматолога",
        "en": "Cardio-rheumatologist consultation",
    },
    "Ginekolog konsultatsiyasi": {"ru": "Консультация гинеколога", "en": "Gynecologist consultation"},
    "Jarroh konsultatsiyasi": {"ru": "Консультация хирурга", "en": "Surgeon consultation"},
    "UZI: bachadon va ortiqlar": {"ru": "УЗИ матки с придатками", "en": "Ultrasound: uterus and adnexa"},
    "MSKT tekshiruvi": {"ru": "МСКТ-исследование", "en": "MSCT scan"},
    "Kardiolog-revmatolog": {"ru": "Кардиоревматолог", "en": "Cardio-rheumatologist"},
    "Ginekolog": {"ru": "Гинеколог", "en": "Gynecologist"},
    "Jarroh": {"ru": "Хирург", "en": "Surgeon"},
    "UZI shifokori": {"ru": "Врач УЗИ", "en": "Ultrasound doctor"},
    "Rentgenolog": {"ru": "Рентгенолог", "en": "Radiologist"},
}


def lang_or_default(lang: str | None) -> str:
    return lang if lang in LANGS else DEFAULT_LANG


def t(key: str, lang: str | None, **kwargs) -> str:
    text = TEXTS[key][lang_or_default(lang)]
    return text.format(**kwargs) if kwargs else text


def cat(name: str, lang: str | None) -> str:
    """A catalogue name (service or doctor) in the user's language."""
    return CATALOG.get(name, {}).get(lang_or_default(lang), name)


def day_label(day: datetime, lang: str | None) -> str:
    lang = lang_or_default(lang)
    weekday, month = WEEKDAYS[lang][day.weekday()], MONTHS[lang][day.month - 1]
    if lang == "uz":
        return f"{weekday}, {day.day}-{month}"
    return f"{weekday}, {day.day} {month}"


def labels(key: str) -> set[str]:
    """The button text for `key` in every language, to recognise a press whatever the user's language."""
    return set(TEXTS[key].values())


MENU_ACTIONS = {label: key for key in MENU_KEYS for label in labels(key)}
