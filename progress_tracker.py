class ProgressTracker:
    def __init__(self, success_limit: int) -> None:
        self.success_limit = max(0, int(success_limit))
        self.success_count = 0

    def should_stop(self) -> bool:
        return self.success_count >= self.success_limit

    def record_success(self) -> None:
        self.success_count += 1
