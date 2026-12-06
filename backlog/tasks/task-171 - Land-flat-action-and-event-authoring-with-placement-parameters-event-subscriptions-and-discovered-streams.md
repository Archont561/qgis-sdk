---
id: TASK-171
title: >-
  Land flat @action and @event authoring with placement decorators, event
  subscriptions and discovered streams
status: In Progress
assignee: []
created_date: '2026-12-04T02:18:45Z'
updated_date: '2026-12-05 17:34'
labels: []
dependencies:
  - TASK-141
references:
  - >-
    backlog/decisions/decision-87 -
    One-action-decorator-declared-events-and-flat-explicit-Plugin-registration.md
  - 'https://github.com/Archont561/qgis-sdk/issues/241'
  - 'https://github.com/Archont561/qgis-sdk/issues/242'
priority: high
type: feature
ordinal: 171000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Implements decision-87: the owner-proposed authoring shape - metadata-only decorators (@action, @event, @on), explicit flat QgisSdkPlugin(actions=[], providers=[...]) registration with events, surfaces and schemas imported as contracts, without include() or sub-app scoping, placement through standalone @menu, @toolbar and @shortcut metadata decorators the app resolver resolves into QgisSdkAction entries on the explicitly listed actions, UI and actions separate with ctx.ui.show as the one opener over imported UI classes and no surfaces list, events as pure declarations with standalone @on(...) subscription decorators delivering the payload as a typed event parameter, auto-derived per-action trigger events that placement clicks synthesise so every run is event-shaped, and ctx.emit dispatch, streams discovered from yield annotations, native default signals on UI elements with no emits= parameter and handlers bridging to the bus through ctx.emit(EventDataClass) carrying only @event classes, the ctx.ui builder namespace inside build() and action bodies with ctx.ui.show opening surfaces and built trees, runtime handler registration through @btn.clicked on builder handles, surfaces as class-var UI trees whose elements come from class variables and a UITree over a Qt Designer file with an optional Manim-style build(self, ctx) for programmatic assembly at open, an explicit Layout declaration composing the vertical root, algorithms authored as plain functions under a standalone @algorithm decorator with a required output type and assembled through Provider(algorithms=[...]) and providers=[...] on the application instead of a container decorator or add_provider, contracts unified on Schema subclasses for event payloads, algorithm inputs and outputs, and jobs with GIS field types carrying the QGIS conversion and validation, a raw ctx.processing.run escape hatch with qgis-sdk generate algorithms <path> emitting Schema-typed wrappers callable directly inside algorithms, the @tool capture declaration, start() and tool descriptions removed from the authoring surface, and decorator wiring in three same-shaped forms - the class-var binding, @tree.<kind>("<id>") for widgets inside the tree, and runtime builder handles - injecting typed events into handlers with the old element-wiring module-level @on removed. Builds on TASK-141 and must not start to completion before it closes; @job stays a separate decorator.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Bare @action and @event attach metadata only; QgisSdkPlugin(actions=[], providers=[...]) registers flat and explicit, with events, surfaces and schemas imported as contracts rather than registered; duplicate ids, double registration and cross-plugin leakage are rejected atomically; include() and sub-app scoping are removed and two plugin instances stay isolated.
- [x] #2 Placement is standalone metadata: @menu(path), @toolbar(icon=, text=) and @shortcut(keys) are metadata-only decorators stacked on an @action function, repeatable for a second place and validating only their own arguments; the app resolver walks the explicitly listed actions, refuses placement metadata on anything that is not a listed action at construction, and constructs a QgisSdkAction() per placed action that the host renders as the menu entry, toolbar button and key sequence; the menu=, toolbar= and shortcut= action parameters are removed with a migration note, and decoration creates no QAction.
- [x] #3 UI and actions are separate: surfaces are standalone Dialog/Dock classes with no constructor registration - imported and opened through ctx.ui.show(Class), which instantiates the declared assembly or the Manim build at open and returns the instance, ctx.ui.show also accepts a built tree for an ephemeral window, the @action-on-a-Dialog/Dock-class form is removed, and add_surface() and any surfaces list stay removed.
- [x] #4 @event declares only an id and a payload Schema subclass; actions subscribe through a standalone @on(event class) decorator stacked on the @action, replacing the on= parameter, and dispatch happens through ctx.emit(event instance) with no id lookup and no events list; event contracts reach describe through these subscriptions of registered actions with payload schemas read off the classes; the dispatched event instance carries the payload and reaches the action as a parameter annotated with the event class - event.layer_id reads the fields directly - while an annotation that does not match the declared payload fails at construction and an action declaring no event parameter runs bare; ordering, partial failure and repeated dispatch are defined under ResourceScope with tests covering BaseException interleaving so no subscriber is stranded.
- [x] #5 An @action function returning an async iterator or generator is registered as a stream with event kinds and payload types inferred statically from yield annotations through type hints; the exported manifest equals what @stream(events=...) declares today and a wrong or uninferable contract fails loudly.
- [x] #6 @job keeps its own decorator while its function takes the (ctx, input: Schema) -> Schema shape shared with algorithms, with registration and submission owned by TASK-172; examples, scaffold, guides, describe/snapshot tooling and the full test suite migrate in the same change; the offscreen QGIS harness proves placement, opening a surface through ctx.ui.show, an event round-trip and a discovered stream against the real host.
- [x] #7 Components emit their default signals natively - a Button emits clicked, an input emits changed - with no emits= parameter and no handler-less auto-emission of plugin events; UI never triggers actions directly, a handler bridges to the event bus with ctx.emit(EventDataClass), and the bus carries only @event classes with no UI-specific event vocabulary crossing it; the typed signal payload a handler receives (Button.Clicked) stays local to the signal; RunButton(action_id=...) and direct Form action triggers are removed; handlers attach through the element decorator in its three roots.
- [x] #8 There is no @ui decorator and no node functions: UI is authored only as classes, the ctx.ui namespace remains the runtime builder inside build(self, ctx) and action bodies with no injected bare ui name, ctx.ui.show opens imported surface classes and built trees as ephemeral windows while action returns never open anything - a plain value answers and an async iterator streams - built handles wire through export = ctx.ui.button(...) then @export.clicked on a nested function with the same typed-event rules, handlers bridge with ctx.emit(EventDataClass), and the migration converts @ui functions to classes or inline builds across examples, scaffold, tests and the offscreen harness.
- [x] #9 Surfaces declare their UI as class attributes: catalogue components as variables like button = Button("id"), the Designer layout as tree = UITree("<path to a .ui file>"), every element needing only an id, and an optional reserved Layout declaration (for example Layout = Column([tree, buttons])) defining the explicit vertical root that composes the tree with hand-laid layouts, with declaration-order stacking as the fallback instead of replacing the whole content the way ui = did; a surface may alternatively define a Manim-style build(self, ctx) that assembles programmatically with the ctx.ui builders at open time and becomes the assembly when present, class-var prototypes are materialised first so self.<element> works inside it, and the old raw-Qt build() hook and the ui = exclusivity stay removed; wiring is decorator-only in two same-shaped forms - @button.clicked on the class-var binding for declared components and @tree.<kind>("<id>").<signal> for widgets inside the tree - each registering the wire on the defining surface class automatically and injecting the typed event the signal declares (for example Button.Clicked) into a declared handler parameter on every emission, with the annotation checked against that declared event type while a handler that declares no event parameter runs bare; the old element-wiring module-level @on is removed in both its marker and string spellings while the name returns for event subscription; an unknown binding, element id or signal fails when the surface class is defined; the global ON_SIGNALS allowlist and QT_CHANGED/QT_SIGNALS first-match probing are removed.
- [x] #10 Algorithms are authored as plain functions under a standalone @algorithm decorator whose first parameter is AlgorithmContext, whose second parameter is a single input Schema subclass, and whose return type is a required output Schema subclass - a missing result type is refused - with id and title derived from the function name when omitted and group= naming the toolbox group; each Schema field maps to a host parameter with the field name and the field type carrying the QGIS conversion and validation the marker aliases did; providers are assembled like the application, Provider(id=, title=, algorithms=[...]) replacing @provider.algorithm and providers=[...] on the application replacing app.add_provider, with context-parameter, field-mapping and unique-id validation performed atomically at construction; invoke(function, ctx, input) runs with a fresh AlgorithmContext per invocation and toolbox ids stay provider:function; examples, the scaffold and guides migrate from @provider.algorithm.
- [x] #11 @tool is dropped from the authoring surface: the decorator, start(), declared_tools(cls) scanning and the tool entries in describe are removed, there is no tools=[...] list or captures= vocabulary, decision-54 point 3 is superseded for the capture declaration while the canvas service operations stand, examples and the scaffold lose their tool code, and a plugin that needs a draw interaction uses the canvas capture operation directly.
- [x] #12 Every action owns an auto-derived trigger event whose id derives from the action id; a placement click dispatches the trigger through the bus instead of calling the function directly, the action is implicitly subscribed to its own trigger so the dispatcher is the single execution path for placement, declared @on subscriptions and programmatic emits, emitting the trigger from a page, console or test invokes the action the same way, the trigger carries no payload so an action with placement declares its event parameter optional while an action without placement keeps it required, an action that calls ctx.ui.show opens the window on any trigger, and the auto-derived triggers appear in describe() and the plugin description like any other event.
- [x] #13 Schema is the unified contract base: event payloads, algorithm inputs and outputs, and jobs are Schema subclasses declared as classes of typed fields; the GIS field types convert and validate QGIS-related values into host parameters in place of the per-parameter marker aliases; existing contract models migrate onto Schema; the description and the generated TypeScript contracts are read from the Schema class rather than inferred from N parameters; decision-22 strict-request and extensible-result rules apply to Schema contracts; job submission passes the input schema instance instead of keyword arguments; and examples, the scaffold and the test suite migrate.
- [x] #14 ctx.processing.run(id, params) is the raw escape hatch over any registered host algorithm with dict inputs and owned outputs under decision-64 run semantics; qgis-sdk generate algorithms <path> writes the host registry algorithms as Schema-typed wrapper functions taking (ctx, input) and returning an output Schema, each calling ctx.processing.run internally and mapping Schema fields to Processing parameters and results back; the generated module is checked in and drift-checked like bridge generate; authors import and call wrappers directly inside their own algorithms; the wrappers run offscreen against the fake and the native host; and decision-64 TypedDict and TypeScript emission stays.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
AC13 scope line: `NetworkRequest` stays a dataclass - out of AC13 by the owner's
call. The same line keeps the decision-64 generated request classes
(`native.Buffer`, ...), the export and value records (`VectorExport`,
`RasterExport`, `RasterStatistics`, ...), `RunResult` and the service models
(connections, features, files) on their own `to_wire`/`from_wire` spellings;
they are not part of the Schema contract system. In: `BufferRequest`,
`CentroidRequest` and the seven layer descriptions, plus the event payloads,
algorithm inputs/outputs and job contracts the earlier ACs landed.

decision-22 application reviewed for AC13: requests are strict (Schema
construction refuses missing and unknown fields, `check_arguments` refuses
wrong-typed values without coercion, `input_refusal` validates with
`additionalProperties: false`, the TS client validates requests strictly);
results are extensible (`output_refusal` and the TS client validate results
with `allow_unknown` while required fields and types still fail); integer
schemas carry the +/-9007199254740991 bounds. The description and the
generated TypeScript read the Schema classes (`resolved_schema_fields` for
algorithm and job inputs, `LAYER_INFO_SCHEMAS` for the layer descriptions)
and the regenerated clients and contract fingerprint stay byte-identical.

Docs: the Next-minor migration notes gained the jobs and contract-models rows
as table rows (prose-neutral), and the scoped-jobs page prose was trimmed back
under its ratchet allowance (2086) after the `delay(input=...)` rewrite.

AC14 (#14): the escape hatch is `Processing.run(id, params=None) -> RunResult`
on the protocol, `NativeProcessing.run` delegating to the toolbox's algorithms,
`FakeProcessing.run` refusing by name unless built with `algorithms=` (its
delegator), and a `processing` capability on PluginContext/JobContext/
AlgorithmContext/AlgorithmServices that `register_provider(..., processing=)`
wires to the bridge; `_run_context` passes it when the context has one. The
emitter is `processing/codegen/_wrappers` (`_blocks` + `_render`): per
algorithm a `<Name>Input(Schema)` with GIS field types where one names the kind
(`LayerInput`, `Metres`, `Destination`, ...) and value types elsewhere, a
`<Name>Output(Schema)` typed with the run's answers, module-level
`_<NAME>_PARAMS`/`_OUTPUTS` QGIS-name-to-field maps, and
`def <provider>_<name>(ctx, input) -> output` that drops `None` fields
(`TypedRun.params()` semantics), calls `ctx.processing.run` and reads outputs
back with `result[name]`. Files chunk like the provider modules (`__init__.py`
+ `_<n>.py` under 300 lines, sorted `__all__`, ruff-format byte-stable).
`qgis-sdk generate algorithms <path>` (new `generate` typer group) takes the
algorithms package directory plus `--catalogue/--provider/--check/--qgis-prefix`
and writes or drift-checks it; `check_generated` gained that check as its third
step over `examples/simple/simple/generated/algorithms` against the committed
catalogue, provider `native` (the example runs `native:centroids`; the command
without `--provider` renders every provider). The example's `centroid_layer`
now calls `native_centroids(ctx, NativeCentroidsInput(...))` and its conftest
hands the fake context `processing=FakeProcessing(scope, algorithms=...)`;
`api/python.json` regenerates (same 636 names, five new CLI entries).
<!-- SECTION:NOTES:END -->
