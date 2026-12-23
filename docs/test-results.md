# Test results

Measured on 23 December 2026. The numbers come from the files in `reports/` and from test runs of this version.

## Automated tests
125 tests passed, 0 failed (`python -m pytest`). `ruff` and the TypeScript check report no errors.

| Area | Files | Tests |
|---|---|---|
| API, end-to-end demo, security | `test_api`, `test_demo_e2e`, `test_security` | 33 |
| Scanner, simulated class and conversations, model | `test_scanner`, `test_simulated`, `test_contact_sim`, `test_model`, `test_robustness` | 30 |
| Import, features and leakage, rules and explanations, CSV | `test_oulad_import`, `test_features`, `test_rules`, `test_csv_source` | 62 |

## Risk model (real OULAD data)
Trained on 2013, tested on 2014. "At risk" means `Fail` or `Withdrawn`. Threshold 0.5. On 23 December the
score feature was changed from the plain average to the difference from the class average, and the models were trained again.
The settings were then chosen inside 2013, and later the 11 weekly models were replaced by one model for all weeks with 12 more
features (see the modelling notes). The table shows the current model.

| Week | Method | Precision | Recall | F1 | PR-AUC | ROC-AUC | Calibration error | Precision, top 10% | Recall, top 10% |
|---|---|---|---|---|---|---|---|---|---|
| 3 | Logistic regression | 0.599 | 0.608 | 0.603 | 0.636 | 0.687 | 0.085 | 0.805 | 0.183 |
| 3 | **Gradient boosting** | 0.609 | 0.592 | 0.600 | 0.673 | 0.707 | 0.048 | 0.814 | 0.185 |
| 3 | No activity in 2 weeks | 0.735 | 0.137 | 0.230 | – | – | – | – | – |
| 5 | Logistic regression | 0.669 | 0.533 | 0.593 | 0.664 | 0.728 | 0.067 | 0.849 | 0.199 |
| 5 | **Gradient boosting** | 0.653 | 0.582 | 0.616 | 0.695 | 0.736 | 0.046 | 0.866 | 0.203 |
| 5 | No activity in 2 weeks | 0.725 | 0.200 | 0.313 | – | – | – | – | – |
| 8 | Logistic regression | 0.704 | 0.580 | 0.636 | 0.718 | 0.775 | 0.052 | 0.919 | 0.224 |
| 8 | **Gradient boosting** | 0.690 | 0.609 | 0.647 | 0.744 | 0.785 | 0.042 | 0.920 | 0.224 |
| 8 | No activity in 2 weeks | 0.771 | 0.304 | 0.436 | – | – | – | – | – |
| 12 | Logistic regression | 0.752 | 0.601 | 0.668 | 0.790 | 0.821 | 0.021 | 0.950 | 0.243 |
| 12 | **Gradient boosting** | 0.723 | 0.656 | 0.688 | 0.802 | 0.832 | 0.031 | 0.961 | 0.246 |
| 12 | No activity in 2 weeks | 0.628 | 0.499 | 0.556 | – | – | – | – | – |

The system uses gradient boosting. It was chosen by cross-validation inside 2013, not from this table.

### Why are the 70-90% scores too high?
In week 8 the students with a score of 80-90% had an average score of 85%, but only 61% were really at risk. At 70-80% it was
75% against 66%. The page "Model Performansı" shows this. One course causes most of it: BBB 2014J (1737 of the test students).
Its first assignment counted 5% of the mark in 2013 but 0% in 2014J. Many students got a token score there: the lowest tenth
got 1 point or less, against 55 in the other terms. The model read this as failing. In the 80-90% range, 471 of the 1149 students
are from this course, and only 31% of them were at risk.

| Week 8, gradient boosting | Calibration error | 70-80%: score / real | 80-90%: score / real |
|---|---|---|---|
| All courses | 0.042 | 75% / 66% | 85% / 61% |
| Without BBB 2014J | 0.016 | 75% / 71% | 85% / 82% |

The second row only explains the error; the reported results keep all courses. A possible fix is to ignore scores of assignments
with no weight. It was found by looking at the test year, so it is not applied: it would need new test data to be judged fairly.

### Did the last change help?
Gradient boosting on 2014, previous version → current version:

| Week | PR-AUC | ROC-AUC | Precision, top 10% |
|---|---|---|---|
| 3 | 0.655 → 0.673 | 0.692 → 0.707 | 0.805 → 0.814 |
| 5 | 0.708 → 0.695 | 0.741 → 0.736 | 0.864 → 0.866 |
| 8 | 0.752 → 0.744 | 0.786 → 0.785 | 0.914 → 0.920 |
| 12 | 0.797 → 0.802 | 0.824 → 0.832 | 0.955 → 0.961 |

**Overall a tie:** better in weeks 3 and 12, slightly worse in weeks 5 and 8. We kept the new version because it was chosen inside
2013 before this comparison, and one model is easier to explain. The 2014 data has now been looked at several times during
development, so small differences on it should not be over-interpreted.

### Eleven different exams
`python -m app.cli test-robustness`. The same model and settings, trained again for each exam. No student is in both parts, and
nothing was chosen from these results. The cells show: at-risk students among 100 chosen at random → among the 10% with
the highest scores. B terms start in February, J terms in October.

| Trained on → tested on | Students (week 8) | Week 3 | Week 5 | Week 8 | Week 12 | ROC-AUC, week 8 |
|---|---|---|---|---|---|---|
| 2013B → 2013J | 7,463 | 42 → 82 | 41 → 85 | 40 → 92 | 39 → 97 | 0.79 |
| 2013 → 2014B | 6,211 | 49 → 87 | 48 → 93 | 46 → 95 | 44 → 99 | 0.81 |
| 2013 → 2014J | 8,792 | 41 → 76 | 39 → 81 | 38 → 90 | 36 → 94 | 0.77 |
| 2013 and 2014B → 2014J | 8,792 | 41 → 76 | 39 → 83 | 38 → 90 | 36 → 94 | 0.77 |
| 2013 without AAA → AAA 2014 | 342 | 28 → 51 | 27 → 80 | 26 → 69 | 24 → 79 | 0.76 |
| 2013 without BBB → BBB 2014 | 2,983 | 39 → 80 | 38 → 78 | 37 → 89 | 36 → 90 | 0.72 |
| 2013 without CCC → CCC 2014 | 3,214 | 53 → 87 | 50 → 93 | 48 → 96 | 45 → 97 | 0.82 |
| 2013 without DDD → DDD 2014 | 2,373 | 49 → 88 | 48 → 91 | 46 → 97 | 44 → 97 | 0.83 |
| 2013 without EEE → EEE 2014 | 1,579 | 36 → 86 | 35 → 91 | 34 → 97 | 32 → 99 | 0.84 |
| 2013 without FFF → FFF 2014 | 3,026 | 44 → 80 | 43 → 90 | 41 → 95 | 39 → 97 | 0.81 |
| 2013 without GGG → GGG 2014 | 1,486 | 39 → 61 | 39 → 72 | 38 → 75 | 37 → 97 | 0.71 |

- In every exam and every week the list was clearly better than a random choice.
- The quality depends on the course. AAA and GGG are the weakest; AAA is also small, so its top 10% is only about 34 students.
- The exams overlap (the course exams are parts of 2014), so they are not 11 independent proofs. All are UK distance courses.

### Confusion matrices, gradient boosting
| Week | Students | Correctly flagged | False alarms | Missed | Correctly not flagged |
|---|---|---|---|---|---|
| 3 | 15,783 | 4,129 | 2,657 | 2,844 | 6,153 |
| 5 | 15,431 | 3,852 | 2,046 | 2,766 | 6,767 |
| 8 | 15,003 | 3,770 | 1,692 | 2,419 | 7,122 |
| 12 | 14,504 | 3,731 | 1,429 | 1,958 | 7,386 |

### What this means
- **False alarms:** in week 3, about 4 of 10 flagged students later pass. The cost is an unnecessary friendly
  contact, which is why the wording is supportive and nothing happens automatically.
- **Missed students:** in week 3 about 4 of 10 at-risk students are not flagged, in week 12 a little more than one third.
  A low level is therefore not proof that a student is fine.
- **Limited time:** among the 10% with the highest scores, 81% (week 3) to 96% (week 12) were at risk. The ranked
  list is more reliable than the yes/no flag.
- **Compared with the simple rule:** until week 8 the rule is more precise but finds far fewer students. In week 12
  the model is better on both.
- Boosting is a little better than logistic regression.

### Fairness check, gradient boosting
False alarm rate / missed rate. These attributes are not model inputs.

| Group | Week 3 | Week 5 | Week 8 | Week 12 |
|---|---|---|---|---|
| Women | 24% / 51% | 26% / 47% | 22% / 45% | 19% / 38% |
| Men | 35% / 34% | 21% / 38% | 17% / 35% | 14% / 32% |
| Age 0–35 | 32% / 40% | 23% / 40% | 19% / 38% | 17% / 32% |
| Age 35–55 | 26% / 44% | 23% / 46% | 19% / 43% | 15% / 40% |
| No disability | 30% / 40% | 23% / 42% | 19% / 39% | 16% / 35% |
| Disability | 31% / 45% | 24% / 42% | 20% / 37% | 20% / 32% |

Error rates are not equal between groups. The age group 55+ has only 105 to 117 students and is left out here; it is in
the JSON report. A real use would need this check on local data. More limitations: [modelling notes](modelling-notes.md).

## Whom does the lecturer reach?
### Real data (OULAD 2014)
Of 100 students a lecturer talks to, how many really failed or withdrew later?

| Week | Chosen at random | Top 10% of the model |
|---|---|---|
| 3 | 44 | 81 |
| 5 | 43 | 87 |
| 8 | 41 | 92 |
| 12 | 39 | 96 |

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
| ÖRİS list | 33.3 | 26.8 | 10.7 | 2.4 | 2.4 ± 0.7 | 8 |
| Random choice, talk or lesson | 33.3 | 15.3 | 6.2 | 2.9 | 2.9 ± 0.8 | 8 |
| ÖRİS list, talk or lesson | 33.3 | 26.8 | 10.8 | 2.9 | 2.9 ± 0.8 | 8 |

- With the same number of conversations, ÖRİS reaches clearly more students who would fail than a random choice.
- Waiting for the midterm finds slightly more of them, but so late that few still pass.
- **ÖRİS does not lead to more passes than a random choice or the simple rule here;** the differences are within the margin. Its list
  also holds students who attend but have low grades, and students whose situation is already hard to turn around.
- "Talk or lesson" was added after the first run, with the same effect size: students whose strongest reason is low scores get
  extra teaching. It helps ÖRİS a little, but within the margin.
- We did not change the original assumptions after seeing the results.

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
