"""Config flow for the Minol integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, UnitOfArea
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .api import MinolClient
from .const import CONF_COMPARISON_AREA, DOMAIN
from .errors import MinolAuthError, MinolConnectionError
from .models import Tenant
from .session import async_create_minol_session

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
)
USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")
        ),
        vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
    }
)
REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR})
OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_COMPARISON_AREA): NumberSelector(
            NumberSelectorConfig(
                min=1,
                max=10000,
                step=0.1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement=UnitOfArea.SQUARE_METERS,
            )
        ),
    }
)


class MinolConfigFlow(ConfigFlow, domain=DOMAIN):
    """Sign in to the Minol customer portal."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> MinolOptionsFlow:
        """Offer the comparison area as an option."""
        return MinolOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for e-mail and password and test the login."""
        errors: dict[str, str] = {}
        if user_input is not None:
            tenant, errors = await self._async_try_login(
                user_input[CONF_EMAIL], user_input[CONF_PASSWORD]
            )
            if tenant is not None:
                await self.async_set_unique_id(tenant.user_number)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=user_input[CONF_EMAIL], data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start re-authentication after the portal rejected the password."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new password of the same account."""
        entry = self._get_reauth_entry()
        email = entry.data[CONF_EMAIL]
        errors: dict[str, str] = {}
        if user_input is not None:
            tenant, errors = await self._async_try_login(email, user_input[CONF_PASSWORD])
            if tenant is not None:
                await self.async_set_unique_id(tenant.user_number)
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            errors=errors,
            description_placeholders={"email": email},
        )

    async def _async_try_login(
        self, email: str, password: str
    ) -> tuple[Tenant | None, dict[str, str]]:
        session = async_create_minol_session(self.hass, auto_cleanup=False)
        try:
            tenant = await MinolClient(session, email, password).async_login()
        except MinolAuthError:
            return None, {"base": "invalid_auth"}
        except MinolConnectionError:
            return None, {"base": "cannot_connect"}
        except Exception:
            _LOGGER.exception("Unexpected error during the Minol login")
            return None, {"base": "unknown"}
        finally:
            session.detach()
        return tenant, {}


class MinolOptionsFlow(OptionsFlowWithReload):
    """Set the area the house average is scaled to; reloads the entry on save."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the comparison area; an empty field keeps Minol's own area."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
