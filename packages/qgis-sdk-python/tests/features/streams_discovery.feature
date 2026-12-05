Feature: Streams are discovered from generator actions
  An @action whose function is a generator or an async iterator is
  registered as a stream: the event kinds and payload types are read
  statically off the yields through type hints, and the exported
  manifest equals what @stream(events=...) declares. A contract that
  cannot be inferred fails loudly at declaration.

  Scenario: A generator action is discovered as a stream
    Given an application whose action is a generator yielding a payload class
    When the application is described
    Then the description lists the generator as a stream
    And the stream's data payload schema matches the payload class

  Scenario: The discovered manifest equals what @stream declares
    Given an application pair whose generator and @stream declare one contract
    When both applications are described
    Then their stream descriptions are equal

  Scenario: A kinded yield carries its own event kind
    Given an application whose action yields a kinded payload mapping
    When the application is described
    Then the stream advertises the kinded payload beside data

  Scenario: An async iterator action is discovered as a stream
    Given an application whose action is an async iterator
    When the application is described
    Then the description lists the generator as a stream

  Scenario: A plain action stays an action
    Given an application whose action returns a plain value
    When the application is described
    Then the description lists the action among the actions

  Scenario: A yield without an inferable payload fails at declaration
    When a generator action yielding a bare name is declared
    Then the declaration is refused naming the inference

  Scenario: A kinded yield with an unknown kind fails at declaration
    When a generator action yielding an unknown event kind is declared
    Then the declaration is refused naming the event kinds

  Scenario: A payload type the wire cannot carry fails at declaration
    When a generator action yielding an unsupported payload is declared
    Then the declaration is refused naming the payload
