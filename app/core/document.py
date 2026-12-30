"""The text read from a document."""

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DocumentText:
    """Source text of a receipt. It is never empty: that is a read failure."""

    text: str

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise ValueError("the document text is empty")

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()
