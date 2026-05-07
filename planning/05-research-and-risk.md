# Research Value And Risk

## Research Value

### Machine-Readable Urban Planning Law

The project turns legal text from a reading resource into computable planning
constraints. The research contribution is not just search. It is the conversion
from article text and local ordinance text into parcel-level rule objects with
source traceability.

### Parcel-Level Spatial Regulation Interpretation

Most urban regulation is applied at parcel scale. Two nearby parcels can differ
because of zoning, district plans, road frontage, parcel shape, or reference
date. The system can make those differences explicit.

### Legal Knowledge Graph Plus GIS

The legal graph gives source and relationship context. GIS gives the location,
shape, and spatial predicates. Combining them allows the system to answer both:

- why this rule is relevant;
- where and how it constrains the parcel.

### Generative Urban Design With Rule Checking

The long-term value is not only drawing an envelope. It is generating multiple
spatial alternatives and checking each one against source-backed rules. This is
a path from legal search to design-space exploration.

### Local Ordinances And District Unit Plans

National statutes are only part of the real constraint surface. Local ordinances
and district-unit plans often determine usable height, use, parking, wall lines,
and local exceptions. Making these computable is a strong urban-planning
research contribution.

### Spatial Legal RAG

RAG is useful when the evidence panel is tied to parcel context, rule IDs,
calculation logs, and uncertainty flags. The research value is highest when RAG
is evidence retrieval, not a hidden judge.

### Policy Simulation

Once rules and parcels are structured, the system can simulate changes such as
FAR relaxation, parking reduction, height caps, or district-plan changes and
measure their effect on theoretical capacity.

## Risk Register

| Risk | Verification | Mitigation |
| --- | --- | --- |
| Statute revision | Compare source effective dates with reference date. | Store rule versions and source dates. |
| Ordinance conflict with upper law | Trace delegation and legal hierarchy. | Add conflict flags and human review. |
| District-plan document irregularity | Compare extracted text with decision drawings and official notice. | Manual curation first; OCR only as candidate. |
| Coordinate reference system error | Check CRS metadata and area against known parcel area. | Normalize CRS and log transformation. |
| Parcel boundary error | Compare cadastral geometry, area, and source date. | Show dataset date and geometry warnings. |
| Road-width error | Compare road GIS, legal road register, and manual input. | Use qualitative frontage status and review-needed flag. |
| Legal ambiguity | Build expert-reviewed test cases. | Do not force pass/fail; expose uncertainty. |
| Precedent difficulty | Link precedents to issues, facts, and articles separately. | Use precedents only as interpretive evidence. |
| Difference from real permit judgment | Compare with known permit or existing-building cases. | Output review candidate, not approval. |
| LLM hallucination | Require source IDs and quote-bound evidence. | RAG cannot write executable rules without approval. |

## Final Deliverables

### System Concept Diagram

Show the separation between Legal KB/RAG, approved rule table, rule engine, GIS
engine, inference layers, case-based sidecar, and viewer.

### Data Flow Diagram

Show source collection, structure extraction, rule curation, parcel overlay,
calculation, envelope generation, validation, and reporting.

### Legal-Spatial Knowledge Graph Structure

Show nodes for law articles, ordinance articles, precedents, jurisdictions,
parcels, zones, district plans, spatial rules, generated masses, and validation
results.

### Parcel-Level Regulation Table

For each selected parcel, list jurisdiction, zoning, district-plan membership,
applicable rule IDs, source articles, formula, calculated values, and
review-needed fields.

### 2D Buildable Area Example

Show parcel boundary, zoning overlap, road frontage, setback/retreat area, and
remaining buildable polygon.

### 3D Building Envelope Example

Show footprint, height cap, FAR-limited floor-area assumption, and any clipped
planes or review-needed warnings.

### Legal Validation Report Example

For each rule, show status, measured value, limit, evidence article, data source,
calculation log, and human-review trigger.

### Research Paper Outline

1. Introduction: parcel-level legal envelope problem.
2. Literature review: legal informatics, GIS regulation analysis, generative
   urban design, case-based planning support.
3. Data: statutes, ordinances, precedents, parcel and planning layers.
4. Legal-spatial knowledge graph model.
5. Rule conversion and inference framework.
6. Parcel-level envelope generation method.
7. MVP implementation and validation set.
8. Results and error analysis.
9. Discussion: legal uncertainty, administrative limits, and research extension.
10. Conclusion.

### Future Extensions

- Article-level legal graph for ordinances.
- District-unit-plan table and drawing extraction.
- Historical parcel and zoning versions.
- Rule-based massing alternatives.
- Permit-case and existing-building comparison database.
- Policy simulation for FAR, height, parking, and public-space changes.
- Expert review workflow for promoting RAG suggestions into approved rules.
