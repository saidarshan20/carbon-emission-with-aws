class ApiError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status

class LeaseBusy(RuntimeError):
    """An earlier invocation still owns the same event; ask Lambda to retry."""
