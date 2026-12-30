"""Expected business failures. The API layer chooses HTTP status codes."""


class DomainError(Exception):
    pass


class UnknownClass(DomainError):
    pass


class UsernameTaken(DomainError):
    pass


class Unauthorized(DomainError):
    pass


class Forbidden(DomainError):
    pass
