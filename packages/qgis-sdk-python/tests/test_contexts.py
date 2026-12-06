"""Pure-Python contracts seen by plugin authors and runtime adapters."""

from dataclasses import dataclass, field

import pytest
from qgis_sdk.core import (
    AlgorithmContext,
    AlgorithmServices,
    Host,
    JobContext,
    JobServices,
    PluginContext,
    PluginServices,
    ResourceScope,
    UiContext,
    UiServices,
    WorkerContext,
)
from qgis_sdk.models import QgisSdkScopeClosedError, QgisSdkUnsupportedCapabilityError
from qgis_sdk.testing import FakeProcessing


@dataclass
class RecordingNotifications:
    messages: list[str] = field(default_factory=list)

    def info(self, message: str) -> None:
        self.messages.append(message)


def test_pure_plugin_context_rejects_native_desktop_access() -> None:
    context = PluginContext(RecordingNotifications(), ResourceScope())

    with pytest.raises(QgisSdkUnsupportedCapabilityError) as caught:
        _ = context.desktop

    assert (caught.value.code, caught.value.capability) == (
        "unsupported_capability",
        "desktop",
    )


# -- capabilities are attributes that refuse by name (decision-39) ----------------


class FakeWorkers:
    def offload(self, work: object) -> object:
        raise AssertionError("never offloaded in a context test")


@pytest.mark.parametrize(
    "capability",
    [
        "desktop",
        "network",
        "layers",
        "project",
        "settings",
        "styles",
        "algorithms",
        "workers",
    ],
)
def test_every_optional_plugin_capability_is_refused_by_name_when_absent(
    capability: str,
) -> None:
    context = PluginContext(RecordingNotifications(), ResourceScope())

    assert context.has(capability) is False
    with pytest.raises(QgisSdkUnsupportedCapabilityError) as caught:
        getattr(context, capability)
    assert caught.value.capability == capability


def test_a_provided_capability_is_the_very_instance_the_host_passed() -> None:
    workers = FakeWorkers()
    context = JobContext(
        progress=RecordingProgress(),
        cancellation=ControlledCancellation(),
        scope=ResourceScope(),
        services=JobServices(workers=workers),
    )

    assert context.workers is workers
    assert context.has("workers") is True
    assert context.has("network") is False
    assert context.capabilities == frozenset({"workers"})
    with pytest.raises(QgisSdkUnsupportedCapabilityError) as caught:
        _ = context.network
    assert caught.value.capability == "network"


def test_a_job_context_carries_processing_when_the_host_handed_one() -> None:
    scope = ResourceScope()
    processing = FakeProcessing(scope)
    context = JobContext(
        progress=RecordingProgress(),
        cancellation=ControlledCancellation(),
        scope=scope,
        services=JobServices(processing=processing),
    )

    assert context.processing is processing
    assert context.has("processing") is True
    assert context.capabilities == frozenset({"processing"})


def test_a_job_context_without_processing_refuses_it_by_name() -> None:
    context = JobContext(
        progress=RecordingProgress(),
        cancellation=ControlledCancellation(),
        scope=ResourceScope(),
    )

    assert context.has("processing") is False
    with pytest.raises(QgisSdkUnsupportedCapabilityError) as caught:
        _ = context.processing
    assert caught.value.capability == "processing"


def test_capabilities_lists_what_the_host_provided() -> None:
    context = PluginContext(
        RecordingNotifications(), ResourceScope(), PluginServices(workers=FakeWorkers())
    )

    assert context.capabilities == frozenset({"workers"})
    assert context.has("workers") is True


def test_probing_an_unknown_capability_is_a_mistake_not_a_false() -> None:
    context = UiContext(RecordingNotifications(), RecordingView(), ResourceScope())

    with pytest.raises(ValueError, match="no capability named 'styels'"):
        context.has("styels")


def test_a_capability_read_on_a_closed_scope_is_refused_as_closed() -> None:
    scope = ResourceScope()
    context = JobContext(
        progress=RecordingProgress(),
        cancellation=ControlledCancellation(),
        scope=scope,
        services=JobServices(workers=FakeWorkers()),
    )
    scope.close()

    with pytest.raises(QgisSdkScopeClosedError):
        _ = context.workers
    assert context.has("workers") is True  # probing does not touch the scope


def test_the_require_accessors_are_gone() -> None:
    for context_type in (
        PluginContext,
        UiContext,
        AlgorithmContext,
        JobContext,
        WorkerContext,
    ):
        leftovers = [name for name in dir(context_type) if name.startswith("require_")]
        assert leftovers == [], (context_type.__name__, leftovers)


# -- the worker context refuses the driving thread by name (decision-65) ----------


@pytest.mark.parametrize(
    "capability",
    [
        "algorithms",
        "files",
        "iface",
        "layers",
        "network",
        "notifications",
        "project",
        "scope",
        "ui",
        "view",
        "workers",
    ],
)
def test_the_worker_context_refuses_every_driving_thread_capability(
    capability: str,
) -> None:
    context = WorkerContext(
        progress=RecordingProgress(), cancellation=ControlledCancellation()
    )

    with pytest.raises(QgisSdkUnsupportedCapabilityError) as caught:
        getattr(context, capability)
    assert (caught.value.code, caught.value.capability) == (
        "unsupported_capability",
        capability,
    )
    # The refusal says what is missing and why, never a bare AttributeError.
    assert WorkerContext._REFUSED[capability] in str(caught.value)


def test_the_worker_context_carries_only_progress_and_cancellation() -> None:
    progress = RecordingProgress()
    cancellation = ControlledCancellation()
    context = WorkerContext(progress=progress, cancellation=cancellation)

    assert (context.progress, context.cancellation) == (progress, cancellation)
    public = {
        name for name in dir(context) if not name.startswith("_") and name != "has"
    }
    assert public == {"progress", "cancellation"}
    # There is no capability registry here: asking for one is refused like any
    # other name a worker cannot have, rather than answering a half-truth.
    with pytest.raises(QgisSdkUnsupportedCapabilityError, match="only progress"):
        _ = context.capabilities


def test_a_worker_context_is_assembled_once() -> None:
    context = WorkerContext(
        progress=RecordingProgress(), cancellation=ControlledCancellation()
    )

    with pytest.raises(AttributeError, match="read-only"):
        context.progress = RecordingProgress()  # type: ignore[misc]
    with pytest.raises(AttributeError, match="read-only"):
        del context.cancellation
    # Dunders stay ordinary, so repr/copy/pickle keep working.
    assert isinstance(repr(context), str)


def test_a_context_is_immutable_once_assembled() -> None:
    context = PluginContext(RecordingNotifications(), ResourceScope())

    with pytest.raises(AttributeError):
        context.workers = FakeWorkers()  # type: ignore[misc]
    with pytest.raises(AttributeError):
        context.scope = ResourceScope()  # type: ignore[misc]


def test_two_plugin_handlers_use_only_their_injected_services() -> None:
    first = RecordingNotifications()
    second = RecordingNotifications()

    def handler(context: PluginContext, message: str) -> None:
        context.notifications.info(message)

    handler(PluginContext(first, ResourceScope()), "first")
    handler(PluginContext(second, ResourceScope()), "second")

    assert (first.messages, second.messages) == (["first"], ["second"])


def test_scope_releases_owned_resources_once() -> None:
    released: list[str] = []
    scope = ResourceScope()
    scope.on_close(lambda: released.append("listener"))

    scope.close()
    scope.close()

    assert released == ["listener"]


def test_scope_runs_cleanup_in_reverse_registration_order() -> None:
    released: list[str] = []
    scope = ResourceScope()
    scope.on_close(lambda: released.append("first"))
    scope.on_close(lambda: released.append("second"))

    scope.close()

    assert released == ["second", "first"]


def test_plugin_scope_closes_owned_view_before_plugin_cleanup() -> None:
    released: list[str] = []
    plugin_scope = ResourceScope()
    plugin_scope.on_close(lambda: released.append("plugin"))
    view_scope = plugin_scope.child()
    view_scope.on_close(lambda: released.append("view"))

    plugin_scope.close()

    assert released == ["view", "plugin"]


def test_closing_one_view_leaves_other_views_and_plugin_running() -> None:
    released: list[str] = []
    plugin_scope = ResourceScope()
    first = plugin_scope.child()
    second = plugin_scope.child()
    first.on_close(lambda: released.append("first"))
    second.on_close(lambda: released.append("second"))

    first.close()
    assert (released, second.closed, plugin_scope.closed) == (["first"], False, False)

    plugin_scope.close()
    assert released == ["first", "second"]


@dataclass
class RecordingView:
    close_requests: int = 0

    def request_close(self) -> None:
        self.close_requests += 1


def test_view_can_request_close_without_disposing_its_plugin() -> None:
    released: list[str] = []
    plugin_scope = ResourceScope()
    view_scope = plugin_scope.child()
    view_scope.on_close(lambda: released.append("view"))
    view = RecordingView()
    context = UiContext(RecordingNotifications(), view, view_scope)

    context.view.request_close()

    assert (view.close_requests, released, view_scope.closed) == (1, [], False)
    view_scope.close()
    assert (released, plugin_scope.closed) == (["view"], False)


@dataclass
class RecordingProgress:
    fractions: list[float] = field(default_factory=list)

    def report(self, fraction: float) -> None:
        self.fractions.append(fraction)


@dataclass
class ControlledCancellation:
    cancelled: bool = False

    def is_cancelled(self) -> bool:
        return self.cancelled


class NoAlgorithms:
    """Stand-in for the execution capability; these tests never execute."""

    def execute(self, request: object) -> object:
        raise AssertionError("no algorithm runs in a context test")


def test_algorithm_receives_execution_capabilities_not_plugin_state() -> None:
    owner = ResourceScope()
    progress = RecordingProgress()
    cancellation = ControlledCancellation()
    context = AlgorithmContext(
        progress=progress,
        cancellation=cancellation,
        scope=owner.child(),
        services=AlgorithmServices(algorithms=NoAlgorithms()),
    )

    context.progress.report(0.5)
    cancellation.cancelled = True

    assert (progress.fractions, context.cancellation.is_cancelled()) == ([0.5], True)
    assert context.scope is not owner


def test_view_owned_job_scope_does_not_close_plugin_owned_work() -> None:
    plugin_scope = ResourceScope()
    view_scope = plugin_scope.child()
    cancel_requests: list[str] = []
    job_scope = view_scope.child()
    job_scope.on_close(lambda: cancel_requests.append("request cancellation"))
    view_job = JobContext(
        progress=RecordingProgress(),
        cancellation=ControlledCancellation(),
        scope=job_scope,
    )
    plugin_job = JobContext(
        progress=RecordingProgress(),
        cancellation=ControlledCancellation(),
        scope=plugin_scope.child(),
    )

    view_scope.close()

    assert (cancel_requests, view_job.scope.closed, plugin_job.scope.closed) == (
        ["request cancellation"],
        True,
        False,
    )
    assert plugin_scope.closed is False


def test_scope_runs_remaining_cleanup_after_an_error() -> None:
    released: list[str] = []
    scope = ResourceScope()
    scope.on_close(lambda: released.append("other listener"))

    def fail() -> None:
        raise ValueError("broken listener")

    scope.on_close(fail)

    with pytest.raises(ExceptionGroup) as caught:
        scope.close()

    assert released == ["other listener"]
    assert scope.closed is True
    assert isinstance(caught.value.exceptions[0], ValueError)


def test_failed_view_cleanup_does_not_skip_siblings_or_plugin_cleanup() -> None:
    released: list[str] = []
    plugin_scope = ResourceScope()
    plugin_scope.on_close(lambda: released.append("plugin"))
    sibling = plugin_scope.child()
    sibling.on_close(lambda: released.append("sibling"))
    failing_view = plugin_scope.child()

    def fail() -> None:
        raise ValueError("view cleanup failed")

    failing_view.on_close(fail)

    with pytest.raises(ExceptionGroup):
        plugin_scope.close()

    assert released == ["sibling", "plugin"]
    assert (plugin_scope.closed, sibling.closed, failing_view.closed) == (
        True,
        True,
        True,
    )


@dataclass
class DesktopStub:
    iface: object


def test_closed_scope_rejects_registration_and_native_access() -> None:
    scope = ResourceScope()
    desktop = DesktopStub(iface=object())
    context = PluginContext(
        RecordingNotifications(), scope, PluginServices(desktop=desktop)
    )
    assert context.desktop is desktop
    scope.close()

    with pytest.raises(QgisSdkScopeClosedError) as caught:
        _ = context.desktop
    assert caught.value.code == "scope_closed"
    with pytest.raises(QgisSdkScopeClosedError):
        scope.on_close(lambda: None)
    with pytest.raises(QgisSdkScopeClosedError):
        scope.child()


def test_a_plugin_context_hands_back_the_injected_services() -> None:
    sentinels = {
        name: object()
        for name in ("layers", "project", "settings", "styles", "algorithms", "workers")
    }
    context = PluginContext(
        notifications=RecordingNotifications(),
        scope=ResourceScope(),
        services=PluginServices(**sentinels),
    )

    for name, service in sentinels.items():
        assert getattr(context, name) is service
    assert context.capabilities == frozenset(sentinels)


def test_an_algorithm_context_hands_back_its_services_record() -> None:
    project, network = object(), object()
    context = AlgorithmContext(
        progress=RecordingProgress(),
        cancellation=ControlledCancellation(),
        scope=ResourceScope(),
        services=AlgorithmServices(
            algorithms=NoAlgorithms(), project=project, network=network
        ),
    )

    assert context.project is project
    assert context.network is network
    assert context.capabilities == frozenset({"project", "network"})


def test_an_algorithm_context_without_a_record_refuses_its_capabilities() -> None:
    context = AlgorithmContext(
        progress=RecordingProgress(),
        cancellation=ControlledCancellation(),
        scope=ResourceScope(),
        services=AlgorithmServices(algorithms=NoAlgorithms()),
    )

    assert context.capabilities == frozenset()
    with pytest.raises(QgisSdkUnsupportedCapabilityError, match="project"):
        _ = context.project


def test_requiring_a_service_on_a_closed_scope_fails_closed() -> None:
    scope = ResourceScope()
    context = PluginContext(
        RecordingNotifications(), scope, PluginServices(layers=object())
    )
    scope.close()

    with pytest.raises(QgisSdkScopeClosedError):
        _ = context.layers


def test_with_services_adds_a_capability_over_the_same_scope() -> None:
    scope = ResourceScope()
    notifications = RecordingNotifications()
    context = PluginContext(notifications, scope, PluginServices(settings=object()))
    ui = object()

    extended = context.with_services(ui=ui)

    assert extended is not context
    assert extended.scope is scope
    assert extended.notifications is notifications
    assert extended.ui is ui
    assert extended.settings is context.settings
    assert context.has("ui") is False
    with pytest.raises(ValueError, match="already provides 'settings'"):
        context.with_services(settings=object())
    with pytest.raises(ValueError, match="no capability named 'iface'"):
        context.with_services(iface=object())


# -- the host a context was built for is stated, never inferred (decision-52) ------


def test_the_three_hosts_and_which_of_them_has_a_gui() -> None:
    assert [host.value for host in Host] == ["desktop", "server", "app"]
    assert str(Host.SERVER) == "server"  # a StrEnum, so metadata and JSON agree
    assert Host.DESKTOP.gui and Host.APP.gui
    assert not Host.SERVER.gui


def test_a_plugin_context_reports_the_host_that_built_it() -> None:
    scope = ResourceScope()
    desktop = PluginContext(RecordingNotifications(), scope)
    server = PluginContext(
        RecordingNotifications(), scope, PluginServices(host=Host.SERVER)
    )

    assert desktop.host is Host.DESKTOP  # what a host that says nothing means
    assert server.host is Host.SERVER
    assert "host=server" in repr(server)


def test_a_view_context_inherits_the_host_and_adding_services_keeps_it() -> None:
    scope = ResourceScope()
    plugin = PluginContext(
        RecordingNotifications(), scope, PluginServices(host=Host.APP)
    )
    view = UiContext(
        plugin.notifications, object(), scope.child(), UiServices(host=plugin.host)
    )

    assert view.host is Host.APP
    assert plugin.with_services(log=object()).host is Host.APP


def test_the_host_is_a_stated_attribute_not_a_capability() -> None:
    context = PluginContext(
        RecordingNotifications(), ResourceScope(), PluginServices(host=Host.SERVER)
    )

    with pytest.raises(ValueError, match="has no capability named 'host'"):
        context.has("host")
