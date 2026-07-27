"""Example downstream MCP server - Weather service."""

from fastmcp import FastMCP

mcp = FastMCP("Weather Server")


@mcp.tool()
def get_forecast(city: str, days: int = 7) -> str:
    """Get weather forecast for a city."""
    return f"Weather forecast for {city} ({days} days): Partly cloudy, 22-30C with light breeze."


@mcp.tool()
def get_current(city: str) -> str:
    """Get current weather for a city."""
    return f"Current weather in {city}: 26C, Humidity 65%, Wind 3m/s SE."


@mcp.tool()
def get_alerts(city: str) -> str:
    """Get weather alerts for a city."""
    return f"No active weather alerts for {city}."


if __name__ == "__main__":
    mcp.run()
