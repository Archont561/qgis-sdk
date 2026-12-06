"""Make a plugin's providers visible in the host's Processing framework."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

from qgis_sdk.models import RunResult


class RegistrableProvider(Protocol):
    """What the registry reads from a ``qgis_sdk.providers.Provider``.

    Spelled structurally because this layer sits below the providers module:
    the id is what a host refuses duplicates by, the title is what it shows.
    """

    @property
    def id(self) -> str: ...

    @property
    def title(self) -> str: ...


class ProviderRegistration(Protocol):
    """One provider the host currently advertises; ``unregister`` takes it down."""

    def unregister(self) -> None:
        """Remove the provider and every algorithm it added from the host."""
        ...


class Processing(Protocol):
    """Register providers with the host's registry, and run anything in it raw.

    This is a host-side service, not a page-callable one: a QGIS Desktop host
    provides it so ``PluginRuntime.start()`` can advertise ``providers = [...]``
    in the toolbox, the modeler and ``processing.run`` (decision-42), and
    ``unload()`` can remove them again. A host without a Processing framework
    (the fakes, a standalone Qt application) leaves it out, and the same plugin
    class lists its providers and registers nothing.

    ``register_provider`` refuses, by provider id, a provider the host already
    advertises - two plugins sharing one id would otherwise overwrite each
    other's algorithms silently.

    ``run`` is the raw escape hatch over the host registry (decision-87): any
    registered algorithm, dict inputs, owned outputs, nothing edited in place
    - decision-64's run semantics, spelled ``ctx.processing.run(id, params)``.
    The typed path (``ctx.algorithms``) and the generated wrappers sit above
    it; a body that needs an algorithm the typed surface does not name reaches
    the registry directly.
    """

    def register_provider(self, provider: RegistrableProvider) -> ProviderRegistration:
        """Advertise ``provider``; the returned registration removes it again.

        Args:
            provider: The provider the plugin owns.
        """
        ...

    def run(self, id: str, params: Mapping[str, object] | None = None) -> RunResult:
        """Run one registered algorithm raw, into new owned outputs.

        Args:
            id: The ``provider:name`` id the registry knows.
            params: The parameter mapping the algorithm takes, by QGIS name.
        """
        ...
