"""PLANNED, not implemented: integration with a university's own systems.

We have no access to any university system, and this project does not try to reach one. A real integration
would need a written agreement, a KVKK assessment, and read-only access to:

- enrolments (student information system): student key, course, term, registration and withdrawal day
- activity (learning management system): student key, course, day, number of views
- assessments and submissions (learning management system): deadline, submission day, score, return day
- attendance: student key, course, week, status

It would replace student numbers with pseudonyms before anything is stored, and return the same
`SourceBundle` as the other sources. Nothing else in the system would have to change.
"""

from app.sources.base import SourceBundle, StudentDataSource


class UniversitySource(StudentDataSource):
    name = "university"

    def load(self) -> SourceBundle:
        raise NotImplementedError("University integration is planned. No system is connected.")
