---
id: TASK-174
title: >-
  Provide scope-owned Qt signal connection and periodic timer helpers
status: To Do
assignee: []
created_date: '2026-12-14T09:04:09Z'
updated_date: '2026-12-14 09:04'
labels: []
references:
  - 'https://github.com/Archont561/qgis-sdk/issues/242'
  - decision-15
  - decision-21
priority: medium
type: feature
ordinal: 174000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Implements GitHub issue #242: authors can register cleanup with
`ResourceScope.on_close`, and `@on` already owns connections for declarative
surface widgets, but native host observations and periodic refreshes still
need bespoke setup and teardown - the view stream pump in
`adapters/surfaces/_entries.py` is the in-tree example of a hand-rolled
`QTimer` plus `scope.on_close(self._stop)`. The task provides public,
host-appropriate helpers for connecting a native Qt signal and starting a
periodic timer under an explicit scope: both stop or disconnect when the
scope closes, and a partial setup failure leaves no connection or timer
behind. The design must cover deleted Qt senders, duplicate/idempotent
cleanup, connection failures after partial attachment, the scope closing
during setup, and callback ownership. Qt-specific functionality stays outside
runtime-independent core APIs - `qgis_sdk.core` keeps no Qt dependency and
the pure-layer import guard keeps passing; the decision-15/21 scope lifecycle
itself is unchanged. Non-goals per the issue: the helpers do not replace
application-specific observation gating, in-flight callback synchronization,
or session finalization - those semantics stay explicit. Exact API and
placement are open to SDK design.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Two public, host-appropriate helpers exist under an explicit `ResourceScope`: one connecting a native Qt signal to a callback, one starting a periodic timer with a callback; both are reachable from plugin code as SDK API, stop or disconnect on scope closure, and live outside runtime-independent core APIs - `qgis_sdk.core` keeps no Qt dependency, the pure-layer import guard keeps passing, and the exact API and placement are recorded as SDK design.
- [ ] #2 Setup is failure-safe: registering on an already-closed scope refuses by name with `QgisSdkScopeClosedError`, a connection or timer that fails to attach leaves nothing behind, a scope closed mid-setup still ends with no live connection or running timer, and cleanup is idempotent - a repeated close or a disconnect of an already-dead connection neither raises nor double-frees.
- [ ] #3 Teardown survives Qt reality: a deleted sender (destroyed native object) does not crash cleanup, the helper holds the connection or timer for the scope's lifetime only and never runs a callback after the scope closed, and the helpers do not absorb application-specific observation gating, in-flight callback synchronization or session finalization - those stay explicit beside the helper.
- [ ] #4 Tests cover partial initialization, normal closure, repeated closure and native Qt object destruction against the offscreen host; the QGIS-free fake either stands in for the helpers or refuses them by name; guides or the scaffold show the pattern where an author would otherwise hand-roll `scope.on_close` teardown, and in-tree bespoke uses are reviewed, adopting the helper only where it does not replace explicit synchronization.
<!-- AC:END -->
