# College sign-up, faculty and students

## Who can create what
| Account | Created by | How it is checked |
|---|---|---|
| Citizen, industry | themselves | e-mail code |
| College head | themselves | picks the college from the registry; e-mail must be on the college's domain; code sent to that mailbox |
| Faculty | the college head | e-mail must be on the college's domain; code on first sign-in; must choose own password |
| Student | faculty (or head) | any e-mail; must choose own password on first sign-in |
| Government | the platform administrators | not available on the public form |

Anything else is refused with 403, including `university_admin` self-linking to a college.

## How a college is proven real
1. The head must **pick** a college from the registry (no free text). Tamil Nadu is the default; other states are data.
2. The head's e-mail is assessed:
   - **verified**: the domain matches a domain known for that college in the registry.
   - **provisional**: an education domain (`.ac.in`, `.edu.in`, …) that can receive mail and resembles the college name. The college waits for a reviewer.
   - **rejected**: Gmail/Yahoo/etc., disposable, or another college's domain.
3. A code is sent to that mailbox. Only then does the head own the college.
4. One head per college.

There is no single official API for "does this e-mail belong to this college", so the check is layered: registry + domain rules + mailbox proof + human review for the unknown ones.

## Review queue
Set `PLATFORM_REVIEWER_EMAILS` to the e-mails of accounts that may approve provisional colleges (for example a government reviewer). They get a **College reviews** page. Nobody can approve their own college.

## Loading more colleges
`python scripts/import_institutions.py --csv file.csv --source aishe`, columns `name,state,district,type,aishe_code,domains,website`. See `data/institutions/README.md`. The importer is safe to re-run.

## College profile and matching
The head records the affiliating university and departments with research areas; faculty list specialisations. A problem is matched to colleges by its category: department names (weight 2), research areas (1), faculty specialisations (0.5) and same district (1). The reason is stored on the notification and shown to reviewers at `GET /universities/matches?problem_id=…`. If no college has described itself, every college is told, as before.

## E-mail delivery
Configure one of Resend, Gmail API or SMTP (see `.env.example`), then check with:
`python scripts/check_email.py` (shows what is set) or `python scripts/check_email.py you@example.com` (sends a real test).
In production the code is never returned by the API, so without a sender head and faculty cannot confirm their mailbox.
