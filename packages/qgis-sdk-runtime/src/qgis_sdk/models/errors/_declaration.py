"""The declaration error, spelled where the contract base can reach it."""

from ._base import QgisSdkError


class QgisSdkDeclarationError(QgisSdkError):
    """A declaration cannot be represented in the versioned contract."""

    code = "invalid_declaration"
