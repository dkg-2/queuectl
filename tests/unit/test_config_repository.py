"""Unit tests for ConfigRepository."""

import pytest

from queuectl.db.config_repository import ConfigRepository


class TestConfigDefaults:
    """Tests for default configuration values."""

    def test_get_default_max_retries(self, config_repo):
        """Default max-retries should be 3."""
        assert config_repo.get("max-retries") == "3"

    def test_get_default_backoff_base(self, config_repo):
        """Default backoff-base should be 2."""
        assert config_repo.get("backoff-base") == "2"

    def test_get_default_poll_interval(self, config_repo):
        """Default poll-interval should be 1000."""
        assert config_repo.get("poll-interval") == "1000"


class TestConfigSetGet:
    """Tests for setting and getting configuration values."""

    def test_set_and_get(self, config_repo):
        """Setting a value should be retrievable."""
        config_repo.set("max-retries", "5")
        assert config_repo.get("max-retries") == "5"

    def test_set_overrides_default(self, config_repo):
        """Setting a value should override the default."""
        assert config_repo.get("backoff-base") == "2"
        config_repo.set("backoff-base", "3")
        assert config_repo.get("backoff-base") == "3"

    def test_set_updates_existing(self, config_repo):
        """Setting a value twice should update it."""
        config_repo.set("max-retries", "5")
        config_repo.set("max-retries", "10")
        assert config_repo.get("max-retries") == "10"

    def test_get_int(self, config_repo):
        """get_int should return an integer."""
        config_repo.set("max-retries", "7")
        assert config_repo.get_int("max-retries") == 7

    def test_get_float(self, config_repo):
        """get_float should return a float."""
        config_repo.set("backoff-base", "2.5")
        assert config_repo.get_float("backoff-base") == 2.5

    def test_get_all(self, config_repo):
        """get_all should include defaults and overrides."""
        config_repo.set("max-retries", "10")
        all_config = config_repo.get_all()
        assert all_config["max-retries"] == "10"
        assert all_config["backoff-base"] == "2"  # default
        assert all_config["poll-interval"] == "1000"  # default


class TestConfigValidation:
    """Tests for configuration value validation."""

    def test_invalid_key_raises(self, config_repo):
        """Unknown keys should raise ValueError."""
        with pytest.raises(ValueError, match="Unknown configuration key"):
            config_repo.get("nonexistent-key")

    def test_invalid_key_set_raises(self, config_repo):
        """Setting unknown keys should raise ValueError."""
        with pytest.raises(ValueError, match="Unknown configuration key"):
            config_repo.set("nonexistent-key", "value")

    def test_non_integer_max_retries_raises(self, config_repo):
        """max-retries must be a positive integer."""
        with pytest.raises(ValueError, match="positive integer"):
            config_repo.set("max-retries", "abc")

    def test_negative_max_retries_raises(self, config_repo):
        """max-retries must be positive."""
        with pytest.raises(ValueError, match="positive integer"):
            config_repo.set("max-retries", "-1")

    def test_non_numeric_backoff_raises(self, config_repo):
        """backoff-base must be a positive number."""
        with pytest.raises(ValueError, match="positive number"):
            config_repo.set("backoff-base", "xyz")

    def test_negative_backoff_raises(self, config_repo):
        """backoff-base must be positive."""
        with pytest.raises(ValueError, match="positive number"):
            config_repo.set("backoff-base", "-1")
