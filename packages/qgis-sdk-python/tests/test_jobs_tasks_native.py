"""Jobs as ``QgsTask``s under ``QgsApplication.taskManager()`` (TASK-82, decision-65).

The QGIS-free suite pins the job rules with scripted workers; `test_jobs_native`
proves the same service over a plain ``QThreadPool``. This file is the native
worker-first evidence: the whole body runs inside one task the task manager
owns, the task bar shows the job's title and its progress, cancelling the task
asks the job to stop, and callbacks still arrive on the thread that ticks.

The imports are guarded like the other native modules so a host without QGIS
reports what it lacks instead of failing collection.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import pytest
from qgis_sdk.declarations import Schema


def _a_finished_task_outlives_facts1(app, deadline, workers):
    while workers.retired and time.monotonic() < deadline:
        app.processEvents()
        # ``0`` also flushes the DeferredDelete events ``deleteLater`` posts;
        # the enum name for that differs between PyQt5 and PyQt6.
        app.sendPostedEvents(None, 0)
        time.sleep(0.001)
    assert workers.retired == 0


pytestmark = pytest.mark.qgis

try:
    from qgis.core import QgsApplication, QgsTask
    from qgis_sdk.adapters.qgis import QgsTaskWorkers
    from qgis_sdk.core import ResourceScope, WorkerContext
    from qgis_sdk.jobs import JobService, JobStatus, job
    from qgis_sdk.models import QgisSdkJobPrerequisiteError
except ImportError as error:  # pragma: no cover - depends on the host
    pytest.skip(
        f"the task-manager backend needs QGIS: {error}", allow_module_level=True
    )

DEADLINE_SECONDS = 10.0


@dataclass(frozen=True)
class Total:
    total: int
    thread: int


class CountInput(Schema):
    count: int


class Empty(Schema):
    pass


@pytest.fixture(scope="module")
def app(qgis_app):
    """The session's one application (see ``tests/layers.py``)."""
    return qgis_app


@pytest.fixture()
def plugin_scope() -> Iterator[ResourceScope]:
    scope = ResourceScope()
    yield scope
    if not scope.closed:
        scope.close()


@pytest.fixture()
def workers(app, plugin_scope: ResourceScope) -> QgsTaskWorkers:
    return QgsTaskWorkers(plugin_scope)


@pytest.fixture()
def jobs(app, plugin_scope: ResourceScope, workers: QgsTaskWorkers) -> JobService:
    return JobService(plugin_scope, workers=workers, gui_thread=lambda: False)


def drive(app, jobs: JobService, until: Callable[[], bool]) -> int:
    """Tick from the GUI thread while Qt's own threads do the work."""
    ticks = 0
    deadline = time.monotonic() + DEADLINE_SECONDS
    while not until():
        if time.monotonic() > deadline:
            raise AssertionError("condition not met within the deadline")
        jobs.tick()
        app.processEvents()
        ticks += 1
        time.sleep(0.001)
    return ticks


def _count_job(started, release, bodies):
    """The counted body: it waits on the GUI tick, then reports each step."""

    @job(id="task.count", title="Count in the task bar")
    def count(ctx: WorkerContext, input: CountInput) -> Total:
        bodies.append(threading.get_ident())
        started.set()
        release.wait(5)
        for step in range(1, input.count + 1):
            ctx.progress.report(step / input.count)
        return Total(total=input.count, thread=threading.get_ident())

    return count


def _assert_owned_task(workers, seen, bodies, gui) -> None:
    """The application's manager owns one task, and the ticking thread is free."""
    assert workers.manager is QgsApplication.taskManager()
    (task,) = workers.tasks
    assert isinstance(task, QgsTask)
    assert task.description() == "Count in the task bar"
    assert workers.manager.countActiveTasks() >= 1
    assert gui not in bodies
    assert seen == []


def _assert_delivered(handle, seen, bodies, gui, workers) -> None:
    """The result and both callbacks arrive on the thread that ticked."""
    assert handle.status is JobStatus.SUCCEEDED
    assert handle.result.total == 4
    assert handle.result.thread == bodies[0]
    assert [kind for kind, _ in seen] == ["progress", "success"]
    assert all(thread == gui for _, thread in seen)
    assert workers.submitted == 1


def _progress_run(app, jobs, workers, fractions, release):
    """Run the progress body with the manager's signal connected for this test."""

    @job(id="task.progress", title="Report progress")
    def progress_job(ctx: WorkerContext, input: Empty) -> Total:
        ctx.progress.report(0.25)
        ctx.progress.report(0.5)
        release.wait(5)
        return Total(total=1, thread=threading.get_ident())

    # Connected before the task exists, and disconnected again below: the
    # manager is the application's singleton, so a connection left behind
    # outlives this test and every task after it.
    def record(task_id: int, fraction: float) -> None:
        fractions.append(fraction)

    workers.manager.progressChanged.connect(record)
    try:
        handle = jobs.bind(progress_job).delay(input=Empty())
        jobs.tick()
        drive(app, jobs, lambda: len(workers.tasks) == 1)
        (task,) = workers.tasks
        assert task.description() == "Report progress"
        release.set()
        drive(app, jobs, lambda: handle.status.settled)
    finally:
        workers.manager.progressChanged.disconnect(record)
    return handle


def _cooperative_job(started, release, observed, threads):
    """A body that observes its cancellation request before it finishes."""

    @job(id="task.cooperative", title="Cooperative")
    def cooperative(ctx: WorkerContext, input: CountInput) -> Total:
        threads.append(threading.get_ident())
        started.set()
        release.wait(5)
        observed.append(ctx.cancellation.is_cancelled())
        return Total(total=input.count, thread=threading.get_ident())

    return cooperative


def _assert_cancelled(handle, observed, threads, gui) -> None:
    """The cancel button asked the body to stop; the body decided when."""
    assert observed == [True]
    assert handle.status is JobStatus.CANCELLED
    assert threads and threads[0] != gui


def _hold_and_queued(ran, gate):
    """One body holds the only worker; the second stays queued behind it."""

    @job(id="task.hold", title="Hold the manager")
    def hold(ctx: WorkerContext, input: Empty) -> Total:
        ran.append("hold")
        gate.wait(5)
        return Total(total=0, thread=threading.get_ident())

    @job(id="task.queued", title="Queued behind it")
    def queued(ctx: WorkerContext, input: Empty) -> Total:
        ran.append("queued")
        return Total(total=0, thread=threading.get_ident())

    return hold, queued


def _run_queued(app, jobs, workers, ran, gate):
    """Queue the second task on a one-thread pool and cancel it before it runs."""
    hold, queued = _hold_and_queued(ran, gate)
    pool = workers.manager.threadPool()
    previous = pool.maxThreadCount()
    pool.setMaxThreadCount(1)  # one worker: the second task stays queued
    try:
        holder = jobs.bind(hold).delay(input=Empty())
        second = jobs.bind(queued).delay(input=Empty())
        drive(app, jobs, lambda: workers.submitted == 2 and ran == ["hold"])
        assert second.cancel() is True
        gate.set()
        drive(app, jobs, lambda: holder.status.settled and second.status.settled)
    finally:
        gate.set()
        pool.setMaxThreadCount(previous)
    return holder, second


def test_the_whole_body_runs_in_one_task_the_task_manager_owns(
    app, jobs: JobService, workers: QgsTaskWorkers
) -> None:
    """AC 1: one task, the job's title, a worker thread, callbacks on the tick."""
    gui = threading.get_ident()
    seen: list[tuple[str, int]] = []
    started = threading.Event()
    release = threading.Event()
    bodies: list[int] = []
    count = _count_job(started, release, bodies)
    handle = jobs.bind(count).delay(input=CountInput(count=4))
    handle.on_progress(
        lambda fraction: seen.append(("progress", threading.get_ident()))
    )
    handle.on_success(lambda result: seen.append(("success", threading.get_ident())))

    jobs.tick()
    assert started.wait(5)
    # The job is one task under the application's manager, titled as declared,
    # and the thread that ticked is free while it runs.
    _assert_owned_task(workers, seen, bodies, gui)
    release.set()
    drive(app, jobs, lambda: handle.status.settled)
    _assert_delivered(handle, seen, bodies, gui, workers)


def test_progress_reported_by_the_body_reaches_the_task(
    app, jobs: JobService, workers: QgsTaskWorkers
) -> None:
    """The task bar's bar follows ``ctx.progress``; the job is not asked twice."""
    fractions: list[float] = []
    release = threading.Event()
    handle = _progress_run(app, jobs, workers, fractions, release)

    assert handle.status is JobStatus.SUCCEEDED
    assert handle.progress == 0.5
    # The worker's reports reached the manager on the 0..100 scale it uses,
    # and completion is the last one it emits.
    assert [fraction for fraction in fractions if fraction < 100.0] == [25.0, 50.0]
    assert fractions[-1] == pytest.approx(100.0)


def test_a_finished_task_outlives_its_own_completion_callback(
    app, jobs: JobService, workers: QgsTaskWorkers
) -> None:
    """A task is deleted by Qt, not from inside its ``finished()`` callback.

    ``QgsTaskManager`` owns a task and keeps using it after ``finished()``
    returns: it posts ``processSubTasksForCompletion`` and emits the completion
    progress the task bar draws. Releasing the Python subclass inside that
    callback freed the object under the manager and segfaulted inside
    ``QgsTaskManager::progressChanged`` (whole-suite runs of the 0.9.0 gate).
    The adapter therefore retires a finished task and only releases it once Qt
    reports the C++ object gone - visible here as ``retired`` returning to zero
    without a job ever being freed for the manager.
    """

    @job(id="task.lifetime", title="Lifetime")
    def lifetime(ctx: WorkerContext, input: Empty) -> Total:
        return Total(total=1, thread=threading.get_ident())

    handle = jobs.bind(lifetime).delay(input=Empty())
    drive(app, jobs, lambda: handle.status.settled)

    assert handle.status is JobStatus.SUCCEEDED
    assert workers.tasks == ()  # nothing running, so nothing in the task bar
    # Deferred deletion: the task is still referenced when ``finished()``
    # returns, and Qt's deleteLater is what ends it.
    deadline = time.monotonic() + DEADLINE_SECONDS
    _a_finished_task_outlives_facts1(app, deadline, workers)


def test_cancelling_the_task_asks_the_job_to_stop_without_killing_it(
    app, jobs: JobService, workers: QgsTaskWorkers
) -> None:
    """The task bar's cancel button is a request: the body decides when to stop."""
    gui = threading.get_ident()
    started = threading.Event()
    release = threading.Event()
    observed: list[bool] = []
    threads: list[int] = []
    cooperative = _cooperative_job(started, release, observed, threads)
    handle = jobs.bind(cooperative).delay(input=CountInput(count=2))
    jobs.tick()
    assert started.wait(5)
    (task,) = workers.tasks

    task.cancel()  # exactly what the task bar does

    assert handle.cancel_requested is True
    release.set()
    drive(app, jobs, lambda: handle.status.settled)
    _assert_cancelled(handle, observed, threads, gui)


def test_a_task_the_manager_never_starts_acknowledges_without_running_the_body(
    app, jobs: JobService, workers: QgsTaskWorkers
) -> None:
    """AC 2: a queued task skipped after a request settles instead of blocking a reload."""
    ran: list[str] = []
    gate = threading.Event()
    holder, second = _run_queued(app, jobs, workers, ran, gate)

    assert holder.status is JobStatus.SUCCEEDED
    assert second.status is JobStatus.CANCELLED
    assert second.cancel_requested is True
    assert ran == ["hold"]  # the queued body never ran


def test_jobs_after_runs_the_dependent_body_only_once_the_prerequisite_succeeded(
    app, jobs: JobService, workers: QgsTaskWorkers
) -> None:
    """AC 2: ``ctx.jobs.after`` is enforced before the dependent task exists."""
    order: list[str] = []

    @job(id="task.first", title="First")
    def first(ctx: WorkerContext, input: Empty) -> Total:
        time.sleep(0.05)
        order.append("first")
        return Total(total=1, thread=threading.get_ident())

    @job(id="task.second", title="Second")
    def second(ctx: WorkerContext, input: Empty) -> Total:
        order.append("second")
        return Total(total=2, thread=threading.get_ident())

    prerequisite = jobs.bind(first).delay(input=Empty())
    dependent = jobs.after(prerequisite).bind(second).delay(input=Empty())

    assert workers.submitted == 0  # nothing is handed over before the first tick
    jobs.tick()
    assert workers.submitted == 1  # only the prerequisite reached the manager
    drive(app, jobs, lambda: dependent.status.settled)

    assert order == ["first", "second"]
    assert (prerequisite.status, dependent.status) == (
        JobStatus.SUCCEEDED,
        JobStatus.SUCCEEDED,
    )


def test_a_failed_prerequisite_fails_the_dependent_job_without_running_it(
    app, jobs: JobService
) -> None:
    ran: list[str] = []

    @job(id="task.boom", title="Boom")
    def boom(ctx: WorkerContext, input: Empty) -> Total:
        raise ValueError("no precondition")

    @job(id="task.never", title="Never")
    def never(ctx: WorkerContext, input: Empty) -> Total:
        ran.append("never")
        return Total(total=0, thread=threading.get_ident())

    prerequisite = jobs.bind(boom).delay(input=Empty())
    dependent = jobs.after(prerequisite).delay(never, input=Empty())
    drive(app, jobs, lambda: dependent.status.settled)

    assert prerequisite.status is JobStatus.FAILED
    assert dependent.status is JobStatus.FAILED
    assert isinstance(dependent.error, QgisSdkJobPrerequisiteError)
    assert dependent.error.prerequisite_id == prerequisite.id
    assert ran == []
