---
id: TASK-172
title: Make jobs contracts with function-reference submission and on-event queueing
status: To Do
assignee: []
created_date: '2026-12-04T15:15:11Z'
labels: []
dependencies:
  - TASK-171
references:
  - decision-87
  - decision-38
  - decision-65
priority: high
type: feature
ordinal: 172000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Implements decision-87 twentieth refinement: jobs stop being registered - @job stays a decorator but @app.job and ctx.jobs.<name> handles are removed - a job is an imported function submitted by reference with ctx.jobs.delay(function, input=SchemaInstance) under the declared id (decision-30), the worker resolving the callable by module, qualname and id while decision-65 owner-scoped named submission semantics stand; @on(EventClass) stacked on a job submits it on event arrival with the event instance as the submission input, type-checked against the input Schema at construction, never running the body inline; an action that must transform an event subscribes itself and calls delay explicitly. Builds on TASK-171 (Schema contracts) and supersedes decision-38 registration-era authoring.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 @job is standalone: there is no @app.job decorator method and no ctx.jobs.<name> handles; a job is an imported function and nothing registers it.
- [ ] #2 ctx.jobs.delay(function, input=SchemaInstance) submits by function reference; the queue key is the declared id derived from the name per decision-30; the worker resolves the callable by module, qualname and id and refuses a mismatch by name; decision-65 owner-scoped named submission semantics are preserved.
- [ ] #3 @on(EventClass) stacked on a job submits it when the event arrives, with the event instance as the submission input and its type checked against the input Schema at construction, and never runs the body inline - actions run, jobs queue; an action that must transform the event first subscribes itself and calls delay explicitly.
- [ ] #4 Job bodies stay directly callable in tests with a fake JobContext; the migration converts @app.job usages to imports plus delay(function, input) across examples, scaffold and guides; worker tests cover resolution failure, id collision and event-typed submission against the offscreen host.
<!-- AC:END -->
