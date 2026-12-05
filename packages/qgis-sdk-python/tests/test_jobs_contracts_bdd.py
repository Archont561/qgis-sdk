"""Job contract scenarios: the (ctx, input: Schema) -> Schema shape.

Registration and submission stay as they are (TASK-172 owns both); this
feature pins the body shape, the instance the body receives, and what
describe reads off the contract classes.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pytest_bdd import given, scenarios, then, when
from qgis_sdk import Schema
from qgis_sdk.core import ResourceScope, WorkerContext
from qgis_sdk.declarations import QgisSdkDeclarationError, describe
from qgis_sdk.jobs import JobHandle, JobService, JobStatus
from qgis_sdk.jobs import job as declare_job
from qgis_sdk.testing import FakeWorkers

scenarios("features/jobs_contracts.feature")


class SumInput(Schema):
    a: int
    b: int


class SumResult(Schema):
    total: int


@dataclass
class ContractScenario:
    workers: FakeWorkers
    jobs: JobService
    scope: ResourceScope
    handle: JobHandle | None = None
    captured: list[object] = field(default_factory=list)
    outcome: str = ""

    def submit(self, function, input) -> None:
        self.handle = self.jobs.bind(function).delay(input=input)


def _service() -> ContractScenario:
    scope = ResourceScope()
    workers = FakeWorkers()
    jobs = JobService(scope, workers=workers, gui_thread=lambda: True)
    return ContractScenario(workers=workers, jobs=jobs, scope=scope)


@given("a job service with a job taking a Schema input", target_fixture="contract")
def running_job():
    scenario = _service()
    captured = scenario.captured

    @declare_job(id="contracts.sum", title="Sum two numbers")
    def sum_job(ctx: WorkerContext, input: SumInput) -> SumResult:
        captured.append(input)
        return SumResult(total=input.a + input.b)

    scenario.function = sum_job  # type: ignore[attr-defined]
    return scenario


@when("the job is submitted with the input's fields")
def submit_job(contract) -> None:
    contract.submit(contract.function, SumInput(a=2, b=3))  # type: ignore[attr-defined]
    contract.jobs.tick()
    contract.workers.run_one()
    contract.jobs.tick()


@then("the body ran with an input instance reading its fields")
def body_received_instance(contract) -> None:
    (received,) = contract.captured
    assert isinstance(received, SumInput)
    assert (received.a, received.b) == (2, 3)
    assert contract.handle is not None
    assert contract.handle.status is JobStatus.SUCCEEDED
    contract.scope.close()


@given(
    "a job taking a Schema input and returning a Schema result",
    target_fixture="described",
)
def described_job():
    @declare_job(id="contracts.sum", title="Sum two numbers")
    def sum_job(ctx: WorkerContext, input: SumInput) -> SumResult:
        return SumResult(total=input.a + input.b)

    return sum_job


@when("the job is described", target_fixture="description")
def describe_the_job(described):
    return describe(described)


@then("the description's input schema matches the input contract")
def input_schema_matches(description) -> None:
    from qgis_sdk.declarations import object_schema, resolved_schema_fields
    from qgis_sdk.declarations._schemas import _schema

    fields = resolved_schema_fields(SumInput, "input")
    expected = object_schema(
        {
            name: _schema(annotation, f"input.{name}", result=False)
            for name, annotation in fields.items()
        },
        list(fields),
    )
    assert description.inputs_schema == expected
    assert description.parameters == ("a", "b")
    assert description.required == ("a", "b")


@then("the description's result schema matches the result contract")
def result_schema_matches(description) -> None:
    from qgis_sdk.declarations import object_schema, resolved_schema_fields
    from qgis_sdk.declarations._schemas import _schema

    fields = resolved_schema_fields(SumResult, "result")
    expected = object_schema(
        {
            name: _schema(annotation, f"result.{name}", result=True)
            for name, annotation in fields.items()
        },
        list(fields),
    )
    assert description.result_schema == expected


@when("a job with keyword inputs is declared", target_fixture="outcome")
def declare_keyword_job() -> str:
    try:

        @declare_job(id="contracts.bad", title="Bad")
        def bad(ctx: WorkerContext, a: int, b: int) -> SumResult:
            return SumResult(total=a + b)

        describe(bad)
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "declared"


@when("a job with no input parameter is declared", target_fixture="outcome")
def declare_inputless_job() -> str:
    try:

        @declare_job(id="contracts.bad", title="Bad")
        def bad(ctx: WorkerContext) -> SumResult:
            return SumResult(total=0)

        describe(bad)
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "declared"


@dataclass
class Plain:
    a: int


@when("a job taking a plain class input is declared", target_fixture="outcome")
def declare_plain_input_job() -> str:
    try:

        @declare_job(id="contracts.bad", title="Bad")
        def bad(ctx: WorkerContext, input: Plain) -> SumResult:
            return SumResult(total=input.a)

        describe(bad)
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "declared"


@then("the declaration is refused naming the Schema input")
def refused_schema_input(outcome: str) -> None:
    assert outcome.startswith("refused:")
    assert "Schema" in outcome


@then("the declaration is refused naming Schema")
def refused_schema(outcome: str) -> None:
    assert outcome.startswith("refused:")
    assert "Schema" in outcome
