FROM python:3.12-slim

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY wsgi.py .
COPY app ./app

# Set by the pipeline so the running site can say which build it is.
ARG GIT_SHA=local
ARG BUILT_BY=local
ENV GIT_SHA=$GIT_SHA BUILT_BY=$BUILT_BY PORT=8000 PYTHONUNBUFFERED=1

RUN useradd --no-create-home appuser
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import os,urllib.request as u; u.urlopen('http://127.0.0.1:%s/health' % os.environ['PORT'], timeout=4)"

# One worker, because the demo database is a file inside the container.
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 --access-logfile - wsgi:app"]
