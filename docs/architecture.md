# ÖRİS architecture

All diagrams describe the system as built. Parts that do not exist yet are marked as planned.

## Block diagram
```mermaid
flowchart LR
    subgraph Sources
        O[OULAD CSV files<br/>real]
        S[Simulated class<br/>simulated]
        C[CSV folder<br/>own data]
        U[University systems<br/>planned, not connected]
    end
    subgraph Backend[Backend: Python]
        I[StudentDataSource<br/>validate, clean, aggregate]
        DB[(SQLite<br/>PostgreSQL untested)]
        F[features.py<br/>weekly cutoff]
        T[train.py<br/>evaluate.py]
        M[models.joblib]
        SC[scoring.py<br/>rules.py, explain.py]
        SN[scanner.py<br/>OpenCV]
        API[FastAPI<br/>roles, audit log]
    end
    UI[React interface<br/>Turkish]
    O --> I
    S --> I
    C --> I
    U -.-> I
    I --> DB
    DB --> F
    F --> T
    T --> M
    F --> SC
    M --> SC
    SC --> DB
    DB <--> API
    SN <--> API
    API <--> UI
```

## Data flow
Training uses only real data. Scoring of the demo class uses the trained model, but its results never return to the metrics.
```mermaid
flowchart TD
    R[Raw OULAD files] --> A[Weekly aggregates in the database]
    A --> X[Features at the end of week N]
    X --> Y13[2013 courses<br/>shared students removed]
    X --> Y14[2014 courses]
    Y13 --> TR[Train and calibrate]
    TR --> MO[One model for weeks 3 to 14]
    Y14 --> EV[Evaluate]
    MO --> EV
    EV --> RP[reports/model_metrics.json]
    SIM[Simulated class] --> XS[Features at the end of week N]
    XS --> P[Model probability]
    MO --> P
    SIM --> AT[Attendance rule<br/>not validated on real data]
    P --> CB[Combined level]
    AT --> CB
    P --> RE[Up to 3 reasons]
    CB --> LI[Ranked list for the advisor]
    RE --> LI
    LI --> H[The advisor decides whom to contact or refer to the lecturer]
```

## Use cases
```mermaid
flowchart LR
    L([Lecturer])
    A([Advisor])
    Y([Administrator])
    U1(View class overview)
    U2(View ranked list and reasons)
    U3(View student detail: lecturers only for referred students)
    U12(Refer a student to the lecturer)
    U13(View referred students and close a referral)
    U4(Record a contact)
    U14(Read and search the contacts)
    U5(Print roster)
    U6(Scan the attendance sheet)
    U7(Confirm uncertain boxes and save)
    U8(View model performance and data sources)
    U9(Change attendance rule, midterm week and retention)
    U10(View audit log)
    U11(Manage accounts)
    L --- U1
    L --- U3
    L --- U4
    L --- U5
    L --- U6
    L --- U13
    L --- U14
    U6 -. include .-> U7
    A --- U1
    A --- U2
    A --- U3
    A --- U14
    A --- U12
    A --- U13
    Y --- U8
    Y --- U9
    Y --- U10
    Y --- U11
```
Administrators cannot open student pages (data minimisation).

Lecturers have little time, so the advisor follows the risk list and passes a student on with a short note. The server
returns the ranked list to advisors only, and opens a student for a lecturer only after a referral (`get_enrollment` in
`backend/app/api/deps.py`). A lecturer still sees class totals and the attendance sheet of the own course.

Only the lecturer writes contact notes, because the lecturer talks to the student. The advisor reads them and can refer the
student again with new advice.

There is no self-registration. The administrator opens accounts, assigns the role and the courses, gives temporary
passwords and closes accounts (`backend/app/api/users.py`). Accounts are closed and not deleted, because contact notes
and the audit log refer to them; a closed account has an empty password hash. Everyone can change their own password.

## Class diagram
Most of the logic is written as plain functions. The diagram shows the classes, and the main modules as «module».
```mermaid
classDiagram
    class StudentDataSource {
        <<abstract>>
        +name: str
        +load() SourceBundle
    }
    class OuladSource
    class SimulatedSource
    class CsvSource
    class UniversitySource {
        planned, raises NotImplementedError
    }
    class SourceBundle {
        +courses, students, enrollments
        +weekly_activity
        +assessments, submissions
        +attendance
        +quality
    }
    class Tables
    class Snapshot {
        +week: int
    }
    class features {
        <<module>>
        +read_tables(con, source) Tables
        +snapshot_at(tables, week) Snapshot
        +build_features(tables, week)
    }
    class AttendanceRule {
        +row_medium, row_high
        +rate_medium, rate_high
        +rate_min_weeks
    }
    class rules {
        <<module>>
        +attendance_indicator(statuses, rule)
        +combine(probability, attendance)
    }
    class explain {
        <<module>>
        +explain(model, x, course)
    }
    class scoring {
        <<module>>
        +score_source(con, source, model_path)
    }
    class scanner {
        <<module>>
        +draw_sheets(title, week, names)
        +decode_upload(data)
        +read_sheet(gray, week, students) Sheet
    }
    class Sheet
    class Box
    StudentDataSource <|-- OuladSource
    StudentDataSource <|-- SimulatedSource
    StudentDataSource <|-- CsvSource
    StudentDataSource <|-- UniversitySource
    StudentDataSource ..> SourceBundle : returns
    Tables <|-- Snapshot
    features ..> Snapshot : creates
    scoring ..> features
    scoring ..> rules
    scoring ..> explain
    rules ..> AttendanceRule
    scanner ..> Sheet
    Sheet "1" *-- "many" Box
```

## Sequence: scan and save attendance
```mermaid
sequenceDiagram
    actor L as Lecturer
    participant UI as React interface
    participant API as FastAPI
    participant SN as scanner.py
    participant SC as scoring.py
    participant DB as Database
    L->>UI: Select week, upload photo
    UI->>API: POST /api/courses/{id}/scan
    API->>DB: Check session, role and course access
    API->>SN: decode_upload, read_sheet
    SN->>SN: Find markers, straighten page, measure ink
    SN-->>API: signed, empty or uncertain for each box
    API-->>UI: Result with close-ups (nothing is stored)
    L->>UI: Decide the uncertain boxes, confirm
    UI->>API: PUT /api/courses/{id}/attendance
    API->>DB: Replace the attendance of that week
    API->>SC: score_source
    SC->>DB: Replace risk scores and reasons
    API->>DB: Audit entry, commit
    API-->>UI: Number of saved students
```

## Sequence: open a student and record a contact
```mermaid
sequenceDiagram
    actor L as Lecturer
    participant UI as React interface
    participant API as FastAPI
    participant DB as Database
    L->>UI: Select a student in week N
    UI->>API: GET /api/students/{id}?week=N
    API->>DB: Check session, role and course access
    API->>DB: Read data up to the end of week N
    API->>DB: Audit entry "view_student"
    API-->>UI: Timeline, class average, reasons, contacts
    L->>UI: Enter date, channel and note
    UI->>API: POST /api/students/{id}/interventions
    API->>DB: Store the contact, close the referral, add an audit entry
    API-->>UI: Updated contact list
```

## ER diagram
```mermaid
erDiagram
    courses ||--o{ enrollments : has
    students ||--o{ enrollments : has
    students ||--o| student_demographics : "fairness check only"
    courses ||--o{ assessments : has
    enrollments ||--o{ weekly_activity : has
    enrollments ||--o{ submissions : has
    assessments ||--o{ submissions : receives
    enrollments ||--o{ attendance : has
    enrollments ||--o{ risk_scores : has
    enrollments ||--o{ interventions : has
    users ||--o{ interventions : writes
    enrollments ||--o{ referrals : has
    users ||--o{ referrals : writes
    users ||--o{ login_sessions : opens
    users ||--o{ course_access : has
    courses ||--o{ course_access : grants
    users |o--o{ audit_log : causes

    courses {
        int id PK
        string source
        string code
        string term
        string title
        int length_days
        date start_date
    }
    students {
        int id PK
        string source
        string pseudonym
    }
    student_demographics {
        int student_id PK, FK
        string gender
        string age_band
        bool disability
    }
    enrollments {
        int id PK
        int course_id FK
        int student_id FK
        int registered_day
        int unregistered_day
        string final_result
    }
    weekly_activity {
        int enrollment_id PK, FK
        int week PK
        int clicks
        int material_clicks
        int active_days
        int last_active_day
    }
    assessments {
        int id PK
        int course_id FK
        string external_id
        string kind
        int due_day
        float weight
    }
    submissions {
        int enrollment_id PK, FK
        int assessment_id PK, FK
        int submitted_day
        float score
        bool is_banked
    }
    attendance {
        int enrollment_id PK, FK
        int week PK
        string status
        string recorded_by
    }
    risk_scores {
        int enrollment_id PK, FK
        int week PK
        float probability
        string attendance_level
        string attendance_reason
        string combined_level
        json reasons
        string model_version
    }
    users {
        int id PK
        string username
        string password_hash
        string role
    }
    login_sessions {
        string token_hash PK
        int user_id FK
        int expires_at
    }
    course_access {
        int user_id PK, FK
        int course_id PK, FK
    }
    interventions {
        int id PK
        int enrollment_id FK
        int user_id FK
        date contacted_on
        string channel
        string note
        datetime created_at
    }
    referrals {
        int id PK
        int enrollment_id FK
        int user_id FK
        string note
        datetime created_at
        datetime closed_at
    }
    audit_log {
        int id PK
        datetime at
        int user_id FK
        string action
        string target
    }
    settings {
        string key PK
        json value
    }
```

## Data sources
| Source | Kind | Provides | Does not provide | Used for |
|---|---|---|---|---|
| OULAD | Real (UK distance learning, 2013–2014) | 22 course presentations, 28,785 students, 32,593 enrolments, weekly clicks, submissions, results | Physical attendance, date on which scores were returned | Training and all model metrics |
| Simulated class | Simulated | 60 fictional students, 14 weeks, activity, submissions, quiz scores, attendance | Final results | Demo only, never in metrics |
| CSV folder | Depends on the file | The same tables, from the user's own export | – | Import of other courses |
| University systems | Planned | – | – | Documented stub, no connection |

OULAD: Kuzilek J., Hlosta M., Zdrahal Z. (2017), *Scientific Data* 4:170171, CC BY 4.0.
