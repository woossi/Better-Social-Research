# Scope And MVP

## Goal

Build a system that lets a user select a parcel or administrative area, finds
the relevant statutes, ordinances, and spatial planning constraints, generates
2D/3D legal building envelope candidates, and shows the source evidence and
uncertainty behind each result.

The first version is not a permit-decision system. It is a review-support
prototype for urban-planning research and early design feasibility checks.

## What Is Technically Possible

### Immediately Implementable

- Search statutes, ordinances, and precedents from the local source corpora.
- Use the generated legal and precedent graphs as an evidence navigation layer.
- Select a parcel polygon and overlay it with zoning and administrative layers.
- Compute clear numeric rules such as building coverage ratio, floor area ratio,
  simple height caps, basic setbacks, and parking counts when the rule is already
  structured.
- Generate a conservative 2D buildable area by shrinking or subtracting restricted
  areas from the parcel polygon.
- Extrude the 2D area into a simple 3D envelope.
- Produce a rule-by-rule report with source article, input data, calculation
  value, pass/fail/review-needed status, and data source.

### Requires Research And Development

- Turning free-form legal text into reliable computable rules.
- Linking national law delegation to local ordinances at article level.
- Parsing district-unit-plan documents, attached tables, and decision drawings.
- Automatically resolving ambiguous frontage, legal-road status, road width,
  sunlight plane, and exceptional relaxation rules.
- Generating multiple useful massing alternatives while preserving explainable
  rule checks.
- Using precedents as interpretation support without turning them into automatic
  rules.

### Difficult To Automate For Legal Or Administrative Reasons

- Final permit approval or final legality judgment.
- Committee review, discretionary relaxation, negotiated public contribution,
  and project-specific administrative interpretation.
- Conflicts between documents when the official source itself is ambiguous.
- Applying incomplete or stale GIS data as if it were authoritative.

## MVP Boundary

### Target

- Area: one Seoul district or one clearly bounded Seoul sample area.
- Zoning: start with either second-class general residential area or
  semi-residential area.
- Building use: start with either apartment housing or neighborhood living
  facility.
- Output: parcel selection, applicable rule table, 2D buildable area, 3D maximum
  envelope, and violation/review-needed report.

### MVP Rules To Keep

| Rule | Why It Stays |
| --- | --- |
| Zoning and administrative applicability | It selects the rule set. |
| Building coverage ratio | It sets the maximum horizontal footprint area. |
| Floor area ratio | It sets the maximum total gross floor area. |
| Height limit | It sets the basic vertical ceiling of the envelope. |
| Setback or road-front retreat | It turns abstract ratios into a real buildable area on the parcel. |

Parking may be included as a fifth output check when the building-use input is
simple enough. If it makes the MVP too wide, keep parking as a structured
report-only rule with manual inputs such as unit count or gross floor area.

### Explicitly Excluded From MVP

- Nationwide automatic legal interpretation.
- All zoning and district combinations.
- Final permit or legality determination.
- Abductive legal interpretation.
- Case-law or civil-petition generalization that changes calculation results.
- BIM-level floor plans, cores, evacuation, structure, MEP, or detailed parking
  layouts.
- Fully automatic real-time statute updates.
- Automatic application of exceptions, relaxations, committee-review outcomes,
  or special project agreements.

## Implementation Order

1. Fix the reference date, target district, target zoning, and target building
   use.
2. Collect or prepare parcel, zoning, administrative boundary, and road sample
   layers for the target area.
3. Build a manually approved rule table for the MVP rules only.
4. Link each rule row to source statute or ordinance article IDs.
5. Implement parcel selection and zoning overlay.
6. Compute parcel area, zoning membership, administrative jurisdiction, frontage
   candidate, and road-width input.
7. Compute building coverage and floor area caps.
8. Compute setback or road-front retreat and produce 2D buildable area.
9. Compute a simple 3D envelope using height and floor-area caps.
10. Generate the rule-by-rule validation report.
11. Attach RAG evidence and graph evidence to each rule row.
12. Build a validation set and compare expected values against system outputs.

## Validation Set

Use a small, known-answer dataset rather than a large random sample.

| Case Type | Count | Purpose |
| --- | ---: | --- |
| Simple single-zone parcels | 10 | Basic area, BCR, FAR, and height checks. |
| Parcels overlapping multiple zones | 5 | Overlay handling and review-needed flags. |
| Different road/frontage conditions | 5 | Frontage and road-width classification. |
| Height-restricted parcels | 5 | Conflict between FAR-driven volume and height cap. |
| Exception or review-needed parcels | 5 | Confirm the system stops instead of over-judging. |

Each validation case should include parcel ID, reference date, input datasets,
expected rule IDs, expected maximum building area, expected maximum floor area,
expected height cap, expected setback behavior, evidence articles, and
human-review triggers.
