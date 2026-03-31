# NIH RePORTER API Research

Base URL: `https://api.reporter.nih.gov`

Documentation: The API homepage at `https://api.reporter.nih.gov/` serves as the primary documentation, built with a Swagger UI interface. A version selector (`?urls.primaryName=V2.0`) switches to the current V2 spec. Two supplemental PDFs are available:

- [Data Elements for RePORTER Project API V2](https://api.reporter.nih.gov/documents/Data%20Elements%20for%20RePORTER%20Project%20API_V2.pdf) -- 51-page data dictionary (version 2.2, dated 07/18/2025)
- [Sample RePORTER API Request Matching ExPORTER Project Files](https://api.reporter.nih.gov/documents/Sample%20RePORTER%20API%20Request%20Matching%20ExPORTER%20Project%20Files.pdf) -- step-by-step walkthrough with field-to-ExPORTER column mapping

## Authentication

No authentication is required. There are no API keys, OAuth tokens, or registration steps. The API is publicly accessible.

## Rate Limits and Usage Policy

- Recommended maximum: **1 request per second**
- Large batch jobs should run on **weekdays 9:00 PM -- 5:00 AM EST** or on **weekends**
- Violating the rate policy may result in IP blocking
- Contact: `RePORT@mail.nih.gov`

## API Endpoints

Only **V2** is supported. V1 returns an explicit `UnsupportedApiVersion` error. Both endpoints accept only **POST** requests (GET returns HTTP 405).

### 1. Project Search

```
POST /v2/projects/search
Content-Type: application/json
```

Retrieves projects matching specified criteria. This is the primary endpoint and the most feature-rich.

### 2. Publication Search

```
POST /v2/publications/search
Content-Type: application/json
```

Retrieves publications linked to NIH-funded projects.

---

## Project Search -- Full Specification

### Request Body Structure

```json
{
  "criteria": { ... },
  "include_fields": ["FieldName1", "FieldName2"],
  "exclude_fields": ["FieldName3"],
  "offset": 0,
  "limit": 50,
  "sort_field": "project_start_date",
  "sort_order": "desc",
  "search_id": null
}
```

### Pagination and Control Parameters

| Parameter | Type | Default | Constraints | Description |
|-----------|------|---------|-------------|-------------|
| `offset` | int | 0 | Max 14,999; cannot exceed total record count; no negatives | Starting index for results |
| `limit` | int | 50 | Max 500 | Records per page |
| `sort_field` | string | null | Any response field name (snake_case) | Field to sort by |
| `sort_order` | string | "ASC" | `"asc"` or `"desc"` | Sort direction |
| `search_id` | string | null | Returned by a previous search | Reuse a prior search without re-specifying criteria. No other criteria should be included when using this. |
| `include_fields` | list | null | Uses **PascalCase** field names (see table below) | Return only these fields |
| `exclude_fields` | list | null | Uses **PascalCase** field names | Omit these fields from response |

### Criteria Fields (Project Search)

All criteria are optional. When multiple criteria are specified, they are combined with AND logic. Within a single criterion accepting a list, items use OR logic.

#### Text and Name Searches

| Criteria Field | Type | Description |
|---|---|---|
| `pi_names` | list of objects | PI name search. Each object: `{"any_name": "...", "first_name": "..."}`. Wildcard-enabled by default (partial match). |
| `po_names` | list of objects | Program Officer name search. Same structure as `pi_names`. |
| `org_names` | list of strings | Organization names. Implicitly wildcarded (e.g., `"JOHNS"` matches `"JOHNS HOPKINS UNIVERSITY"`). |
| `org_names_exact_match` | list of strings | Exact organization name match (no wildcard). |
| `advanced_text_search` | object | Full-text search across titles, abstracts, and terms. See dedicated section below. |

#### Identifier Searches

| Criteria Field | Type | Description |
|---|---|---|
| `appl_ids` | list of int | Application IDs (unique per record). |
| `project_nums` | list of strings | Full project numbers. Supports wildcard `*` (e.g., `"5UG1HD0784*"`). |
| `project_num_split` | object | Search by decomposed project number components: `appl_type_code`, `activity_code`, `ic_code`, `serial_num`, `support_year`, `full_support_year`, `suffix_code`. |
| `pi_profile_ids` | list of int | PI profile IDs. |

#### Classification and Funding Filters

| Criteria Field | Type | Description |
|---|---|---|
| `fiscal_years` | list of int | Fiscal years. Use `[]` for all years. |
| `agencies` | list of strings | Agency/IC abbreviations (e.g., `"NIGMS"`, `"AHRQ"`). |
| `activity_codes` | list of strings | Activity codes (e.g., `"R01"`, `"P20"`, `"K01"`). |
| `award_types` | list of strings | Application type codes. Use `"4C"` for competing type 4, `"4N"` for noncompeting type 4. |
| `funding_mechanism` | list of strings | Funding mechanism codes: `"SB"`, `"RP"`, `"RC"`, `"OR"`, `"TR"`, `"TI"`, `"CO"`, `"NSRDC"`, `"SRDC"`, `"IAA"`, `"IM"`, `"Other"`. `"Other"` combines `"UK"`, `"OT"`, and `"CP"`. |
| `spending_categories` | object | `{"values": [27, 92], "match_all": "false"}`. `match_all: true` = projects in ALL listed categories; `false` = projects in ANY. |
| `opportunity_numbers` | list of strings | Funding opportunity announcement numbers (e.g., `"RFA-DA-18-020"`). |
| `dept_types` | list of strings | Department types (e.g., `"PEDIATRICS"`, `"NONE"`). |
| `organization_type` | list of strings | Organization types (e.g., `"SCHOOLS OF MEDICINE"`). |

#### Geographic Filters

| Criteria Field | Type | Description |
|---|---|---|
| `org_cities` | list of strings | Organization cities. |
| `org_states` | list of strings | US state/territory abbreviations. No wildcard. |
| `org_countries` | list of strings | Country names (e.g., `"UNITED STATES"`). |
| `cong_dists` | list of strings | Congressional districts (e.g., `"NC-04"`, `"MI-12"`). |

#### Date Filters

All date objects use `{"from_date": "YYYY-MM-DD", "to_date": "YYYY-MM-DD"}`. Either date can be empty string to make it open-ended.

| Criteria Field | Description |
|---|---|
| `project_start_date` | Filter by project start date range. |
| `project_end_date` | Filter by project end date range. |
| `award_notice_date` | Filter by award notice date range. |
| `date_added` | Filter by when the record was added to RePORTER (available from 1/1/2011). |

#### Amount Filter

| Criteria Field | Type | Description |
|---|---|---|
| `award_amount_range` | object | `{"min_amount": 0, "max_amount": 50000000}` |

#### Boolean Filters

| Criteria Field | Type | Description |
|---|---|---|
| `include_active_projects` | bool | Include/exclude active projects. |
| `exclude_subprojects` | bool | Exclude subprojects from results. |
| `multi_pi_only` | bool | Only return multi-PI projects. |
| `newly_added_projects_only` | bool | Only return newly added projects. |
| `sub_project_only` | bool | Only return subprojects. |
| `is_agency_admin` | bool | Filter by admin agency status. |
| `is_agency_funding` | bool | Filter by funding agency status. |
| `use_relevance` | bool | When true, sorts results by relevance score (most closely matching records first). |

#### COVID-19 Filter

| Criteria Field | Type | Description |
|---|---|---|
| `covid_response` | list of strings | Filter by COVID appropriation type. Values: `"All"`, `"Reg-CV"` (regular appropriations for COVID), `"CV"` (CARES Preparedness Act 2020), `"C3"` (CARES Act), `"C4"` (Paycheck Protection), `"C5"` (Coronavirus Response 2021), `"C6"` (American Rescue Plan 2021). |

### Advanced Text Search

The `advanced_text_search` object provides full-text search with three operator modes:

```json
{
  "criteria": {
    "advanced_text_search": {
      "operator": "and",
      "search_field": "projecttitle,terms",
      "search_text": "brain disorder"
    }
  }
}
```

| Parameter | Values | Description |
|---|---|---|
| `operator` | `"and"`, `"or"`, `"advanced"` | `"and"`: all terms must appear. `"or"`: any term matches. `"advanced"`: supports complex boolean expressions and chemical references. |
| `search_field` | `"projecttitle"`, `"terms"`, `"abstracttext"`, or comma-separated combination. Use `"all"` or `""` to search all fields. | Which text fields to search. |
| `search_text` | string | The search terms. Use `\"quotes\"` for exact phrases. Common stop words are automatically ignored. |

### Project Search Response

```json
{
  "meta": {
    "search_id": "aez5GkTAnUqd-GkwA1MJgA",
    "total": 462,
    "offset": 0,
    "limit": 1,
    "sort_field": null,
    "sort_order": "ASC",
    "sorted_by_relevance": true,
    "properties": {
      "URL": "https:/reporter.nih.gov/search/<search_id>/projects"
    }
  },
  "results": [ ... ]
}
```

The `meta.properties.URL` links to the same results in the RePORTER web application. The `search_id` can be reused in subsequent requests to page through the same result set without re-specifying criteria.

### Response Data Fields (Project)

Each result object contains the fields below. The **IncludeFieldName** column shows the PascalCase name used with `include_fields` / `exclude_fields`.

| Response Field | Type | IncludeFieldName | Description |
|---|---|---|---|
| `appl_id` | int | ApplId | Unique application ID |
| `subproject_id` | string | SubprojectId | Subproject identifier |
| `fiscal_year` | int | FiscalYear | Fiscal year of appropriation |
| `project_num` | string | ProjectNum | Full project number (e.g., `"5K01TW012181-03"`) |
| `project_serial_num` | string | ProjectSerialNum | Serial number portion |
| `core_project_num` | string | CoreProjectNum | Core project number (activity + IC + serial, e.g., `"K01TW012181"`) |
| `project_title` | string | ProjectTitle | Project title |
| `abstract_text` | string | AbstractText | Full abstract |
| `phr_text` | string | PhrText | Public Health Relevance statement |
| `terms` | string | PrefTerms | RCDC scientific terms (angle-bracket delimited) |
| `pref_terms` | string | PrefTerms | Preferred terms (semicolon-delimited) |
| `project_start_date` | datetime | ProjectStartDate | ISO 8601 format |
| `project_end_date` | datetime | ProjectEndDate | ISO 8601 format |
| `award_notice_date` | datetime | AwardNoticeDate | Date of award notice |
| `budget_start` | datetime | BudgetStart | Current budget period start |
| `budget_end` | datetime | BudgetEnd | Current budget period end |
| `date_added` | datetime | -- | When record was added to RePORTER |
| `award_type` | string | AwardType | Application type code |
| `activity_code` | string | ActivityCode | 3-char activity code |
| `award_amount` | int | AwardAmount | Total award amount |
| `direct_cost_amt` | int | DirectCostAmt | Direct costs |
| `indirect_cost_amt` | int | IndirectCostAmt | Indirect costs |
| `is_active` | bool | -- | Whether project is currently active |
| `is_new` | bool | -- | Whether project is newly added |
| `cfda_code` | string | CfdaCode | Catalog of Federal Domestic Assistance code |
| `funding_mechanism` | string | FundingMechanism | Human-readable funding mechanism name |
| `mechanism_code_dc` | string | MechanismCodeDc | Funding mechanism code (e.g., `"OR"`, `"SB"`) |
| `opportunity_number` | string | OpportunityNumber | Funding opportunity number |
| `covid_response` | string | -- | COVID-19 appropriation codes |
| `arra_funded` | string | ArraFunded | `"Y"` or `"N"` for ARRA funding |
| `agency_code` | string | -- | Top-level agency (e.g., `"NIH"`) |
| `cong_dist` | string | CongDist | Congressional district |
| `spending_categories` | list of int | SpendingCategories | Numeric category IDs |
| `spending_categories_desc` | string | SpendingCategoriesDesc | Semicolon-separated category names |
| `project_detail_url` | string | -- | URL to project details page on RePORTER |
| `contact_pi_name` | string | -- | Contact PI name (LAST, FIRST format) |

#### Nested Object: `organization`

| Field | Type | Description |
|---|---|---|
| `org_name` | string | Organization name |
| `org_city` | string | City |
| `org_state` | string | State abbreviation |
| `org_country` | string | Country name |
| `dept_type` | string | Department |
| `org_zipcode` | string | ZIP code |
| `org_duns` | list of strings | DUNS numbers |
| `org_ueis` | list of strings | Unique Entity Identifiers |
| `primary_duns` | string | Primary DUNS |
| `primary_uei` | string | Primary UEI |
| `org_fips` | string | FIPS country code |
| `org_ipf_code` | string | Institution Profile (IPF) number |
| `external_org_id` | int | External organization ID |
| `city` | string | (deprecated, null) |
| `country` | string | (deprecated, null) |
| `fips_country_code` | string | (deprecated, null) |
| `org_state_name` | string | (deprecated, null) |

IncludeFieldName for the whole object: `Organization`

#### Nested Object: `organization_type`

| Field | Type | Description |
|---|---|---|
| `name` | string | Type name (e.g., `"SCHOOLS OF MEDICINE"`) |
| `code` | string | Type code |
| `is_other` | bool | Whether this is an "other" type |

IncludeFieldName: `OrganizationType`

#### Nested Object: `project_num_split`

| Field | Type | Description |
|---|---|---|
| `appl_type_code` | string | Application type (1-9) |
| `activity_code` | string | Activity code |
| `ic_code` | string | IC code |
| `serial_num` | string | Serial number |
| `support_year` | string | Support year |
| `full_support_year` | string | Full support year (includes amendment suffix) |
| `suffix_code` | string | Suffix code |

IncludeFieldName: `ProjectNumSplit`

#### Nested Array: `principal_investigators`

| Field | Type | Description |
|---|---|---|
| `profile_id` | int | PI profile ID |
| `first_name` | string | First name |
| `middle_name` | string | Middle name |
| `last_name` | string | Last name |
| `full_name` | string | Full name |
| `is_contact_pi` | bool | Whether this PI is the contact PI |
| `title` | string | Title |

IncludeFieldName: `PrincipalInvestigators`

#### Nested Array: `program_officers`

| Field | Type | Description |
|---|---|---|
| `first_name` | string | First name |
| `middle_name` | string | Middle name |
| `last_name` | string | Last name |
| `full_name` | string | Full name |

IncludeFieldName: `ProgramOfficers`

#### Nested Object: `agency_ic_admin`

| Field | Type | Description |
|---|---|---|
| `code` | string | 2-char IC code |
| `abbreviation` | string | IC abbreviation (e.g., `"FIC"`) |
| `name` | string | Full IC name |
| `admin_org_id` | string | Admin organization ID |

IncludeFieldName: `AgencyIcAdmin`

#### Nested Array: `agency_ic_fundings`

| Field | Type | Description |
|---|---|---|
| `fy` | int | Fiscal year |
| `code` | string | IC code |
| `name` | string | IC name |
| `abbreviation` | string | IC abbreviation |
| `total_cost` | float | Total funding |
| `direct_cost_ic` | float | Direct costs from this IC |
| `indirect_cost_ic` | float | Indirect costs from this IC |

IncludeFieldName: `AgencyIcFundings`

#### Nested Object: `full_study_section`

| Field | Type | Description |
|---|---|---|
| `srg_code` | string | Scientific Review Group code |
| `srg_flex` | string | SRG flex code |
| `sra_designator_code` | string | SRA designator code |
| `sra_flex_code` | string | SRA flex code |
| `group_code` | string | Group code |
| `name` | string | Full study section name |

IncludeFieldName: `FullStudySection`

#### Nested Object: `geo_lat_lon`

| Field | Type |
|---|---|
| `lat` | float |
| `lon` | float |

---

## Publication Search -- Full Specification

### Request Body Structure

```json
{
  "criteria": { ... },
  "offset": 0,
  "limit": 50,
  "sort_field": "coreproject",
  "sort_order": "desc"
}
```

### Pagination

Same constraints as Project Search except `offset` maximum is **9,999** (vs. 14,999 for projects).

### Criteria Fields (Publication Search)

| Criteria Field | Type | Description |
|---|---|---|
| `pmids` | list of int | PubMed IDs |
| `appl_ids` | list of int | Application IDs |
| `core_project_nums` | list of strings | Core project numbers. Supports wildcard `*`. |

### Publication Search Response

```json
{
  "meta": {
    "search_id": null,
    "total": 3,
    "offset": 0,
    "limit": 1,
    "sort_field": "coreproject",
    "sort_order": "desc",
    "sorted_by_relevance": false,
    "properties": {}
  },
  "results": [
    {
      "coreproject": "T32DA007292",
      "pmid": 33298401,
      "applid": 11092316
    }
  ],
  "facet_results": []
}
```

Publication results are simpler than project results, returning only the core project number, PubMed ID, and latest application ID.

---

## Error Handling

The API returns JSON error messages for validation failures:

**Offset exceeds maximum (14,999 for projects, 9,999 for publications):**
```json
["System doesn't support offset value greater than 14,999. Please narrow down your search criteria."]
```

**Limit exceeds 500:**
```json
["System doesn't support limit value greater than 500. Please reduce your limit value."]
```

**Unsupported API version:**
```json
{
  "error": {
    "code": "UnsupportedApiVersion",
    "message": "The HTTP resource that matches the request URI '...' does not support the API version '1'."
  }
}
```

**Empty criteria (no criteria object at all):** Returns HTTP 500.

**GET instead of POST:** Returns HTTP 405.

---

## Complete Example: Project Search

### Request

```bash
curl -X POST "https://api.reporter.nih.gov/v2/projects/search" \
  -H "Content-Type: application/json" \
  -d '{
    "criteria": {
      "fiscal_years": [2024],
      "agencies": ["NIGMS"],
      "advanced_text_search": {
        "operator": "and",
        "search_field": "projecttitle",
        "search_text": "machine learning"
      }
    },
    "include_fields": [
      "ApplId", "ProjectNum", "ProjectTitle",
      "AwardAmount", "Organization", "PrincipalInvestigators"
    ],
    "offset": 0,
    "limit": 5,
    "sort_field": "award_amount",
    "sort_order": "desc"
  }'
```

### Response (abbreviated)

```json
{
  "meta": {
    "search_id": "dNIxAk6B1km4bbqfhbu_2w",
    "total": 8604,
    "offset": 0,
    "limit": 5,
    "sort_field": "award_amount",
    "sort_order": "desc",
    "sorted_by_relevance": false,
    "properties": {
      "URL": "https:/reporter.nih.gov/search/dNIxAk6B1km4bbqfhbu_2w/projects"
    }
  },
  "results": [
    {
      "appl_id": 10878415,
      "project_num": "1R24GM154192-01",
      "award_amount": 7709519,
      "project_title": "NCCAT: National Center for CryoEM Access and Training",
      "organization": { "org_name": "...", ... },
      "principal_investigators": [ { "full_name": "...", ... } ]
    }
  ]
}
```

### Paging Through Results with search_id

After the initial search, reuse `search_id` to fetch subsequent pages without resending criteria:

```bash
curl -X POST "https://api.reporter.nih.gov/v2/projects/search" \
  -H "Content-Type: application/json" \
  -d '{
    "search_id": "dNIxAk6B1km4bbqfhbu_2w",
    "offset": 5,
    "limit": 5
  }'
```

---

## Complete Example: Publication Search

```bash
curl -X POST "https://api.reporter.nih.gov/v2/publications/search" \
  -H "Content-Type: application/json" \
  -d '{
    "criteria": {
      "core_project_nums": ["K01TW012181"]
    },
    "offset": 0,
    "limit": 10
  }'
```

---

## include_fields Reference

The complete list of valid `include_fields` values (PascalCase), as documented in the official data dictionary and the sample request PDF:

`ApplId`, `SubprojectId`, `FiscalYear`, `ProjectNum`, `ProjectSerialNum`, `Organization`, `OrganizationType`, `AwardType`, `ActivityCode`, `AwardAmount`, `ProjectNumSplit`, `PrincipalInvestigators`, `ProgramOfficers`, `AgencyIcAdmin`, `AgencyIcFundings`, `CongDist`, `ProjectStartDate`, `ProjectEndDate`, `OpportunityNumber`, `FullStudySection`, `AwardNoticeDate`, `CoreProjectNum`, `PrefTerms`, `ProjectTitle`, `PhrText`, `SpendingCategoriesDesc`, `ArraFunded`, `BudgetStart`, `BudgetEnd`, `CfdaCode`, `FundingMechanism`, `DirectCostAmt`, `IndirectCostAmt`, `MechanismCodeDc`, `SpendingCategories`, `AbstractText`, `FullFoa`

---

## Application Type Codes

| Code | Meaning |
|---|---|
| 1 | New application |
| 2 | Competing continuation (competing renewal) |
| 3 | Application for additional (supplemental) support |
| 4 | Competing extension for R37 or first non-competing year of Fast-Track SBIR/STTR |
| 4C | Competing Type 4 |
| 4N | Noncompeting Type 4 |
| 5 | Non-competing continuation |
| 6 | Change of Organization Status (Successor-In-Interest) |
| 7 | Change of grantee institution |
| 8 | Change of Institute or Division (Type 5 transfer to another NIH IC) |
| 9 | Change of NIH awarding IC (on a competing continuation) |

## Funding Mechanism Codes

| Code | Meaning |
|---|---|
| RP | Non-SBIR/STTR Research Projects |
| SB | SBIR/STTR Research Projects |
| RC | Research Centers |
| OR | Other Research-Related |
| TR | Training, Individual |
| TI | Training, Institutional |
| CO | Construction Grants |
| NSRDC | Non-SBIR/STTR Contracts |
| SRDC | SBIR/STTR Contracts |
| IAA | Interagency Agreements |
| IM | Intramural Research |
| OT | Other |
| UK | Unknown |
| CP | Cancer Control |
| Other | Combines OT, UK, and CP |

## NIH Institute/Center (IC) Codes

The `agencies` payload criterion uses the abbreviation (rightmost column). A selection of common ICs:

| Abbreviation | Org Code | Full Name |
|---|---|---|
| NCI | CA | National Cancer Institute |
| NEI | EY | National Eye Institute |
| NHLBI | HL | National Heart, Lung, and Blood Institute |
| NHGRI | HG | National Human Genome Research Institute |
| NIA | AG | National Institute on Aging |
| NIAAA | AA | National Institute on Alcohol Abuse and Alcoholism |
| NIAID | AI | National Institute of Allergy and Infectious Diseases |
| NIAMS | AR | National Institute of Arthritis and Musculoskeletal and Skin Diseases |
| NIBIB | EB | National Institute of Biomedical Imaging and Bioengineering |
| NICHD | HD | Eunice Kennedy Shriver National Institute of Child Health and Human Development |
| NIDA | DA | National Institute on Drug Abuse |
| NIDCD | DC | National Institute on Deafness and Other Communication Disorders |
| NIDCR | DE | National Institute of Dental and Craniofacial Research |
| NIDDK | DK | National Institute of Diabetes and Digestive and Kidney Diseases |
| NIEHS | ES | National Institute of Environmental Health Sciences |
| NIGMS | GM | National Institute of General Medical Sciences |
| NIMH | MH | National Institute of Mental Health |
| NIMHD | MD | National Institute on Minority Health and Health Disparities |
| NINDS | NS | National Institute of Neurological Disorders and Stroke |
| NINR | NR | National Institute of Nursing Research |
| NLM | LM | National Library of Medicine |
| FIC | TW | John E. Fogarty International Center |
| NCATS | TR | National Center for Advancing Translational Sciences |
| NCCIH | AT | National Center for Complementary and Integrative Health |
| CLC | CC | Clinical Center |
| CSR | RG | Center for Scientific Review |
| CIT | CIT | Center for Information Technology |
| OD | OD | Office of the Director |

## Spending Categories

There are approximately 300 spending category IDs available for FY2024. These are congressionally mandated reporting categories (RCDC). A few commonly used examples:

| ID | Category |
|---|---|
| 31 | Aging |
| 132 | Cancer |
| 140 | Cardiovascular |
| 224 | Diabetes |
| 284 | HIV/AIDS |
| 338 | Infectious Diseases |
| 443 | Mental Health |
| 525 | Neurosciences |
| 4372 | Machine Learning and Artificial Intelligence |
| 4531 | Data Science |
| 4835 | Coronaviruses |

The full list of ~300 categories with their numeric IDs is in Appendix I of the [Data Elements PDF](https://api.reporter.nih.gov/documents/Data%20Elements%20for%20RePORTER%20Project%20API_V2.pdf).

---

## Key Design Notes

1. **No fuzzy/proximity/range search** except where explicitly specified (date ranges, amount ranges, wildcard `*` on project numbers).

2. **Wildcard behavior varies by field.** `org_names` and `pi_names` are implicitly wildcarded. `org_states` is not. `project_nums` requires explicit `*` for wildcards.

3. **Field naming is inconsistent across contexts.** The API uses three different naming conventions depending on context:
   - **PayloadCriteriaName** (request criteria): `snake_case` (e.g., `fiscal_years`, `pi_names`)
   - **APIResponseName** (response fields): `snake_case` (e.g., `fiscal_year`, `award_amount`)
   - **IncludeFieldName** (for `include_fields`/`exclude_fields`): `PascalCase` (e.g., `FiscalYear`, `AwardAmount`)

4. **Total result limit:** With offset max of 14,999 and limit max of 500, you can access at most 15,499 records per search. For larger result sets, narrow the criteria.

5. **ExPORTER bulk data** is also available at `https://reporter.nih.gov/exporter/` for full dataset downloads. The API is designed for targeted queries, not bulk extraction.

6. **Dates** are returned in ISO 8601 format with time component (e.g., `"2024-04-24T00:00:00"`). Date criteria use `YYYY-MM-DD` format without the time component.

7. **The `search_id`** generated by the API can also be used to view the same results in the RePORTER web application by navigating to the URL in `meta.properties.URL`.
