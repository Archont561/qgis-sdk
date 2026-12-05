"""The ``ctx.ui`` runtime builders: assembly, not authoring (decision-87).

UI is authored only as classes; these methods are the namespace an action
body or a surface's ``build`` assembles with. They are stateless
constructors: the components they answer are detached until ``ctx.ui.show``
windows them as an ephemeral tree, and a handle they answer takes the same
signal decorators as a declared one - ``@handle.clicked`` on a nested
function - with the typed-event rules of decision-87.
"""

from __future__ import annotations

from .components import Button, Column, Component
from .containers import Row

__all__ = ["UiBuilders"]


class UiBuilders:
    """``button``/``row``/``columns``: the stateless half of ``ctx.ui``.

    Every host that serves the ``Ui`` protocol shares these, so
    ``ctx.ui.button(...)`` reads the same in an action body, inside a
    ``build`` and under the recording fake. They construct catalogue
    components and nothing else: no opening, no wiring, no ``ctx``.
    """

    def button(
        self,
        name: str | None = None,
        text: str | None = None,
        *,
        label: str | None = None,
    ) -> Button:
        """A detached ``Button`` handle for ``@handle.clicked`` to wire.

        Args:
            name: The button's name, which its ``Button.Clicked`` payload
                carries.
            text: The caption on the button.
            label: The text shown beside it, or ``None`` for the text.
        """
        return Button(name, text, label=label)

    def row(self, *children: Component) -> Row:
        """A detached ``Row`` laying ``children`` out left to right.

        Args:
            *children: The components the row holds, in order.
        """
        return Row(list(children))

    def columns(self, *children: Component) -> Column:
        """A detached ``Column`` stacking ``children`` top to bottom.

        Args:
            *children: The components the column holds, in order.
        """
        return Column(list(children))
