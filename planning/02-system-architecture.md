# System Architecture

## Design Principle

Separate document retrieval, legal rule calculation, spatial geometry, case
comparison, and visual review. No component should silently do another
component's job.

```text
Legal/ordinance/precedent sources
  -> Legal KB and RAG
  -> Approved rule table / rule compiler
  -> Rule engine
  -> Spatial-temporal applicability layer
  -> GIS engine
  -> Case-based sidecar
  -> Viewer and review report
```

## Component Boundaries

### Legal KB And RAG

Purpose: find source evidence.

Inputs:

- statutes, ordinances, precedents, district-plan documents;
- graph nodes and edges from `graphify-legal-wiki`;
- user question, parcel context, building use, and reference date.

Outputs:

- candidate articles;
- source paths and excerpts;
- related laws, ordinances, and precedents;
- evidence confidence and missing-source warnings.

Must not:

- declare final legality;
- turn searched text into executable rules without approval;
- invent missing sources;
- directly generate building envelopes.

### Rule Engine

Purpose: calculate approved legal constraints.

Inputs:

- approved computable rule rows;
- parcel attributes from GIS preprocessing;
- building use and scenario assumptions;
- reference date and jurisdiction.

Outputs:

- applicable constraints;
- numeric limits;
- pass/fail/review-needed results;
- calculation log and source article IDs.

Must not:

- perform document search;
- call an LLM;
- perform GIS geometry operations;
- decide ambiguous legal interpretation by itself.

### GIS Engine

Purpose: compute spatial facts and envelope geometry.

Inputs:

- parcel, road, zoning, district, administrative, building-line, and other
  spatial layers;
- applicable constraints from the rule engine;
- coordinate reference system metadata;
- reference date.

Outputs:

- overlay results;
- frontage and road-width candidates;
- buildable area;
- 3D envelope geometry;
- spatial warnings and topology errors.

Must not:

- interpret legal text;
- infer missing legal rules from geometry;
- hide coordinate-system or topology problems.

### Spatial-Temporal Reasoning Layer

Purpose: decide which rules and spatial layers are valid for a parcel at a
reference date.

Position: between rule applicability filtering and GIS calculation.

Outputs:

- valid rule set for the selected date;
- valid spatial layer versions for the selected date;
- change-history warnings when law date and GIS date differ.

Must treat reference date as a primary input, not a display option.

### Qualitative Reasoning Layer

Purpose: classify uncertain states before hard pass/fail decisions.

Examples:

- `frontage_status = confirmed / partial / inferred / none / review_needed`
- `zone_overlap_status = inside / mostly_inside / split / edge_uncertain`
- `road_width_status = sufficient / insufficient / estimated / missing`
- `district_plan_status = not_applicable / applies / partial / review_needed`

Position: between RAG/rule compilation and rule-engine or GIS inputs.

Must not convert uncertain predicates into final legal decisions.

### Case-Based Reasoning Sidecar

Purpose: compare results to similar parcels, prior permits, precedents, or
district-plan examples.

Position: after rule and GIS calculation, before viewer display.

Outputs:

- similar cases;
- similarities and differences;
- risk notes;
- links to evidence.

Must not override rule-engine results.

### Viewer And Review UI

Purpose: show geometry, evidence, calculations, and uncertainty.

Outputs:

- map and 3D envelope;
- applied-rule table;
- source article panel;
- calculation log;
- similar-case panel;
- review-needed checklist.

Must not:

- compute authoritative envelope logic in the browser;
- fetch raw large `graph.json` files directly;
- hide uncertainty flags.

## Data Flow

1. User selects parcel and reference date.
2. GIS engine resolves parcel geometry, administrative area, zoning overlap,
   district-plan overlap, frontage candidates, and road-width candidates.
3. Legal KB/RAG retrieves candidate statutes, ordinances, precedents, and
   district-plan sources for that context.
4. Rule compiler or approved rule table maps source articles to computable rule
   rows.
5. Spatial-temporal layer filters rules and spatial layers by reference date.
6. Qualitative layer labels ambiguous spatial or legal predicates.
7. Rule engine calculates numeric constraints and flags unclear predicates.
8. GIS engine creates 2D buildable area and 3D envelope from constraints.
9. Case-based sidecar finds similar examples and adds non-binding risk notes.
10. Viewer displays the envelope, rules, evidence, uncertainty, and report.

## Dangerous Couplings To Avoid

| Coupling | Why It Is Dangerous |
| --- | --- |
| RAG directly creates executable rules | Retrieval errors or hallucinations become geometry. |
| Rule engine performs GIS operations | Legal and spatial tests become hard to audit separately. |
| GIS engine interprets law | Missing legal context gets inferred from shapes. |
| Case similarity overrides rules | Similar examples become fake law. |
| Viewer recalculates core results | Display can diverge from server audit logs. |
| KB has no time versioning | Past/future reference dates produce wrong constraints. |
