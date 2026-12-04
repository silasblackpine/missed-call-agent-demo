"""On-call page: one urgent SMS to the on-call tech per conversation.

``claim`` is the rate limit: it succeeds once per conversation id, so a looping
or replayed tool call can never send a second page. In-memory by default
(tests/local); ``app.storage.configure_from_env`` swaps in Postgres.
"""
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import env

E164 = re.compile(r"^\+[1-9]\d{7,14}$")
MAX_FIELD = 140
_CTRL = re.compile(r"[\x00-\x1f\x7f]+")


class MemoryClaims:
    def __init__(self):
        self._claimed: set[str] = set()

    def claim_page(self, conversation_id: str) -> bool:
        if conversation_id in self._claimed:
            return False
        self._claimed.add(conversation_id)
        return True

    def release_page(self, conversation_id: str, message_sid: str = "", failed: bool = True) -> None:
        if failed:
            self._claimed.discard(conversation_id)


_store = MemoryClaims()


def set_store(store) -> None:
    global _store
    _store = store


def reset() -> None:
    set_store(MemoryClaims())


def claim(conversation_id: str) -> bool:
    return _store.claim_page(conversation_id)


def release(conversation_id: str, message_sid: str = "", failed: bool = True) -> None:
    _store.release_page(conversation_id, message_sid, failed)


def on_call_number() -> str:
    """ON_CALL_NUMBER, falling back to FORWARD_TO_NUMBER. Empty/invalid -> ''."""
    for name in ("ON_CALL_NUMBER", "FORWARD_TO_NUMBER"):
        value = env(name)
        if value and E164.match(value):
            return value
    return ""


def clean(value: object, limit: int = MAX_FIELD) -> str:
    text = _CTRL.sub(" ", str(value or "")).strip()
    return text[:limit]


def vulnerable_flag(value: object) -> str:
    if isinstance(value, bool):
        return "YES" if value else "no"
    return "YES" if str(value or "").strip().lower() in {"true", "yes", "y", "1"} else "no"


def page_body(name: str, callback: str, address: str, issue: str, vulnerable: str,
              now: datetime | None = None) -> str:
    now = (now or datetime.now(ZoneInfo("America/Los_Angeles"))).astimezone(
        ZoneInfo("America/Los_Angeles"))
    stamp = now.strftime("%a %b %-d %-I:%M %p PT")
    return (
        "URGENT - Black Pine Lab\n"
        f"Caller: {name or 'not given'}\n"
        f"Callback: {callback or 'not given'}\n"
        f"Address: {address or 'not given'}\n"
        f"Issue: {issue or 'not given'}\n"
        f"Vulnerable person: {vulnerable}\n"
        f"Time: {stamp}"
    )
