from typing import Any


class SharedMemory:
    def __init__(self) -> None:
        self._values: dict[str, dict[str, Any]] = {}

    def write(self, run_id: str, key: str, value: Any) -> None:
        self._values.setdefault(run_id, {})[key] = value

    def read_all_shared(self, run_id: str) -> dict[str, Any]:
        return dict(self._values.get(run_id, {}))

    def clear(self, run_id: str) -> None:
        self._values.pop(run_id, None)


shared_memory = SharedMemory()
