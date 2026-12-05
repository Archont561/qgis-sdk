"""Small host-facing Protocols for the first pure authoring slice."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

from .notifications import Notifications

__all__ = [
    "Cancellation",
    "DesktopAccess",
    "Notifications",
    "ObservableProgress",
    "Progress",
    "Ui",
    "ViewControl",
    "WorkItem",
    "Workers",
]

T_co = TypeVar("T_co", covariant=True)


class Cancellation(Protocol):
    """Read-only cancellation signal for one execution, not plugin state."""

    def is_cancelled(self) -> bool: ...


class Progress(Protocol):
    """Report a fraction from 0.0 to 1.0 for one execution."""

    def report(self, fraction: float) -> None:
        """Report one fraction.

        Args:
            fraction: How much is done, from ``0.0`` to ``1.0``.
        """
        ...


class ObservableProgress(Progress, Protocol):
    """A ``Progress`` a backend can mirror into a surface it owns.

    The job runtime's progress is observable, so a backend that shows work to a
    user - the QGIS task manager's task bar - can follow every report without
    the author knowing: the callback runs on the thread that reported, and the
    backend is responsible for marshalling anything it touches.
    """

    def observe(self, callback: Callable[[float], None]) -> None:
        """Hear each fraction reported from now on, on the reporting thread.

        Args:
            callback: What each later fraction is handed to.
        """
        ...


@dataclass(frozen=True, slots=True)
class WorkItem:
    """What a backend may show and honour while it runs one job body (decision-65).

    ``offload`` receives one when the work is a declared job, so a backend that
    presents work to a user can title it and follow it. ``progress`` is the
    attempt's observable progress (a backend may mirror it into its own bar),
    and ``cancel`` asks the job to stop - it is what a task bar's cancel button
    calls, and it is a request, never an interruption (decision-21).

    Attributes:
        title: What the work is called in a surface that shows it.
        progress: The attempt's progress, when a backend may show it.
        cancel: How a surface requests cancellation, when it may offer it.
    """

    title: str
    progress: Progress | None = None
    cancel: Callable[[], None] | None = None


class ViewControl(Protocol):
    """Request view closure; the owning runtime decides when to dispose it."""

    def request_close(self) -> None: ...


class Ui(Protocol):
    """The runtime builder and the one opener (decision-87).

    The builders - ``button``, ``row``, ``columns`` - assemble detached
    catalogue components inside an action body or a surface's ``build``;
    ``show`` opens a surface class or a built tree as an ephemeral window.
    ``target`` for ``show`` is a ``Dialog``/``Dock`` subclass the
    application declared with its surface decorator, or that built tree;
    ``initial`` is handed to the instance as ``self.initial`` before
    ``build()``. The Desktop host shows the window and returns the surface
    instance; the fake records the request; a host without a GUI does not
    provide the capability at all.
    """

    def button(
        self,
        name: str | None = None,
        text: str | None = None,
        *,
        label: str | None = None,
    ) -> Any:
        """A detached Button handle; ``@handle.clicked`` wires it.

        Args:
            name: The button's name, which its payload carries.
            text: The caption on the button.
            label: The text shown beside it, or ``None`` for the text.
        """
        ...

    def row(self, *children: object) -> Any:
        """A detached Row of ``children``, left to right.

        Args:
            *children: The components the row holds.
        """
        ...

    def columns(self, *children: object) -> Any:
        """A detached Column of ``children``, top to bottom.

        Args:
            *children: The components the column holds.
        """
        ...

    def show(
        self, target: object, *, initial: Mapping[str, object] | None = None
    ) -> object:
        """Show a surface class or a built tree and answer its instance.

        Args:
            target: The ``Dialog``/``Dock`` subclass or the built tree.
            initial: What to hand the instance as ``self.initial``.
        """
        ...


class DesktopAccess(Protocol):
    """Explicit native Desktop escape hatch; never a serializable bridge value."""

    @property
    def iface(self) -> object:
        """The runtime-owned QGIS Desktop interface (opaque to pure code)."""
        ...


class Workers(Protocol):
    """Run one plain callable off the thread that drives the scheduler.

    ``offload`` returns an awaitable the job suspends on; the callable runs on
    a worker the host owns (``QgsTaskManager`` in QGIS Desktop, a scripted fake
    in a test) and its return value or exception resumes the job on the driving
    thread at the next tick. The callable must be worker-safe: no widgets, no
    live layers - it may poll the job's ``Cancellation`` and report
    ``Progress``, both of which are thread-safe by contract.

    ``item`` describes the work when it is a declared job: its title, its
    progress and how to request its cancellation. A backend that shows work to
    a user uses it; one that does not ignores it, and ``offload(fn)`` alone
    stays valid.
    """

    def offload(
        self, fn: Callable[[], T_co], *, item: WorkItem | None = None
    ) -> Awaitable[T_co]:
        """Run ``fn`` off the driving thread; the job suspends on the awaitable.

        Args:
            fn: The worker-safe callable to run.
            item: What a surface showing the work needs, when it is a job.

        Returns:
            The awaitable that resumes the job with ``fn``'s outcome.
        """
        ...
