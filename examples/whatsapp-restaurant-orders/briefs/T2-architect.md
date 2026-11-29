[role card: roles/architect.md body, verbatim]
ROLE: architect  TASK: T2
GOAL: Simplest system that ships v1: WhatsApp orders + escalating confirmation (WA button -> IVR call).
INPUT: idea-verdict.md (GO, sector: small Indian restaurants; condition: calls only as escalation). Environment: Python 3.13 stdlib only, no pip.
DO: components, data flow, stack with reasons, entities for DB engineer, API list for developer, left-out list; flag DPDP Act / TRAI / Meta rules.
DON'T: write code or schema SQL.
RETURN: architecture.md (<=1 page) + 3 lines.
