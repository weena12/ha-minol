"""Minimal HTML form reader for the SAML auto-submit pages."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from html.parser import HTMLParser
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class HtmlForm:
    """A form's target and the values of its named inputs."""

    action: str
    method: str
    fields: Mapping[str, str]


class _FormCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[HtmlForm] = []
        self._action: str | None = None
        self._method = "get"
        self._fields: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value or "" for name, value in attrs}
        if tag == "form":
            self._finish_form()
            self._action = values.get("action", "")
            self._method = values.get("method", "get").lower()
        elif tag == "input" and self._action is not None and values.get("name"):
            self._fields[values["name"]] = values.get("value", "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self._finish_form()

    def close(self) -> None:
        super().close()
        self._finish_form()

    def _finish_form(self) -> None:
        if self._action is not None:
            fields = MappingProxyType(dict(self._fields))
            self.forms.append(HtmlForm(self._action, self._method, fields))
        self._action = None
        self._method = "get"
        self._fields = {}


def find_form(html: str, required_field: str | None = None) -> HtmlForm | None:
    """Return the first POST form with an action (and ``required_field``, if given).

    SAML hand-overs are always POST forms; GET forms (search boxes and the like)
    are never part of the login and are ignored.
    """
    collector = _FormCollector()
    collector.feed(html)
    collector.close()
    for form in collector.forms:
        if not form.action or form.method != "post":
            continue
        if required_field is None or required_field in form.fields:
            return form
    return None
