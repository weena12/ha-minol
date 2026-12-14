"""HTTP helpers: bounded responses, redirects only between known servers."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any

import aiohttp
from yarl import URL

from .errors import MinolConnectionError, MinolParseError

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=90)
# Portal pages and JSON answers stay far below this; anything larger is refused.
MAX_BODY_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 10
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_KEEP_METHOD_STATUSES = frozenset({307, 308})
_CHUNK_BYTES = 64 * 1024


@dataclass(frozen=True, slots=True)
class HttpResponse:
    """A fully read response."""

    url: URL
    status: int
    headers: Mapping[str, str]
    body: str

    @property
    def redirect_target(self) -> URL | None:
        """Return the absolute redirect target, if this is a redirect."""
        location = self.headers.get("Location")
        if self.status not in REDIRECT_STATUSES or not location:
            return None
        # Keep the encoding byte for byte: the SAML redirect carries a signature over the
        # raw query, and re-quoting (e.g. %2F -> /) makes B2C reject it.
        return self.url.join(URL(location, encoded=True))


def connection_error(err: BaseException) -> MinolConnectionError:
    """Wrap a transport exception without leaking URLs or payloads."""
    return MinolConnectionError(f"Portal nicht erreichbar: {err.__class__.__name__}")


def _server(url: URL) -> tuple[str, str | None, int | None]:
    """Scheme, host and effective port: ``https://h`` and ``https://h:443`` are one server."""
    return url.scheme, url.host, url.port


def ensure_allowed(url: URL, allowed: Collection[URL]) -> None:
    """Refuse any request to a server outside ``allowed``."""
    if _server(url) not in {_server(server) for server in allowed}:
        raise MinolParseError(f"Die Anmeldung sollte an einen fremden Server gehen ({url.host}).")


async def fetch(
    session: aiohttp.ClientSession, method: str, url: URL, **kwargs: Any
) -> HttpResponse:
    """Send one request without following redirects and read the body (bounded)."""
    try:
        async with session.request(
            method, url, allow_redirects=False, timeout=REQUEST_TIMEOUT, **kwargs
        ) as response:
            body = await _read_limited(response)
            return HttpResponse(
                url=url, status=response.status, headers=response.headers, body=body
            )
    except (aiohttp.ClientError, TimeoutError) as err:
        raise connection_error(err) from err


async def fetch_following(
    session: aiohttp.ClientSession,
    method: str,
    url: URL,
    allowed: Collection[URL],
    **kwargs: Any,
) -> HttpResponse:
    """Follow redirects by hand, only between ``allowed`` origins; fail on HTTP errors."""
    for _ in range(MAX_REDIRECTS + 1):
        ensure_allowed(url, allowed)
        response = await fetch(session, method, url, **kwargs)
        target = response.redirect_target
        if target is None:
            if response.status >= 400:
                raise MinolConnectionError(f"Server antwortet mit HTTP {response.status}")
            return response
        url = target
        if response.status not in _KEEP_METHOD_STATUSES:
            method = "GET"
            kwargs = {key: value for key, value in kwargs.items() if key != "data"}
    raise MinolParseError("Zu viele Weiterleitungen bei der Anmeldung.")


async def _read_limited(response: aiohttp.ClientResponse) -> str:
    if (response.content_length or 0) > MAX_BODY_BYTES:
        raise _too_large()
    chunks: list[bytes] = []
    size = 0
    async for chunk in response.content.iter_chunked(_CHUNK_BYTES):
        size += len(chunk)
        if size > MAX_BODY_BYTES:
            raise _too_large()
        chunks.append(chunk)
    raw = b"".join(chunks)
    try:
        return raw.decode(response.charset or "utf-8", errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def _too_large() -> MinolParseError:
    return MinolParseError("Der Server hat eine unerwartet große Antwort geschickt.")
