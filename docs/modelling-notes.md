# Modelling notes

Numbers come from `reports/model_metrics.json`, produced by `python -m app.cli train`.

## Choices
| Topic | Choice | Reason |
|---|---|---|
| Cutoff | `snapshot_at` drops all later events and the outcome columns | One place to check for leakage |
| Click features | Compared with the course median or the student's own past | Normal activity differs widely between courses |
| Score feature | Each score minus the class average of the same assessment | 40 points is good in a hard exam with an average of 30. The reason for the change was fairness, not a better test result; the results hardly changed |
| Returned scores | Tutor-marked work counts 14 days after the later of deadline and submission; computer-marked work from the later of the two | OULAD has no return date, so 14 days is our assumption |
| Weeks | One model for each of weeks 3 to 14; weeks 3, 5, 8 and 12 are the reported ones | The demo replays every week; earlier weeks have too little history |
| Split | Train 2013, test 2014, shared students removed from training | Imitates using last year's model this year |
| Settings | Nine settings of gradient boosting, random forest and extra trees compared by cross-validation inside 2013 | The test year influences nothing |
| Calibration | Sigmoid, on folds that keep each student together | Few parameters, easy to explain |
| Threshold | 0.5 | "More likely than not" for a calibrated probability |
| Unknown leaving day | 93 withdrawn records without a day are left out | We cannot tell whether they were still registered |

## Choosing the settings (2013 only)
Mean PR-AUC in 5-fold cross-validation, students kept together, weeks 3, 5, 8 and 12:

| Model | PR-AUC |
|---|---|
| **Boosting, 7 leaves (chosen)** | 0.771 |
| The same with repeated attempts and course load | 0.773 |
| Boosting, 15 leaves (used before) | 0.767 |
| Random forest | 0.767 |
| Extra trees | 0.765 |
| Boosting, 31 leaves | 0.759 |

All results lie close together, so the data, not the method, sets the limit. The two extra inputs were left out: +0.002 does
not justify collecting more data about students. On 2014 the new settings find 0.5 to 3 points more at-risk students, rank them
about equally well, and give slightly more false alarms in weeks 3, 8 and 12.

Other public datasets we looked at (descriptions only): UCI 697, Portugal, has no weekly activity; Mendeley fj67jtpfp8
has attendance, but one row per student instead of weeks, and its origin is unclear. Neither can replace OULAD here.

## Limitations
- Gradient boosting is only slightly better than logistic regression.
- Week 3 is weak: about half of the students who later fail or withdraw are missed.
- The interface shows the courses AAA to GGG as "Ders 1" to "Ders 7", because the codes look like letter grades.
- CCC exists only in 2014, so the model never saw it in training. Its week 3 false alarm rate is far above the others.
- Predictions between 0.6 and 0.9 are often too high. The largest gap is in week 5: 0.75 predicted, 0.57 observed. We did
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
