# Institution registry sources

Public data used to check that a college head is signing up for a real college.

| File | Source | Used for |
|---|---|---|
| `tn_dce_colleges.csv` | Tamil Nadu Directorate of Collegiate Education, https://tndce.tn.gov.in/Colleges (fetched 2026-12-29) | Name, district, region, type of Tamil Nadu arts, science and education colleges. No e-mail domains. |
| `hipo_india_universities.csv` | https://github.com/Hipo/university-domains-list (public API, fetched 2026-12-29) | Official e-mail domains and websites of Indian universities and some colleges. Community maintained, so some domains are old. |

More data (AISHE, AICTE, NIRF) can be dropped in as a CSV with the columns
`name,state,district,type,aishe_code,domains,website` and loaded with
`python scripts/import_institutions.py --csv path/to/file.csv --source aishe`.
