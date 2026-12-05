from __future__ import annotations

import ast
from collections.abc import Iterator

from qgis_sdk_tools.check.diagnostics import Diagnostic

from ._contexts import COMPOUND, MISSING, CheckContext, DeclaredSite, UiScope
from ._functions import Names, bound_attributes


def _custom_diagnostic(
    attribute: str, value: ast.expr | None, site: DeclaredSite
) -> Diagnostic | None:
    """UI005 for a ``Custom`` holding a widget built at class definition time."""
    if not isinstance(value, ast.Call) or callee_name(value) != "Custom":
        return None
    widget = _custom_widget(value)
    if not isinstance(widget, ast.Call):
        return None
    return Diagnostic(
        rule="UI005",
        path=site.path,
        line=value.lineno,
        column=value.col_offset + 1,
        message=(
            f"{site.node.name}.{attribute} = Custom({callee_name(widget)}"
            "(...)): a widget built when the class is defined cannot "
            "be copied for each window"
        ),
        remediation=(
            "Pass Custom the widget class or a factory "
            "(Custom(widget=QLabel), Custom(lambda parent: ...)); it "
            "runs once per opening, when the tree is mounted."
        ),
    )


def _literal_on_diagnostic(
    name: str, kind: str, site: DeclaredSite, label: str
) -> tuple[str, str]:
    """The UI005 wording for a class attribute that is a literal, not a component."""
    return (
        f"{label} in {site.node.name}: {name!r} is {kind}, not a component",
        (
            f"Assign a catalogue component to the class attribute "
            f"({name} = Button(text=...)) and wire {label}, or point the "
            f"binding at the widget's objectName in a UITree."
        ),
    )


def _missing_on_diagnostic(
    name: str, site: DeclaredSite, label: str
) -> tuple[str, str]:
    """The UI005 wording for a binding name the class never declares."""
    return (
        (
            f"{label} in {site.node.name}: the class declares no component "
            f"named {name!r}"
        ),
        (
            f"Declare the component as a class attribute ({name} = "
            f"Button(text=...)) above the method, or bind the widget's "
            f"objectName through a UITree."
        ),
    )


def _on_diagnostic(
    decorator: ast.expr, name: str, site: DeclaredSite, label: str
) -> Diagnostic | None:
    """UI005 for a binding decorator that resolves to no component."""
    value = site.bound.get(name, MISSING)
    if value is not MISSING:
        kind = _literal_kind(value)  # type: ignore[arg-type]
        if kind is None:
            return None  # a call, a name, an attribute: the host resolves it
        message, remediation = _literal_on_diagnostic(name, kind, site, label)
    elif name in site.names.module_names:
        return None  # a module-level component or import: the host decides
    else:
        message, remediation = _missing_on_diagnostic(name, site, label)
    return Diagnostic(
        rule="UI005",
        path=site.path,
        line=decorator.lineno,
        column=decorator.col_offset + 1,
        message=message,
        remediation=remediation,
    )


def _flat_binding_name(decorator: ast.expr, site: DeclaredSite) -> str | None:
    """The attribute a flat ``@attribute.<signal>`` decorator binds, if any."""
    if not isinstance(decorator, ast.Attribute):
        return None
    if not isinstance(decorator.value, ast.Name):
        return None
    name = decorator.value.id
    return None if name in site.names.constants else name


def _binding_diagnostic(decorator: ast.expr, site: DeclaredSite) -> Diagnostic | None:
    """UI005 for one method decorator, in either the legacy or flat form."""
    target = site.names.on_target(decorator)
    if isinstance(target, ast.Name) and target.id not in site.names.constants:
        return _on_diagnostic(decorator, target.id, site, f"@on({target.id})")
    if target is not None:
        return None  # a string target: UI002's Designer-file pass
    name = _flat_binding_name(decorator, site)
    if name is None or not isinstance(decorator, ast.Attribute):
        return None
    return _on_diagnostic(decorator, name, site, f"@{name}.{decorator.attr}")


def _literal_arg(call: ast.Call) -> str | None:
    """The first positional argument of ``call`` when it is a string literal."""
    if not call.args:
        return None
    first = call.args[0]
    return (
        first.value
        if isinstance(first, ast.Constant) and isinstance(first.value, str)
        else None
    )


def _tree_id(decorator: ast.expr, trees: tuple[str, ...]) -> tuple[str, str] | None:
    """The ``(tree attr, element id)`` a ``@tree.<kind>("<id>")`` spells."""
    if not isinstance(decorator, ast.Attribute) or not isinstance(
        decorator.value, ast.Call
    ):
        return None
    call = decorator.value
    element = _literal_arg(call)
    func = call.func
    if element is None or not (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id in trees
    ):
        return None
    return func.value.id, element


def _ui_name_diagnostic(
    decorator: ast.expr, name: str, scope: UiScope, label: str
) -> Diagnostic:
    return Diagnostic(
        rule="UI002",
        path=scope.path,
        line=decorator.lineno,
        column=decorator.col_offset + 1,
        message=(
            f"{label} in {scope.node.name}: {scope.ui} declares no "
            f"widget named {name!r}"
        ),
        remediation=(
            f"Use one of the objectNames the file declares ({scope.known}) or "
            "name the widget in Qt Designer; wiring fails when the "
            "surface opens otherwise."
        ),
    )


def check_ui_names(node: ast.ClassDef, context: CheckContext) -> Iterator[Diagnostic]:
    """Yield UI002 when ``@on`` names no widget in the Designer file."""
    from ._functions import ui_scope

    scope = ui_scope(node, context)
    if scope is None:
        return
    if scope.error is not None:
        yield scope.error
        return
    for method in node.body:
        if not isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for decorator in method.decorator_list:
            target = context.names.on_target(decorator)
            if target is not None:
                name = literal_name(target, context.names)
                label = f"@on({name!r})" if name is not None else "@on"
            else:
                tree_id = _tree_id(decorator, scope.trees)
                if tree_id is None:
                    continue
                _tree, element = tree_id
                name = element
                label = f"@{ast.unparse(decorator.value.func)}({element!r})"
            if name is None or name in scope.declared:
                continue
            yield _ui_name_diagnostic(decorator, name, scope, label)


def check_declared(node: ast.ClassDef, context: CheckContext) -> Iterator[Diagnostic]:
    """Yield UI005 for the declarative form, as far as the source shows it."""
    bound = bound_attributes(node)
    site = DeclaredSite(node, context.names, bound, context.path)
    for attribute, value in bound.items():
        diagnostic = _custom_diagnostic(attribute, value, site)
        if diagnostic is not None:
            yield diagnostic
    for method in node.body:
        if not isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for decorator in method.decorator_list:
            diagnostic = _binding_diagnostic(decorator, site)
            if diagnostic is not None:
                yield diagnostic


def _custom_widget(call: ast.Call) -> ast.expr | None:
    """The ``widget`` argument of a ``Custom(...)`` call, however it is passed."""
    for keyword in call.keywords:
        if keyword.arg == "widget":
            return keyword.value
    positional = list(call.args)
    if positional and isinstance(positional[0], ast.Constant):
        positional = positional[1:]  # Custom("name", widget)
    return positional[0] if positional else None


def _literal_kind(value: ast.expr | None) -> str | None:
    """``"a str"``/``"an int"``/``"a list"`` for a literal, ``None`` for the rest."""
    if isinstance(value, ast.Constant):
        name = type(value.value).__name__
    elif isinstance(value, ast.List | ast.Tuple | ast.Dict | ast.Set):
        name = type(value).__name__.lower()
    else:
        return None
    article = "an" if name[0] in "aeiou" else "a"
    return f"{article} {name}"


def _child_statements(statement: ast.stmt) -> Iterator[ast.stmt]:
    """The nested statements a compound statement may bind names in."""
    for child in ast.iter_child_nodes(statement):
        if isinstance(child, ast.stmt):
            yield child


def bound_names(statement: ast.stmt) -> Iterator[str]:
    """The names a statement binds in its scope, as far as a checker needs."""
    if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        yield statement.name
        return
    if isinstance(statement, ast.Import | ast.ImportFrom):
        for alias in statement.names:
            yield alias.asname or alias.name.split(".")[0]
        return
    if isinstance(statement, ast.Assign):
        for target in statement.targets:
            yield from _names_in(target)
        return
    if isinstance(statement, ast.AnnAssign | ast.AugAssign):
        yield from _names_in(statement.target)
        return
    if isinstance(statement, COMPOUND):
        for child in _child_statements(statement):
            yield from bound_names(child)
        if isinstance(statement, ast.For):
            yield from _names_in(statement.target)


def _names_in(target: ast.expr) -> Iterator[str]:
    if isinstance(target, ast.Name):
        yield target.id
    elif isinstance(target, ast.Tuple | ast.List):
        for element in target.elts:
            yield from _names_in(element)


def literal_name(target: ast.expr | None, names: Names) -> str | None:
    """The node name an ``@on`` target spells, when the checker can read it.

    A string literal, or a module-level ``NAME = "literal"``; a component
    declared on the class (``@on(clear)``) or anything else is left to the
    host, which resolves it when the surface opens.
    """
    if isinstance(target, ast.Constant) and isinstance(target.value, str):
        return target.value
    if isinstance(target, ast.Name):
        return names.constants.get(target.id)
    return None


def _uitree_call(value: ast.expr) -> ast.Call | None:
    """``value`` as a ``UITree(...)`` call, when it is one."""
    if not isinstance(value, ast.Call):
        return None
    func = value.func
    if not (isinstance(func, ast.Name) and func.id == "UITree"):
        return None
    return value if value.args else None


def _uitree_file(value: ast.expr) -> str | None:
    """The path a ``UITree("x.ui")`` call holds, when it holds a literal."""
    call = _uitree_call(value)
    if call is None:
        return None
    first = call.args[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    return None


def tree_file(node: ast.ClassDef) -> tuple[str, tuple[str, ...]] | None:
    """The Designer path a ``tree = UITree("x.ui")`` attribute holds, if any."""
    trees: list[str] = []
    ui: str | None = None
    for statement in node.body:
        if isinstance(statement, ast.Assign):
            targets, value = statement.targets, statement.value
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            targets, value = [statement.target], statement.value
        else:
            continue
        found = _uitree_file(value)
        if found is None:
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                trees.append(target.id)
                ui = found
    if ui is None:
        return None
    return ui, tuple(trees)


def class_constant(node: ast.ClassDef, name: str) -> object:
    for statement in node.body:
        if isinstance(statement, ast.Assign):
            targets = statement.targets
            value = statement.value
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            targets = [statement.target]
            value = statement.value
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Name) and target.id == name:
                return value.value if isinstance(value, ast.Constant) else None
    return None


def callee_name(call: ast.Call) -> str:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""
