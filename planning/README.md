# Legal Spatial Envelope Planning

This folder contains planning artifacts for a parcel-level legal building
envelope system.

## Current Local Assets

- Converter and app repository:
  - `graphify-legal-wiki/`
- Statute source corpus:
  - `graphify-legal-wiki/data/legalize-kr/`
- Precedent source corpus:
  - `graphify-legal-wiki/data/precedent-kr/`
- Ordinance source corpus:
  - `graphify-legal-wiki/data/ordinance-kr/`
- Generated statute graph:
  - `graphify-legal-wiki/data/legalize-kr/graphify-out/`
- Generated precedent graph:
  - `graphify-legal-wiki/data/precedent-kr/graphify-out/`

## Planning Documents

1. `01-scope-and-mvp.md`
   - MVP boundary, exclusions, first implementation order, validation set.
2. `02-system-architecture.md`
   - Component boundaries for RAG, rule engine, GIS engine, inference layers, and viewer.
3. `03-data-schema.md`
   - Data item tables for law, ordinance, precedent, parcels, zoning, rules, massing, and validation.
4. `04-rule-conversion-and-inference.md`
   - How legal text becomes computable spatial rules, and where spatial-temporal, qualitative, and case-based reasoning fit.
5. `05-research-and-risk.md`
   - Research value, risk register, and final deliverables.

## Standing Design Position

The system must not output final legal determinations. It should output
review candidates with source evidence, calculation logs, uncertainty flags,
and human-review triggers.

Abductive reasoning is deferred. The current planning direction uses:

- spatial-temporal reasoning to select valid rules and layers for a parcel and
  reference date;
- qualitative reasoning to classify uncertain spatial states such as frontage,
  overlap, adjacency, and review-needed conditions;
- case-based reasoning only as a post-calculation sidecar for similar examples,
  not as a rule override.
