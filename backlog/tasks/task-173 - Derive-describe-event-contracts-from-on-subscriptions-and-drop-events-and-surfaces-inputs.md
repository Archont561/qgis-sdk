---
id: TASK-173
title: >-
  Derive describe event contracts from on-subscriptions and drop events and
  surfaces inputs
status: To Do
assignee: []
created_date: '2026-12-04T15:15:11Z'
labels: []
dependencies:
  - TASK-171
references:
  - decision-87
  - decision-2
  - decision-43
priority: high
type: feature
ordinal: 173000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Implements decision-87 nineteenth and twentieth refinements on the description contract: with the constructor carrying only actions and providers, describe derives event contracts (id and payload Schema) from the @on subscriptions of registered actions and the auto-derived triggers, payload schemas read off the classes; events nobody subscribes to are not described; surfaces are absent as imported classes; the generated TypeScript and schema contracts and HOST_FINGERPRINT regenerate in the same change (decision-2, decision-26, decision-43); the page can emit exactly the events the plugin subscribes to; page observation of plugin-emitted events stays out of scope per the decision pin. Builds on TASK-171.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 describe lists each event contract - id and payload Schema - derived from the @on subscriptions of registered actions and their auto-derived triggers, with payload schemas read off the classes, no events or surfaces constructor inputs, and no module scanning.
- [ ] #2 Events with no subscribers are not described, the page can emit exactly the subscribed set, and page observation of plugin-emitted events stays out of scope per the decision-87 pin.
- [ ] #3 The generated TypeScript and schema contracts and HOST_FINGERPRINT regenerate in the same change with drift checks like bridge generate, and the bridge manifest stays equivalent or is versioned explicitly per decision-26 and decision-28.
- [ ] #4 describe_plugin and the snapshot tooling migrate with fixtures updated in the same change, and a fixture plugin proves subscription-derived events round-trip through the wire offscreen.
<!-- AC:END -->
