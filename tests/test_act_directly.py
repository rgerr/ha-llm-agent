"""A clear request for one device goes straight to the tool; the approval does the asking."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.llm_agent.agent import MEMBER_PROMPT, SYSTEM_PROMPT, Agent, ChatRun

from .conftest import entry_options
from .test_agent import ScriptedProvider, reply_text, reply_tool
from .test_phone_message import LIGHT_ON, OLLAMA, _dutch

RULE = 'call the tool\n  right away; do not first ask "shall I?"'
AUTOMATION = "nobody can answer a question before it ends"


def test_both_prompts_say_act_and_ask_back_only_when_in_doubt() -> None:
    assert RULE in SYSTEM_PROMPT
    assert "Ask back only when in doubt: several candidates" in SYSTEM_PROMPT
    assert 'do it right away;\n  do not first ask "shall I?"' in MEMBER_PROMPT


async def _system_of(hass: HomeAssistant, unattended: bool) -> tuple[str, list]:
    _dutch(hass)
    notified = async_mock_service(hass, "notify", "mobile_app_iphone")
    async_mock_service(hass, "light", "turn_on")
    rob = await hass.auth.async_create_user("Rob", group_ids=["system-admin"])
    agent = Agent(
        hass,
        entry_options(
            approval_phone="notify.mobile_app_iphone",
            approval_mode="ask_all",
            providers=[dict(OLLAMA)],
        ),
    )
    await agent.store.async_load()
    conv = await agent.store.create("desk", "qwen3.8:27b", "", rob.id)
    run = ChatRun(agent, conv, rob.id, unattended=unattended)
    provider = ScriptedProvider([reply_tool("c1", "call_service", LIGHT_ON), reply_text("Ok.")])
    with patch("custom_components.llm_agent.agent.make_provider", return_value=provider):
        task = hass.async_create_task(run.run("Zet de lichtstrip in de werkkamer aan."))
        for _ in range(100):
            if notified or run.pending:
                break
            await asyncio.sleep(0.01)
        run.answer("c1", False, "test over")
        await task
    agent.phone.close()
    return provider.calls[0]["system"], notified


async def test_an_automation_request_is_told_nobody_can_answer(hass: HomeAssistant) -> None:
    system, notified = await _system_of(hass, unattended=True)
    assert RULE in system
    assert AUTOMATION in system
    # the first model call went straight to the tool, so the phone got the approval
    assert notified and notified[0].data["message"].startswith("Lichtstrip werkkamer aanzetten")


async def test_the_chat_gets_the_rule_but_not_the_automation_line(hass: HomeAssistant) -> None:
    system, _ = await _system_of(hass, unattended=False)
    assert RULE in system
    assert AUTOMATION not in system
