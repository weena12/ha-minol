"""Login to the Minol portal: SAML between the SAP portal and Azure AD B2C.

1. GET  portal ``/?redirect2=true``                    → SAP load-balancer cookies
2. GET  portal SAML login path                         → 302 to the B2C login page
3. GET  B2C login page                                 → CSRF token, transaction, policy
   (an active B2C session answers with the SAML form right away)
4. POST B2C ``SelfAsserted``                           → e-mail and password
5. GET  B2C ``…/confirmed``                            → auto-submit SAMLResponse form
6. POST the form chain back to the portal              → ``MYSAPSSO2`` ticket cookie

Requests only ever go to the portal and the B2C server; the password only to B2C.
The flow is documented in docs/portal-api.md.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
import json
import logging
from typing import Any

import aiohttp
from yarl import URL

from .errors import MinolAuthError, MinolConnectionError, MinolParseError
from .html_forms import HtmlForm, find_form
from .http import HttpResponse, ensure_allowed, fetch, fetch_following

_LOGGER = logging.getLogger(__name__)

SAML_LOGIN_PATH = "/minol.com~kundenportal~login~saml/"
IDP_NAME = "B2C-Minol"
TICKET_COOKIE = "MYSAPSSO2"
DEFAULT_API = "CombinedSigninAndSignup"
MAX_FORM_HOPS = 5
MAX_MESSAGE_CHARS = 200


@dataclass(frozen=True, slots=True)
class B2CPage:
    """What the B2C login page tells us about the running transaction."""

    url: URL
    csrf: str
    trans_id: str
    tenant_path: str
    policy: str
    api: str
    username_field: str


async def async_login(
    session: aiohttp.ClientSession,
    email: str,
    password: str,
    portal_base: str,
    b2c_base: str,
) -> None:
    """Log in and leave the SAP ticket cookie in the session's cookie jar."""
    portal, b2c = URL(portal_base), URL(b2c_base)
    allowed = frozenset({portal.origin(), b2c.origin()})
    entry = portal.with_path("/").with_query(redirect2="true")
    await fetch_following(session, "GET", entry, allowed)
    login_url = await _start_saml(session, portal, allowed)
    page = await fetch_following(session, "GET", login_url, allowed)
    if find_form(page.body, required_field="SAMLResponse") is None:
        page = await _sign_in(session, b2c, page, email=email, password=password, allowed=allowed)
    else:
        _LOGGER.debug("B2C session still active, skipping the credential step")
    saml_form = find_form(page.body, required_field="SAMLResponse")
    if saml_form is None:
        raise MinolParseError("Der Anmeldedienst hat keine SAML-Antwort geliefert.")
    await _post_form_chain(session, portal, page.url, saml_form, allowed)
    if not has_ticket(session, portal):
        raise MinolParseError("Das Portal hat kein Anmelde-Ticket ausgestellt.")
    _LOGGER.debug("Logged in to the Minol portal")


def has_ticket(session: aiohttp.ClientSession, portal: URL) -> bool:
    """Return True if the jar holds an SAP logon ticket for the portal."""
    return TICKET_COOKIE in session.cookie_jar.filter_cookies(portal)


def parse_b2c_page(url: URL, html: str, session: aiohttp.ClientSession) -> B2CPage:
    """Read CSRF token, transaction id and policy from the B2C login page."""
    settings = _extract_settings(html)
    hosts = settings.get("hosts")
    if not isinstance(hosts, Mapping):
        raise MinolParseError("Die Anmeldeseite enthält keine Policy-Angaben.")
    csrf = settings.get("csrf") or _cookie_value(session, url, "x-ms-cpim-csrf")
    trans_id = settings.get("transId")
    tenant_path = hosts.get("tenant")
    policy = hosts.get("policy")
    if not all(isinstance(v, str) and v for v in (csrf, trans_id, tenant_path, policy)):
        raise MinolParseError("Die Anmeldeseite ist unvollständig (CSRF, Transaktion, Policy).")
    if not tenant_path.startswith("/"):
        raise MinolParseError("Die Anmeldeseite nennt einen ungültigen Pfad.")
    username_field = "logonIdentifier" if 'id="logonIdentifier"' in html else "signInName"
    return B2CPage(
        url=url,
        csrf=csrf,
        trans_id=trans_id,
        tenant_path=tenant_path,
        policy=policy,
        api=str(settings.get("api") or DEFAULT_API),
        username_field=username_field,
    )


async def _start_saml(session: aiohttp.ClientSession, portal: URL, allowed: Collection[URL]) -> URL:
    url = portal.with_path(SAML_LOGIN_PATH).with_query(
        logonTargetUrl=str(portal.with_path("/")), saml2idp=IDP_NAME
    )
    target = (await fetch(session, "GET", url)).redirect_target
    if target is None:
        raise MinolParseError("Das Portal hat keine Weiterleitung zur Anmeldung geschickt.")
    ensure_allowed(target, allowed)
    _LOGGER.debug("SAML redirect to %s", target.host)
    return target


async def _sign_in(
    session: aiohttp.ClientSession,
    b2c: URL,
    page: HttpResponse,
    *,
    email: str,
    password: str,
    allowed: Collection[URL],
) -> HttpResponse:
    """Send the credentials to B2C and return the page with the SAML answer."""
    b2c_page = parse_b2c_page(page.url, page.body, session)
    await _submit_credentials(session, b2c, b2c_page, email, password)
    confirm_url = b2c.with_path(f"{b2c_page.tenant_path}/api/{b2c_page.api}/confirmed").with_query(
        rememberMe="false", csrf_token=b2c_page.csrf, tx=b2c_page.trans_id, p=b2c_page.policy
    )
    return await fetch_following(session, "GET", confirm_url, allowed)


async def _submit_credentials(
    session: aiohttp.ClientSession, b2c: URL, page: B2CPage, email: str, password: str
) -> None:
    url = b2c.with_path(f"{page.tenant_path}/SelfAsserted").with_query(
        tx=page.trans_id, p=page.policy
    )
    headers = {
        "X-CSRF-TOKEN": page.csrf,
        "X-Requested-With": "XMLHttpRequest",
        "Origin": str(b2c.origin()),
        "Referer": str(page.url),
    }
    form = {"request_type": "RESPONSE", page.username_field: email, "password": password}
    _check_sign_in_answer(await fetch(session, "POST", url, data=form, headers=headers))


def _check_sign_in_answer(response: HttpResponse) -> None:
    """B2C answers JSON with its own status, also when the HTTP status is 400."""
    if response.redirect_target is not None:
        raise MinolParseError("Der Anmeldedienst hat unerwartet weitergeleitet.")
    try:
        answer = json.loads(response.body)
    except ValueError:
        answer = None
    if not isinstance(answer, Mapping):
        raise MinolConnectionError(f"Der Anmeldedienst antwortet mit HTTP {response.status}.")
    status = str(answer.get("status"))
    if status == "200":
        return
    if status.startswith("4"):
        message = str(answer.get("message") or "Die Zugangsdaten wurden abgelehnt.")
        raise MinolAuthError(message[:MAX_MESSAGE_CHARS])
    raise MinolConnectionError(f"Der Anmeldedienst meldet Status {status[:10]}.")


async def _post_form_chain(
    session: aiohttp.ClientSession,
    portal: URL,
    base_url: URL,
    form: HtmlForm,
    allowed: Collection[URL],
) -> None:
    """Post the auto-submit forms to the portal until it has issued its ticket."""
    current_url, current_form = base_url, form
    for _ in range(MAX_FORM_HOPS):
        target = current_url.join(URL(current_form.action))
        ensure_allowed(target, {portal.origin()})
        response = await fetch_following(
            session, "POST", target, allowed, data=dict(current_form.fields)
        )
        if has_ticket(session, portal):
            return
        next_form = find_form(response.body)
        if next_form is None:
            return
        current_url, current_form = response.url, next_form
    raise MinolParseError("Zu viele Weiterleitungen bei der Anmeldung.")


def _extract_settings(html: str) -> dict[str, Any]:
    marker = html.find("var SETTINGS")
    start = html.find("{", marker) if marker >= 0 else -1
    if start < 0:
        raise MinolParseError("Die Anmeldeseite enthält keine Einstellungen (SETTINGS).")
    try:
        settings, _ = json.JSONDecoder().raw_decode(html, start)
    except ValueError as err:
        raise MinolParseError("Die Einstellungen der Anmeldeseite sind unlesbar.") from err
    if not isinstance(settings, dict):
        raise MinolParseError("Die Einstellungen der Anmeldeseite sind unlesbar.")
    return settings


def _cookie_value(session: aiohttp.ClientSession, url: URL, name: str) -> str | None:
    cookie = session.cookie_jar.filter_cookies(url).get(name)
    return cookie.value if cookie else None
