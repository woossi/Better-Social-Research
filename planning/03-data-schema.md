# Data Schema

This document defines the first planning schema. It is a data item table, not a
database migration. Field names should remain stable enough that later
implementation can map them to SQL tables, graph nodes, or JSON documents.

## Law Article

| Field | Plain Meaning | Example | Required | Candidate Source |
| --- | --- | --- | --- | --- |
| `article_id` | Stable article identifier | `building_act.article_60` | Yes | legalize-kr, official law source |
| `law_name` | Statute name | `건축법` | Yes | legalize-kr |
| `article_no` | Article number | `제60조` | Yes | legalize-kr |
| `article_title` | Article title | `건축물의 높이 제한` | No | legalize-kr |
| `text` | Full article text | article body | Yes | legalize-kr, official law source |
| `effective_from` | Start date | `2026-01-01` | Yes | official law source |
| `effective_to` | End date | `null` | No | official law source |
| `delegates_to` | Delegated lower rule | `서울특별시 건축 조례` | No | article text, rule curation |
| `source_path` | Local source file | `kr/건축법/법률.md` | Yes | local corpus |
| `official_url` | Official source link | law.go.kr URL | No | official law source |

## Ordinance Article

| Field | Plain Meaning | Example | Required | Candidate Source |
| --- | --- | --- | --- | --- |
| `ordinance_article_id` | Stable ordinance article ID | `seoul_building_ord.article_35` | Yes | ordinance-kr |
| `jurisdiction_code` | Administrative code | `11` | Yes | ordinance metadata |
| `jurisdiction_name` | Local government | `서울특별시` | Yes | ordinance metadata |
| `ordinance_name` | Ordinance name | `서울특별시 건축 조례` | Yes | ordinance-kr |
| `article_no` | Article number | `제35조` | Yes | ordinance-kr |
| `text` | Article text | article body | Yes | ordinance-kr |
| `upper_law_ref` | Delegating law article | `건축법 제60조` | No | curated link |
| `effective_from` | Start date | `2025-07-01` | Yes | ordinance metadata |
| `source_path` | Local source file | `서울특별시/_본청/조례/.../본문.md` | Yes | ordinance-kr |

## Precedent

| Field | Plain Meaning | Example | Required | Candidate Source |
| --- | --- | --- | --- | --- |
| `case_id` | Case identifier | `supreme_2010du...` | Yes | precedent-kr |
| `case_name` | Case name | `건축허가신청반려처분취소` | Yes | precedent-kr |
| `court` | Court | `대법원` | Yes | precedent-kr |
| `decision_date` | Decision date | `2010-01-28` | Yes | precedent-kr |
| `cited_articles` | Cited laws | `건축법 제...` | No | graph extraction, curation |
| `issue_tags` | Legal issue labels | `도로`, `건축허가` | No | curation |
| `holding_summary` | Short holding | summary text | No | human/approved extraction |
| `source_path` | Local source file | `일반행정/대법원/...md` | Yes | precedent-kr |

## Parcel

| Field | Plain Meaning | Example | Required | Candidate Source |
| --- | --- | --- | --- | --- |
| `pnu` | Parcel unique number | `1168010100100010000` | Yes | cadastral data |
| `geometry` | Parcel polygon | WKB/GeoJSON | Yes | continuous cadastral map |
| `area_m2` | Parcel area | `532.4` | Yes | cadastral data, recalculation |
| `admin_code` | Administrative area code | `11680` | Yes | boundary overlay |
| `address` | Lot address | `서울특별시 ...` | No | cadastral data |
| `land_category` | Land category | `대` | No | cadastral data |
| `reference_date` | Analysis date | `2026-05-08` | Yes | user input |
| `source_date` | Data base date | `2026-04-01` | Yes | dataset metadata |

## Zoning Area

| Field | Plain Meaning | Example | Required | Candidate Source |
| --- | --- | --- | --- | --- |
| `zone_id` | Zoning area ID | `zone_001` | Yes | zoning GIS |
| `zone_name` | Zoning name | `제2종일반주거지역` | Yes | zoning GIS |
| `geometry` | Zoning polygon | WKB/GeoJSON | Yes | zoning GIS |
| `effective_from` | Start date | `2020-01-01` | No | planning notice |
| `legal_basis` | Legal basis | `국토계획법` | No | curated |
| `default_bcr` | Default coverage ratio | `60` | No | curated rule |
| `default_far` | Default floor area ratio | `200` | No | curated rule |

## Use District Or Zone

| Field | Plain Meaning | Example | Required | Candidate Source |
| --- | --- | --- | --- | --- |
| `district_id` | District ID | `height_district_001` | Yes | GIS layer |
| `district_name` | District name | `고도지구` | Yes | GIS layer |
| `district_type` | Restriction family | `height_limit` | Yes | curated |
| `geometry` | District polygon | WKB/GeoJSON | Yes | GIS layer |
| `related_articles` | Source articles | article IDs | No | legal KB |
| `priority` | Conflict priority | `special_over_general` | No | curation |

## District Unit Plan

| Field | Plain Meaning | Example | Required | Candidate Source |
| --- | --- | --- | --- | --- |
| `plan_id` | Plan ID | `dup_gangnam_001` | Yes | planning data |
| `plan_name` | Plan name | `OO 지구단위계획` | Yes | city planning portal |
| `area_geometry` | Plan area | polygon | Yes | GIS layer |
| `block_id` | Block or lot unit | `A-3` | No | plan drawing |
| `decision_doc` | Decision text source | PDF/document path | Yes | official notice |
| `special_rules` | Structured special rules | JSON rows | No | manual curation |
| `confidence` | Extraction confidence | `manual_verified` | Yes | curation |

## Road

| Field | Plain Meaning | Example | Required | Candidate Source |
| --- | --- | --- | --- | --- |
| `road_id` | Road segment ID | `road_123` | Yes | road GIS |
| `geometry` | Road line or polygon | WKB/GeoJSON | Yes | road GIS |
| `width_m` | Road width | `8.0` | No | road register, GIS |
| `legal_road_status` | Legal road status | `법정도로` | No | road register |
| `frontage_length_m` | Shared boundary length | `12.5` | No | GIS calculation |
| `source_date` | Data date | `2026-04-01` | Yes | dataset metadata |

## Building Constraint

| Field | Plain Meaning | Example | Required | Candidate Source |
| --- | --- | --- | --- | --- |
| `rule_id` | Rule ID | `seoul_r2_bcr` | Yes | curated rule table |
| `rule_type` | Constraint type | `BCR`, `FAR`, `HEIGHT`, `SETBACK` | Yes | curation |
| `condition` | When it applies | `zone == 제2종일반주거지역` | Yes | curation |
| `formula` | Calculation formula | `parcel_area * 0.60` | Yes | curation |
| `limit_value` | Numeric limit | `60` | No | curation |
| `unit` | Unit | `%`, `m`, `spaces` | Yes | curation |
| `source_article_id` | Legal source | article ID | Yes | legal KB |
| `uncertainty_reason` | Why unclear | `road width missing` | No | system/user |

## Generated Mass

| Field | Plain Meaning | Example | Required | Candidate Source |
| --- | --- | --- | --- | --- |
| `mass_id` | Mass candidate ID | `mass_001` | Yes | system |
| `parcel_pnu` | Parcel ID | PNU | Yes | parcel table |
| `footprint_geometry` | Building footprint | polygon | Yes | GIS engine |
| `envelope_geometry_3d` | 3D geometry | mesh/CityJSON | Yes | GIS engine |
| `height_m` | Height | `20` | Yes | GIS/rule engine |
| `floors` | Floors | `6` | No | scenario input |
| `building_area_m2` | Footprint area | `318.0` | Yes | GIS calculation |
| `gross_floor_area_m2` | Total floor area | `1064.0` | Yes | scenario/rule engine |
| `scenario_name` | Candidate label | `max_envelope` | Yes | system |

## Validation Result

| Field | Plain Meaning | Example | Required | Candidate Source |
| --- | --- | --- | --- | --- |
| `validation_id` | Result ID | `val_001` | Yes | system |
| `mass_id` | Checked mass | `mass_001` | Yes | system |
| `rule_id` | Checked rule | `seoul_r2_bcr` | Yes | rule table |
| `status` | Result | `pass`, `fail`, `review_needed` | Yes | rule engine |
| `measured_value` | Calculated value | `58.4` | Yes | rule engine |
| `limit_value` | Legal limit | `60` | Yes | rule table |
| `calculation_log` | Calculation explanation | `310.8 / 532.4` | Yes | rule engine |
| `evidence_article_id` | Legal evidence | article ID | Yes | legal KB |
| `human_review_required` | Needs human check | `true` | Yes | system |
