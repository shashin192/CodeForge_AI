
from abc import ABC, abstractmethod
from typing import Any


class BaseAnalyzer(ABC):

    @abstractmethod
    def analyze(self, source_code: str) -> dict[str, Any]:
        """Analyze source code and return standardized results."""
        raise NotImplementedError
