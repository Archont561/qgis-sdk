Feature: A job is a contract: one Schema input in, one result out
  The @job decorator keeps its own name while its function takes the
  (ctx, input: Schema) -> Schema shape shared with algorithms. The
  submitted fields arrive at the body as an input instance, describe
  reads both schemas off the contract classes, and any other shape
  fails at declaration. Registration and submission stay with TASK-172.

  Scenario: The body receives the submitted fields as an input instance
    Given a job service with a job taking a Schema input
    When the job is submitted with the input's fields
    Then the body ran with an input instance reading its fields

  Scenario: Describe reads the schemas off the contract classes
    Given a job taking a Schema input and returning a Schema result
    When the job is described
    Then the description's input schema matches the input contract
    And the description's result schema matches the result contract

  Scenario: A keyword-input job fails at declaration
    When a job with keyword inputs is declared
    Then the declaration is refused naming the Schema input

  Scenario: A job without an input parameter fails at declaration
    When a job with no input parameter is declared
    Then the declaration is refused naming the Schema input

  Scenario: A non-Schema input fails at declaration
    When a job taking a plain class input is declared
    Then the declaration is refused naming Schema
