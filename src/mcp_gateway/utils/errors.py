"""Custom exception classes for MCP Gateway."""


class GatewayError(Exception):
    """Base gateway error."""


class ServerNotFoundError(GatewayError):
    """Raised when a server configuration is not found."""


class ConnectionError(GatewayError):
    """Raised when connecting to a downstream server fails."""


class ConfigurationError(GatewayError):
    """Raised when configuration is invalid."""
