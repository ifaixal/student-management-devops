# Student Management System: DevOps on Microsoft Azure

A small Flask application, deployed to one Azure App Service by two independent
CI/CD pipelines: Jenkins and GitHub Actions. Semester project for Cloud Computing.

## Features

- **Students**: add, list and delete students, with unique roll numbers.
- **Courses**: add courses and see how many students are enrolled.
- **Attendance**: mark each student present or absent for a date.
- **Dashboard** with totals, and `/health`, which reports the running commit.

## Technologies

Python 3.12, Flask, SQLite, pytest, Docker, Docker Hub, Jenkins, GitHub Actions,
Azure App Service, Azure Monitor.

## Run locally

```bash
git clone https://github.com/ifaixal/student-management-devops.git
cd student-management-devops
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
python wsgi.py            # http://127.0.0.1:8000
```

## Run with Docker

```bash
docker build -t student-management .
docker run -d --name sms -p 8000:8000 -e SECRET_KEY=change-me student-management
docker logs sms
docker rm -f sms
```

## Settings

| Variable | Purpose | Default |
| --- | --- | --- |
| `SECRET_KEY` | Signs session cookies | Random at each start |
| `PORT` | Port the server listens on | `8000` |
| `DATABASE_PATH` | SQLite file | Temporary folder |
| `SEED_DEMO_DATA` | Load demo records into an empty database | `true` |
| `LOG_LEVEL` | Application log level | `INFO` |

## Pipelines

| | Jenkins | GitHub Actions |
| --- | --- | --- |
| Definition | `Jenkinsfile` | `.github/workflows/` |
| Trigger | GitHub webhook | Push and pull request |
| Azure sign-in | Managed identity of the Jenkins VM | OpenID Connect |
| Image tag | `jenkins-<commit>` | `gha-<commit>` |

Both run the tests, build and publish the image, deploy with `scripts/deploy.sh`,
then wait in `scripts/verify.sh` until the site reports the new commit.

**Recover from a bad release:** run either pipeline by hand and enter a known-good
image tag as `ROLLBACK_TAG` (Jenkins) or `rollback_tag` (GitHub Actions).

`infra/create-azure.sh` creates the Azure resources.

## Limits

This is a demonstration. There is no login, so store only made-up data. The
database lives inside the container and resets on every deployment.
