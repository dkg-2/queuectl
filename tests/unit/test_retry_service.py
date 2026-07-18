"""Unit tests for RetryService."""

import pytest

from queuectl.services.retry_service import RetryService


class TestCalculateDelay:
    """Tests for exponential backoff calculation."""

    def setup_method(self):
        self.retry = RetryService()

    def test_base_2_backoff(self):
        """Default base=2: delay = 2^attempts."""
        assert self.retry.calculate_delay(1) == 2.0    # 2^1
        assert self.retry.calculate_delay(2) == 4.0    # 2^2
        assert self.retry.calculate_delay(3) == 8.0    # 2^3
        assert self.retry.calculate_delay(4) == 16.0   # 2^4

    def test_base_3_backoff(self):
        """Custom base=3: delay = 3^attempts."""
        assert self.retry.calculate_delay(1, backoff_base=3.0) == 3.0    # 3^1
        assert self.retry.calculate_delay(2, backoff_base=3.0) == 9.0    # 3^2
        assert self.retry.calculate_delay(3, backoff_base=3.0) == 27.0   # 3^3

    def test_base_1_5_backoff(self):
        """Fractional base=1.5."""
        assert self.retry.calculate_delay(1, backoff_base=1.5) == 1.5
        assert self.retry.calculate_delay(2, backoff_base=1.5) == pytest.approx(2.25)
        assert self.retry.calculate_delay(3, backoff_base=1.5) == pytest.approx(3.375)

    def test_zero_attempts(self):
        """Zero attempts should return base^0 = 1."""
        assert self.retry.calculate_delay(0) == 1.0


class TestShouldMoveToDLQ:
    """Tests for DLQ threshold detection."""

    def setup_method(self):
        self.retry = RetryService()

    def test_under_max_retries(self):
        """Should not move to DLQ when under max retries."""
        assert self.retry.should_move_to_dlq(0, 3) is False
        assert self.retry.should_move_to_dlq(1, 3) is False
        assert self.retry.should_move_to_dlq(2, 3) is False

    def test_at_max_retries(self):
        """Should move to DLQ when at max retries."""
        assert self.retry.should_move_to_dlq(3, 3) is True

    def test_over_max_retries(self):
        """Should move to DLQ when over max retries."""
        assert self.retry.should_move_to_dlq(5, 3) is True

    def test_zero_max_retries(self):
        """With max_retries=0, should always move to DLQ."""
        assert self.retry.should_move_to_dlq(0, 0) is True
