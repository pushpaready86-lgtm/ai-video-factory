class PermanentError(Exception):
    """A job failed in a way retrying will not fix."""


class TemporaryError(Exception):
    """A job failed for a reason that may pass (network, quota). Retried with backoff up to max_attempts."""
    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class JobCancelled(Exception):
    pass


class ProviderError(Exception):
    """AI provider rejected or failed the request."""


class ProviderAuthError(ProviderError):
    pass


class QuotaError(ProviderError):
    """Free quota or rate limit reached."""


class ProviderUnavailable(ProviderError):
    """Provider unreachable or returned a server error."""


class ProviderNotConfigured(ProviderError):
    pass
