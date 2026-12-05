Feature: Flat application registration
  The application takes its declarations explicitly in one constructor list.
  The bare action decorator only attaches metadata; nothing registers until
  the application is constructed with it.

  Scenario: A constructor-listed action function becomes a described action
    Given a plain function carrying a bare action declaration
    When an application is constructed with that action in its actions list
    Then the application describes one action
    And the action id is the function name
    And the action title reads as a sentence

  Scenario: A duplicated action id rejects the whole list
    Given a plain function carrying a bare action declaration
    And another action function declaring the same id
    When an application is constructed with both in its actions list
    Then the construction is refused with a duplicate id message
    And a later construction with the first action alone succeeds

  Scenario: Two applications stay isolated from each other
    Given a plain function carrying a bare action declaration
    And a second action function with a different name
    When two applications are each constructed with one of them
    Then each application describes only its own action

  Scenario: A constructor-listed provider joins the application
    Given a processing provider with an id and a title
    When an application is constructed with that provider in its providers list
    Then the application exposes that provider

  Scenario: The application exposes no sub-app composition
    Given an application instance
    When the application is inspected for composition methods
    Then it has no include method

  Scenario: An event class carries its declaration as a contract
    Given a payload Schema subclass
    When the class is decorated as an event
    Then it carries event metadata with an id derived from its name

  Scenario: Events stay contracts and never enter the constructor
    Given a payload Schema subclass decorated as an event
    When an application is constructed with that class in an events list
    Then the construction is refused
