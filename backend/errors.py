class Problem(Exception):
    """An expected failure with a message suitable for API clients."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


def missing() -> Problem:
    return Problem(404, "not_found", "Document not found.")


def too_large() -> Problem:
    return Problem(413, "upload_too_large", "The upload exceeds the configured size limit.")
