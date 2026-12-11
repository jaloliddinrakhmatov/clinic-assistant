"""Bot handlers, run through the real aiogram dispatcher with a fake Telegram connection."""

import asyncio
from datetime import datetime

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendMessage, TelegramMethod
from aiogram.types import Chat, Message, Update
from sqlalchemy import func, select

from app.bot import dispatcher
from app.db import SessionLocal
from app.models import Booking, FunnelEvent, TelegramUser


class RecordingSession(BaseSession):
    """Answers every Bot API call locally and remembers what was sent."""

    def __init__(self):
        super().__init__()
        self.sent: list[TelegramMethod] = []

    async def make_request(self, bot, method, timeout=None):
        self.sent.append(method)
        if isinstance(method, SendMessage):
            return Message(
                message_id=len(self.sent),
                date=datetime.now(),
                chat=Chat(id=method.chat_id, type="private"),
                text=method.text,
            )
        return True

    async def stream_content(self, *args, **kwargs):
        raise NotImplementedError

    async def close(self):
        pass


USER = {"id": 777, "is_bot": False, "first_name": "Aziza"}


def text_update(text: str, user_id: int = 777) -> Update:
    return message_update({"text": text}, user_id)


def message_update(fields: dict, user_id: int = 777) -> Update:
    return Update.model_validate(
        {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "date": int(datetime.now().timestamp()),
                "chat": {"id": user_id, "type": "private"},
                "from": USER | {"id": user_id},
                **fields,
            },
        }
    )


def callback_update(data: str, user_id: int = 777) -> Update:
    return Update.model_validate(
        {
            "update_id": 2,
            "callback_query": {
                "id": "1",
                "from": USER | {"id": user_id},
                "chat_instance": "1",
                "data": data,
                "message": {
                    "message_id": 5,
                    "date": int(datetime.now().timestamp()),
                    "chat": {"id": user_id, "type": "private"},
                    "text": "…",
                },
            },
        }
    )


def feed(update: Update, settings, monkeypatch) -> RecordingSession:
    monkeypatch.setattr(settings, "public_url", "https://clinic.test")
    session = RecordingSession()
    bot = Bot("123456:TEST", session=session)
    asyncio.run(dispatcher.feed_update(bot, update))
    return session


def run(text: str, settings, monkeypatch) -> list[SendMessage]:
    return [m for m in feed(text_update(text), settings, monkeypatch).sent if isinstance(m, SendMessage)]


def edits(session: RecordingSession) -> list[EditMessageText]:
    return [m for m in session.sent if isinstance(m, EditMessageText)]


def callbacks(markup) -> list[str]:
    return [b.callback_data for row in markup.inline_keyboard for b in row if b.callback_data]


def db(query):
    async def go():
        async with SessionLocal() as session:
            return await query(session)

    return asyncio.run(go())


def onboard(settings, monkeypatch, lang="uz"):
    """/start -> language -> share own contact."""
    run("/start", settings, monkeypatch)
    feed(callback_update(f"lang:{lang}"), settings, monkeypatch)
    contact = {"contact": {"phone_number": "998901234567", "first_name": "Aziza", "user_id": 777}}
    return feed(message_update(contact), settings, monkeypatch)


def test_start_greets_saves_campaign_and_asks_for_language(client, settings, monkeypatch):
    replies = run("/start ig_story", settings, monkeypatch)

    assert "Aziza" in replies[0].text
    assert callbacks(replies[1].reply_markup) == ["lang:uz", "lang:ru", "lang:en"]

    async def read(session):
        user = await session.get(TelegramUser, 777)
        events = (await session.scalars(select(FunnelEvent.name).where(FunnelEvent.user_id == 777))).all()
        return user.source, events

    assert db(read) == ("ig_story", ["bot_start"])


def test_bad_start_payload_counts_as_organic(client, settings, monkeypatch):
    run("/start <script>", settings, monkeypatch)
    assert db(lambda s: s.get(TelegramUser, 777)).source == "organic"


def test_language_then_contact_button_then_main_menu(client, settings, monkeypatch):
    run("/start", settings, monkeypatch)
    sent = feed(callback_update("lang:ru"), settings, monkeypatch).sent
    ask = [m for m in sent if isinstance(m, SendMessage)][0]
    assert ask.reply_markup.keyboard[0][0].request_contact is True
    assert "Отправить" in ask.reply_markup.keyboard[0][0].text

    replies = [m for m in onboard(settings, monkeypatch, "ru").sent if isinstance(m, SendMessage)]
    assert "+998901234567" in replies[0].text
    assert replies[0].reply_markup.keyboard[0][0].text == "📅 Записаться на приём"
    user = db(lambda s: s.get(TelegramUser, 777))
    assert (user.language, user.phone) == ("ru", "+998901234567")


def test_someone_elses_contact_is_refused(client, settings, monkeypatch):
    run("/start", settings, monkeypatch)
    contact = {"contact": {"phone_number": "998901111111", "first_name": "Other", "user_id": 555}}
    feed(message_update(contact), settings, monkeypatch)
    assert db(lambda s: s.get(TelegramUser, 777)).phone is None


def test_booking_in_chat_with_buttons_then_cancel(client, settings, monkeypatch):
    onboard(settings, monkeypatch)

    services = run("📅 Qabulga yozilish", settings, monkeypatch)[0]
    first_service = callbacks(services.reply_markup)[0]
    assert first_service == "bk:svc:1"

    days = edits(feed(callback_update(first_service), settings, monkeypatch))[0]
    times = edits(feed(callback_update(callbacks(days.reply_markup)[0]), settings, monkeypatch))[0]
    confirm = edits(feed(callback_update(callbacks(times.reply_markup)[0]), settings, monkeypatch))[0]
    assert "+998901234567" in confirm.text
    ok = callbacks(confirm.reply_markup)[0]
    assert ok.startswith("bk:ok:")

    done = edits(feed(callback_update(ok), settings, monkeypatch))[0]
    assert "Qabulga yozildingiz" in done.text

    booking = db(lambda s: s.scalar(select(Booking)))
    assert (booking.phone, booking.patient_name, booking.status) == ("+998901234567", "Aziza", "new")

    async def steps(session):
        return set((await session.scalars(select(FunnelEvent.name).where(FunnelEvent.user_id == 777))).all())

    assert {"webapp_open", "service_selected", "slot_selected", "booking_created"} <= db(steps)

    # The same slot cannot be booked twice...
    again = feed(callback_update(ok), settings, monkeypatch)
    assert any(isinstance(m, AnswerCallbackQuery) and m.show_alert for m in again.sent)

    # ...until the patient cancels it from "My appointments".
    mine = run("📋 Mening qabullarim", settings, monkeypatch)[0]
    cancel = callbacks(mine.reply_markup)[0]
    feed(callback_update(cancel), settings, monkeypatch)
    assert db(lambda s: s.get(Booking, booking.id)).status == "cancelled"
    rebooked = edits(feed(callback_update(ok), settings, monkeypatch))[0]
    assert "Qabulga yozildingiz" in rebooked.text  # the cancelled slot is free again
    assert db(lambda s: s.scalar(select(func.count(Booking.id)))) == 2


def test_booking_needs_phone_first(client, settings, monkeypatch):
    run("/start", settings, monkeypatch)
    reply = run("📅 Qabulga yozilish", settings, monkeypatch)[0]
    assert reply.reply_markup.keyboard[0][0].request_contact is True


def test_question_is_answered_by_the_assistant(client, settings, monkeypatch):
    replies = run("Ish vaqti qanday?", settings, monkeypatch)
    assert "08:00" in replies[0].text


def test_my_bookings_when_empty(client, settings, monkeypatch):
    replies = run("/mybookings", settings, monkeypatch)
    assert "qabul yo'q" in replies[0].text
