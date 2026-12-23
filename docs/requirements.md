# Requirements

**System name:** ÖRİS (*Öğrenci Risk İzleme Sistemi*, Student Risk Monitoring System).

**Purpose:** combine weekly attendance, learning-system activity and submission behaviour to show lecturers which
students may need support early, why, and what they could do about it.
**Users:** lecturer, academic advisor, administrator. **Decision it supports:** whom to contact this week.

## Functional requirements
| ID | Requirement | Where it is met | Checked by |
|---|---|---|---|
| F1 | Import, validate and aggregate OULAD by student and week | `sources/oulad.py`, `loader.py` | `test_oulad_import.py` |
| F2 | Accept other sources through one interface (simulated, CSV) | `sources/base.py` | `test_simulated.py`, `test_csv_source.py` |
| F3 | Compute features for week N from data up to the end of week N | `features.py` | `test_features.py` |
| F4 | Estimate the probability of needing support, for weeks 3 to 14 | `model.py`, `train.py` | `test_model.py`, `reports/model_metrics.json` |
| F5 | Separate, configurable attendance rule and a documented combined level | `rules.py` | `test_rules.py` |
| F6 | Up to three reasons per student in plain Turkish | `explain.py` | `test_rules.py` |
| F7 | Print a roster and read marks from a photo, with manual review of uncertain boxes | `scanner.py`, `api/attendance.py` | `test_scanner.py`, `test_demo_e2e.py` |
| F8 | Record contacts with date, channel and note | `api/students.py` | `test_api.py` |
| F9 | Overview, ranked list, student detail, scanner, model and data source pages in Turkish | `frontend/src/pages/` | manual browser check |
| F10 | Replay the term with a week selector; the midterm week is an administrator setting | `frontend/src/App.tsx` | manual browser check |

## Non-functional requirements
| ID | Requirement | State |
|---|---|---|
| N1 | No information from after the cutoff reaches the model | Tested with changed future events and outcomes |
| N2 | Demographic data never enters the model | Separate table, tested |
| N3 | Role-based access and an audit log | Tested |
| N4 | Pseudonymous student IDs, retention setting | Implemented; deletion runs when `purge` is called |
| N5 | Simulated data is labelled in the interface | Implemented |
| N6 | Risk is never shown by colour alone | Text labels next to colours |
| N7 | Usable on a phone screen | Overview and list checked at mobile width; other pages not checked |
| N8 | Response time for several users at once | Measured, see [test results](test-results.md#load-test) |
| N9 | PostgreSQL support | Written, **not tested** |

## Out of scope
Automatic grades or penalties, automatic messages to students, handwriting or signature recognition, and a
connection to any university system.
