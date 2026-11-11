"""The approval on the phone reads as a sentence and still shows the whole action."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from pytest_homeassistant_custom_component.common import async_mock_service

from custom_components.llm_agent.agent import Agent, ChatRun
from custom_components.llm_agent.phone import APPROVE, DENY
from custom_components.llm_agent.phone_message import (
    approval_message,
    reason_text,
    requester_line,
    summary_text,
)
from custom_components.llm_agent.tools import Preview

from .conftest import entry_options
from .test_agent import ScriptedProvider, reply_text, reply_tool
from .test_init import _setup

OLLAMA = {
    "id": "desk",
    "type": "ollama",
    "name": "Ollama desktop",
    "base_url": "http://desktop.invalid:11435",
    "default_model": "qwen3.8:27b",
    "context_window": 49152,
}
LIGHT_ON = {
    "domain": "light",
    "service": "turn_on",
    "target": {"entity_id": "light.lichtstrip_werkkamer"},
    "data": {"brightness_pct": 50},
}


def _dutch(hass: HomeAssistant) -> None:
    hass.config.language = "nl"
    hass.states.async_set(
        "light.lichtstrip_werkkamer", "off", {"friendly_name": "Lichtstrip werkkamer"}
    )


async def test_a_light_reads_as_a_dutch_sentence(hass: HomeAssistant) -> None:
    _dutch(hass)
    requester = requester_line("nl", "qwen3.8:27b", True, "Rob", unattended=True)
    text = approval_message(
        hass,
        tool="call_service",
        args=LIGHT_ON,
        preview=None,
        reason="",
        requester=requester,
        phone_only=True,
    )
    assert text == (
        "Lichtstrip werkkamer aanzetten, helderheid 50 procent?\n"
        "Gevraagd door LLM Agent (lokaal model qwen3.8:27b), gestart door Rob via "
        "llm_agent.ask.\n"
        "Actie: light.turn_on → light.lichtstrip_werkkamer\n"
        "Houd ingedrukt om te kiezen; tikken opent het verzoek in LLM Agent."
    )


async def test_english_puts_the_verb_first(hass: HomeAssistant) -> None:
    hass.states.async_set("light.desk", "off", {"friendly_name": "Desk lamp"})
    args = {"domain": "light", "service": "turn_off", "target": {"entity_id": ["light.desk"]}}
    text = approval_message(
        hass,
        tool="call_service",
        args=args,
        preview=None,
        reason="",
        requester=requester_line("en", "gpt-5.4-mini", False, None, unattended=False),
        phone_only=False,
    )
    lines = text.splitlines()
    assert lines[0] == "Turn off Desk lamp?"
    assert lines[1] == "Requested by LLM Agent (model gpt-5.4-mini), in the chat."
    assert lines[-1].startswith("Press and hold to choose, or tap")


async def test_what_has_no_words_stays_visible_and_a_code_does_not(
    hass: HomeAssistant,
) -> None:
    _dutch(hass)
    hass.states.async_set("lock.voordeur", "locked", {"friendly_name": "Voordeur"})
    args = {
        "domain": "lock",
        "service": "unlock",
        "target": {"entity_id": "lock.voordeur"},
        "data": {"code": "4321", "flash": "short"},
    }
    text = approval_message(
        hass,
        tool="call_service",
        args=args,
        preview=None,
        reason="lock.unlock: controls a lock; your rules ask for lock.*",
        requester=requester_line("nl", "qwen3.8:27b", True, None, unattended=True),
        phone_only=True,
    )
    lines = text.splitlines()
    assert lines[0] == "Voordeur van het slot halen, met code?"
    assert lines[1].endswith("vanuit een automatisering of script.")
    assert lines[2] == (
        "Reden: lock.unlock: bestuurt een slot; je regels vragen goedkeuring voor lock.*"
    )
    assert "Actie: lock.unlock → lock.voordeur" in lines
    assert 'Overig: {"data": {"flash": "short"}}' in lines
    assert "4321" not in text


async def test_an_unknown_service_and_an_area_are_named(hass: HomeAssistant) -> None:
    _dutch(hass)
    area = ar.async_get(hass).async_create("Werkkamer")
    args = {"domain": "light", "service": "blink", "target": {"area_id": area.id}}
    text = approval_message(
        hass,
        tool="call_service",
        args=args,
        preview=None,
        reason="",
        requester="x",
        phone_only=False,
    )
    assert text.splitlines()[0] == "Gebied Werkkamer: light.blink uitvoeren?"
    assert f"Actie: light.blink → {area.id}" in text


async def test_other_tools_keep_their_summary_details_and_diff(hass: HomeAssistant) -> None:
    _dutch(hass)
    preview = Preview("Create automation spots_off", "--- a\n+++ b\n+alias: Spots off")
    args = {"kind": "automation", "config": {"alias": "Spots off"}, "id": "spots_off"}
    text = approval_message(
        hass,
        tool="save_config_item",
        args=args,
        preview=preview,
        reason="",
        requester="x",
        phone_only=False,
    )
    lines = text.splitlines()
    assert lines[0] == "Automatisering spots_off aanmaken"
    assert 'Details: {"kind": "automation", "id": "spots_off"}' in lines
    assert text.endswith("+alias: Spots off")


def test_reasons_and_summaries_in_dutch_and_unknown_ones_as_they_are() -> None:
    assert reason_text("nl", "opens cover.garage (garage)") == "opent cover.garage (garage)"
    assert reason_text("nl", "something new") == "something new"
    assert reason_text("nl", "restarts Home Assistant; reviewer: looks fine; no doubt") == (
        "herstart Home Assistant; beoordelaar: looks fine; no doubt"
    )
    assert reason_text("en", "restarts Home Assistant") == "restarts Home Assistant"
    assert summary_text("nl", "Save dashboard energy") == "Dashboard energy opslaan"
    assert summary_text("nl", "Run x on the MCP server 'y' with:\n{}") == (
        "Run x on the MCP server 'y' with:\n{}"
    )


async def test_the_phone_gets_the_sentence_a_title_and_a_link_to_the_chat(
    hass: HomeAssistant,
) -> None:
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
    run = ChatRun(agent, conv, rob.id, unattended=True)
    provider = ScriptedProvider([reply_tool("c1", "call_service", LIGHT_ON), reply_text("Ok.")])
    with patch("custom_components.llm_agent.agent.make_provider", return_value=provider):
        task = hass.async_create_task(run.run("Zet de lichtstrip in de werkkamer aan."))
        for _ in range(100):
            if notified:
                break
            await asyncio.sleep(0.01)
        assert notified, "the approval was not sent to the phone"
        sent = notified[0].data
        assert sent["title"] == "LLM Agent vraagt goedkeuring"
        lines = sent["message"].splitlines()
        assert lines[0] == "Lichtstrip werkkamer aanzetten, helderheid 50 procent?"
        assert lines[1] == (
            "Gevraagd door LLM Agent (lokaal model qwen3.8:27b), gestart door Rob via "
            "llm_agent.ask."
        )
        assert "via een automatisering" not in sent["message"]
        assert "{" not in lines[0]
        assert sent["data"]["url"] == f"/llm-agent?chat={conv['id']}"
        assert sent["data"]["clickAction"] == sent["data"]["url"]
        actions = [a["action"] for a in sent["data"]["actions"]]
        assert actions[0].startswith(APPROVE) and actions[1].startswith(DENY)
        run.answer("c1", False, "test over")
        await task
    agent.phone.close()


async def test_a_tap_opens_the_ask_chat_and_an_admin_chooses_there(
    hass: HomeAssistant, hass_ws_client, hass_read_only_user
) -> None:
    """The request came from another admin's llm_agent.ask; the phone's admin taps the
    notification, finds the chat in the panel and approves it there. A household member
    can neither see nor answer it."""
    _dutch(hass)
    notified = async_mock_service(hass, "notify", "mobile_app_iphone")
    turned_on = async_mock_service(hass, "light", "turn_on")
    entry = await _setup(
        hass,
        approval_phone="notify.mobile_app_iphone",
        approval_mode="ask_all",
        household_chat=True,
    )
    agent = entry.runtime_data
    other = await hass.auth.async_create_user("Gebruiker", group_ids=["system-admin"])
    conv = await agent.store.create("p1", "gpt-5.4-mini", "", other.id)
    conv["source"] = "action"
    agent.store.save(conv)
    run = ChatRun(agent, conv, other.id, unattended=True)
    agent.runs[conv["id"]] = run
    provider = ScriptedProvider([reply_tool("c1", "call_service", LIGHT_ON), reply_text("Aan.")])
    with patch("custom_components.llm_agent.agent.make_provider", return_value=provider):
        task = hass.async_create_task(run.run("Zet de lichtstrip aan."))
        for _ in range(100):
            if notified:
                break
            await asyncio.sleep(0.01)
        assert notified, "the approval was not sent to the phone"
        sent = notified[0].data
        assert sent["data"]["url"] == f"/llm-agent?chat={conv['id']}"
        assert sent["message"].splitlines()[-1].startswith("Houd ingedrukt om te kiezen, of tik")
        assert [a["title"] for a in sent["data"]["actions"]] == ["Goedkeuren", "Weigeren"]

        member = await hass_ws_client(hass, access_token=await _token(hass, hass_read_only_user))
        await member.send_json_auto_id(
            {
                "type": "llm_agent/approve",
                "conversation_id": conv["id"],
                "call_id": "c1",
                "approved": True,
            }
        )
        assert not (await member.receive_json())["success"]

        admin = await hass_ws_client(hass)
        await admin.send_json_auto_id({"type": "llm_agent/conversations/list"})
        assert conv["id"] in {c["id"] for c in (await admin.receive_json())["result"]}
        await admin.send_json_auto_id(
            {
                "type": "llm_agent/approve",
                "conversation_id": conv["id"],
                "call_id": "c1",
                "approved": True,
            }
        )
        assert (await admin.receive_json())["success"]
        await task
    assert len(turned_on) == 1
    assert notified[-1].data["message"] == "clear_notification"  # gone from the phone too


async def _token(hass: HomeAssistant, user) -> str:
    refresh = await hass.auth.async_create_refresh_token(user, "https://example.com/")
    return hass.auth.async_create_access_token(refresh)
