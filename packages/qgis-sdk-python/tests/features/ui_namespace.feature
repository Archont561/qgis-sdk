Feature: ctx.ui is the runtime builder; UI is authored only as classes
  There is no @ui decorator and no node functions and no injected bare ui
  name: an action body assembles with ctx.ui.button, ctx.ui.row and
  ctx.ui.columns and opens the tree with ctx.ui.show. A handle the builder
  answers wires through the same signal decorators with the typed-event
  rules, its handler bridges to the bus with ctx.emit, and an action's
  return answers the caller - a plain value, or a surface class handed
  back - instead of opening anything; an async iterator streams, which
  discovery already pins.

  Scenario: there is no ui decorator and no node functions
    When the test imports the ui decorator and the node functions from qgis_sdk.ui
    Then the import fails

  Scenario: an action body gets no injected bare ui name
    Given a running application that assembles through ctx.ui
    When the test calls the "probe.bare" action
    Then the call fails with NameError
    And no window was opened

  Scenario: an action assembles a row of handles and show records the tree
    Given a running application that assembles through ctx.ui
    When the test calls the "build.panel" action
    Then the call answers "panel"
    And the fake recorded a row of two buttons

  Scenario: a built handle wires its nested handler with the typed payload
    Given a running application that assembles through ctx.ui
    When the test calls the "build.panel" action
    And the test clicks the built handle named "export"
    Then the handler received one Button.Clicked payload named "export"

  Scenario: a built handle's handler bridges to the bus with ctx.emit
    Given a running application that assembles through ctx.ui
    When the test calls the "build.panel" action
    And the test clicks the built handle named "export"
    Then the subscriber received one ExportCancelled with the source "export"

  Scenario: a plain return answers the caller and opens nothing
    Given a running application that assembles through ctx.ui
    When the test calls the "answer.value" action
    Then the call answers 17
    And no window was opened

  Scenario: returning a surface class answers it without opening
    Given a running application that assembles through ctx.ui
    When the test calls the "answer.surface" action
    Then the call answers the surface class
    And no window was opened
