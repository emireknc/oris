# Test results

Measured on 23 December 2026. The numbers come from the files in `reports/` and from test runs of this version.

## Automated tests
112 tests passed, 0 failed (`python -m pytest`). `ruff` and the TypeScript check report no errors.

| Area | Files | Tests |
|---|---|---|
| API, end-to-end demo, security | `test_api`, `test_demo_e2e`, `test_security` | 31 |
| Scanner, simulated class, model | `test_scanner`, `test_simulated`, `test_model` | 23 |
| Import, features and leakage, rules and explanations, CSV | `test_oulad_import`, `test_features`, `test_rules`, `test_csv_source` | 58 |

## Risk model (real OULAD data)
Trained on 2013, tested on 2014. "At risk" means `Fail` or `Withdrawn`. Threshold 0.5. Training was repeated on
23 December and gave identical results.

| Week | Method | Precision | Recall | F1 | PR-AUC | ROC-AUC | Calibration error | Precision, top 10% | Recall, top 10% |
|---|---|---|---|---|---|---|---|---|---|
| 3 | Logistic regression | 0.595 | 0.605 | 0.600 | 0.648 | 0.687 | 0.058 | 0.798 | 0.181 |
| 3 | **Gradient boosting** | 0.615 | 0.525 | 0.567 | 0.656 | 0.692 | 0.039 | 0.797 | 0.181 |
| 3 | No activity in 2 weeks | 0.735 | 0.137 | 0.230 | – | – | – | – | – |
| 5 | Logistic regression | 0.659 | 0.552 | 0.601 | 0.693 | 0.735 | 0.050 | 0.865 | 0.203 |
| 5 | **Gradient boosting** | 0.641 | 0.588 | 0.614 | 0.699 | 0.737 | 0.045 | 0.851 | 0.200 |
| 5 | No activity in 2 weeks | 0.725 | 0.200 | 0.313 | – | – | – | – | – |
| 8 | Logistic regression | 0.694 | 0.592 | 0.639 | 0.729 | 0.778 | 0.040 | 0.904 | 0.220 |
| 8 | **Gradient boosting** | 0.688 | 0.615 | 0.649 | 0.747 | 0.784 | 0.037 | 0.919 | 0.224 |
| 8 | No activity in 2 weeks | 0.771 | 0.304 | 0.436 | – | – | – | – | – |
| 12 | Logistic regression | 0.702 | 0.630 | 0.664 | 0.779 | 0.814 | 0.046 | 0.953 | 0.244 |
| 12 | **Gradient boosting** | 0.729 | 0.639 | 0.681 | 0.794 | 0.824 | 0.028 | 0.953 | 0.244 |
| 12 | No activity in 2 weeks | 0.628 | 0.499 | 0.556 | – | – | – | – | – |

The system uses gradient boosting. It was chosen by cross-validation inside 2013, not from this table.

### Confusion matrices, gradient boosting
| Week | Students | Correctly flagged | False alarms | Missed | Correctly not flagged |
|---|---|---|---|---|---|
| 3 | 15,783 | 3,663 | 2,289 | 3,310 | 6,521 |
| 5 | 15,431 | 3,892 | 2,175 | 2,726 | 6,638 |
| 8 | 15,003 | 3,805 | 1,727 | 2,384 | 7,087 |
| 12 | 14,504 | 3,633 | 1,350 | 2,056 | 7,465 |

### What this means
- **False alarms:** in week 3, about 4 of 10 flagged students later pass. The cost is an unnecessary friendly
  contact, which is why the wording is supportive and nothing happens automatically.
- **Missed students:** in week 3 almost half of the at-risk students are not flagged, in week 12 about one third.
  A low level is therefore not proof that a student is fine.
- **Limited time:** among the 10% with the highest scores, 80% (week 3) to 95% (week 12) were at risk. The ranked
  list is more reliable than the yes/no flag.
- **Compared with the simple rule:** until week 8 the rule is more precise but finds far fewer students. In week 12
  the model is better on both.
- Boosting is only slightly better than logistic regression.

### Fairness check, gradient boosting
False alarm rate / missed rate. These attributes are not model inputs.

| Group | Week 3 | Week 5 | Week 8 | Week 12 |
|---|---|---|---|---|
| Women | 21% / 56% | 26% / 47% | 23% / 43% | 19% / 38% |
| Men | 30% / 42% | 24% / 37% | 17% / 36% | 12% / 35% |
| Age 0–35 | 28% / 46% | 25% / 39% | 20% / 37% | 16% / 34% |
| Age 35–55 | 21% / 51% | 23% / 46% | 18% / 43% | 15% / 41% |
| No disability | 26% / 47% | 25% / 41% | 19% / 39% | 15% / 36% |
| Disability | 31% / 48% | 25% / 42% | 21% / 36% | 21% / 34% |

Error rates are not equal between groups. The age group 55+ has only 105 to 117 students and is left out here; it is in
the JSON report. A real use would need this check on local data. More limitations: [modelling notes](modelling-notes.md).

## Attendance scanner (synthetic)
**Generated sheets, not real photos.** 20 sheets and 1,200 boxes per condition.

| Condition | Correct | Wrongly signed | Wrongly empty | Left to the lecturer |
|---|---|---|---|---|
| Flat, rotation, perspective, shadow, noise, blur, combined (each) | 1,200 | 0 | 0 | 0 |
| Small signatures | 1,197 | 0 | 0 | 3 |
| Stray pen marks | 949 | 6 | 0 | 245 |

Not tested: a real phone photo of a printed and signed sheet.

## Load test
`python -m app.cli load-test`: one server process with SQLite on a temporary copy of the demo database, on a Windows
computer with 12 logical processors that also ran the test clients. Users send requests without pauses, 8 seconds per level.

| Users at once | Requests | Failed | Requests/s | Median | 95th percentile |
|---|---|---|---|---|---|
| 1 | 465 | 0 | 57.8 | 11 ms | 33 ms |
| 10 | 402 | 0 | 47.7 | 151 ms | 499 ms |
| 30 | 357 | 0 | 38.1 | 498 ms | 1,245 ms |

The slowest page is the student detail (30 users: median 857 ms). Throughput does not grow with more users, so one
process is the limit. That is enough for a demo. A university-wide installation was not tested.

## Security check (own local application only)
| Topic | Check | Result |
|---|---|---|
| Access control | Every endpoint without login; each role; another lecturer's course | Refused |
| Login | SQL text as password, five wrong attempts, logout, expired session | Refused, blocked for 5 minutes |
| SQL injection | SQL in addresses and in a note | Refused, or stored as plain text; the tables are intact |
| Input validation | Invalid weeks, settings, dates, foreign student IDs | Refused |
| File upload | Not an image, TIFF named `.jpg`, 11 MB file | Refused |
| Path traversal | Four ways to reach a file outside the interface folder | Not served |
| Browser protection | Content security policy, `nosniff`, no caching of API answers, HttpOnly and SameSite cookie | Present |
| Secrets | Git history searched by file name for `.env`, databases, password file, model file, CSV data | None found |
| npm packages | `npm audit` | 0 known vulnerabilities |
| Python packages | 40 installed packages compared with osv.dev | 2 with entries, see below |

- **Pillow 13.0.0**, CVE-2026-137940 (moderate): a crash in `ImageMath` with a crafted TIFF. No fixed version is listed. The
  application does not use `ImageMath` and does not open TIFF, so it should not be reachable. Update when a fix appears.
- **pip 25.0.1:** several entries. pip installs packages and is not part of the running application. Update it before
  the next installation.

Remaining risks:
- The login block is per user name and in memory, so someone could lock out a user on purpose, and a restart clears it.
- The demo runs over HTTP on one computer. Real use needs HTTPS.
- The database file is not encrypted.
- The upload size is checked after the file has been received. Real use needs a limit in the web server.
- This was a basic check, not a penetration test.
