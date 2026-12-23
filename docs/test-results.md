# Test results

Measured on 23 December 2026. The numbers come from the files in `reports/` and from test runs of this version.

## Automated tests
120 tests passed, 0 failed (`python -m pytest`). `ruff` and the TypeScript check report no errors.

| Area | Files | Tests |
|---|---|---|
| API, end-to-end demo, security | `test_api`, `test_demo_e2e`, `test_security` | 33 |
| Scanner, simulated class and conversations, model | `test_scanner`, `test_simulated`, `test_contact_sim`, `test_model` | 27 |
| Import, features and leakage, rules and explanations, CSV | `test_oulad_import`, `test_features`, `test_rules`, `test_csv_source` | 60 |

## Risk model (real OULAD data)
Trained on 2013, tested on 2014. "At risk" means `Fail` or `Withdrawn`. Threshold 0.5. On 23 December the
score feature was changed from the plain average to the difference from the class average, and the models were trained again.

| Week | Method | Precision | Recall | F1 | PR-AUC | ROC-AUC | Calibration error | Precision, top 10% | Recall, top 10% |
|---|---|---|---|---|---|---|---|---|---|
| 3 | Logistic regression | 0.599 | 0.607 | 0.603 | 0.652 | 0.691 | 0.058 | 0.798 | 0.181 |
| 3 | **Gradient boosting** | 0.616 | 0.524 | 0.566 | 0.656 | 0.692 | 0.039 | 0.797 | 0.181 |
| 3 | No activity in 2 weeks | 0.735 | 0.137 | 0.230 | – | – | – | – | – |
| 5 | Logistic regression | 0.666 | 0.546 | 0.600 | 0.698 | 0.734 | 0.053 | 0.869 | 0.203 |
| 5 | **Gradient boosting** | 0.645 | 0.589 | 0.616 | 0.700 | 0.737 | 0.041 | 0.856 | 0.201 |
| 5 | No activity in 2 weeks | 0.725 | 0.200 | 0.313 | – | – | – | – | – |
| 8 | Logistic regression | 0.696 | 0.591 | 0.639 | 0.737 | 0.777 | 0.042 | 0.908 | 0.221 |
| 8 | **Gradient boosting** | 0.690 | 0.615 | 0.650 | 0.759 | 0.790 | 0.030 | 0.919 | 0.224 |
| 8 | No activity in 2 weeks | 0.771 | 0.304 | 0.436 | – | – | – | – | – |
| 12 | Logistic regression | 0.708 | 0.631 | 0.668 | 0.780 | 0.808 | 0.053 | 0.952 | 0.244 |
| 12 | **Gradient boosting** | 0.739 | 0.628 | 0.679 | 0.796 | 0.823 | 0.025 | 0.955 | 0.244 |
| 12 | No activity in 2 weeks | 0.628 | 0.499 | 0.556 | – | – | – | – | – |

The system uses gradient boosting. It was chosen by cross-validation inside 2013, not from this table.

### Confusion matrices, gradient boosting
| Week | Students | Correctly flagged | False alarms | Missed | Correctly not flagged |
|---|---|---|---|---|---|
| 3 | 15,783 | 3,655 | 2,279 | 3,318 | 6,531 |
| 5 | 15,431 | 3,898 | 2,146 | 2,720 | 6,667 |
| 8 | 15,003 | 3,804 | 1,709 | 2,385 | 7,105 |
| 12 | 14,504 | 3,575 | 1,262 | 2,114 | 7,553 |

### What this means
- **False alarms:** in week 3, about 4 of 10 flagged students later pass. The cost is an unnecessary friendly
  contact, which is why the wording is supportive and nothing happens automatically.
- **Missed students:** in week 3 almost half of the at-risk students are not flagged, in week 12 a little more than one third.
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
| Women | 21% / 56% | 26% / 47% | 22% / 43% | 17% / 40% |
| Men | 30% / 42% | 23% / 37% | 17% / 35% | 12% / 35% |
| Age 0–35 | 28% / 46% | 25% / 40% | 20% / 37% | 15% / 36% |
| Age 35–55 | 21% / 51% | 23% / 45% | 18% / 43% | 13% / 41% |
| No disability | 25% / 48% | 24% / 41% | 19% / 39% | 14% / 38% |
| Disability | 30% / 48% | 26% / 41% | 20% / 37% | 19% / 35% |

Error rates are not equal between groups. The age group 55+ has only 105 to 117 students and is left out here; it is in
the JSON report. A real use would need this check on local data. More limitations: [modelling notes](modelling-notes.md).

## Whom does the lecturer reach?
### Real data (OULAD 2014)
Of 100 students a lecturer talks to, how many really failed or withdrew later?

| Week | Chosen at random | Top 10% of the model |
|---|---|---|
| 3 | 44 | 80 |
| 5 | 43 | 86 |
| 8 | 41 | 92 |
| 12 | 39 | 95 |

### Conversations during a term (SIMULATED)
`python -m app.cli simulate-contacts`. 30 fictional classes of 60 students. The risk model is the real one; the students, their reactions and
the results are simulated. **This is not evidence that conversations work.** Assumptions, fixed before the first run:
- At most 20 conversations per class with every method: 2 per week in weeks 3 to 12, or all of them in week 10 after the midterm results.
- 20%, 40% or 60% of the students listen. They move half of the way to high engagement from the next week on.
- Grade: 20% coursework, 30% midterm, 50% final exam. Pass at 50, without grading on a curve.

Without any conversation 44.3 of 100 students fail. If 40% listen (per 100 students):

| Method | Talked to | Would have failed | Of these listened | Of these passed | Fewer failures (95% margin) | Median week |
|---|---|---|---|---|---|---|
| Random choice | 33.3 | 15.3 | 6.2 | 2.7 | 2.7 ± 0.8 | 8 |
| No activity in 2 weeks | 23.0 | 17.2 | 7.6 | 2.9 | 2.9 ± 0.7 | 9 |
| Wait for the midterm, lowest marks | 33.3 | 27.9 | 11.7 | 0.7 | 0.7 ± 0.4 | 10 |
| ÖRİS list | 33.1 | 25.9 | 10.2 | 1.9 | 1.9 ± 0.7 | 8 |

- With the same number of conversations, ÖRİS reaches clearly more students who would fail than a random choice.
- Waiting for the midterm finds slightly more of them, but so late that few still pass.
- **ÖRİS does not lead to more passes than a random choice or the simple rule here.** It also lists students who attend but have low
  grades. Under our assumptions a conversation raises engagement and hardly helps them; they would need academic support.
- We did not change the assumptions after seeing this result.

A real answer needs a pilot: agree on the method in advance, contact students in some groups and not in comparable others,
and compare the pass rates. Ethics approval and the KVKK assessment come first.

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
| 1 | 498 | 0 | 62.2 | 11 ms | 29 ms |
| 10 | 390 | 0 | 46.9 | 143 ms | 564 ms |
| 30 | 402 | 0 | 43.5 | 430 ms | 1,323 ms |

The slowest page is the student detail (30 users: median 780 ms). Throughput does not grow with more users, so one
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
