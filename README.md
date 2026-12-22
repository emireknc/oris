# Student Risk Early Warning System

Shows lecturers which students may need support early, why, and what they could do about it.
The score supports a human decision. It must never affect grades or trigger penalties.

## Setup
```
python -m venv .venv
.venv\Scripts\activate
cd backend
pip install -r requirements.txt
python -m app.cli import-oulad
python -m app.cli import-simulated
python -m app.cli train
python -m pytest
```
The database is SQLite (`data/app.db`) by default. Set `DATABASE_URL` to use PostgreSQL.

## Real data
Download OULAD from https://archive.ics.uci.edu/dataset/349 and extract the CSV files into `data/raw/oulad/`:
`courses`, `assessments`, `studentInfo`, `studentRegistration`, `studentAssessment`, `studentVle`, `vle`.

Kuzilek J., Hlosta M., Zdrahal Z. (2017). Open University Learning Analytics dataset.
*Scientific Data* 4:170171. https://doi.org/10.1038/sdata.2017.171. Licence: CC BY 4.0.
