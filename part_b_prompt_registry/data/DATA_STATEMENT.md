# Data Handling Statement

**Source.** The use case comes from Org-X's incident and problem management process for a banking
client under a managed-services contract. No real ticket can leave the organisation, so every golden
case is a **synthetic re-creation**. Each one keeps the real ticket schema, the real priority matrix and
SLA targets (schedule 4 of the contract, figures preserved), the root-cause taxonomy (PM-07) and
realistic incident patterns, but uses invented content.

**Masking.** The client is shown only as `CLT-BNK` and the organisation as `Org-X`. Incident and change
numbers (`INC…`, `CHG…`), CMDB configuration item names, branch numbers, user identifiers (`USER_xxxx`),
vendor names and all timestamps are invented. No personal names, email addresses, phone numbers,
account numbers, PAN or Aadhaar numbers, IP addresses or financial amounts from real records appear in
the repository. The RCA schema enforces this for generated output (validator BR-R3 rejects emails, phone
numbers and IP addresses).

**Ground truth.** Extraction and classification labels were written by the student acting in the
incident-manager and problem-manager roles, following the Incident Intake SOP v3.2 and PM-07.
SLA labels are **computed** by `rules/sla_engine.py`, a direct implementation of the contract rules, so
they are deterministic and auditable. RCA references are assembled from authored key facts (5-whys,
root cause, actions). `data/build_golden.py` validates every expected output against its Pydantic
output schema; the build fails on any invalid case.

*Student: edit this statement to match your real organisation, your real review process (for example,
a peer review by a colleague or comparison with historical tickets), and any business rules you changed.*
