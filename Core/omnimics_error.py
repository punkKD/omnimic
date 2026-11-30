# Raised by any manager when a request can't be done. The API turns it into
# {"error": message} with the given HTTP status, and rolls back unsaved changes.
class OmnimicsError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
