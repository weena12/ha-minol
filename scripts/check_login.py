"""Check the Minol login and data access outside Home Assistant.

    uv run python scripts/check_login.py [-v]

Asks for e-mail and password (the password is not echoed, nothing is stored) and
prints what the integration would see. ``-v`` shows the login steps.
"""

from __future__ import annotations

import asyncio
from datetime import date
import getpass
import logging
from pathlib import Path
import sys

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.minol.api import MinolClient
from custom_components.minol.errors import MinolError
from custom_components.minol.models import MinolData


async def _fetch(email: str, password: str) -> MinolData:
    jar = aiohttp.CookieJar(quote_cookie=False)
    async with aiohttp.ClientSession(cookie_jar=jar) as session:
        client = MinolClient(session, email, password)
        tenant = await client.async_login()
        print(f"Anmeldung ok, Nutzeinheit {tenant.unit_number}")
        return await client.async_fetch(date.today())


def _kwh(value: float) -> str:
    """Format with a German thousands separator: 2.010, not 2,010."""
    return f"{value:,.0f}".replace(",", ".")


def _report(data: MinolData) -> None:
    print("\nZähler mit Messwert:")
    for meter in data.meters:
        print(
            f"  {meter.serial} ({meter.room}): {_kwh(meter.reading_kwh)} kWh "
            f"zum {meter.reading_date:%d.%m.%Y}"
        )
    if not data.meters:
        print("  keiner")
    print("\nMonatsverbrauch:")
    for month in data.months:
        note = "" if month.measured else "  (ohne Messwert)"
        print(f"  {month.month:%m.%Y}: {_kwh(month.kwh):>8} kWh{note}")


def main() -> int:
    """Run the check and return the exit code."""
    logging.basicConfig(level=logging.DEBUG if "-v" in sys.argv else logging.WARNING)
    email = input("Minol-E-Mail: ").strip()
    password = getpass.getpass("Passwort (wird nicht angezeigt): ")
    try:
        data = asyncio.run(_fetch(email, password))
    except MinolError as err:
        print(f"Fehler ({err.__class__.__name__}): {err}")
        return 1
    _report(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
