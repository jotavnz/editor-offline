"""Minimal JSON-schema validator (subset: type, required, properties, additionalProperties, enum, const,
minimum, maximum, minLength, maxLength, pattern, items, minItems, maxItems, anyOf). No third-party
dependency (the interpreter in use has no jsonschema). Schemas live in bmedit/schemas/*.json."""
from __future__ import annotations

import json
import re
from pathlib import Path

SCHEMA_DIR = Path(__file__).with_name("schemas")
_TYPES = {
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "null": lambda v: v is None,
}


class SchemaError(ValueError):
    def __init__(self, errors):
        self.errors = errors
        super().__init__("; ".join(errors[:8]))


def load_schema(name: str) -> dict:
    with open(SCHEMA_DIR / f"{name}.schema.json", encoding="utf-8") as f:
        return json.load(f)


def errors_for(value, schema: dict, path: str = "$") -> list:
    out = []
    t = schema.get("type")
    if t is not None:
        types = t if isinstance(t, list) else [t]
        if not any(_TYPES[x](value) for x in types):
            return [f"{path}: tipo esperado {types}, recibido {type(value).__name__}"]
    if "anyOf" in schema:
        if not any(not errors_for(value, s, path) for s in schema["anyOf"]):
            out.append(f"{path}: no cumple ninguna de las opciones permitidas")
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{path}: valor {value!r} fuera de {schema['enum']}")
    if "const" in schema and value != schema["const"]:
        out.append(f"{path}: debe ser {schema['const']!r}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            out.append(f"{path}: {value} < minimo {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            out.append(f"{path}: {value} > maximo {schema['maximum']}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            out.append(f"{path}: texto demasiado corto")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            out.append(f"{path}: texto demasiado largo")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{path}: no cumple el patron {schema['pattern']}")
    if isinstance(value, dict):
        if "minProperties" in schema and len(value) < schema["minProperties"]:
            out.append(f"{path}: pocos campos")
        for req in schema.get("required", []):
            if req not in value:
                out.append(f"{path}: falta el campo '{req}'")
        props = schema.get("properties", {})
        addl = schema.get("additionalProperties", True)
        for k, v in value.items():
            if k in props:
                out += errors_for(v, props[k], f"{path}.{k}")
            elif addl is False:
                out.append(f"{path}: campo no permitido '{k}'")
            elif isinstance(addl, dict):
                out += errors_for(v, addl, f"{path}.{k}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            out.append(f"{path}: pocos elementos")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            out.append(f"{path}: demasiados elementos")
        if "items" in schema:
            for i, v in enumerate(value):
                out += errors_for(v, schema["items"], f"{path}[{i}]")
    return out


def validate(value, schema_name: str) -> None:
    errs = errors_for(value, load_schema(schema_name))
    if errs:
        raise SchemaError(errs)
