# Backlog: <ProjectName>

## Feature Slice Order (Risk-Ordered)
<!-- Purpose: Order features from lowest risk (read-only discovery) to highest risk (irreversible writes/deletes). -->
| ID | Feature | Risk Profile | Order | Rationale |
| :--- | :--- | :--- | :--- | :--- |
| `F01` | `<Read-Only Feature>` | Read-only | 1st | Proves real vendor data shapes and auth with zero mutation risk. |
| `F02` | `<Create / Write Feature>` | Write | 2nd | First state mutation using validated contracts from `F01`. |
| `F03` | `<Delete / Destructive Feature>` | Irreversible | 3rd | Highest blast radius; relies on safety gates proven in `F01`–`F02`. |

## Core Use Cases
<!-- Purpose: Concrete actor-to-outcome scenarios showing how features solve real operator workflows. -->
| ID | Actor & Goal | Feature | Trigger / Input | Expected Outcome |
| :--- | :--- | :--- | :--- | :--- |
| `UC-01` | `<Actor + goal>` | `F01` | `<Input>` | `<Observable result>` |

## Locked Global Product Rules
<!-- Purpose: Cross-feature business thresholds, naming formats, or taxonomies shared by multiple features. -->
| Rule / Decision | Locked Value | Date |
| :--- | :--- | :--- |
| `<Global threshold or taxonomy>` | `<Exact value>` | `<YYYY-MM-DD>` |
