"""The embedding model that runs on this machine. For now, only the error of not having it."""


class EmbeddingModelUnavailable(Exception):
    """A text needs the local model, and it is not installed or cannot run."""

    def __init__(self) -> None:
        super().__init__("the embedding model is not installed or cannot run")
