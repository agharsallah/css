from typing import Annotated, Literal

import pytest
from conftest import FakeGateway, answer, call

from apertus_client import ApertusError, Tool, Toolbox, ToolCall, ToolLoopError, tool, user


@tool
def split_bill(
    bill: Annotated[float, "Bill amount in CHF"],
    franchise: Annotated[float, "Yearly deductible in CHF"],
    already_paid: float = 0,
    age_group: Literal["adult", "child"] = "adult",
    note: str | None = None,
) -> dict:
    """Compute how a medical bill is split between the insured person and the insurer."""
    franchise_part = min(bill, max(franchise - already_paid, 0))
    co_payment = min((bill - franchise_part) * 0.1, 700)
    return {"you_pay": franchise_part + co_payment, "insurer_pays": bill - franchise_part - co_payment}


# ---------- the schema ----------


def test_schema_from_signature_and_docstring():
    schema = split_bill.schema()
    function = schema["function"]
    assert schema["type"] == "function" and function["name"] == "split_bill"
    assert function["description"].startswith("Compute how a medical bill")
    params = function["parameters"]
    assert params["required"] == ["bill", "franchise"]
    assert params["properties"]["bill"] == {"type": "number", "description": "Bill amount in CHF"}
    assert params["properties"]["already_paid"] == {"type": "number", "default": 0}
    assert params["properties"]["age_group"] == {"type": "string", "enum": ["adult", "child"], "default": "adult"}
    assert params["properties"]["note"] == {"type": "string"}


def test_more_types_and_overrides():
    @tool(name="lookup", description="Find sources")
    def find(topics: list[str], limit: int = 3, strict: bool = False, filters: dict | None = None) -> list:
        return []

    params = find.schema()["function"]["parameters"]
    assert find.name == "lookup" and find.description == "Find sources"
    assert params["properties"]["topics"] == {"type": "array", "items": {"type": "string"}}
    assert params["properties"]["limit"] == {"type": "integer", "default": 3}
    assert params["properties"]["strict"] == {"type": "boolean", "default": False}
    assert params["properties"]["filters"] == {"type": "object"}
    assert params["required"] == ["topics"]


def test_a_tool_is_still_a_normal_function():
    assert split_bill(1000, 300) == {"you_pay": 370.0, "insurer_pays": 630.0}


# ---------- running calls ----------


def test_toolbox_runs_a_call():
    box = Toolbox([split_bill])
    message = box.run(ToolCall(id="c1", name="split_bill", arguments={"bill": 1000, "franchise": 300}))
    assert message == {"role": "tool", "tool_call_id": "c1", "content": '{"you_pay": 370.0, "insurer_pays": 630.0}'}


@pytest.mark.parametrize(
    ("tool_call", "error"),
    [
        (ToolCall.from_dict(call("nope", {})), "unknown tool 'nope'"),
        (ToolCall.from_dict(call("split_bill", "{not json")), "not valid JSON"),
        (ToolCall.from_dict(call("split_bill", {"bill": 1})), "wrong arguments"),
        (ToolCall.from_dict(call("split_bill", {"bill": "x", "franchise": 1})), "split_bill failed"),
    ],
)
def test_toolbox_sends_errors_back_instead_of_crashing(tool_call, error):
    message = Toolbox([split_bill]).run(tool_call)
    assert message["role"] == "tool" and error in message["content"]


def test_duplicate_tool_names_are_refused():
    with pytest.raises(ValueError, match="two tools"):
        Toolbox([split_bill, split_bill])


def test_plain_functions_become_tools():
    def today() -> str:
        """Today's date."""
        return "2026-12-04"

    assert isinstance(Toolbox([today]).add(lambda: 1), Tool)


# ---------- complete() with tools: the calls come back, nothing runs ----------


def test_complete_returns_tool_calls_without_running_them():
    gw = FakeGateway(answer(tool_calls=[call("split_bill", {"bill": 1000, "franchise": 300})]))
    response = gw.client().complete([user("x")], tools=[split_bill], tool_choice="required")
    assert response.tool_calls[0].arguments == {"bill": 1000, "franchise": 300}
    assert gw.bodies[0]["tools"][0]["function"]["name"] == "split_bill"
    assert gw.bodies[0]["tool_choice"] == "required"


def test_thinking_models_refuse_tools():
    with pytest.raises(ApertusError, match="does not support tool calls"):
        FakeGateway().client().complete([user("x")], tools=[split_bill], model="apertus-v1-5-8b-thinking")


# ---------- run_tools(): the whole loop ----------


def test_run_tools_loops_until_the_final_answer():
    gw = FakeGateway(
        answer(tool_calls=[call("split_bill", {"bill": 1000, "franchise": 300})]),
        answer("Sie zahlen CHF 370, die Versicherung CHF 630."),
    )
    original = [user("Rechnung 1000, Franchise 300?")]
    run = gw.client().run_tools(original, tools=[split_bill], tool_choice="required")

    assert run.content == "Sie zahlen CHF 370, die Versicherung CHF 630."
    assert [c.name for c in run.tool_calls] == ["split_bill"]
    assert run.usage.total_tokens == 30
    assert [m["role"] for m in run.messages] == ["assistant", "tool", "assistant"]
    assert original == [user("Rechnung 1000, Franchise 300?")]  # not changed

    second = gw.bodies[1]["messages"]
    assert second[1]["tool_calls"][0]["id"] == "call_1"
    assert second[2]["tool_call_id"] == "call_1"
    assert second[2]["content"] == '{"you_pay": 370.0, "insurer_pays": 630.0}'
    assert "tool_choice" in gw.bodies[0] and gw.bodies[1]["tool_choice"] == "auto"  # forced only in round 1


def test_run_tools_handles_parallel_calls():
    gw = FakeGateway(
        answer(tool_calls=[call("split_bill", {"bill": 1000, "franchise": 300}, "a"),
                           call("split_bill", {"bill": 200, "franchise": 300}, "b")]),
        answer("done"),
    )
    run = gw.client().run_tools([user("x")], tools=[split_bill])
    assert [m.get("tool_call_id") for m in run.messages if m["role"] == "tool"] == ["a", "b"]


def test_run_tools_stops_after_max_steps():
    loop = [answer(tool_calls=[call("split_bill", {"bill": 1, "franchise": 1})]) for _ in range(3)]
    with pytest.raises(ToolLoopError, match="3 tool rounds"):
        FakeGateway(*loop).client().run_tools([user("x")], tools=[split_bill], max_steps=3)
