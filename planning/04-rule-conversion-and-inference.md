# Rule Conversion And Inference

## Core Separation

Legal text search is not the same as spatial rule execution.

- RAG finds candidate source documents and explanations.
- Approved rule curation turns selected articles into computable rule rows.
- The rule engine performs numeric checks.
- The GIS engine performs geometry checks.
- Inference layers classify applicability and uncertainty.

Abductive reasoning is deferred. It should not be part of the MVP.

## Rule Conversion Pattern

Each spatial legal rule should be represented as:

```text
source article
  -> applicability condition
  -> required spatial or scenario data
  -> formula or predicate
  -> output constraint
  -> uncertainty and human-review conditions
```

## Rule Types

| Rule | Original Legal Form | Needed Spatial Data | Calculation | Output Constraint | Uncertainty And Human Review |
| --- | --- | --- | --- | --- | --- |
| Building coverage ratio | Coverage ratio is at or below N percent. | Parcel area, zoning, excluded areas. | `building_area <= parcel_area * N/100`. | Maximum footprint area. | Legal parcel area, excluded areas, split zoning. |
| Floor area ratio | FAR is at or below N percent. | Parcel area, gross floor area, excluded floor areas. | `gross_floor_area <= parcel_area * N/100`. | Maximum total floor area. | Basement, parking, service-area exclusions. |
| Maximum height | Building height is at or below N meters. | Parcel, height district, district plan, road context. | Minimum of applicable height caps. | Maximum Z value. | Height relaxation, special planning area, datum. |
| Floor count | Floors are at or below N. | Scenario floors, floor height assumptions. | `floors <= N`. | Floor-count cap. | Floor definition, mezzanine, basement. |
| Setback within parcel | Keep N meters from parcel boundary. | Parcel polygon, boundary type. | Negative buffer or side-specific offset. | Buildable area polygon. | Different rules by side, use, scale. |
| Building line retreat | Retreat from building line by N meters. | Building line, road edge, parcel boundary. | Offset from legal building line. | Front buildable limit. | Missing building-line layer. |
| Road-width rule | Apply condition based on road width. | Legal road status, road width, frontage. | Compare measured or registered road width to thresholds. | Eligibility, setback, or height relation. | Legal road vs existing road, width source conflict. |
| Sunlight plane | Apply north-side or sunlight slope rule. | Parcel orientation, adjacent lots, building use, height. | Create control plane and clip envelope. | Sloped 3D maximum envelope. | Applicability by use/zone, terrain, adjacent context. |
| Parking | Install N spaces by unit, use, or floor area. | Building use, unit count, gross floor area, local ordinance. | Table lookup and rounding. | Minimum parking spaces. | Local reductions, mechanical parking, transit areas. |
| Landscaping | Reserve N percent or area. | Parcel area, building use, building area. | `landscape_area >= parcel_area * N/100`. | Minimum open/green area. | Recognized landscape categories. |
| Public open space | Provide public open space for large buildings. | Use, gross floor area, site area, district. | Trigger check and area formula. | Minimum public open space. | Applicability threshold and local variation. |
| Allowed use | Use is allowed, conditional, or prohibited. | Zoning, district, building use code. | Lookup use matrix. | Use permission status. | Mixed use, conditional permission, plan override. |
| District-unit special rule | Lot/block-specific height, use, wall line, or shape. | Plan area, block ID, decision text, drawing. | Structured override over general rules. | Special local constraint. | PDF/drawing parsing and latest notice validation. |

## Parcel Projection Workflow

1. Select parcel polygon.
2. Confirm administrative area.
3. Overlay zoning and district layers. Overlay means placing map layers on top
   of each other to identify which regulations cover the parcel.
4. Compute frontage and road width.
5. Compute building line and setback distances.
6. Extract buildable area.
7. Compute maximum building area from coverage ratio.
8. Compute maximum gross floor area from FAR.
9. Compute height and floor-count caps.
10. Generate 3D envelope.
11. Generate massing alternatives if the scenario allows.
12. Validate each alternative rule by rule.

## Inference Layer Roles

### Spatial-Temporal Reasoning

Use this to decide what is valid at the selected place and time.

It answers:

- Which statute version is effective on the reference date?
- Which ordinance version applies in the jurisdiction?
- Which zoning or district-plan layer is valid on the reference date?
- Did parcel, road, or zoning boundaries change after the selected date?

Output:

- `reference_date`
- `valid_rule_versions`
- `valid_spatial_layer_versions`
- `date_mismatch_warnings`

Do not use it to decide final legality.

### Qualitative Reasoning

Use this when exact numbers are missing or legally sensitive.

Useful labels:

- `confirmed`
- `partial`
- `inferred`
- `missing`
- `conflicting`
- `review_needed`

Examples:

- frontage is confirmed, partial, inferred, or review-needed;
- zoning overlap is inside, split, edge-uncertain, or review-needed;
- district-plan match is clear, partial, or review-needed.

Qualitative results should trigger conservative behavior. They should not
silently become pass/fail decisions.

### Case-Based Reasoning

Use this after calculation to compare against similar cases.

Similarity features:

- jurisdiction;
- zoning;
- parcel area;
- frontage and road width;
- building use;
- district-plan membership;
- BCR, FAR, height;
- permit, precedent, or existing building outcome.

Output:

- similar cases;
- differences from the current parcel;
- risk notes;
- links to source evidence.

Case-based reasoning must never override an explicit statute, ordinance, or
approved rule. It is a review aid, not a rule engine.

## Three Levels Of 3D Generation

| Level | Meaning | Strength | Limit | Needed Data | Verification Difficulty |
| --- | --- | --- | --- | --- | --- |
| Simple maximum envelope | Generate the largest conservative legal block. | Fast, explainable, MVP-ready. | Not a real design. | Parcel, zoning, setback, height, FAR/BCR. | Low. |
| Rule-based massing | Generate several shapes satisfying numeric rules. | More useful for design feasibility. | Requires assumptions about floors, cores, parking. | MVP data plus scenario rules. | Medium. |
| Generative design | Optimize legal compliance, daylight, view, walking, publicness, and value. | Strong research potential. | Hard to verify and explain. | Rich urban context and validated objectives. | High. |
