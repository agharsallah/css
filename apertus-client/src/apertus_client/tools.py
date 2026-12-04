"""Tools: Python functions the model can ask to run (function calling).

Write a normal function, with type hints and a docstring, and put @tool on it:

    from typing import Annotated
    from apertus_client import tool

    @tool
    def split_bill(bill: Annotated[float, "Bill amount in CHF"],
                   franchise: Annotated[float, "Yearly deductible in CHF"]) -> dict:
        '''Compute how a medical bill is split between the insured person and the insurer.'''
        ...
        return {"you_pay": 370, "insurer_pays": 630}

The JSON schema the model needs is built from the signature:
  - the docstring becomes the tool's description (the model reads it to decide when to call the tool),
  - Annotated[type, "text"] gives a parameter its description,
  - a parameter without a default is required.

Supported types: str, int, float, bool, list[...], dict, Literal[...] (a fixed set of values), X | None.

The function still works as a normal function: split_bill(1000, 300).
"""

import inspect
import json
import logging
import types
import typing
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Annotated, Any, Literal, Union, get_args, get_origin

from .messages import Message, ToolCall, tool_result

log = logging.getLogger("apertus_client")

_JSON_TYPES = {str: "string", int: "integer", float: "number", bool: "boolean", dict: "object", list: "array"}


@dataclass(frozen=True)
class Tool:
    """A tool the model can call. Usually made with @tool; build one by hand for a custom schema."""

    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema of the arguments
    function: Callable[..., Any]

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.function(*args, **kwargs)

    def schema(self) -> dict[str, Any]:
        """The tool as the gateway expects it in `tools=[...]`."""
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": self.parameters},
        }


def tool(function: Callable[..., Any] | None = None, *, name: str | None = None, description: str | None = None):
    """Turn a function into a Tool. Use as @tool, or @tool(name="...", description="...") to override."""

    def wrap(fn: Callable[..., Any]) -> Tool:
        return Tool(
            name=name or fn.__name__,
            description=description or inspect.getdoc(fn) or fn.__name__.replace("_", " "),
            parameters=_parameters_schema(fn),
            function=fn,
        )

    return wrap(function) if function is not None else wrap


# ---------- running tools for the model ----------


class Toolbox:
    """The tools available in one request or conversation, by name."""

    def __init__(self, tools: Iterable[Tool | Callable[..., Any]] = ()):
        self._tools: dict[str, Tool] = {}
        for item in tools:
            self.add(item)

    def add(self, item: Tool | Callable[..., Any]) -> Tool:
        t = item if isinstance(item, Tool) else tool(item)
        if t.name in self._tools:
            raise ValueError(f"two tools are called {t.name!r}")
        self._tools[t.name] = t
        return t

    def __bool__(self) -> bool:
        return bool(self._tools)

    def __contains__(self, name: str) -> bool:
        return name in self._tools

    def schemas(self) -> list[dict[str, Any]]:
        return [t.schema() for t in self._tools.values()]

    def run(self, call: ToolCall) -> Message:
        """Run one tool call and return the message with its result.

        Never raises: an unknown tool, bad arguments or an exception in the tool is sent back to the model
        as {"error": "..."}, so it can correct itself or tell the user, instead of crashing the conversation.
        """
        t = self._tools.get(call.name)
        if t is None:
            return tool_result(call.id, {"error": f"unknown tool {call.name!r}; available: {sorted(self._tools)}"})
        if call.arguments_error:
            return tool_result(call.id, {"error": call.arguments_error})
        try:
            inspect.signature(t.function).bind(**call.arguments)  # missing or unexpected argument?
        except TypeError as exc:
            return tool_result(call.id, {"error": f"wrong arguments for {call.name}: {exc}"})
        try:
            result = t.function(**call.arguments)
        except Exception as exc:
            # The tool's own failure. Log its type only: the arguments may contain customer data.
            log.warning("tool %s raised %s", call.name, type(exc).__name__)
            return tool_result(call.id, {"error": f"{call.name} failed: {exc}"})
        return tool_result(call.id, result)


# ---------- building the JSON schema from a signature ----------


def _parameters_schema(fn: Callable[..., Any]) -> dict[str, Any]:
    hints = typing.get_type_hints(fn, include_extras=True)
    properties: dict[str, Any] = {}
    required: list[str] = []
    for param in inspect.signature(fn).parameters.values():
        if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
            continue  # *args / **kwargs cannot be described to the model
        annotation = hints.get(param.name, str)
        schema, optional = _type_schema(annotation)
        if param.default is not inspect.Parameter.empty:
            if param.default is not None:
                schema["default"] = param.default
        elif not optional:
            required.append(param.name)
        properties[param.name] = schema
    return {"type": "object", "properties": properties, "required": required}


def _type_schema(annotation: Any) -> tuple[dict[str, Any], bool]:
    """JSON schema of one type, and whether it is optional (X | None)."""
    description = None
    if get_origin(annotation) is Annotated:
        annotation, *extras = get_args(annotation)
        description = next((e for e in extras if isinstance(e, str)), None)

    optional = False
    if get_origin(annotation) in (Union, types.UnionType):
        members = [a for a in get_args(annotation) if a is not type(None)]
        optional = len(members) < len(get_args(annotation))
        annotation = members[0] if len(members) == 1 else str  # X | Y (other than None): described as text

    schema = _base_schema(annotation)
    if description:
        schema["description"] = description
    return schema, optional


def _base_schema(annotation: Any) -> dict[str, Any]:
    origin = get_origin(annotation)
    if origin is Literal:
        values = list(get_args(annotation))
        return {"type": _JSON_TYPES.get(type(values[0]), "string"), "enum": values}
    if origin in (list, tuple, set, frozenset):
        args = get_args(annotation)
        return {"type": "array", "items": _type_schema(args[0])[0] if args else {}}
    if origin is dict or annotation is dict:
        return {"type": "object"}
    if annotation in _JSON_TYPES:
        return {"type": _JSON_TYPES[annotation]}
    return {"type": "string"}  # anything else: the model sends text


def describe(tools: Iterable[Tool]) -> str:
    """The tools' schemas as readable JSON, to check what the model will see."""
    return json.dumps([t.schema() for t in tools], indent=2, ensure_ascii=False)
