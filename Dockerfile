FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -r retech && mkdir /srv/instance
COPY app.py security.py compose_roles.py grants.sql ./
COPY src src
USER retech
CMD ["gunicorn","--bind","0.0.0.0:8000","--workers","2","--threads","2","--access-logfile","-","--access-logformat","%(m)s %(U)s %(s)s %(D)s","app:app"]
EXPOSE 8000
