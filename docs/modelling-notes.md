# Modelling notes

Numbers come from `reports/model_metrics.json`, produced by `python -m app.cli train`.

## Choices
| Topic | Choice | Reason |
|---|---|---|
| Cutoff | `snapshot_at` drops all later events and the outcome columns | One place to check for leakage |
| Click features | Compared with the course median or the student's own past | Normal activity differs widely between courses |
| Score feature | Each score minus the class average of the same assessment | 40 points is good in a hard exam with an average of 30. The reason for the change was fairness, not a better test result; the results hardly changed |
| Returned scores | Tutor-marked work counts 14 days after the later of deadline and submission; computer-marked work from the later of the two | OULAD has no return date, so 14 days is our assumption |
| Weeks | One model for weeks 3 to 14, with the week as an input; weeks 3, 5, 8 and 12 are the reported ones | More examples per model, and more stable when the term or the course changes |
| Split | Train 2013, test 2014, shared students removed from training | Imitates using last year's model this year |
| Settings | Features, methods and settings compared inside 2013 only | The test year influences nothing |
| Fixed directions | More missing work can never lower the risk, a better score can never raise it | Single predictions are easier to defend |
| Calibration | Sigmoid, on folds that keep each student together | Few parameters, easy to explain |
| Threshold | 0.5 | "More likely than not" for a calibrated probability |
| Unknown leaving day | 93 withdrawn records without a day are left out | We cannot tell whether they were still registered |

## Choosing the model (2013 only)
Every candidate had to pass three different tests. All use weeks 3, 5, 8 and 12, and no student is in both parts:
- **New students:** 5-fold cross-validation, repeated with 2 different divisions.
- **New term:** train on February 2013, test on October 2013. This is closest to real use.
- **New course:** leave out one course, train on the others.

Mean PR-AUC:

| Version | New students | New term | New course |
|---|---|---|---|
| Before: one model per week, 13 features | 0.770 | 0.688 | 0.693 |
| One model, 19 features | 0.768 | 0.710 | 0.705 |
| **One model, 25 features (chosen)** | 0.772 | 0.712 | 0.707 |
| One model, 37 features | 0.772 | 0.713 | 0.703 |

(The week number is an extra input and is not counted.)

What we learned:
- More than 50 extra features were tried. A more detailed history of activity, missing work and scores helped. Clicks on quizzes, forums
  and the home page added nothing on top of that.
- The method matters little. Random forest, extra trees, logistic regression and blends of them were within about 0.01 in the
  first test. A blend was slightly better, but harder to explain, so we left it out.
- Left out on purpose: activity before the term (our setting has none), class-level values that only reveal which course it
  is, the plain score (we compare with the class), and repeated attempts and course load (little gain for more personal data).
- **On 2014 the new version is a tie with the old one** (see the test results). The gain inside 2013 did not carry over. The data,
  not the method, sets the limit. Better results need new information, such as real attendance.

Other public datasets we looked at (descriptions only): UCI 697, Portugal, has no weekly activity; Mendeley fj67jtpfp8
has attendance, but one row per student instead of weeks, and its origin is unclear. Neither can replace OULAD here.

## Limitations
- Gradient boosting is only a little better than logistic regression.
- Week 3 is weak: about 4 of 10 students who later fail or withdraw are missed.
- The interface shows the courses AAA to GGG as "Ders 1" to "Ders 7", because the codes look like letter grades.
- CCC exists only in 2014, so the model never saw it in training. Its week 3 false alarm rate is far above the others.
- Predictions between 0.6 and 0.9 are often too high. The largest gap is in week 5: 0.85 predicted, 0.59 observed. We did
  not adjust for this, because that would mean tuning on the test year.
- A score relative to the class says nothing when the whole class struggles. The lecturer still sees the class average.
- The "no activity in the last 2 weeks" rule is precise but finds few students early. Its precision falls around week 12.
- `Withdrawn` includes people who left for reasons unrelated to study behaviour.
- OULAD is UK distance learning. Nothing here is validated for Sakarya or for face-to-face courses.
- The marking delay is an assumption. In the simulated class it applies to assignments, but not to quizzes.

## Levels, attendance rule and explanations
- Model level: medium from 0.5, high from 0.7. Medium starts at the evaluated threshold, so the reported
  precision and recall describe "medium or high".
- Attendance level (rule, NOT validated on real data): medium from 2 absences in a row or 20% absent, high from 3
  in a row or 30%. The rate needs 5 recorded weeks. Excused weeks are ignored. An administrator can change the limits.
- Combined level: the model level, raised by one step if the attendance level is higher. It is never lowered.
- Reasons: for each feature group we measure how much the score would fall if the student had the class median.
  The three largest falls are shown, if a true sentence can be written about them. These are associations, not causes.

## Scanner
`reports/scanner_synthetic.json` is measured on generated sheets, not on real photos. All decided boxes were right
under rotation, perspective, shadow, noise and blur. Stray pen marks in empty boxes are the weak point: about a
fifth of all boxes go to manual review and a few are wrongly read as signed. Any ink counts as a signature.

## Simulated class
Term dates and exam weeks follow Sakarya University's public 2026-2027 calendar: teaching 21 September to 27 December,
midterms 9 to 15 November (week 8), finals from 28 December. An administrator can change the midterm week. The week notes are labels only; the simulated behaviour does not change in exam weeks.
Calendar: https://ogrisl.sakarya.edu.tr/sites/ogrisl.sakarya.edu.tr/file/2026-2027_Yili_Akademik_Takvimi.pdf

60 fictional students, 14 weeks, five patterns, fixed seed. Week 14 has no attendance until the scanner fills it. It has no final results, so it cannot enter any metric.
Model scores on it only demonstrate the interface; they say nothing about accuracy.
The midterm ("Vize", week 8) is a hard simulated exam. Its score is known from week 10, after the assumed 14 marking days.
OULAD has no midterm of this kind, so the model treats it like any other marked assessment. Changing the midterm week in
the settings moves the label, not the simulated exam.
