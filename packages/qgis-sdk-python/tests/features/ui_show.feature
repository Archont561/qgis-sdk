Feature: ctx.ui.show is the one opener over imported surfaces and built trees
  Surfaces are standalone Dialog/Dock classes the constructor never lists.
  An action opens one with ctx.ui.show, which instantiates the declared
  assembly at open and answers the instance, and show windows a built tree
  as an ephemeral window. The add_surface method and the action-on-a-surface
  class forms are gone from the authoring surface.

  Scenario: Opening a surface through ctx.ui.show answers its instance
    Given an application declaring a surface with the surface decorator
    And a context whose UI service is that application's fake
    When the context opens the surface through ctx.ui.show
    Then the fake recorded the opening of that surface
    And the answer names that surface

  Scenario: Showing a built tree opens an ephemeral window
    Given a context whose UI service is a fake without an application
    When the context shows a built tree through ctx.ui.show
    Then the fake recorded an ephemeral window

  Scenario: A surface class cannot be an action
    When the author registers a Dialog class as an action
    Then the registration is refused naming a function

  Scenario: The constructor takes no surfaces list
    When an application is constructed with a surfaces parameter
    Then the construction is refused

  Scenario: The application has no add_surface method
    When the authoring surface is asked for add_surface
    Then the request is refused as missing
