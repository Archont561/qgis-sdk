Feature: Placement is standalone metadata the application resolves at construction
  The menu, toolbar and shortcut decorators decorate an action function with
  metadata only. The constructor walks its explicitly listed actions and
  builds one renderable entry per placed action; decoration itself never
  touches Qt, and the action registry takes no placement parameters.

  Scenario: A placed action resolves into a renderable entry
    Given an action carrying menu, toolbar and shortcut declarations
    When an application is constructed with that action in its actions list
    Then the application exposes one placed action
    And the placed action carries its menu path, toolbar button and key sequence

  Scenario: A second menu place repeats on the same placed entry
    Given an action carrying two menu declarations
    When an application is constructed with that action in its actions list
    Then the placed action carries both menu paths

  Scenario: Decorating a placement creates no QAction
    Given a bomb wired as the QAction factory
    When an action is decorated with menu, toolbar and shortcut declarations
    Then the QAction factory was never called

  Scenario: The action registry takes no placement parameters
    When an application registers an action with a menu parameter
    Then the registration is refused

  Scenario: Placement on an unlisted function is refused at construction
    Given a generated module declaring an application and an orphan placed function
    When the module is imported
    Then the import is refused naming the function

  Scenario: Placement on a surface is refused when the application takes it
    Given a surface class carrying a menu declaration
    When the application registers that surface
    Then the registration is refused naming the surface

  Scenario: A placement click dispatches the trigger through the bus
    Given a running application with a placed action and a trigger subscriber
    When the host clicks the placed action's entry
    Then the placed action ran
    And the trigger subscriber observed the dispatch

  Scenario: An action that opens a window opens it on any trigger
    Given a running application whose placed action opens a window through ctx.ui
    When the host clicks the placed action's entry
    Then the window opened once
    When the action's trigger is emitted directly
    Then the window opened twice
