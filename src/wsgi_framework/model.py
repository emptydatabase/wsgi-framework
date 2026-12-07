import dataclasses
from dataclasses import Field
from dataclasses import MISSING, dataclass
from types import NoneType, UnionType
from typing import ForwardRef, Any, get_origin, get_args, ClassVar


class Model:
    __columns__: ClassVar[dict[str, Column]]
    __primary_key__: ClassVar[Column]

    def __init__(self, **kwargs):
        for name, value in kwargs.items():
            setattr(self, name, value)


@dataclass
class Column:
    name: str
    base_type: Any
    default: Any
    primary_key: bool
    unique: bool
    references: tuple[Any, str] | None


class ModelGroup:
    def __init__(self):
        self._models: dict[type, type[Model]] = {}

    def register(self, dataclass_type: type):
        if dataclass_type in self._models:
            raise TypeError
        model = type(dataclass_type.__name__, (Model,), {
            "__columns__": {},
            "__primary_key__": None
        })
        self._models[dataclass_type] = model
        return model

    def init(self):
        for dataclass_type, model in self._models.items():
            init_model(dataclass_type, model)

    def __iter__(self):
        return iter(self._models.values())

    def __getitem__(self, item):
        return self._models[item]


def init_model(definition, model: type[Model]):
    for field in dataclasses.fields(definition):
        col = parse_field(field)
        if col.primary_key:
            if model.__primary_key__:
                raise TypeError
            model.__primary_key__ = col
        model.__columns__[col.name] = col
    if not model.__primary_key__:
        raise TypeError


def parse_field(field: Field) -> Column:
    # Evaluate ForwardRef
    annotation = field.type
    if isinstance(annotation, ForwardRef):
        annotation = annotation.evaluate()

    # Check Default
    default = field.default
    if default is MISSING:
        default = field.default_factory

    # Unpack Optional
    if isinstance(annotation, UnionType):
        args = list(get_args(annotation))
        if len(args) != 2 or NoneType not in args:
            raise NotImplementedError
        args.remove(NoneType)
        annotation = args[0]
        if default is MISSING:
            default = None

    # Column
    base_type = get_origin(annotation) or annotation
    return Column(
        name=field.name,
        base_type=base_type,
        default=default,
        primary_key=field.metadata.get("primary_key", False),
        unique=field.metadata.get("unique", False),
        references=field.metadata.get("references", None)
    )
