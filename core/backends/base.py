from abc import ABC, abstractmethod

class TunnelBackend(ABC):
    @abstractmethod
    def start(self, config: dict, mode: str = "proxy") -> bool:
        ...

    @abstractmethod
    def stop(self) -> None:
        ...

    @abstractmethod
    def is_running(self) -> bool:
        ...