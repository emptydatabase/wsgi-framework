from contextvars import ContextVar


def singleton[T](ctx: ContextVar[T]) -> T:
    return type(ctx.name, (), {
        "__getattribute__": lambda _, name: ctx.get().__getattribute__(name)
    })()


def split_header(value: str | None) -> list[str]:
    if value is None:
        return []
    encodings = []
    for item in value.split(","):
        parts = item.split(";")
        encodings.append(parts[0].strip())
    return encodings
