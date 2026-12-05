---
title: Migrating a raw PyQGIS plugin
kind: how-to
description: Take a plugin written directly against iface, QgsProject and QgsProcessingProvider and move it onto the SDK's declarations - about an hour for a medium plugin.
---

This page is for a plugin with no framework at all: a `classFactory`, an `initGui`
that builds `QAction`s, handlers that read `QgsProject.instance()`, and a
`QgsProcessingProvider` subclass. The SDK does not take that code away; it takes
the plumbing around it.

## What maps to what

| Raw PyQGIS | SDK equivalent |
| :-- | :-- |
| `classFactory(iface)` returning a `QgisPlugin` | `QgisSdkPlugin(id=..., title=...)` in `<name>/plugin.py`; `qgis-sdk build` generates the entry point |
| `initGui` / `unload` | `@app.surface`, `@toolbar`, `@menu`, `@shortcut`; teardown through `ctx.scope` |
| `QAction` created and `connect`ed by hand | `@app.action(id=..., title=...)` |
| `iface.messageBar().pushMessage(...)` | `ctx.notifications.warning(...)`, `ctx.notifications.success(...)` |
| `QgsProject.instance()` and its layer registry | `ctx.project`, `ctx.layers` |
| `QgsProcessingProvider` subclass with `loadAlgorithms`, and `QgsProcessingAlgorithm` subclasses | `Provider(id=..., title=..., algorithms=[...])` over plain functions under `@algorithm` |
| `iface.activeLayer()` | the layer id an action takes as an input |
| `metadata.txt` written and versioned by hand | rendered from the declaration at build time |
| `QgsApplication` stubs in your tests | `qgis-sdk test`, whose fakes come with the kit |

## Step by step

1. Scaffold beside the old plugin and keep both working while you port:

   ```sh
   qgis-sdk new field_tools --title "Field tools" --no-input
   cd field_tools
   ```

2. Move the plugin class into a declaration, keeping the id it already has, so
   an installed copy keeps its settings:

   ```python
   from qgis_sdk import QgisSdkPlugin

   app = QgisSdkPlugin(id="field_tools", title="Field tools")
   ```

3. Turn each `QAction` handler into an action. The layer becomes an input
   instead of a lookup, so the handler works the same in a test:

   ```python
   @app.action(id="buffer", title="Buffer")
   def buffer(ctx: PluginContext, layer_id: str, distance_metres: float) -> VectorLayerInfo:
       ...
   ```

4. Swap the message bar and the project singleton for the context services:

   ```python
   # before
   iface.messageBar().pushWarning("Field tools", f"buffer failed: {error}")
   layer = QgsProject.instance().mapLayer(layer_id)

   # after
   ctx.notifications.warning(f"buffer failed: {error}")
   layer = ctx.layers.layer(layer_id)
   ```

5. Move the Processing algorithms from class methods to decorated functions
   (decision-87); `describe_algorithm` and the Processing description come from
   the Schemas and the docstring:

   ```python
   from qgis_sdk.algorithms import algorithm
   from qgis_sdk.declarations import Schema
   from qgis_sdk.providers import Provider

   class BufferGridInput(Schema):
       layer_id: str
       spacing: float

   class BufferGridOutput(Schema):
       layer: VectorLayerInfo

   @algorithm(id="buffer_grid", title="Buffer to grid")
   def buffer_grid(ctx: AlgorithmContext, input: BufferGridInput) -> BufferGridOutput:
       """Buffer a layer and snap the result to a grid."""

   provider = Provider(
       id="field_tools", title="Field tools", algorithms=[buffer_grid]
   )
   ```

6. Run the gates, then delete the hand-written `metadata.txt`, the `QAction`
   wiring and the test stubs:

   ```sh
   qgis-sdk check
   qgis-sdk test
   qgis-sdk dev
   qgis-sdk build       # dist/field_tools-<version>.zip
   ```

## What you lose, what you gain

Moving onto declarations is a trade, and it is worth knowing which side of it
you are choosing before the port rather than after.

| You lose | You gain |
| :-- | :-- |
| `iface` breadth. A handler no longer reaches the whole `QgisInterface`; it gets the services the context carries, and the rest stays behind `ctx.desktop.iface` one call at a time. | Fakes for every service. The same handler runs in a test without QGIS, because the services are Protocols with `qgis_sdk.testing` implementations. |
| Arbitrary Qt widgets as the primary interface. A window is a `Dialog`/`Dock` over catalogue components or a `.ui` file, so a bespoke widget tree is a `Custom` inside that structure. | Grants and a generated page. A web view reaches exactly the host operations its grants name, and the client is generated from the declarations rather than hand-written. |
| Hand-written lifecycle. `initGui`/`unload`, `QAction` plumbing and `metadata.txt` stop being yours: `host()` binds `classFactory` and `build` renders the metadata. | One description of the plugin. `describe(app)` feeds `check`, `build`, the bridge schema, `dev` reload and the agent tool surface from the same declarations. |
| The direct `QgsApplication` loop. Long work goes through `@job`, whose body gets a worker context - no widgets, no `iface`. | Cancellation, progress and a queue that behave the same on Desktop, in an app window and in a test. |

What does *not* change: the plugin's id and its code. The id stays so an
installed copy keeps its settings, and everything below the declarations is
still ordinary PyQGIS reached through the exits described in
[going deeper](/python/going-deeper-where-this-contract-stops/).

## Before and after

```python
# before: __init__.py, one module doing everything
class FieldTools:
    def __init__(self, iface):
        self.iface = iface

    def initGui(self):
        self.action = QAction("Buffer", self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)

    def run(self):
        layer = self.iface.activeLayer()
        if layer is None:
            self.iface.messageBar().pushWarning("Field tools", "select a layer")
            return
        QgsProject.instance().addMapLayer(self._buffer(layer))
```

```python
# after: field_tools/plugin.py, and the toolbar entry is a decorator
app = QgisSdkPlugin(id="field_tools", title="Field tools")

@toolbar(icon="buffer.svg", text="Buffer")
@app.action(id="buffer", title="Buffer")
def buffer(ctx: PluginContext, layer_id: str, distance_metres: float) -> VectorLayerInfo:
    output = LocalGisWorkflow(ctx).buffer(layer_id, distance_metres)
    ctx.notifications.success(f"Buffered into {output.name}")
    return output
```

## Gotchas

- `iface` is never serialised; a handler that needs the host reads `ctx`. That
  is what keeps it testable from source.
- An action that takes inputs cannot run from a toolbar button - give it a
  surface, or `check` reports `UI003`.
- `metadata.txt` becomes build output; a `hasProcessingProvider` line is
  derived from whether the app declares providers.
- A QGIS built without Server refuses the `server` host by name (`HOST003`), so
  a Desktop-only plugin does not silently grow a broken server path.

## Where next

- [Declarations](/python/declarations/) - hosts, bindings and the manifest keys.
- [Processing algorithms and safe outputs](/python/processing-algorithms-and-safe-outputs/) -
  the provider model.
- [Testing a plugin](/guides/test-a-plugin/) - the fakes the pure tests use.
