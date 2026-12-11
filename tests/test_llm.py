from types import SimpleNamespace

from app import llm


def test_retrieval_finds_the_right_section():
    assert llm.retrieve("Narxlar qancha?")[0].title == "Narxlar"
    assert llm.retrieve("UZI dan oldin ovqat yesa bo'ladimi?")[0].title == "UZI tekshiruviga tayyorgarlik"
    assert llm.retrieve("Klinika qayerda joylashgan, manzil?")[0].title == "Manzil va yo'l"


async def test_without_llm_answers_from_knowledge_base():
    reply = await llm.answer("Ish vaqti qanday?")
    assert "08:00" in reply


async def test_unknown_question_gets_safe_fallback():
    assert await llm.answer("xyzzy qwerty") == llm.FALLBACK_NO_MATCH


async def test_llm_gets_context_and_guardrails(settings, monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", "http://llm.test/v1")
    captured = {}

    class FakeCompletions:
        async def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Narx 250 000 so'mdan."))])

    class FakeClient:
        def __init__(self, **_):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr(llm, "AsyncOpenAI", FakeClient)
    reply = await llm.answer("Kardiolog narxi qancha?")

    system = captured["messages"][0]["content"]
    assert reply == "Narx 250 000 so'mdan."
    assert "250 000" in system  # retrieved knowledge is in the prompt
    assert "Tashxis qo'ymang" in system  # medical guardrail is always there


async def test_llm_failure_falls_back_to_knowledge_base(settings, monkeypatch):
    monkeypatch.setattr(settings, "llm_base_url", "http://llm.test/v1")

    class BrokenClient:
        def __init__(self, **_):
            async def fail(**kwargs):
                raise ConnectionError("down")

            self.chat = SimpleNamespace(completions=SimpleNamespace(create=fail))

    monkeypatch.setattr(llm, "AsyncOpenAI", BrokenClient)
    assert "08:00" in await llm.answer("Ish vaqti qanday?")


# ---------- Claude (Anthropic SDK) ----------


def fake_anthropic(captured: dict, *, stop_reason="end_turn", text="Kardiolog 250 000 so'mdan.", error=None):
    class FakeMessages:
        async def create(self, **kwargs):
            captured.update(kwargs)
            if error:
                raise error
            blocks = [SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)]
            return SimpleNamespace(stop_reason=stop_reason, content=blocks)

    class FakeClient:
        def __init__(self, **kwargs):
            captured["client_kwargs"] = kwargs
            self.beta = SimpleNamespace(messages=FakeMessages())

    return FakeClient


async def test_claude_is_used_when_anthropic_key_is_set(settings, monkeypatch):
    from app import claude

    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    captured = {}
    monkeypatch.setattr(claude.anthropic, "AsyncAnthropic", fake_anthropic(captured))

    reply = await llm.answer("Kardiolog narxi qancha?")

    assert reply == "Kardiolog 250 000 so'mdan."  # thinking block skipped, only text returned
    assert captured["client_kwargs"]["api_key"] == "sk-ant-test"
    assert captured["model"] == "claude-opus-5-5"
    assert captured["fallbacks"] == "default"
    assert "temperature" not in captured  # rejected by current Claude models
    assert "250 000" in captured["system"] and "Tashxis qo'ymang" in captured["system"]
    assert captured["messages"] == [{"role": "user", "content": "Kardiolog narxi qancha?"}]


async def test_claude_refusal_falls_back_to_knowledge_base(settings, monkeypatch):
    from app import claude

    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    monkeypatch.setattr(claude.anthropic, "AsyncAnthropic", fake_anthropic({}, stop_reason="refusal", text=""))
    assert "08:00" in await llm.answer("Ish vaqti qanday?")


async def test_claude_network_error_falls_back_to_knowledge_base(settings, monkeypatch):
    import httpx2

    from app import claude

    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    error = claude.anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    monkeypatch.setattr(claude.anthropic, "AsyncAnthropic", fake_anthropic({}, error=error))
    assert "08:00" in await llm.answer("Ish vaqti qanday?")


async def test_claude_answers_in_the_users_language(settings, monkeypatch):
    from app import claude

    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-test")
    captured = {}
    monkeypatch.setattr(claude.anthropic, "AsyncAnthropic", fake_anthropic(captured))

    await llm.answer("Сколько стоит МСКТ?", "ru")

    assert "Faqat rus tilida" in captured["system"]
    assert "300 000" in captured["system"]  # nothing matched the Russian words, so the whole knowledge base is sent
