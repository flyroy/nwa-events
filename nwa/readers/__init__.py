"""Source readers. Each reader: read(source: dict, fetch: Fetcher, today: date) -> list[RawEvent]."""
from __future__ import annotations

import time
from typing import Callable

import requests

Fetcher = Callable[[str], str]
USER_AGENT = "nwa-events (+https://flyroy.github.io/nwa-events/)"


class ReaderError(Exception):
    """A source could not be read."""


def http_fetch(url: str) -> str:
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-US"}
    try:
        r = requests.get(url, timeout=20, headers=headers)
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
        time.sleep(10)  # one retry: a slow moment shouldn't cost a source its week
        r = requests.get(url, timeout=30, headers=headers)
    r.raise_for_status()
    return r.text


from . import accrisoft, ace, communico, ical, imperisoft, jsonld, shopify, ticketmaster, tribe  # noqa: E402

READERS: dict[str, Callable] = {
    "ical": ical.read,
    "jsonld": jsonld.read,
    "ticketmaster": ticketmaster.read,
    "ace": ace.read,
    "communico": communico.read,
    "tribe": tribe.read,
    "shopify": shopify.read,
    "imperisoft": imperisoft.read,
    "accrisoft": accrisoft.read,
}

try:  # registered in Task 3
    from . import ai_extract  # noqa: E402

    READERS["ai"] = ai_extract.read
except ImportError:  # pragma: no cover
    pass
