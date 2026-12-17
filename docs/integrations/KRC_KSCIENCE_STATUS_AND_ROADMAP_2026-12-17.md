# K_Science / K_Sentinel / KRC integration

Status date: 2026-12-17. Scope: engineering integration only.

## Goal

A persistent private channel: K_Science submits a research request, K_Sentinel transports it, KRC presents an executor profile for approval and returns a full report, and K_Science stores and opens the report by request ID. No SSH or separate transport approval per routine request. Scientific acceptance is a separate activity.

## Verified work

- A controlled synthetic staging exchange completed after an explicit executor profile decision. The project client verified the returned report. The test did not exercise real providers or establish scientific acceptance.
- Offline testing covered process interruption after report storage, recovery without another producer call, and cancellation without execution. The recovery candidate is not merged, deployed or enabled. The one-shot synthetic executor was used for live acceptance, not the intended routine KRC operator interface.

## KRC implementation plan

- Wire the persistent request ledger, private result custody and recovery into a dedicated default-off worker. A missing, ambiguous, damaged or expired artifact must fail closed; recovery must never be a new research trigger.
- Integrate a visible profile and executor decision with the intended KRC interface. Transport must never approve a profile or trigger execution.
- Return the full report only to its bound project/request, including source provenance, Critic outcome and limitations. Keep free-only and no-send constraints for the bounded pilot.

## Shared roadmap and release gates

| Gate | Lead | Exit criteria |
| --- | --- | --- |
| Package private staging, disabled by default | All three projects | Pin reviewed source and the intended workflow; record state paths, credentials ownership, backup and rollback. No new public listener. |
| Accept persistent staging | K_Sentinel + KRC + K_Science | Two distinct requests without per-request SSH; profile visible in the intended KRC operator interface; no work without approval; cancellation stops execution; duplicate delivery and lost acknowledgments do not run research twice; restart restores a committed report; full content remains readable after the job ends; old routes and rollback verified. |
| Bounded pilot | KRC + K_Science | Separately authorized real request; free sources only, no third-party sends; verify delivery, state history and recovery. Scientific acceptance remains separate. |
| Routine operation | Owner + all three projects | Approve activation only after pilot acceptance; document health checks, retention, access review and rollback. |

No service change, activation, deployment or workflow dispatch is part of this documentation update.

## Offline recovery follow-up

An isolated integration rehearsal passed with two distinct synthetic
requests. A committed report was recovered after a simulated interruption
without running its producer again; a separate request completed
independently. This does not demonstrate live service restart recovery,
production deployment or scientific acceptance.

## Operator decision follow-up

An offline terminal candidate displays the exact profile before accepting
one explicit decision. Offline checks covered approval, cancellation,
leaving the profile pending, and reading a recorded decision without
prompting again. A combined rehearsal recovered one committed synthetic
report without a second producer call. No live operator interface,
deployment or scientific acceptance is claimed.
