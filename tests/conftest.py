"""Pytest fixtures for MCP Gateway tests."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))


@pytest.fixture
def temp_db():
    """Create a temporary SQLite database path."""
    fd, path = tempfile.mkstemp(suffix=".db", prefix="mcp_gateway_test_")
    os.close(fd)
    yield path
    try:
        os.unlink(path)
    except OSError:
        pass
