Feature: Component signals (TASK-171 AC7)
  Components emit their default signals natively with typed payloads, the
  element decorator attaches handlers at its roots, and component action
  triggers are gone: UI never triggers actions directly, a handler bridges
  to the event bus with ctx.emit, and the bus carries only @event classes.

  Scenario: a Button carries a clicked signal with a typed payload
    Given a surface holding a Button named "run"
    When the test clicks the live Button
    Then the handler received one Button.Clicked payload
    And the payload carries the button name

  Scenario: an input carries a changed signal with a typed payload
    Given a surface holding a Number input named "count"
    When the test sets the input's value to 4
    Then the handler received one Changed payload
    And the payload carries the name "count" and the value 4

  Scenario: a component takes no emits parameter
    When the test builds Button("run", emits=[])
    Then construction refused it with TypeError

  Scenario: a press with no handler reaches no plugin event
    Given a plugin that records every event it dispatches
    When a handler-less Button is clicked
    Then the plugin recorded no event

  Scenario: the bus refuses a component payload
    Given a running plugin
    When ctx.emit is given a Button.Clicked instance
    Then the emit is refused as not a declared event

  Scenario: a class-var handler attaches through the element decorator
    Given a surface class declaring
      """
      pressed = []

      export = Button("export")

      @export.clicked
      def exported(self, event):
          self.pressed.append(event)
      """
    When the surface opens and the live export Button is clicked
    Then the handler recorded one Button.Clicked payload

  Scenario: a runtime handle attaches through the element decorator
    Given a surface holding a Button named "run"
    When a nested handler decorates the live handle with @btn.clicked
    And the live Button is clicked
    Then the nested handler recorded one Button.Clicked payload

  Scenario: a handler bridges to the bus with ctx.emit
    Given a plugin declares
      """
      @event
      class RunRequested(Schema):
          source: str

      @on(RunRequested)
      @action(id="bridge.ping", title="Ping")
      def ping(ctx: PluginContext, event: RunRequested) -> None:
          received.append(event)
      """
    And the plugin's surface holds a Button whose decorated handler emits RunRequested
    When the plugin opens its surface and the Button is clicked
    Then the action received one RunRequested with the source "run"

  Scenario: a run button no longer exists
    When the test imports RunButton from qgis_sdk.ui
    Then the import fails

  Scenario: a form carries no action trigger
    When the test inspects the Form API
    Then Form exposes no submit, no for_action and no action_id
