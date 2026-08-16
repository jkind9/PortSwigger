from .annotate import annotate_contract
from .autofill import draft_reply
from .client import OllamaClient, OllamaError
from .judge import judge_clause

__all__ = [
    "OllamaClient",
    "OllamaError",
    "annotate_contract",
    "draft_reply",
    "judge_clause",
]
