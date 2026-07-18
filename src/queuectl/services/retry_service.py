"""Retry service — exponential backoff calculation for QueueCTL."""


class RetryService:
    """Handles retry delay calculation with exponential backoff."""

    def calculate_delay(self, attempts: int, backoff_base: float = 2.0) -> float:
        """Calculate the exponential backoff delay in seconds.

        Formula: delay = base ^ attempts

        Args:
            attempts: Current attempt number (1-indexed after increment).
            backoff_base: Base for the exponential calculation.

        Returns:
            Delay in seconds before the next retry.

        Examples:
            base=2: attempt 1 → 2s, attempt 2 → 4s, attempt 3 → 8s
            base=3: attempt 1 → 3s, attempt 2 → 9s, attempt 3 → 27s
        """
        return backoff_base ** attempts

    def should_move_to_dlq(self, attempts: int, max_retries: int) -> bool:
        """Determine if a job should be moved to the Dead Letter Queue.

        Args:
            attempts: Current number of attempts (after incrementing).
            max_retries: Maximum allowed retry attempts.

        Returns:
            True if the job has exhausted all retry attempts.
        """
        return attempts >= max_retries
