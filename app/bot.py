"""Telegram bot for VIVAMED (demo).

Flow, like the clinic's own bot: /start -> choose a language -> share the phone number with
Telegram's contact button -> main menu. From the menu a patient can book right in the chat
with inline buttons (service -> doctor -> day -> time -> confirm), see and cancel their
appointments, read services, departments and contacts, or ask the AI assistant anything.
The Mini App does the same booking in a web view once the bot has an HTTPS address.
"""

import logging
import re
import uuid
from datetime import UTC, datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatAction, ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    MenuButtonWebApp,
    Message,
    ReplyKeyboardMarkup,
    User,
    WebAppInfo,
)
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import llm
from app.analytics import track
from app.booking import BookingError, as_utc, available_slots, create_booking
from app.config import get_settings
from app.db import SessionLocal
from app.i18n import CHOOSE_LANG, DEMO_NOTE, LANG_NAMES, LANGS, MENU_ACTIONS, cat, day_label, labels, t
from app.models import Booking, Doctor, Service, TelegramUser
from app.notifications import RequestMeta, after_booking, cancel_alert_text, confirmation_text, format_price

log = logging.getLogger(__name__)
router = Router()

SOURCE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAP_URL = "https://yandex.uz/maps/?text=41.239514,69.21105"
CLINIC_LOCATION = (41.239514, 69.21105)


# ---------- helpers ----------


def webapp_url() -> str:
    return f"{get_settings().public_url.rstrip('/')}/webapp"


def webapp_available() -> bool:
    # Telegram opens Mini Apps only over HTTPS; in local HTTP dev booking happens in the chat.
    return webapp_url().startswith("https://")


def parse_source(payload: str | None) -> str:
    """Campaign from the deep link t.me/<bot>?start=<source>, e.g. ig_story or fb_ads_march."""
    if payload and SOURCE_PATTERN.match(payload):
        return payload.lower()
    return "organic"


def normalize_phone(raw: str) -> str:
    return "+" + re.sub(r"\D", "", raw)


def full_name(user: User) -> str:
    return " ".join(part for part in (user.first_name, user.last_name) if part) or "Telegram user"


def epoch(dt: datetime) -> int:
    return int(dt.timestamp())


async def load_user(user_id: int) -> TelegramUser | None:
    async with SessionLocal() as session:
        return await session.get(TelegramUser, user_id)


async def user_lang(user_id: int) -> str:
    user = await load_user(user_id)
    return user.language if user and user.language else "uz"


async def upsert_user(tg: User, source: str) -> None:
    async with SessionLocal() as session:
        user = await session.get(TelegramUser, tg.id)
        if user is None:
            session.add(
                TelegramUser(
                    id=tg.id,
                    first_name=tg.first_name or "",
                    username=tg.username,
                    language_code=tg.language_code,
                    source=source,
                )
            )
        else:
            user.first_name = tg.first_name or user.first_name
            user.username = tg.username
            if source != "organic":  # attribute to the latest campaign the user came from
                user.source = source
        await session.commit()
        await track(session, tg.id, "bot_start", {"source": source})


async def edit(callback: CallbackQuery, text: str, markup: InlineKeyboardMarkup | None = None) -> None:
    try:
        await callback.message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as exc:  # e.g. "message is not modified" after a double tap
        log.debug("edit skipped: %s", exc)


def button(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def rows(buttons: list[InlineKeyboardButton], width: int) -> list[list[InlineKeyboardButton]]:
    return [buttons[i : i + width] for i in range(0, len(buttons), width)]


def inline(*button_rows: list[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=list(button_rows))


# ---------- keyboards ----------


def language_keyboard() -> InlineKeyboardMarkup:
    return inline(*([button(LANG_NAMES[lang], f"lang:{lang}")] for lang in LANGS))


def phone_keyboard(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t("btn_phone", lang), request_contact=True)],
            [KeyboardButton(text=t("btn_back", lang))],
        ],
        resize_keyboard=True,
    )


def main_menu(lang: str) -> ReplyKeyboardMarkup:
    keys = ("m_book", "m_services", "m_directions", "m_mybookings", "m_contacts", "m_ask", "m_lang")
    k = [KeyboardButton(text=t(key, lang)) for key in keys]
    return ReplyKeyboardMarkup(keyboard=[[k[0]], [k[1], k[2]], [k[3], k[4]], [k[5], k[6]]], resize_keyboard=True)


def back_button(lang: str, data: str) -> InlineKeyboardButton:
    return button(t("btn_back", lang), data)


# ---------- onboarding: /start -> language -> phone -> menu ----------


@router.message(CommandStart())
async def on_start(message: Message, command: CommandObject) -> None:
    await upsert_user(message.from_user, parse_source(command.args))
    user = await load_user(message.from_user.id)
    clinic = get_settings().clinic_name
    await message.answer(t("welcome", user.language, name=message.from_user.first_name, clinic=clinic))
    await message.answer(CHOOSE_LANG, reply_markup=language_keyboard())


@router.message(Command("language"))
async def on_language_command(message: Message) -> None:
    await message.answer(CHOOSE_LANG, reply_markup=language_keyboard())


@router.callback_query(F.data.startswith("lang:"))
async def on_language(callback: CallbackQuery) -> None:
    lang = callback.data.split(":", 1)[1]
    if lang not in LANGS:
        await callback.answer()
        return
    async with SessionLocal() as session:
        user = await session.get(TelegramUser, callback.from_user.id)
        if user is None:  # pressed an old button before /start in this database
            user = TelegramUser(id=callback.from_user.id, first_name=callback.from_user.first_name or "")
            session.add(user)
        user.language = lang
        has_phone = bool(user.phone)
        await session.commit()
    await callback.answer()
    await edit(callback, t("lang_set", lang))
    if has_phone:
        await callback.message.answer(t("main_menu", lang), reply_markup=main_menu(lang))
    else:
        await callback.message.answer(t("ask_phone", lang), reply_markup=phone_keyboard(lang))


@router.message(F.contact)
async def on_contact(message: Message) -> None:
    lang = await user_lang(message.from_user.id)
    if message.contact.user_id != message.from_user.id:  # someone else's contact card
        await message.answer(t("not_your_contact", lang), reply_markup=phone_keyboard(lang))
        return
    phone = normalize_phone(message.contact.phone_number)
    async with SessionLocal() as session:
        user = await session.get(TelegramUser, message.from_user.id)
        if user is None:
            user = TelegramUser(id=message.from_user.id, first_name=message.from_user.first_name or "")
            session.add(user)
        user.phone = phone
        await session.commit()
        await track(session, message.from_user.id, "phone_shared")
    await message.answer(t("phone_saved", lang, phone=phone), reply_markup=main_menu(lang))
    await message.answer(DEMO_NOTE[lang])


@router.message(F.text.in_(labels("btn_back")))
async def on_back_to_language(message: Message) -> None:
    await message.answer(CHOOSE_LANG, reply_markup=language_keyboard())


# ---------- booking inside the chat ----------


async def service_list(lang: str) -> InlineKeyboardMarkup:
    async with SessionLocal() as session:
        services = (await session.scalars(select(Service).order_by(Service.id))).all()
    buttons = [[button(f"{cat(s.name, lang)} — {format_price(s.price)}", f"bk:svc:{s.id}")] for s in services]
    if webapp_available():
        buttons.append([InlineKeyboardButton(text=t("btn_miniapp", lang), web_app=WebAppInfo(url=webapp_url()))])
    return inline(*buttons)


async def start_booking(message: Message, user_id: int) -> None:
    lang = await user_lang(user_id)
    async with SessionLocal() as session:
        await track(session, user_id, "webapp_open", {"channel": "chat"})
    await message.answer(t("choose_service", lang), reply_markup=await service_list(lang))


async def slots_by_day(doctor_id: int) -> tuple[Doctor | None, dict[str, list[datetime]]]:
    tz = get_settings().tz
    async with SessionLocal() as session:
        doctor = await session.scalar(
            select(Doctor).options(selectinload(Doctor.service)).where(Doctor.id == doctor_id)
        )
        slots = await available_slots(session, doctor) if doctor else []
    days: dict[str, list[datetime]] = {}
    for slot in slots:
        local = as_utc(slot).astimezone(tz)
        days.setdefault(f"{local:%Y%m%d}", []).append(local)
    return doctor, days


def header(doctor: Doctor, lang: str) -> str:
    return f"🩺 <b>{cat(doctor.service.name, lang)}</b>\n👨‍⚕️ {cat(doctor.full_name, lang)}"


async def show_days(callback: CallbackQuery, doctor_id: int, lang: str) -> None:
    doctor, days = await slots_by_day(doctor_id)
    if doctor is None:
        await edit(callback, t("choose_service", lang), await service_list(lang))
        return
    back = back_button(lang, "bk:list")
    if not days:
        await edit(callback, f"{header(doctor, lang)}\n\n{t('no_slots', lang)}", inline([back]))
        return
    day_buttons = [button(day_label(times[0], lang), f"bk:day:{doctor.id}:{key}") for key, times in days.items()]
    await edit(callback, f"{header(doctor, lang)}\n\n{t('choose_day', lang)}", inline(*rows(day_buttons, 2), [back]))


async def require_phone(callback: CallbackQuery, lang: str) -> TelegramUser | None:
    user = await load_user(callback.from_user.id)
    if user and user.phone:
        return user
    await callback.answer()
    await callback.message.answer(t("need_phone", lang), reply_markup=phone_keyboard(lang))
    return None


@router.callback_query(F.data.startswith("bk:"))
async def on_booking_step(callback: CallbackQuery, bot: Bot) -> None:
    parts = callback.data.split(":")
    step, args = parts[1], parts[2:]
    user_id = callback.from_user.id
    lang = await user_lang(user_id)

    if step == "list":
        await callback.answer()
        await edit(callback, t("choose_service", lang), await service_list(lang))

    elif step == "x":
        await callback.answer()
        await edit(callback, t("flow_cancelled", lang))

    elif step == "svc":
        await callback.answer()
        service_id = int(args[0])
        async with SessionLocal() as session:
            service = await session.get(Service, service_id)
            doctors = (await session.scalars(select(Doctor).where(Doctor.service_id == service_id))).all()
            if service:
                await track(session, user_id, "service_selected", {"service": service.name, "channel": "chat"})
        if not service or not doctors:
            await edit(callback, t("choose_service", lang), await service_list(lang))
        elif len(doctors) == 1:
            await show_days(callback, doctors[0].id, lang)
        else:
            buttons = [[button(cat(d.full_name, lang), f"bk:doc:{d.id}")] for d in doctors]
            text = f"🩺 <b>{cat(service.name, lang)}</b>\n\n{t('choose_doctor', lang)}"
            await edit(callback, text, inline(*buttons, [back_button(lang, "bk:list")]))

    elif step == "doc":
        await callback.answer()
        await show_days(callback, int(args[0]), lang)

    elif step == "day":
        await callback.answer()
        doctor, days = await slots_by_day(int(args[0]))
        times = days.get(args[1], [])
        if doctor is None or not times:
            await show_days(callback, int(args[0]), lang)
            return
        time_buttons = [button(f"{dt:%H:%M}", f"bk:slot:{doctor.id}:{epoch(dt)}") for dt in times]
        text = f"{header(doctor, lang)}\n🗓 {day_label(times[0], lang)}\n\n{t('choose_time', lang)}"
        await edit(callback, text, inline(*rows(time_buttons, 4), [back_button(lang, f"bk:doc:{doctor.id}")]))

    elif step == "slot":
        user = await require_phone(callback, lang)
        if user is None:
            return
        await callback.answer()
        doctor_id, ts = int(args[0]), int(args[1])
        doctor, _ = await slots_by_day(doctor_id)
        if doctor is None:
            await edit(callback, t("choose_service", lang), await service_list(lang))
            return
        when = datetime.fromtimestamp(ts, UTC).astimezone(get_settings().tz)
        async with SessionLocal() as session:
            await track(session, user_id, "slot_selected", {"channel": "chat"})
        text = t(
            "confirm",
            lang,
            service=cat(doctor.service.name, lang),
            doctor=cat(doctor.full_name, lang),
            day=day_label(when, lang),
            time=f"{when:%H:%M}",
            price=format_price(doctor.service.price),
            name=full_name(callback.from_user),
            phone=user.phone,
        )
        markup = inline(
            [button(t("btn_confirm", lang), f"bk:ok:{doctor_id}:{ts}")],
            [back_button(lang, f"bk:day:{doctor_id}:{when:%Y%m%d}"), button(t("btn_cancel", lang), "bk:x")],
        )
        await edit(callback, text, markup)

    elif step == "ok":
        user = await require_phone(callback, lang)
        if user is None:
            return
        doctor_id, ts = int(args[0]), int(args[1])
        async with SessionLocal() as session:
            try:
                booking = await create_booking(
                    session,
                    user_id=user_id,
                    doctor_id=doctor_id,
                    start_at=datetime.fromtimestamp(ts, UTC),
                    patient_name=full_name(callback.from_user),
                    phone=user.phone,
                    comment="",
                    event_id=uuid.uuid4().hex,
                )
            except BookingError:
                await callback.answer(t("slot_taken", lang), show_alert=True)
                await show_days(callback, doctor_id, lang)
                return
            await track(session, user_id, "booking_created", {"booking_id": booking.id, "channel": "chat"})
            text = confirmation_text(booking, lang)
        await callback.answer()
        await edit(callback, text)
        # Staff alert, Meta CAPI, Odoo and the webhook; the patient already sees the confirmation.
        await after_booking(booking.id, RequestMeta(), bot, notify_user=False)

    else:
        await callback.answer()


# ---------- my appointments ----------


async def send_my_bookings(message: Message, user_id: int) -> None:
    lang = await user_lang(user_id)
    tz = get_settings().tz
    async with SessionLocal() as session:
        bookings = (
            await session.scalars(
                select(Booking)
                .options(selectinload(Booking.doctor), selectinload(Booking.service))
                .where(
                    Booking.user_id == user_id,
                    Booking.status != "cancelled",
                    Booking.start_at >= datetime.now(UTC),
                )
                .order_by(Booking.start_at)
                .limit(5)
            )
        ).all()
    if not bookings:
        await message.answer(t("my_empty", lang), reply_markup=inline([button(t("m_book", lang), "bk:list")]))
        return
    lines, buttons = [], []
    for b in bookings:
        when = f"{as_utc(b.start_at).astimezone(tz):%d.%m %H:%M}"
        lines.append(f"• {when} — {cat(b.service.name, lang)}, {cat(b.doctor.full_name, lang)}")
        buttons.append([button(t("btn_cancel_booking", lang, when=when), f"cancel:{b.id}")])
    await message.answer(t("my_list", lang) + "\n" + "\n".join(lines), reply_markup=inline(*buttons))


@router.message(Command("mybookings"))
async def on_my_bookings(message: Message) -> None:
    await send_my_bookings(message, message.from_user.id)


@router.callback_query(F.data.startswith("cancel:"))
async def on_cancel_booking(callback: CallbackQuery, bot: Bot) -> None:
    lang = await user_lang(callback.from_user.id)
    booking_id = int(callback.data.split(":")[1])
    async with SessionLocal() as session:
        booking = await session.scalar(
            select(Booking).options(selectinload(Booking.service)).where(Booking.id == booking_id)
        )
        if (
            booking is None
            or booking.user_id != callback.from_user.id  # only your own appointments
            or booking.status == "cancelled"
            or as_utc(booking.start_at) < datetime.now(UTC)
        ):
            await callback.answer(t("cannot_cancel", lang), show_alert=True)
            return
        booking.status = "cancelled"
        await session.commit()
        when = f"{as_utc(booking.start_at).astimezone(get_settings().tz):%d.%m %H:%M}"
        alert = cancel_alert_text(booking)
    await callback.answer()
    await edit(callback, t("booking_cancelled", lang, when=when))
    admin = get_settings().admin_chat_id
    if admin:
        try:
            await bot.send_message(admin, alert)
        except Exception:
            log.exception("could not notify the admin about a cancellation")


# ---------- main menu ----------


@router.message(Command("book"))
async def on_book_command(message: Message) -> None:
    await on_menu_action(message, "m_book")


@router.message(F.text.in_(set(MENU_ACTIONS)))
async def on_menu(message: Message) -> None:
    await on_menu_action(message, MENU_ACTIONS[message.text])


async def on_menu_action(message: Message, action: str) -> None:
    user_id = message.from_user.id
    lang = await user_lang(user_id)

    if action == "m_book":
        user = await load_user(user_id)
        if not user or not user.phone:
            await message.answer(t("need_phone", lang), reply_markup=phone_keyboard(lang))
            return
        await start_booking(message, user_id)
    elif action == "m_services":
        async with SessionLocal() as session:
            services = (await session.scalars(select(Service).order_by(Service.id))).all()
        lines = [f"• {cat(s.name, lang)} — <b>{format_price(s.price)}</b>" for s in services]
        await message.answer(
            "\n".join([t("services_title", lang), "", *lines, "", t("services_footer", lang)]),
            reply_markup=inline([button(t("m_book", lang), "bk:list")]),
        )
    elif action == "m_directions":
        await message.answer(t("directions", lang))
    elif action == "m_mybookings":
        await send_my_bookings(message, user_id)
    elif action == "m_contacts":
        await message.answer_location(*CLINIC_LOCATION)
        await message.answer(
            t("contacts", lang),
            reply_markup=inline(
                [InlineKeyboardButton(text=t("btn_map", lang), url=MAP_URL)],
                [InlineKeyboardButton(text=t("btn_site", lang), url=f"https://vivamed.uz/{lang}")],
            ),
        )
    elif action == "m_ask":
        await message.answer(t("ask", lang))
    elif action == "m_lang":
        await message.answer(CHOOSE_LANG, reply_markup=language_keyboard())


# ---------- free text: AI assistant ----------


@router.message(F.text & ~F.text.startswith("/"))
async def on_question(message: Message, bot: Bot) -> None:
    lang = await user_lang(message.from_user.id)
    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    reply = await llm.answer(message.text, lang)
    await message.answer(reply, parse_mode=None)


def create_bot() -> Bot:
    return Bot(get_settings().telegram_bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


# One dispatcher per process: an aiogram router can only be attached once.
dispatcher = Dispatcher()
dispatcher.include_router(router)


async def configure_bot(bot: Bot) -> None:
    """Commands list and the menu button next to the message field."""
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Boshlash / Начать / Start"),
            BotCommand(command="book", description="Qabulga yozilish"),
            BotCommand(command="mybookings", description="Mening qabullarim"),
            BotCommand(command="language", description="Til / Язык / Language"),
        ]
    )
    if webapp_available():
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="Qabulga yozilish", web_app=WebAppInfo(url=webapp_url()))
        )
