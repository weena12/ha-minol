"""Exceptions raised by the Minol portal client."""


class MinolError(Exception):
    """Base class for all Minol portal errors."""


class MinolAuthError(MinolError):
    """The portal rejected the credentials."""


class MinolConnectionError(MinolError):
    """The portal could not be reached or answered with an unexpected HTTP status."""


class MinolParseError(MinolError):
    """The portal answered with content the integration does not understand."""
