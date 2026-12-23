# ÖRİS: Student Risk Monitoring System

ÖRİS stands for *Öğrenci Risk İzleme Sistemi*.

Shows academic advisors which students may need support early, why, and what they could do about it.
Advisors refer students to the lecturer when the course itself is the problem.
The score supports a human decision. It must never affect grades or trigger penalties.

## Setup
Needs Python 3.12 and Node.js. From the project folder:
```
python -m venv .venv
.venv\Scripts\activate
pip install -r backend/requirements.txt
cd frontend
npm install
npm run build
cd ../backend
python -m app.cli import-oulad
python -m app.cli train
python -m app.cli seed-demo
```

## Run the demo
From `backend/`: `python -m uvicorn --factory app.main:create_app`, then open http://localhost:8000.

- Users: `ogretim` (lecturer), `danisman` (advisor), `yonetici` (administrator).
  `seed-demo` creates random local passwords in `data/demo_users.json`.
  The administrator opens more accounts on the Yönetim page. `seed-demo` resets the three demo accounts only.
- `data/demo/yoklama-hafta-14.jpg` is a generated photo for the attendance scanner. Select week 14.
- Run `seed-demo` again before a presentation to remove earlier test entries.

Tests: `python -m pytest` in `backend/`. Load test: `python -m app.cli load-test`.
Simulated conversations: `python -m app.cli simulate-contacts`.
The database is SQLite (`data/app.db`) by default. `DATABASE_URL` selects PostgreSQL, which has not been tested yet.

## Documents
[Requirements](docs/requirements.md) · [Architecture and diagrams](docs/architecture.md) ·
[Modelling notes](docs/modelling-notes.md) · [Test results](docs/test-results.md) ·
[Project notes](docs/project-notes.md) · [Change log](docs/changelog.md)

## Real data
Download OULAD from https://archive.ics.uci.edu/dataset/349 and extract the CSV files into `data/raw/oulad/`:
`courses`, `assessments`, `studentInfo`, `studentRegistration`, `studentAssessment`, `studentVle`, `vle`.

Kuzilek J., Hlosta M., Zdrahal Z. (2017). Open University Learning Analytics dataset.
*Scientific Data* 4:170171. https://doi.org/10.1038/sdata.2017.171. Licence: CC BY 4.0.

The interface uses the Poppins font (SIL Open Font License 1.1). Its look is inspired by the student information system
of Sakarya University. There is no connection to that system, and no logo or data was taken from it.
