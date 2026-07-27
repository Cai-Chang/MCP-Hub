"""SQLite store implementation for MCP server configurations."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

import aiosqlite

from ..models import MCPServerConfig
from .base import AbstractStore


class SQLiteStore(AbstractStore):
    """SQLite-based persistent store for server configurations."""

    def __init__(self, db_path: str = "gateway_config.db"):
        self.db_path = Path(db_path)
        self._conn: Optional[aiosqlite.Connection] = None

    async def initialize(self) -> None:
        """Create database and tables if they don't exist."""
        self._conn = await aiosqlite.connect(str(self.db_path))
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS servers (
                server_id TEXT PRIMARY KEY,
                config_json TEXT NOT NULL,
                enabled INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now'))
            );
        """)
        await self._conn.commit()

    async def save(self, config: MCPServerConfig) -> None:
        """Insert or update a server configuration."""
        now = datetime.utcnow().isoformat()
        config.updated_at = now
        if not config.created_at:
            config.created_at = now

        config_json = config.model_dump_json()
        await self._conn.execute(
            """
            INSERT INTO servers (server_id, config_json, enabled, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(server_id) DO UPDATE SET
                config_json = excluded.config_json,
                enabled = excluded.enabled,
                updated_at = excluded.updated_at
            """,
            (config.server_id, config_json, int(config.enabled), config.created_at, config.updated_at),
        )
        await self._conn.commit()

    async def get(self, server_id: str) -> Optional[MCPServerConfig]:
        """Get a single server configuration."""
        cursor = await self._conn.execute(
            "SELECT config_json FROM servers WHERE server_id = ?", (server_id,)
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        return MCPServerConfig.model_validate_json(row[0])

    async def get_all(self) -> list[MCPServerConfig]:
        """Get all server configurations."""
        cursor = await self._conn.execute("SELECT config_json FROM servers ORDER BY server_id")
        rows = await cursor.fetchall()
        return [MCPServerConfig.model_validate_json(row[0]) for row in rows]

    async def delete(self, server_id: str) -> bool:
        """Delete a server configuration."""
        cursor = await self._conn.execute(
            "DELETE FROM servers WHERE server_id = ?", (server_id,)
        )
        await self._conn.commit()
        return cursor.rowcount > 0

    async def set_enabled(self, server_id: str, enabled: bool) -> bool:
        """Enable or disable a server."""
        now = datetime.utcnow().isoformat()
        cursor = await self._conn.execute(
            "UPDATE servers SET enabled = ?, updated_at = ? WHERE server_id = ?",
            (int(enabled), now, server_id),
        )
        await self._conn.commit()
        if cursor.rowcount == 0:
            return False

        # Update the config_json's enabled field too
        row = await self._conn.execute(
            "SELECT config_json FROM servers WHERE server_id = ?", (server_id,)
        )
        row = await row.fetchone()
        if row:
            config = json.loads(row[0])
            config["enabled"] = enabled
            config["updated_at"] = now
            await self._conn.execute(
                "UPDATE servers SET config_json = ? WHERE server_id = ?",
                (json.dumps(config), server_id),
            )
            await self._conn.commit()
        return True

    async def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            await self._conn.close()
            self._conn = None
