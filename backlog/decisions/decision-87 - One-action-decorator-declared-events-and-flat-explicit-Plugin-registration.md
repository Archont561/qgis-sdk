---
updated_date: '2026-12-04T11:48:53Z'
id: decision-87
title: One action decorator, declared events, and flat explicit Plugin registration
date: '2026-12-04T02:18:31Z'
status: proposed
---
## Context

<!-- SECTION:CONTEXT:BEGIN -->
The owner proposed the next authoring shape on top of TASK-141, the in-flight migration to the application API. Today one concept - a declared operation the host can trigger - is spelled across the @action and @stream decorators, the placement decorators @toolbar, @menu and @shortcut, surface registration through add_surface() and the surfaces list, direct UI triggers such as RunButton(action_id=...) and Form submission, and include() composition that snapshots child plugins into a root. The owner wants a single action decorator, events as pure declarations that actions subscribe to, placement as action parameters, streams discovered from generator shapes, UI components that emit instead of triggering, and flat explicit registration through Plugin(actions=[], events=[]) so that no scoping remains to flatten.

Four forks were resolved with the owner: registration uses explicit constructor lists with metadata-only decorators and no global registry, continuing the ban on implicit scanning from decision-68; stream event kinds and payload types are inferred from yield annotations resolved through type hints; @job and @tool keep their own decorators; direct RunButton and Form triggers are replaced by native default signals plus handlers that bridge with ctx.emit.

A fifth owner refinement settles signals and the surface model: catalogue components declare their signals as @property members carrying a typed event (for example Button.Clicked); a surface declares its elements as class variables (button = Button("id")) and its tree as tree = UITree("<path to a Qt Designer .ui file>"), with no build() method; module-level @on is removed entirely; an unknown id or signal fails where the class is defined instead of at connect time. The Designer tree composes with hand-laid layouts inside one surface, replacing the exclusive ui = spelling, under which naming the file made build() return it alone and ignored declared components.

A sixth refinement composes the surface explicitly and splits wiring into two same-shaped decorator roots: a reserved Layout declaration (Layout = Column([tree, buttons])) defines the vertical root of the UI tree and a row of buttons, with declaration-order stacking as the fallback; declared components are wired by their class-var binding (@export.clicked) and widgets inside the Designer tree by kind and id (@tree.<kind>("<id>").<signal>), both injecting the typed event into the handler.

A seventh refinement moves UI construction into actions: the builder lives on the context as a ui namespace (ctx.ui.columns(...)) inside action functions, a standalone @ui decorator declares reusable UI nodes only - it injects nothing and opens nothing - and an action that returns a UI node opens it automatically, alongside the value and async-iterator return cases. Returned nodes wire through handlers, and class-declared surfaces remain for windows that need decorator wiring and long-lived state.

An eighth refinement adds runtime handler registration: a handle obtained from the builder inside an action or a @ui node function (btn = ctx.ui.button(...)) takes @btn.clicked on a nested function, subscribing it to that instance with the same typed-event rules - the same signal-property decorator applied where a ctx exists, complementing bus bridging for local in-place logic.

A ninth refinement removes the emits= parameter: UI elements emit their default signals natively - clicked for a Button, changed for an input - so no emission is declared, and the only event machinery is @event as a class with ctx.emit(EventDataClass): handlers bridge clicks onto the bus with normal events, which carry no UI-specific vocabulary. The typed signal payload a @btn.clicked handler receives (Button.Clicked) stays local to the signal and never crosses the bus.

A tenth refinement returns a build method in Manim style: a surface may define build(self, ctx), which runs at open with the ui context in hand and assembles programmatically with the same ctx.ui builders an action uses - like Scene.construct for a Dock - becoming the assembly when present while the declarative class body stays the default; class-var prototypes are materialised first so self.<element> works inside it, and the old raw-Qt build() hook stays dead.

An eleventh refinement gives algorithms the same flat shape: the class-form @algorithm was already removed in favour of plain functions, and the remaining container decorator @provider.algorithm goes too - a standalone @algorithm carries id/title/group metadata with AlgorithmContext first, typed keyword inputs and a required output type, while the Provider is assembled like the application itself: Provider(id=, title=, algorithms=[...]) explicit constructor lists, with the application taking providers=[...] alongside actions and events instead of app.add_provider.

A twelfth refinement drops tools rather than assembling them: the @tool capture declaration, start() and the tool entries in describe leave the authoring surface with this redesign - there is no tools=[...] list, no captures= vocabulary and no binding refusal to route around - a plugin that needs a draw interaction reaches the canvas capture operation directly, outside the declaration vocabulary, or hands the host's map tool; @job keeps its own decorator and registration path, and decision-54 point 3 is superseded for the capture declaration while the rest of the canvas service stands.

A thirteenth refinement returns placement to standalone decorators: @menu, @toolbar and @shortcut attach metadata only, stacked on an @action function or Dialog/Dock class; the app resolver walks the explicitly listed actions, finds a function that is an action and carries placement metadata, and constructs QgisSdkAction() for the host to render as the menu entry, toolbar button and key sequence; the menu=, toolbar= and shortcut= action parameters are dropped.

A fourteenth refinement moves event subscription from the on= action parameter to a standalone @on(...) decorator stacked on the @action - the name returns for events only, distinct from the removed element-wiring form - and answers payload access with the same typed-parameter rule signal handlers use: a parameter annotated with the event class receives the dispatched instance and reads its fields directly, an annotation that does not match the declared payload fails at construction, and an action that declares no event parameter runs bare.

A fifteenth refinement makes every run event-shaped: each action owns an auto-derived trigger event whose id derives from the action id (decision-30), a placement click synthesises it through the bus instead of calling the function directly, and the action is implicitly subscribed to its own trigger so the dispatcher is the single execution path for placement, declared @on subscriptions and programmatic emits alike; the trigger carries no payload, so an action with placement declares its event parameter optional while an action without placement keeps it required, and the auto-derived trigger joins the plugin description like any other event.

A sixteenth refinement unifies contracts on a Schema class: events, algorithm inputs and outputs, and jobs are declared as Schema subclasses - a class of typed fields, declared like class BufferInput(Schema): working_crs: CrsInput - so one shape carries every contract; the GIS field types handle the QGIS-related input and output conversion and validation the per-parameter marker aliases did, algorithms take one input schema and return one output schema instead of N keyword parameters, jobs take the same (ctx, input) -> output shape, and existing contract models migrate onto Schema as its subclasses.

A seventeenth refinement adds the escape hatch and generated wrappers: ctx.processing.run(id, params) runs any registered host algorithm raw - dict inputs, owned outputs, decision-64 semantics - while qgis-sdk generate algorithms <path> emits the host's current algorithms as Schema-typed wrapper functions taking (ctx, input) and returning an output Schema, each calling ctx.processing.run internally and mapping inputs and outputs, so an author imports a wrapper and calls it directly inside their own algorithm with only the SDK context needed.

An eighteenth refinement separates UI from actions: surfaces are standalone Dialog/Dock classes registered through surfaces=[...] on the application, an action opens one explicitly with ctx.ui.show(class of ui) - which accepts a surface class or a built node and returns the instance - the @action-on-a-Dialog/Dock-class form goes, and an action return no longer opens anything: a plain value answers, an async iterator streams, and opening is show's job alone.

A nineteenth refinement shrinks registration to contracts: the application constructor registers only its actions and providers - QgisSdkPlugin(id=, title=, actions=[...], providers=[...]) - while everything else is a contract imported by name: events carry their metadata on the @event class, surfaces are UI classes opened through ctx.ui.show with no surfaces=[...] list, and schemas stay contracts; the standalone @ui decorator and its node functions go - UI is authored only as classes - with the ctx.ui builder remaining for assembly inside build() and action bodies. Without an events list the id-string form of @on has no registry to resolve against, so subscriptions name event classes.

A twentieth refinement settles the open suggestions: jobs become contracts too - @job stays a decorator but there is no @app.job and no ctx.jobs.<name> handles, submission is ctx.jobs.delay(function, input=...) under the declared id, and @on on a job queues it with the event instance as the input instead of running it inline; event contracts reach the description from the @on subscriptions of registered actions, with events nobody subscribes to off the wire and page observation of emitted events left open; and every UI class shares one assembly protocol - class vars, optional Layout, optional build(self, ctx) - composing by being listed as a child in another tree, with ctx.ui.show windowing any top-level class.
<!-- SECTION:CONTEXT:END -->

## Decision

<!-- SECTION:DECISION:BEGIN -->
**Shape.** The authoring decorators carry metadata only: `@action` on a function or instance method, `@event` on a payload class, `@on` subscribing an action to declared events. The application constructor takes explicit flat lists - `QgisSdkPlugin(id=..., title=..., actions=[...], providers=[...])` - and registers only those at construction; events, surfaces and schemas are contracts imported by name, not registered. Duplicate ids and cross-plugin leakage are rejected atomically; `include()` and sub-app scoping disappear, and two plugin instances stay isolated.

**Placement is standalone metadata on the action.** `@menu(path)`, `@toolbar(icon=, text=)` and `@shortcut(keys)` are standalone metadata-only decorators stacked on an `@action` function, repeatable for a second place, each validating only its own arguments and creating no QAction at decoration. The app resolver walks the explicitly listed actions, finds the placement metadata, refuses it on anything that is not a listed action at construction, and constructs a `QgisSdkAction()` per placed action - the host-facing wrapper carrying id, title, function and placement - which the host renders as the menu entry, toolbar button and key sequence. A click dispatches the action's auto-derived trigger event through the bus rather than calling the function directly. The `menu=`, `toolbar=` and `shortcut=` action parameters are dropped; an action with no placement metadata simply gets no entries.

**UI and actions are separate; `ctx.ui.show` opens.** Surfaces are standalone `Dialog`/`Dock` classes - nothing about them is an action and nothing lists them: they are imported and opened explicitly with `ctx.ui.show(Class)`, which instantiates the declared assembly or the Manim `build` at open and returns the instance; `show` also accepts a built node for an ephemeral window. The `@action`-on-a-class form goes, `add_surface()` and any surfaces list stay gone, and an event-triggered open is the same call inside a subscribed action's body.

**Events are declarations; actions own the effects.** `@event` declares an id and a payload Schema subclass and cannot declare side effects. Actions subscribe with a standalone `@on(EventClass)` decorator stacked on the `@action` - repeatable, one entry per subscription, event classes only now that no events list exists to resolve ids against - replacing the `on=` action parameter; dispatch is `ctx.emit(event instance)`, whose class is its identity, so no id lookup exists; event contracts reach the description through these subscriptions of registered actions, payload schemas read off the classes. The dispatched event instance carries the payload and reaches the action as a typed parameter: a parameter annotated with the event class receives it and reads its fields directly (for example `event.layer_id`), an annotation that does not match the declared payload fails at construction, and an action that declares no event parameter runs bare. The dispatcher is the single execution path because every run is event-shaped: each action owns an auto-derived trigger event - its id derived from the action id (decision-30) - to which it is implicitly subscribed, and a placement click synthesises that trigger through the bus instead of calling the function directly; emitting the trigger from a page, console, agent or test invokes the action the same way. The trigger carries no payload: an action with placement declares its event parameter optional (`event: T | None = None`) while an action without placement keeps it required, the auto-derived trigger appears in describe() and the plugin description like any other event, and other actions may subscribe to it for sequencing without authoring an event of their own. A subscribed action opens a window by calling `ctx.ui.show` in its body; there is no separate UI-element kind. Ordering, partial failure and repeated dispatch follow ResourceScope semantics.

**Streams are discovered.** An `@action` whose function returns an async iterator or generator is registered as a stream; event kinds and payload types are inferred statically from the yield annotations through type hints. The exported wire manifest stays explicit - inference is authoring sugar over the same declared contract (decision-2, decision-28) - and a contract that cannot be inferred fails loudly at declaration time.

**UI emits its default signals; the bus carries only `@event` classes.** Every element emits its default signal natively - a Button emits `clicked`, an input emits `changed` - with no declaration: there is no `emits=` parameter and no handler-less auto-emission of plugin events. UI never triggers actions directly; a handler bridges to the event system with `ctx.emit(EventDataClass)`, and the bus carries only `@event` classes - no UI-specific event vocabulary crosses it. The typed signal payload a handler receives (`Button.Clicked`) stays local to the signal. `RunButton(action_id=...)` and direct Form submission triggers are removed. Signal-handle decorators remain for handlers, which emit through `ctx.emit`.

**UI is authored as classes; the builder assembles at runtime.** There is no `@ui` decorator and no node functions - UI is classes only, surfaces among them, imported and opened through `ctx.ui.show`. Every UI class shares one assembly protocol - class-var declaration, optional reserved Layout, optional `build(self, ctx)` returning the root - and composes by being listed as a child in another tree (`Column([ExportButtons, tree])`), assembled recursively at open with prototypes materialised at every level; `ctx.ui.show` windows any top-level class. The `ctx.ui` namespace remains the runtime builder inside a Manim-style `build(self, ctx)` and inside action bodies: `ctx.ui.columns(...)`, `ctx.ui.row(...)`, `ctx.ui.button(...)`, extending today's `ctx.ui` SurfaceHost, assembling trees that `show` opens as ephemeral windows or that `build` returns as the surface root. An action's return is no longer an opener: a plain value answers the caller and an async iterator streams, while opening is `ctx.ui.show`'s job alone. Handles built at runtime wire through the signal decorators with the same typed-event rules, and handlers bridge to the bus with `ctx.emit(EventDataClass)`.

**The surface is its tree - declared by default, assembled on demand.** A surface declares every element as a class attribute - `button = Button("id")` for catalogue components, and `tree = UITree("<path to the Designer .ui file>")` to pull in a Qt Designer layout - and every element needs only an id. By default there is no dynamic tree construction: the class body is the whole UI, resolved against `ctx` when the surface opens. For assembly that needs loops, conditionals or computed trees, a surface may instead define a Manim-style `build(self, ctx)` - like Manim's `Scene.construct` - which runs at open with the context in hand and builds with the same `ctx.ui` builders an action uses, returning the assembled node; when present it is the assembly, and class-var prototypes are materialised first, so `self.<element>` works inside it. The tree composes: `tree = UITree(...)` is itself a declared element, and a reserved `Layout` declaration - `Layout = Column([tree, buttons])` - defines the root arrangement explicitly, the vertical composition of the Designer tree and a row of buttons; without `Layout`, the roots stack in declaration order exactly as class-var surfaces stack today. This replaces `ui = "<file>"`, which was exclusive - naming it made the old hook return the file alone and ignored every declared component - and that old raw-Qt `build()` hook stays dead: the new build assembles SDK nodes and never touches Qt.

**Wiring is decorators: by binding, by id, or on a runtime handle.** Every catalogue component type declares its signals as `@property` members carrying the typed event (for example `Button.Clicked`), and all attachment roots share one shape. A declared component is wired by its class-var binding: `@export.clicked`. A widget inside the Designer tree has no Python binding, so it is wired by kind and id: `@tree.button("run").clicked` - the tree only needs to define the id. A handle obtained at runtime from the builder - `export = ctx.ui.button(...)` inside an action or a `build` body - takes the same decorator on a nested function, which subscribes it to that instance: `@export.clicked` with the handler as a plain function closing over `ctx`. Either way the signal property makes the handle a decorator, the wire or subscription registers with the same typed-event rules (a handler that declares none runs bare; a declared annotation must match the event the signal declares), and runtime registration complements bus bridging - local in-place logic subscribes directly to the signal, event-mediated flows cross the bus through `ctx.emit`. The old element-wiring `@on` is removed in both its marker and string spellings - the name returns only for event subscription; there is no shared allowlist and no Qt probing; an unknown binding, id or signal fails when the surface class is defined.

**Algorithms are assembled like the application.** `@algorithm` decorates a plain function - the first parameter is the `AlgorithmContext`, the second parameter is a single input Schema subclass, and the return type is a required output Schema subclass, so a missing result type is refused; `id=` and `title=` derive from the function name when omitted, and `group=` names the toolbox group, as with the container decorator it replaces. The provider is the flat assembly: `Provider(id=..., title=..., algorithms=[buffer_layer, ...])` lists functions explicitly at construction, replacing `@provider.algorithm`; construction validates one leading context parameter, every Schema field mapped to a host parameter, an output Schema of declared fields, and unique ids inside the provider, rejecting failures atomically before anything registers. The application lists its providers the same way - `providers=[...]` alongside `actions` and `events` - replacing `app.add_provider(...)`. The runner keeps its semantics: `invoke(function, ctx, input)` receives the input Schema instance and builds a fresh `AlgorithmContext` per invocation, the toolbox shows `provider:function`, and `AlgorithmContext` still carries no `iface` or GUI notifications.

**Contracts are Schema subclasses.** One `Schema` class is the contract base for every declaration: event payloads, algorithm inputs and outputs, and jobs are Schema subclasses - a class of typed fields, for example `class BufferInput(Schema): layer_id: LayerInput, working_crs: CrsInput, distance_metres: Metres` - so one shape carries every contract across Python, the description and the generated TypeScript, with decision-22's strict requests and extensible results applying unchanged. The GIS field types do the QGIS work the per-parameter marker aliases did: a field's type converts and validates its value into the host parameter representation. `@algorithm` therefore takes one input schema and returns one output schema (`def buffer(ctx: AlgorithmContext, input: BufferInput) -> VectorLayerInfo`), jobs take the same `(ctx, input) -> output` shape in place of decision-38's keyword inputs, and `invoke(function, ctx, input)` receives the input instance. Existing contract models - requests, results, event payloads - migrate onto Schema as its subclasses, and the description generator reads the Schema class instead of inferring from N parameters.

**One raw escape hatch; typed wrappers are generated.** `ctx.processing.run(id, params)` is the raw escape hatch over the host registry: any registered algorithm, dict inputs, owned outputs, nothing edited in place (decision-64's run semantics). Above it, `qgis-sdk generate algorithms <path>` writes the host's current algorithms as typed wrapper functions with Schemas - `def native_buffer(ctx: AlgorithmContext, input: NativeBufferInput) -> NativeBufferOutput` - generated, never hand-written, each wrapper calling `ctx.processing.run` internally and mapping Schema fields to Processing parameters and results back; the wrapper needs only the SDK context because the mapping lives in the generated code. An author imports a wrapper and calls it directly inside their own algorithm, and the generated module is checked in and drift-checked like the bridge manifest; TypeScript and TypedDict emission (decision-64) stays as the wire shape.

**Tools are dropped.** The `@tool` capture declaration, `start()` and the tool entries in `describe` leave the authoring surface with this redesign: there is no `tools=[...]` list, no `captures=` vocabulary and no binding refusal to route around - a plugin that needs a draw interaction reaches the canvas capture operation directly (decision-54's `canvas` service), outside the declaration vocabulary, or hands the host's map tool. `@job` keeps its own decorator; every former `include()` composition becomes explicit constructor lists.

**Jobs are contracts; `@on` submits them.** `@job` stays a decorator, but jobs need no registration: there is no `@app.job` and no `ctx.jobs.<name>` handles - a job is an imported function submitted by reference with `ctx.jobs.delay(rebuild, input=RebuildInput(...))`, the queue key its declared id (derived from the name, decision-30), the worker resolving the callable by module, qualname and id because it runs the same plugin code, refusing a mismatch by name. `@on(EventClass)` stacked on a job submits it when the event arrives - the event instance is the submission input, its type checked against the input Schema at construction - and never runs the body inline: actions run, jobs queue; an action that must transform an event first subscribes itself and calls delay explicitly.

```python
@event
class SelectionChanged(Schema):
    layer_id: str

# a menu click dispatches the auto-derived trigger; emitting it invokes the action
@action(id="refresh_results", title="Refresh results")
@on(SelectionChanged)
@menu("View")
@toolbar(icon="refresh.png")
@shortcut("Ctrl+R")
def refresh_results(ctx: PluginContext, event: SelectionChanged | None = None) -> Results: ...

class BufferDialog(Dialog): ...          # a surface: nothing about it is an action

@action(id="buffer_dialog", title="Buffer in a projected CRS")
@menu("Plugins/Simple")
def buffer_dialog(ctx: PluginContext):
    ctx.ui.show(BufferDialog)            # UI and actions separate: the action opens it

@action(id="watch_layers", title="Watch layers")
async def watch_layers(ctx) -> AsyncIterator[LayerEvent]: ...   # discovered as a stream

@job(id="refresh_stats", title="Refresh stats")              # a contract: imported, never registered
@on(SelectionChanged)                           # an event arrival submits the job; its instance is the input
async def refresh_stats(ctx: JobContext, input: SelectionChanged) -> StatsResult: ...

class BufferInput(Schema):
    layer_id: LayerInput
    distance_metres: Metres
    working_crs: CrsInput

from generated.algorithms import native_buffer    # qgis-sdk generate algorithms <path>; wraps ctx.processing.run

@algorithm(title="Buffer a layer in an explicit working CRS", group="Geometry")
def buffer_layer(ctx: AlgorithmContext, input: BufferInput) -> VectorLayerInfo: ...  # outputs are Schema subclasses too

tools = Provider(id="field_tools", title="Field tools", algorithms=[buffer_layer])

app = QgisSdkPlugin(id="demo", title="Demo",
                    actions=[refresh_results, buffer_dialog, watch_layers],
                    providers=[tools])

ctx.emit(SelectionChanged(layer_id="l1"))            # dispatch: normal @event classes only

@action(id="export_panel", title="Export panel")
def export_panel(ctx: PluginContext):
    export = ctx.ui.button("export", text="Export")    # runtime handle: build inline, no @ui functions
    cancel = ctx.ui.button("cancel", text="Cancel")

    @export.clicked                    # runtime registration: same decorator, built handle
    def exported(event: Button.Clicked) -> None:
        ctx.notifications.success("Exporting...")

    @cancel.clicked                    # bridge: handler emits a normal @event onto the bus
    def cancelled(event: Button.Clicked) -> None:
        ctx.emit(ExportCancelled())

    ctx.ui.show(ctx.ui.row(export, cancel))            # built inline; show opens it

# a surface: class-var tree, no build(); Layout composes the vertical root
class ExportDock(Dock, area="right"):
    tree = UITree("export_panel.ui")
    export = Button("export", text="Export")
    cancel = Button("cancel", text="Cancel")
    buttons = Row([export, cancel])        # double-button layout

    Layout = Column([tree, buttons])       # explicit vertical root: tree, then buttons

    @export.clicked                        # button handler: class-var binding
    def exported(self, event: Button.Clicked) -> None: ...

    @tree.button("run").clicked            # @tree handler: widget inside the tree
    def run_clicked(self, event: Button.Clicked) -> None: ...

# or assemble programmatically at open - Manim-style, same builders as actions
class ComputedDock(Dock, area="right"):
    def build(self, ctx: UiContext) -> Column:
        export = ctx.ui.button("export", text="Export")

        @export.clicked                    # runtime registration inside build
        def exported(event: Button.Clicked) -> None:
            ctx.notifications.success("Exporting...")

        return ctx.ui.columns(ctx.ui.row(export, ctx.ui.button("cancel", text="Cancel")))
```
<!-- SECTION:DECISION:END -->

## Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
Breaking, stacked on TASK-141 (its qualification AC is still open): examples, scaffold, guides, describe/snapshot tooling and the test suite migrate in the same change, and the bridge manifest must stay equivalent or the bridge is versioned explicitly (decision-26, decision-28). decision-42's container-decorator authoring form is superseded in the same migration: @provider.algorithm and app.add_provider become a standalone @algorithm plus Provider(algorithms=[...]) and providers=[...] on the application, while its execution semantics - a fresh AlgorithmContext per invocation, declared output kinds and toolbox registration - carry over unchanged. The @tool removal lands in the same migration: the decorator, start(), declared_tools(cls) and the tool entries in describe are deleted, the @tool declaration shipped by TASK-85 is unshipped, and decision-54 point 3 is superseded for the capture declaration while the rest of the canvas service stands. Placement migrates the other way: the menu=, toolbar= and shortcut= parameters become standalone @menu, @toolbar and @shortcut decorators, the resolver builds a QgisSdkAction() per placed action at construction, and no QAction exists at import. Event subscription migrates the same way: on=[str or class] becomes a stacked @on(...) decorator, the payload reaches the action through a typed event parameter whose annotation is checked at construction, and an action declaring no event parameter runs bare. Invocation becomes uniform in the same migration: clicks dispatch auto-derived trigger events with ids derived like every other id, the plugin description gains them generated rather than hand-written, and page, console and test invocation is emitting the trigger. Contracts unify on Schema in the same migration: algorithm keyword parameters become one input schema with invoke(function, ctx, input), decision-38's keyword-input job form is superseded for authoring while its context injection and decision-65 submission stand, event payloads and contract models become Schema subclasses, the per-parameter marker aliases become field types, and the description generator reads the Schema class. The generation tooling joins it: qgis-sdk generate algorithms <path> emits the Schema-typed wrappers beside decision-64 catalogue and decision-43 host-artifact generation, drift-checked like bridge generate, over the ctx.processing.run escape hatch. UI decouples from actions in the same migration: @action-on-a-class becomes a thin action calling ctx.ui.show, action returns stop opening while value and async-iterator discovery stay, events and surfaces leave the constructor as imported contracts, the harness opens a surface through show, and jobs become contracts - @app.job and ctx.jobs.<name> go, submission is ctx.jobs.delay(function, input=...), and @on on a job queues the submission. Event dispatch leans on ResourceScope cleanup semantics, so issue #241 should land first; issue #242 (scope-owned Qt signal and timer helpers) is complementary and separate. The three existing event vocabularies - stream event kinds, component signal wires and `@event` - need a naming pass before docs; how a plugin-emitted event reaches the description for page observation - subscription-derived contracts cover what the plugin reacts to - is pinned during implementation. This further supersedes the action-group direction of decision-68: composition is flat explicit lists, not groups, while its ban on implicit scanning and a global registry stands. No release authorization: qualification is the full suite, an offscreen QGIS harness proving placement, opening a surface through ctx.ui.show, an event round-trip, a discovered stream and a built node shown against the real host, and the docs build.
<!-- SECTION:CONSEQUENCES:END -->

## Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
- Auto-registration at decoration into a process-wide registry: rejected; decision-68 forbids a global current-plugin registry and QGIS hosts several plugins in one interpreter.
- Module-level collections concatenated by the plugin as the primary path: rejected; explicit constructor lists keep ownership visible, though a module may still export a list the root passes in.
- Routing `runs=[...]` side effects on `@event`: rejected; events stay pure data and side effects live in action subscriptions.
- Reading the `AsyncIterator[...]` type argument as the stream contract: rejected; per-kind payload types live on the yield annotations.
- Keeping `@stream(events=...)` as authoring syntax: removed; the explicit event map survives only as the exported manifest, produced from inference.
- Keeping the global `ON_SIGNALS` allowlist, `QT_CHANGED`/`QT_SIGNALS` first-match probing and method-name fallback: rejected; signals are declared per component type, resolved when the surface class is defined, and an unknown binding, id or signal fails loudly there.
- Keeping the old `@on` for element wiring in any form - marker chaining, the argument form or the `element:signal` string: rejected; UI-element wiring is decorators on the roots that exist - the class-var binding for declared components, `@tree.<kind>("<id>")` for widgets inside the tree, and runtime builder handles. The name returns only for event subscription, the standalone `@on(EventClass)` on an action that this decision introduces.
- Injecting a bare `ui` name into action bodies through a decorator: rejected; the builder is the `ctx.ui` namespace inside build() and action bodies; UI is authored only as classes and the `@ui` decorator is gone.
- Keeping an `emits=` parameter on components for handler-less auto-emission: rejected; elements emit their default signals natively and a handler bridges to the bus with `ctx.emit(EventDataClass)` - the bus carries only `@event` classes, with no UI-specific event vocabulary.
- Forbidding class-bound programmatic assembly and forcing every dynamic tree through actions and `@ui` functions: rejected; a surface may define a Manim-style `build(self, ctx)` that assembles with the same `ctx.ui` builders at open, keeping class identity and state, while the declarative class body stays the default and the old raw-Qt `build()` hook stays dead.
- Keeping `@provider.algorithm` as the container decorator (and `app.add_provider` as the way an application takes ownership): rejected; a standalone `@algorithm` plus `Provider(algorithms=[...])` and `providers=[...]` on the application match the flat explicit assembly of `QgisSdkPlugin(actions=[], providers=[...])`, move duplicate-id and shape validation to one atomic construction step, and keep decoration metadata-only.
- Keeping `@tool` as a declaration - a flat `tools=[...]` list or plugin-class scanning alike: dropped; the capture declaration, `start()` and the `captures=` vocabulary leave the authoring surface, while the canvas capture operation itself stays available for plugins that need the interaction.
- Placement as `menu=`, `toolbar=` and `shortcut=` action parameters: dropped; the three decorators return as standalone metadata-only `@menu`, `@toolbar` and `@shortcut`, discovered by the app resolver on the explicitly listed actions and resolved into `QgisSdkAction()`, because stacking repeats a placement naturally and every decorator keeps one shape.
- Event subscription through the `on=[str or class]` action parameter: dropped; subscription is the standalone `@on(...)` decorator stacked on the `@action`, the same shape as placement, with the payload delivered as a typed event parameter.
- Running placement clicks by direct function call, outside the event bus: rejected; a click synthesises the action's auto-derived trigger event so every run arrives through one dispatcher - placement, declared subscriptions and programmatic emits - while the bus still carries only @event classes, authored or auto-derived.
- Contracts as scattered per-function keyword parameters with marker aliases (LayerInput, CrsInput, Metres repeated on every signature): rejected; Schema subclasses unify event payloads, algorithm inputs and outputs, and jobs on one declared contract, with the GIS field types carrying the QGIS conversion and validation.
- Generating TypedDicts and request classes only, with nothing callable directly: rejected; `qgis-sdk generate algorithms <path>` emits Schema-typed wrapper functions taking (ctx, input) and returning the output Schema, built on the raw `ctx.processing.run` escape hatch.
- Keeping UI and actions coupled - `@action` on a `Dialog`/`Dock` class and action returns that open automatically: rejected; surfaces stand alone as imported classes and `ctx.ui.show(class or node)` is the one opener, called from an action body, while a plain return answers or streams.
- Keeping constructor lists for events and surfaces, or the standalone `@ui` node functions: dropped; the application registers only actions and providers, events and surfaces are contracts imported by name - `@on` and `ctx.emit` take event classes, `ctx.ui.show` takes the imported surface class - and UI is authored only as classes.
- Keeping `@app.job` registration, `ctx.jobs.<name>` handles, or inline execution for event-triggered jobs: rejected; jobs are contracts submitted by function reference under their declared id, and `@on` on a job queues it with the event instance as the input.
<!-- SECTION:ALTERNATIVES:END -->

