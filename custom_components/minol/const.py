"""Constants for the Minol eMonitoring integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "minol"

PORTAL_BASE: Final = "https://webservices.minol.com"
# Azure AD B2C sign-in server; the password is only ever sent here.
B2C_BASE: Final = "https://minolauth.b2clogin.com"
REST_PATH: Final = "/minol.com~kundenportal~em~web/rest/EMData"

# The portal publishes one value per month, so twice a day is plenty.
UPDATE_INTERVAL: Final = timedelta(hours=12)

# The SAP logon ticket lives about eight hours; renew it before it runs out.
SESSION_MAX_AGE_SECONDS: Final = 6 * 60 * 60

# Months requested per update; the portal trims the window to the months it has.
HISTORY_MONTHS: Final = 36

MANUFACTURER: Final = "Minol"
STATISTIC_NAME: Final = "Minol Heizung"
HOUSE_STATISTIC_NAME: Final = "Minol Heizung Ø Haus"

# Option: area (m²) the house average is scaled to instead of the area Minol keeps.
CONF_COMPARISON_AREA: Final = "comparison_area"
