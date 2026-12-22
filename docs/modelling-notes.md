# Modelling notes

Numbers come from `reports/model_metrics.json`, produced by `python -m app.cli train`.

## Choices
| Topic | Choice | Reason |
|---|---|---|
| Cutoff | `snapshot_at` drops all later events and the outcome columns | One place to check for leakage |
| Click features | Compared with the course median or the student's own past | Normal activity differs widely between courses |
| Returned scores | Tutor-marked work counts 14 days after the later of deadline and submission; computer-marked work from the later of the two | OULAD has no return date, so 14 days is our assumption |
| Weeks | One model for each of weeks 3 to 14; weeks 3, 5, 8 and 12 are the reported ones | The demo replays every week; earlier weeks have too little history |
| Split | Train 2013, test 2014, shared students removed from training | Imitates using last year's model this year |
| Settings | Fixed in advance, not tuned; model type chosen by cross-validation inside 2013 | The test year influences nothing |
| Calibration | Sigmoid, on folds that keep each student together | Few parameters, easy to explain |
| Threshold | 0.5 | "More likely than not" for a calibrated probability |
| Unknown leaving day | 93 withdrawn records without a day are left out | We cannot tell whether they were still registered |

## Limitations
- Gradient boosting is only slightly better than logistic regression.
- Week 3 is weak: about half of the students who later fail or withdraw are missed.
- CCC exists only in 2014, so the model never saw it in training. Its week 3 false alarm rate is far above the others.
- In week 5, predictions between 0.7 and 0.8 are too high (0.75 predicted, 0.55 observed). Most of these
  students are in CCC and in BBB 2014J. CCC was not in training, and the BBB assessment plan changed
  between years. We did not adjust for this, because that would mean tuning on the test year.
- The "no activity in the last 2 weeks" rule is precise but finds few students early. Its precision falls around week 12.
- `Withdrawn` includes people who left for reasons unrelated to study behaviour.
- OULAD is UK distance learning. Nothing here is validated for Sakarya or for face-to-face courses.
- The marking delay is an assumption. In the simulated class it applies to assignments, but not to quizzes.

## Simulated class
60 fictional students, 14 weeks, five patterns, fixed seed. It has no final results, so it cannot enter any metric.
Model scores on it only demonstrate the interface; they say nothing about accuracy.
