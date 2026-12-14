"""HTTP session used for the Minol portal."""

from __future__ import annotations

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession


def async_create_minol_session(
    hass: HomeAssistant, *, auto_cleanup: bool = True
) -> aiohttp.ClientSession:
    """Return a session with its own cookie jar.

    The login cookies must not leak into HA's shared session, and the SAP ticket
    contains characters that aiohttp would otherwise re-quote.
    """
    return async_create_clientsession(
        hass, auto_cleanup=auto_cleanup, cookie_jar=aiohttp.CookieJar(quote_cookie=False)
    )
