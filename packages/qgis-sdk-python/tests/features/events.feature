Feature: Events are declared contracts that actions subscribe to and emit
  An event class carries an id and a payload Schema subclass. Actions stack
  an on-decorator naming the event class on their action declaration, and
  ctx.emit delivers the instance to every subscribed action in declaration
  order, attempting each subscriber even when one fails. Event contracts
  reach the description through those subscriptions only.

  Scenario: An event class declares its id and payload schema
    Given a payload Schema subclass carrying a field
    When the class is decorated as an event
    Then it carries event metadata with an id derived from its name
    And an instance built with that field reads it directly

  Scenario: A non-Schema class cannot be an event
    When a plain class is decorated as an event
    Then the declaration is refused naming Schema

  Scenario: Emitting delivers the instance to a subscribed action
    Given a running application whose action subscribes to an event
    When the context emits an event instance
    Then the subscriber received that instance
    And the instance's field reads directly

  Scenario: An action without an event parameter runs bare
    Given a running application whose bare action subscribes to an event
    When the context emits an event instance
    Then the bare subscriber ran

  Scenario: A mismatched event annotation fails at construction
    Given an action subscribing to one event with a parameter annotated another
    When the application is constructed with that action
    Then the construction is refused naming the mismatch

  Scenario: Emitting takes only instances of declared events
    Given a running application
    When the context emits a plain object
    Then the emit is refused naming the event contract

  Scenario: A failing subscriber does not strand the ones after it
    Given a running application whose first subscriber fails with an interrupt
    When the context emits an event instance
    Then the later subscriber still ran in declaration order
    And the interruption propagated

  Scenario: Repeated dispatch runs the subscribers again
    Given a running application whose action subscribes to an event
    When the context emits an event instance twice
    Then the subscriber received two instances

  Scenario: Event contracts reach describe through subscriptions only
    Given an application whose action subscribes to one event and ignores another
    When the application is described
    Then the description carries the subscribed event's payload schema
    And the unsubscribed event is absent

  Scenario: A subscription must name a declared event
    When an action stacks a subscription on a plain class
    Then the declaration is refused naming the event decorator
