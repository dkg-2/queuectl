"""Configuration data access layer for QueueCTL."""

from queuectl.db.database import get_connection


class ConfigRepository:
    """Handles configuration key-value storage with sensible defaults."""

    DEFAULTS = {
        "max-retries": "3",
        "backoff-base": "2",
        "poll-interval": "1000",  # milliseconds
    }

    VALID_KEYS = set(DEFAULTS.keys())

    def get(self, key: str) -> str:
        """Get a configuration value by key.

        Args:
            key: Configuration key name.

        Returns:
            The configured value, or the default if not set.

        Raises:
            ValueError: If the key is not a valid configuration key.
        """
        self._validate_key(key)

        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT value FROM config WHERE key = ?", (key,)
            ).fetchone()
            if row:
                return row["value"]
            return self.DEFAULTS.get(key, "")
        finally:
            conn.close()

    def set(self, key: str, value: str) -> None:
        """Set a configuration value.

        Args:
            key: Configuration key name.
            value: Value to set.

        Raises:
            ValueError: If the key is invalid or the value type is wrong.
        """
        self._validate_key(key)
        self._validate_value(key, value)

        conn = get_connection()
        try:
            conn.execute(
                """INSERT INTO config (key, value) VALUES (?, ?)
                   ON CONFLICT(key) DO UPDATE SET value = excluded.value""",
                (key, value),
            )
            conn.commit()
        finally:
            conn.close()

    def get_all(self) -> dict:
        """Get all configuration values, including defaults.

        Returns:
            Dict of all config key-value pairs.
        """
        result = dict(self.DEFAULTS)
        conn = get_connection()
        try:
            rows = conn.execute("SELECT key, value FROM config").fetchall()
            for row in rows:
                result[row["key"]] = row["value"]
            return result
        finally:
            conn.close()

    def get_int(self, key: str) -> int:
        """Get a configuration value as an integer.

        Args:
            key: Configuration key name.

        Returns:
            Integer value.
        """
        return int(self.get(key))

    def get_float(self, key: str) -> float:
        """Get a configuration value as a float.

        Args:
            key: Configuration key name.

        Returns:
            Float value.
        """
        return float(self.get(key))

    def _validate_key(self, key: str) -> None:
        """Validate that the key is a known configuration key."""
        if key not in self.VALID_KEYS:
            valid_keys = ", ".join(sorted(self.VALID_KEYS))
            raise ValueError(
                f"Unknown configuration key: '{key}'. Valid keys: {valid_keys}"
            )

    def _validate_value(self, key: str, value: str) -> None:
        """Validate the value type for a given key."""
        if key in ("max-retries", "poll-interval"):
            try:
                int_val = int(value)
                if int_val <= 0:
                    raise ValueError(
                        f"Value for '{key}' must be a positive integer, got: {value}"
                    )
            except ValueError as e:
                if "positive integer" in str(e):
                    raise
                raise ValueError(
                    f"Value for '{key}' must be a positive integer, got: '{value}'"
                ) from e
        elif key == "backoff-base":
            try:
                float_val = float(value)
                if float_val <= 0:
                    raise ValueError(
                        f"Value for '{key}' must be a positive number, got: {value}"
                    )
            except ValueError as e:
                if "positive number" in str(e):
                    raise
                raise ValueError(
                    f"Value for '{key}' must be a positive number, got: '{value}'"
                ) from e
