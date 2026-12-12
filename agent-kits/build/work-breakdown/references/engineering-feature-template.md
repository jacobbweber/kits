# [Engineering Feature Name]

[One or two sentences: the capability to build and the outcome it supports.]

**Status:** [Draft / in progress / implemented]. **Product context:** [Link or short description].

This overview maps one engineering capability to the technical work needed to deliver it. Use the
headings that fit. Mark decisions as proposed until the right people confirm them.

## Goal

- [State the observable capability and its important boundaries.]
- [State who or what uses it.]

## Reference implementations

| Concern | Reference | What it shows |
| --- | --- | --- |
| [Concern] | [Existing code or documentation link] | [Relevant pattern and its limits] |

Use verified references. Do not assume an existing implementation is automatically appropriate.

## End-to-end flow

```text
[Trigger]
  -> [Existing or proposed pieces and their responsibilities]
  -> [Observable result]
```

Label proposed steps and leave unknown steps open. Do not invent a component to complete the flow.

## Tickets

| Ticket | Purpose | Depends on |
| --- | --- | --- |
| [Ticket link or draft name] | [Focused piece and what it enables] | [Actual prerequisites, or none] |

Use [technical tickets](./technical-ticket-template.md) for buildable pieces and
[spikes](./spike-template.md) for blocking questions. Technical pieces may be independently
verifiable without being user-facing. Do not force a split with no meaningful purpose.

## Proposed design decisions

| Decision | Proposal or confirmed choice | Why / evidence | Status |
| --- | --- | --- | --- |
| [Decision] | [Choice] | [Evidence or reason] | [Proposed / confirmed / unknown] |

## Open questions

- [Question, why it matters, and who can answer it.]

## Definition of done

- [Observable feature outcome.]
- [Relevant verification and safety requirements.]
- [Documentation or operational readiness, if needed.]

Revise the map as evidence arrives. A later ticket does not need a detailed design before its
prerequisites and decisions are understood.
