"""Local stand-in for the Minol portal and its Azure AD B2C login.

Portal and B2C share one aiohttp test server; the paths mirror the real ones.
"""

from __future__ import annotations

import json
from typing import Any

from aiohttp import web

from .conftest import load_fixture

POLICY = "B2C_1A_Signup_Signin_Groups_SAML"
TENANT_PATH = f"/minolauth.onmicrosoft.com/{POLICY}"
CSRF = "csrf-token-123"
TRANS_ID = "StateProperties=eyJUSUQiOiIxIn0"
EMAIL = "test@example.com"
PASSWORD = "geheim!$`"
TICKET = "AjExMDAg!dGVzdA%3D%3D"
LOGIN_PATH = "/minol.com~kundenportal~login~saml/"
REST_PATH = "/minol.com~kundenportal~em~web/rest/EMData"
# Like the real portal: a redirect-binding signature whose encoding must stay untouched.
SIGNED_QUERY = "SAMLRequest=fZ%2Bx&RelayState=xyz&SigAlg=rsa%3Asha256&Signature=ab%2Fcd%2B%3D"
B2C_LOGIN_PAGE = f"{TENANT_PATH}/samlp/sso/login?{SIGNED_QUERY}"


class FakePortal:
    """Configurable fake of the SAP portal plus the B2C identity provider."""

    def __init__(
        self,
        *,
        username_field: str = "signInName",
        sso_active: bool = False,
        issue_ticket: bool = True,
        acs_action: str = LOGIN_PATH,
        saml_location: str | None = B2C_LOGIN_PAGE,
        self_asserted_redirect: str | None = None,
        b2c_down: bool = False,
        entry_padding: int = 0,
        tenants_body: str | None = None,
        read_data_denied: bool = False,
        window_fixture: str = "read_data_window.json",
        house_average_status: int = 200,
    ) -> None:
        self.username_field = username_field
        self.sso_active = sso_active
        self.issue_ticket = issue_ticket
        self.acs_action = acs_action
        self.saml_location = saml_location
        self.self_asserted_redirect = self_asserted_redirect
        self.b2c_down = b2c_down
        self.entry_padding = entry_padding
        self.tenants_body = tenants_body
        self.read_data_denied = read_data_denied
        self.window_fixture = window_fixture
        self.house_average_status = house_average_status
        self.logins = 0
        self.rejected = 0
        self.read_bodies: list[dict[str, Any]] = []
        self.rest_status = 200
        self._valid_tickets: set[str] = set()
        self.base = ""

    def expire_sessions(self) -> None:
        """Invalidate every issued SAP ticket."""
        self._valid_tickets.clear()

    def app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/", self._portal_entry)
        app.router.add_get(LOGIN_PATH, self._saml_start)
        app.router.add_post(LOGIN_PATH, self._saml_finish)
        app.router.add_get(f"{TENANT_PATH}/samlp/sso/login", self._b2c_login_page)
        app.router.add_post(f"{TENANT_PATH}/SelfAsserted", self._b2c_self_asserted)
        app.router.add_get(
            f"{TENANT_PATH}/api/CombinedSigninAndSignup/confirmed", self._b2c_confirmed
        )
        app.router.add_post("/saml2/sp/acs", self._acs)
        app.router.add_get(f"{REST_PATH}/getUserTenants", self._tenants)
        app.router.add_post(f"{REST_PATH}/readData", self._read_data)
        return app

    async def _portal_entry(self, request: web.Request) -> web.Response:
        page = '<html><form action="/irj/search"><input name="q"></form></html>'
        response = _html(page + " " * self.entry_padding)
        response.set_cookie("PortalAlias", "portal")
        response.set_cookie("saplb_*", "(J2EE1)1")
        return response

    async def _saml_start(self, request: web.Request) -> web.Response:
        if request.query.get("saml2idp") != "B2C-Minol" or self.saml_location is None:
            return _html("<html>kein Redirect</html>")
        # Set the header by hand: web.HTTPFound would normalise the percent-encoding.
        return web.Response(status=302, headers={"Location": self.saml_location})

    async def _b2c_login_page(self, request: web.Request) -> web.Response:
        if request.raw_path.partition("?")[2] != SIGNED_QUERY:
            # Real B2C answers a broken signature with a SAML error for the portal.
            return _html(_auto_form(f"{self.base}/saml2/sp/acs", SAMLResponse="invalid-signature"))
        if self.sso_active:
            return _html(_auto_form(f"{self.base}/saml2/sp/acs", SAMLResponse="PHNzbz4="))
        settings = {
            "csrf": CSRF,
            "transId": TRANS_ID,
            "api": "CombinedSigninAndSignup",
            "hosts": {"tenant": TENANT_PATH, "policy": POLICY, "static": "/static/"},
        }
        page = (
            f"<html><head><script>var SETTINGS = {json.dumps(settings)};</script></head><body>"
            f'<form id="localAccountForm"><input type="email" id="{self.username_field}" '
            f'name="{self.username_field}"><input type="password" id="password"></form>'
            "</body></html>"
        )
        response = _html(page)
        response.set_cookie("x-ms-cpim-csrf", CSRF)
        response.set_cookie("x-ms-cpim-trans", "trans")
        return response

    async def _b2c_self_asserted(self, request: web.Request) -> web.Response:
        if self.b2c_down:
            return web.Response(status=503, text="<html>Wartung</html>", content_type="text/html")
        if self.self_asserted_redirect:
            raise web.HTTPTemporaryRedirect(self.self_asserted_redirect)
        form = await request.post()
        valid_request = (
            request.query.get("tx") == TRANS_ID
            and request.query.get("p") == POLICY
            and request.headers.get("X-CSRF-TOKEN") == CSRF
            and request.headers.get("X-Requested-With") == "XMLHttpRequest"
            and form.get("request_type") == "RESPONSE"
        )
        valid_user = form.get(self.username_field) == EMAIL and form.get("password") == PASSWORD
        if not (valid_request and valid_user):
            return web.json_response({"status": "400", "message": "Falsches Passwort."}, status=400)
        self.logins += 1
        return web.json_response({"status": "200"})

    async def _b2c_confirmed(self, request: web.Request) -> web.Response:
        if request.query.get("csrf_token") != CSRF or request.query.get("tx") != TRANS_ID:
            return web.Response(status=400)
        return _html(_auto_form(f"{self.base}/saml2/sp/acs", SAMLResponse="PHNzbz4="))

    async def _acs(self, request: web.Request) -> web.Response:
        form = await request.post()
        if form.get("SAMLResponse") != "PHNzbz4=":
            return web.Response(status=400)
        return _html(_auto_form(self.acs_action, j_salt="salz"))

    async def _saml_finish(self, request: web.Request) -> web.Response:
        response = web.HTTPFound("/")
        if self.issue_ticket:
            self._valid_tickets.add(TICKET)
            response.set_cookie("MYSAPSSO2", TICKET)
        raise response

    def _require_ticket(self, request: web.Request) -> None:
        if request.cookies.get("MYSAPSSO2") not in self._valid_tickets:
            self.rejected += 1
            raise web.HTTPFound(LOGIN_PATH)

    async def _tenants(self, request: web.Request) -> web.Response:
        self._require_ticket(request)
        if self.tenants_body is not None:
            return web.Response(text=self.tenants_body, content_type="application/json")
        return web.json_response(load_fixture("tenants.json"))

    async def _read_data(self, request: web.Request) -> web.Response:
        if self.read_data_denied:
            self.rejected += 1
            raise web.HTTPFound(LOGIN_PATH)
        self._require_ticket(request)
        if self.rest_status != 200:
            return web.Response(status=self.rest_status)
        body = await request.json()
        self.read_bodies.append(body)
        if body["refObject"] == "UPPER_LEVEL" and self.house_average_status != 200:
            return web.Response(status=self.house_average_status)
        single_month = body["timelineStart"] == body["timelineEnd"]
        fixture = "read_data_month.json" if single_month else self.window_fixture
        if not single_month and body["chartRefUnit"] == "M2":
            fixture = "read_data_window_m2.json"
        return web.json_response(load_fixture(fixture))


def _auto_form(action: str, **fields: str) -> str:
    inputs = "".join(f'<input type="hidden" name="{k}" value="{v}"/>' for k, v in fields.items())
    return (
        '<html><body onload="document.forms[0].submit()">'
        f'<form method="post" action="{action}">{inputs}</form></body></html>'
    )


def _html(text: str) -> web.Response:
    return web.Response(text=text, content_type="text/html")
