"""The words of an approval on the phone.

Whoever approves on a phone must see the whole action there. So the message gives, in
Home Assistant's language where it can (Dutch and English; others get English):

1. a readable sentence: what happens to which device ("Lichtstrip werkkamer aanzetten,
   helderheid 50 procent?"), with the friendly names;
2. who asks: LLM Agent with its model, and who started it and how;
3. why it needs approval;
4. everything that could not be put into words, as it is, and the action itself
   (domain.service and the target ids), so a misleading name can't hide what runs.

A tap opens the chat with the waiting request; a long press shows the buttons.
"""

from __future__ import annotations

import json
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    floor_registry as fr,
    label_registry as lr,
)

TARGET_KEYS = ("entity_id", "device_id", "area_id", "floor_id", "label_id")
# Arguments a preview's diff already shows in full (as in the agent).
DIFF_ARGS = {"config", "content", "old", "new", "notes"}
LONG_VALUE = 80  # longer text stays in the "other" line as it is


def language(hass: HomeAssistant) -> str:
    lang = str(getattr(hass.config, "language", "") or "en").split("-")[0].lower()
    return "nl" if lang == "nl" else "en"


WORDS: dict[str, dict[str, str]] = {
    "en": {
        "asked_by": "Requested by LLM Agent ({model})",
        "local_model": "local model {model}",
        "model": "model {model}",
        "started_by": "started by {who} via llm_agent.ask",
        "from_automation": "from an automation or script",
        "in_chat_of": "in {who}'s chat",
        "in_chat": "in the chat",
        "reason": "Why: {reason}",
        "action": "Action: {action}",
        "other": "Other: {other}",
        "details": "Details: {details}",
        "hint_phone_only": "Press and hold to choose; a tap opens the request in LLM Agent.",
        "hint": "Press and hold to choose, or tap to open the request in LLM Agent.",
        "and": "and",
        "all": "all entities",
        "area": "area {name}",
        "device": "device {name}",
        "floor": "floor {name}",
        "label": "label {name}",
        "with_code": "with a code",
        "run": "Run {what}?",
        "run_on": "Run {what} on {targets}?",
    },
    "nl": {
        "asked_by": "Gevraagd door LLM Agent ({model})",
        "local_model": "lokaal model {model}",
        "model": "model {model}",
        "started_by": "gestart door {who} via llm_agent.ask",
        "from_automation": "vanuit een automatisering of script",
        "in_chat_of": "in de chat van {who}",
        "in_chat": "in de chat",
        "reason": "Reden: {reason}",
        "action": "Actie: {action}",
        "other": "Overig: {other}",
        "details": "Details: {details}",
        "hint_phone_only": "Houd ingedrukt om te kiezen; tikken opent het verzoek in LLM Agent.",
        "hint": "Houd ingedrukt om te kiezen, of tik om het verzoek in LLM Agent te openen.",
        "and": "en",
        "all": "alle entiteiten",
        "area": "gebied {name}",
        "device": "apparaat {name}",
        "floor": "verdieping {name}",
        "label": "label {name}",
        "with_code": "met code",
        "run": "{what} uitvoeren?",
        "run_on": "{targets}: {what} uitvoeren?",
    },
}


def word(lang: str, key: str, **values: Any) -> str:
    return WORDS[lang][key].format(**values)


# What a service does, by service name, and where a domain differs. Dutch puts the verb
# last ("Lamp aanzetten?"), English first ("Turn on Lamp?").
VERBS: dict[str, dict[str, str]] = {
    "en": {
        "turn_on": "turn on",
        "turn_off": "turn off",
        "toggle": "toggle",
        "open_cover": "open",
        "close_cover": "close",
        "stop_cover": "stop",
        "set_cover_position": "set the position of",
        "open_cover_tilt": "tilt open",
        "close_cover_tilt": "tilt closed",
        "set_cover_tilt_position": "set the tilt of",
        "open_valve": "open",
        "close_valve": "close",
        "set_valve_position": "set the position of",
        "lock": "lock",
        "unlock": "unlock",
        "open": "open",
        "press": "press",
        "select_option": "set",
        "set_value": "set",
        "set_temperature": "set the temperature of",
        "set_hvac_mode": "set the mode of",
        "set_preset_mode": "set the preset of",
        "set_fan_mode": "set the fan mode of",
        "set_percentage": "set the speed of",
        "set_humidity": "set the humidity of",
        "media_play": "play",
        "media_pause": "pause",
        "media_stop": "stop",
        "media_play_pause": "play or pause",
        "volume_set": "set the volume of",
        "volume_mute": "mute",
        "start": "start",
        "stop": "stop",
        "pause": "pause",
        "return_to_base": "send back to its base",
        "trigger": "run",
        "reload": "reload",
        "increment": "increase",
        "decrement": "decrease",
        "alarm_arm_away": "arm (away)",
        "alarm_arm_home": "arm (home)",
        "alarm_arm_night": "arm (night)",
        "alarm_disarm": "disarm",
        "send_command": "send a command to",
        "set_datetime": "set the date and time of",
        "script.turn_on": "run",
        "scene.turn_on": "activate",
        "button.press": "press",
    },
    "nl": {
        "turn_on": "aanzetten",
        "turn_off": "uitzetten",
        "toggle": "omschakelen",
        "open_cover": "openen",
        "close_cover": "sluiten",
        "stop_cover": "stoppen",
        "set_cover_position": "op een positie zetten",
        "open_cover_tilt": "lamellen openen",
        "close_cover_tilt": "lamellen sluiten",
        "set_cover_tilt_position": "lamellen zetten",
        "open_valve": "openen",
        "close_valve": "sluiten",
        "set_valve_position": "op een positie zetten",
        "lock": "op slot doen",
        "unlock": "van het slot halen",
        "open": "openen",
        "press": "indrukken",
        "select_option": "instellen",
        "set_value": "instellen",
        "set_temperature": "temperatuur instellen",
        "set_hvac_mode": "stand instellen",
        "set_preset_mode": "voorkeursstand instellen",
        "set_fan_mode": "ventilatorstand instellen",
        "set_percentage": "snelheid instellen",
        "set_humidity": "luchtvochtigheid instellen",
        "media_play": "afspelen",
        "media_pause": "pauzeren",
        "media_stop": "stoppen",
        "media_play_pause": "afspelen of pauzeren",
        "volume_set": "volume instellen",
        "volume_mute": "dempen",
        "start": "starten",
        "stop": "stoppen",
        "pause": "pauzeren",
        "return_to_base": "terug naar het laadstation sturen",
        "trigger": "uitvoeren",
        "reload": "herladen",
        "increment": "verhogen",
        "decrement": "verlagen",
        "alarm_arm_away": "inschakelen (afwezig)",
        "alarm_arm_home": "inschakelen (thuis)",
        "alarm_arm_night": "inschakelen (nacht)",
        "alarm_disarm": "uitschakelen",
        "send_command": "opdracht sturen",
        "set_datetime": "datum en tijd instellen",
        "script.turn_on": "starten",
        "scene.turn_on": "activeren",
        "button.press": "indrukken",
    },
}


def _number(value: Any) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return f"{value:g}" if isinstance(value, float) else str(value)


def _short(value: Any) -> str | None:
    """A plain value as text, or None when it is too long or not plain."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return _number(value)
    if isinstance(value, str) and 0 < len(value) <= LONG_VALUE and "\n" not in value:
        return value
    return None


def _rgb(value: Any) -> str | None:
    if isinstance(value, (list, tuple)) and len(value) == 3:
        parts = [_number(v) for v in value]
        if all(parts):
            return ", ".join(p for p in parts if p)
    return None


def _percent(value: Any) -> str | None:
    """volume_level 0.4 as 40."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
        return None
    return f"{round(value * 100)}"


# Service data in words: key -> (how to read the value, Dutch, English)
DATA_WORDS: dict[str, tuple[Any, str, str]] = {
    "brightness_pct": (_number, "helderheid {v} procent", "brightness {v} percent"),
    "brightness": (_number, "helderheid {v} van 255", "brightness {v} of 255"),
    "color_temp_kelvin": (_number, "kleurtemperatuur {v} K", "colour temperature {v} K"),
    "color_name": (_short, "kleur {v}", "colour {v}"),
    "rgb_color": (_rgb, "kleur RGB {v}", "colour RGB {v}"),
    "effect": (_short, "effect {v}", "effect {v}"),
    "transition": (_number, "overgang {v} seconden", "transition {v} seconds"),
    "temperature": (_number, "{v} graden", "{v} degrees"),
    "target_temp_low": (_number, "minimaal {v} graden", "at least {v} degrees"),
    "target_temp_high": (_number, "maximaal {v} graden", "at most {v} degrees"),
    "humidity": (_number, "luchtvochtigheid {v} procent", "humidity {v} percent"),
    "hvac_mode": (_short, "stand {v}", "mode {v}"),
    "preset_mode": (_short, "voorkeursstand {v}", "preset {v}"),
    "fan_mode": (_short, "ventilatorstand {v}", "fan mode {v}"),
    "percentage": (_number, "{v} procent", "{v} percent"),
    "position": (_number, "positie {v} procent", "position {v} percent"),
    "tilt_position": (_number, "lamellen {v} procent", "tilt {v} percent"),
    "volume_level": (_percent, "volume {v} procent", "volume {v} percent"),
    "option": (_short, "keuze {v}", "option {v}"),
    "value": (_short, "waarde {v}", "value {v}"),
}


def _area_name(hass: HomeAssistant, area_id: str) -> str:
    area = ar.async_get(hass).async_get_area(area_id)
    return area.name if area else area_id


def _device_name(hass: HomeAssistant, device_id: str) -> str:
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return device_id
    return device.name_by_user or device.name or device_id


def _floor_name(hass: HomeAssistant, floor_id: str) -> str:
    floor = fr.async_get(hass).async_get_floor(floor_id)
    return floor.name if floor else floor_id


def _label_name(hass: HomeAssistant, label_id: str) -> str:
    label = lr.async_get(hass).async_get_label(label_id)
    return label.name if label else label_id


def _entity_name(hass: HomeAssistant, entity_id: str) -> str:
    if state := hass.states.get(entity_id):
        return state.name
    entry = er.async_get(hass).async_get(entity_id)
    if entry is not None and (entry.name or entry.original_name):
        return str(entry.name or entry.original_name)
    return entity_id


def _ids(value: Any) -> list[str] | None:
    """A target value as a list of ids, or None when it isn't one."""
    if isinstance(value, str):
        ids = [p.strip() for p in value.split(",") if p.strip()]
        return ids or None
    if isinstance(value, (list, tuple)) and value and all(isinstance(v, str) for v in value):
        return [v.strip() for v in value]
    return None


def _join(lang: str, names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + f" {word(lang, 'and')} " + names[-1]


def _service_sentence(
    hass: HomeAssistant, lang: str, args: dict[str, Any]
) -> tuple[str, str, dict[str, Any]]:
    """The readable sentence, the action line and what is left unsaid."""
    domain = str(args.get("domain", "")).strip().lower()
    service = str(args.get("service", "")).strip().lower()
    rest: dict[str, Any] = {
        k: v
        for k, v in args.items()
        if k not in ("domain", "service", "target", "data", "return_response")
    }
    if args.get("return_response"):
        rest["return_response"] = True
    target = args.get("target")
    data = args.get("data")
    data = dict(data) if isinstance(data, dict) else ({} if data in (None, "") else data)
    if not isinstance(data, dict):
        rest["data"] = data
        data = {}
    if target not in (None, "", {}) and not isinstance(target, dict):
        rest["target"] = target
        target = {}
    target = dict(target or {})
    # HA reads target fields in the service data too
    for key in TARGET_KEYS:
        if key in data and key not in target:
            target[key] = data.pop(key)

    names: list[str] = []
    ids: list[str] = []
    readers = {
        "entity_id": _entity_name,
        "device_id": _device_name,
        "area_id": _area_name,
        "floor_id": _floor_name,
        "label_id": _label_name,
    }
    for key in TARGET_KEYS:
        if key not in target:
            continue
        value = target.pop(key)
        found = _ids(value)
        if found is None:
            rest.setdefault("target", {})[key] = value
            continue
        ids += found
        for item in found:
            if key == "entity_id":
                names.append(word(lang, "all") if item == "all" else _entity_name(hass, item))
            else:
                kind = key.removesuffix("_id")
                names.append(word(lang, kind, name=readers[key](hass, item)))
    if target:  # keys HA doesn't know as targets
        rest.setdefault("target", {}).update(target)

    extras: list[str] = []
    for key in list(data):
        if key == "code":
            data.pop(key)
            extras.append(word(lang, "with_code"))  # a code never goes to a lock screen
            continue
        if key == "is_volume_muted" and isinstance(data[key], bool):
            muted = data.pop(key)
            extras.append(
                ("dempen aan" if muted else "dempen uit")
                if lang == "nl"
                else ("muted" if muted else "unmuted")
            )
            continue
        if key not in DATA_WORDS:
            continue
        read, nl, en = DATA_WORDS[key]
        text = read(data[key])
        if text is None:
            continue
        data.pop(key)
        extras.append((nl if lang == "nl" else en).format(v=text))
    if data:
        rest["data"] = data

    what = f"{domain}.{service}"
    verb = VERBS[lang].get(what) or VERBS[lang].get(service)
    targets = _join(lang, names)
    if verb and targets:
        sentence = f"{targets} {verb}" if lang == "nl" else f"{verb} {targets}"
    elif targets:
        sentence = word(lang, "run_on", what=what, targets=targets).removesuffix("?")
    else:
        sentence = word(lang, "run", what=what).removesuffix("?")
    if extras:
        sentence += ", " + ", ".join(extras)
    sentence = sentence[:1].upper() + sentence[1:] + "?"
    action = what + (" → " + ", ".join(ids) if ids else "")
    return sentence, action, rest


# Risk reasons in Dutch, part by part ("; " joins them). Unknown parts stay as they are.
_RISKY_DOMAINS_NL = {
    "controls a lock": "bestuurt een slot",
    "controls an alarm": "bestuurt een alarm",
    "Supervisor action": "actie van de Supervisor",
    "backup action": "actie voor back-ups",
    "installs an update": "installeert een update",
    "core Home Assistant action": "kernactie van Home Assistant",
    "changes recorded history": "wijzigt de opgeslagen geschiedenis",
    "opens or closes a valve": "opent of sluit een klep",
    "controls a siren": "bestuurt een sirene",
    "runs a script, which can call any action": "start een script, dat elke actie kan uitvoeren",
    "triggers or switches an automation": "start of schakelt een automatisering",
    "runs a shell command": "voert een shell-opdracht uit",
    "runs a Python script": "voert een Python-script uit",
    "runs Python code": "voert Python-code uit",
    "runs a command": "voert een opdracht uit",
    "sends a web request": "stuurt een webverzoek",
    "publishes to MQTT, which can control devices directly": (
        "publiceert op MQTT, dat apparaten direct kan aansturen"
    ),
}
_FIXED_NL = {
    "this chat has read web content": "deze chat heeft webinhoud gelezen",
    "only a person can approve this": "alleen een persoon mag dit goedkeuren",
    "too large to check every action": "te groot om elke actie te controleren",
    "replaces your main dashboard": "vervangt je hoofddashboard",
    "adds or changes an integration": "voegt een integratie toe of wijzigt er een",
    "changes what the AI remembers in every chat": "wijzigt wat de AI in elke chat onthoudt",
    "runs a shell command": "voert een shell-opdracht uit",
    "restarts Home Assistant": "herstart Home Assistant",
    "restores a previous version": "zet een eerdere versie terug",
    "runs a script sequence directly, which can call any action": (
        "voert direct een scriptreeks uit, die elke actie kan aanroepen"
    ),
}
_PATTERNS_NL: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"your rules ask for (.+)"), r"je regels vragen goedkeuring voor \1"),
    (re.compile(r"(.+) is on your always-ask list"), r"\1 staat op je lijst 'altijd vragen'"),
    (re.compile(r"reviewer: (.+)", re.S), r"beoordelaar: \1"),
    (re.compile(r"reaches (\d+)\+ entities, too many to check"), r"raakt \1 of meer entiteiten, te veel om na te gaan"),
    (re.compile(r"(\S+) deletes or clears data"), r"\1 verwijdert of wist gegevens"),
    (re.compile(r"scene\.(\S+) can set any device to any state"), r"scene.\1 kan elk apparaat in elke stand zetten"),
    (re.compile(r"(\S+): can't tell which devices it sets"), r"\1: niet na te gaan welke apparaten deze zet"),
    (re.compile(r"opens (\S+) \((\w+)\)"), r"opent \1 (\2)"),
    (re.compile(r"(\S+) restarts a device"), r"\1 herstart een apparaat"),
    (re.compile(r"(\S+) updates a device"), r"\1 werkt een apparaat bij"),
    (re.compile(r"affects (\S+)"), r"raakt \1"),
    (re.compile(r"runs (\S+), which can call any action"), r"start \1, dat elke actie kan uitvoeren"),
    (re.compile(r"uses blueprint (.+), whose actions aren't checked here"), r"gebruikt blauwdruk \1; de acties daarvan worden hier niet gecontroleerd"),
    (re.compile(r"runs an action chosen at run time \((.+)\)"), r"voert een actie uit die pas bij het uitvoeren wordt gekozen (\1)"),
    (re.compile(r"(.+) on targets chosen at run time"), r"\1 op doelen die pas bij het uitvoeren worden gekozen"),
    (re.compile(r"cover device action (.+)"), r"apparaatactie voor een rolluik of deur: \1"),
    (re.compile(r"deletes dashboard (.+)"), r"verwijdert dashboard \1"),
    (re.compile(r"deletes (\S+) (.+)"), r"verwijdert \1 \2"),
    (re.compile(r"edits file (.+)"), r"wijzigt bestand \1"),
    (re.compile(r"removes integration entry (.+)"), r"verwijdert integratie-item \1"),
    (re.compile(r"(\S+) reads or changes user accounts"), r"\1 leest of wijzigt gebruikersaccounts"),
    (re.compile(r"(\S+) can remove data or change system settings"), r"\1 kan gegevens verwijderen of systeeminstellingen wijzigen"),
    (re.compile(r"sends data to the outside MCP server '(.+)', which may change things"), r"stuurt gegevens naar de externe MCP-server '\1', die dingen kan wijzigen"),
]  # fmt: skip


def _reason_part_nl(part: str) -> str:
    if part in _FIXED_NL:
        return _FIXED_NL[part]
    # "lock.unlock: controls a lock"
    if ": " in part:
        head, tail = part.split(": ", 1)
        if tail in _RISKY_DOMAINS_NL and " " not in head:
            return f"{head}: {_RISKY_DOMAINS_NL[tail]}"
    for pattern, replacement in _PATTERNS_NL:
        if pattern.fullmatch(part):
            return pattern.sub(replacement, part, count=1)
    return part


def reason_text(lang: str, reason: str) -> str:
    """The risk reason in the phone's language; what has no translation stays as it is."""
    if lang != "nl" or not reason:
        return reason
    # the reviewer's own words come last and may hold "; " themselves
    head, sep, review = reason.partition("; reviewer: ")
    parts = [_reason_part_nl(p) for p in head.split("; ") if p]
    if sep:
        parts.append(_reason_part_nl("reviewer: " + review))
    return "; ".join(parts)


_SUMMARIES_NL: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"Create (automation|script|scene) (.+)"), r"\1 \2 aanmaken"),
    (re.compile(r"Update (automation|script|scene) (.+)"), r"\1 \2 bijwerken"),
    (re.compile(r"Save dashboard (\S+) \(new or taking over auto-generated\)"), r"Dashboard \1 opslaan (nieuw of in plaats van het automatische)"),
    (re.compile(r"Save dashboard (.+)"), r"Dashboard \1 opslaan"),
    (re.compile(r"Edit (.+)"), r"Bestand \1 wijzigen"),
    (re.compile(r"Create (.+)"), r"Bestand \1 aanmaken"),
    (re.compile(r"Update home notes"), r"Huisnotities bijwerken"),
]  # fmt: skip
_KINDS_NL = {"automation": "Automatisering", "script": "Script", "scene": "Scène"}


def summary_text(lang: str, summary: str) -> str:
    """A preview's summary in the phone's language, when it has a known shape."""
    if lang != "nl" or "\n" in summary:
        return summary
    for pattern, replacement in _SUMMARIES_NL:
        if pattern.fullmatch(summary):
            text = pattern.sub(replacement, summary, count=1)
            first = text.split(" ", 1)[0]
            if first in _KINDS_NL:
                text = _KINDS_NL[first] + text[len(first) :]
            return text
    return summary


def requester_line(
    lang: str,
    model: str | None,
    local: bool,
    user_name: str | None,
    unattended: bool,
) -> str:
    """'Gevraagd door LLM Agent (lokaal model x), gestart door Rob via llm_agent.ask'."""
    model_text = word(lang, "local_model" if local else "model", model=model or "?")
    line = word(lang, "asked_by", model=model_text)
    if unattended:
        how = (
            word(lang, "started_by", who=user_name) if user_name else word(lang, "from_automation")
        )
    else:
        how = word(lang, "in_chat_of", who=user_name) if user_name else word(lang, "in_chat")
    return f"{line}, {how}."


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def approval_message(
    hass: HomeAssistant,
    *,
    tool: str,
    args: dict[str, Any],
    preview: Any,
    reason: str,
    requester: str,
    phone_only: bool,
) -> str:
    """The notification text, everything included. The caller limits its length."""
    lang = language(hass)
    lines: list[str] = []
    tail: list[str] = []
    if tool == "call_service" and not preview:
        sentence, action, rest = _service_sentence(hass, lang, args)
        lines.append(sentence)
        tail.append(word(lang, "action", action=action))
        if rest:
            tail.append(word(lang, "other", other=_json(rest)))
    else:
        if preview:
            lines.append(summary_text(lang, preview.summary))
            # the diff shows the content; every other argument is shown too
            rest = {k: v for k, v in args.items() if not (preview.diff and k in DIFF_ARGS)}
        else:
            lines.append(word(lang, "run", what=tool))
            rest = dict(args)
        if rest:
            tail.append(word(lang, "details", details=_json(rest)))
    lines.append(requester)
    if reason:
        lines.append(word(lang, "reason", reason=reason_text(lang, reason)))
    lines += tail
    lines.append(word(lang, "hint_phone_only" if phone_only else "hint"))
    text = "\n".join(lines)
    if preview and preview.diff:
        text += "\n\n" + preview.diff
    return text
