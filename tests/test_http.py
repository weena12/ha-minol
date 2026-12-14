"""Tests for the server allowlist of the HTTP helpers."""

from __future__ import annotations

import pytest
from yarl import URL

from custom_components.minol.errors import MinolParseError
from custom_components.minol.http import ensure_allowed

B2C = URL("https://minolauth.b2clogin.com")


def test_explicit_default_port_is_the_same_server() -> None:
    # The portal really redirects to "https://minolauth.b2clogin.com:443/...".
    ensure_allowed(URL("https://minolauth.b2clogin.com:443/tenant/login"), {B2C})


@pytest.mark.parametrize(
    "url",
    [
        "http://minolauth.b2clogin.com/tenant/login",
        "https://minolauth.b2clogin.com:8443/tenant/login",
        "https://fremd.example/tenant/login",
    ],
)
def test_other_scheme_port_or_host_is_refused(url: str) -> None:
    with pytest.raises(MinolParseError, match="fremden Server"):
        ensure_allowed(URL(url), {B2C})
