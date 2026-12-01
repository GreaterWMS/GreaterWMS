 
# ==========================================
# Backend: Django + Daphne + PostgreSQL
# ==========================================
FROM python:3.8.20-slim-bookworm AS backend

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /GreaterWMS

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       supervisor \
       build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY ./requirements.txt ./requirements.txt

RUN python -m pip install --no-cache-dir -r requirements.txt

COPY . .

RUN chmod +x ./backend_start.sh

EXPOSE 8008

CMD ["/GreaterWMS/backend_start.sh"]


# ==========================================
# Frontend: Quasar
# ==========================================
FROM node:14.19.3-buster-slim AS front

WORKDIR /GreaterWMS/templates

RUN yarn --version

COPY ./templates/package.json ./package.json
COPY ./templates/yarn.lock ./yarn.lock

RUN yarn install --frozen-lockfile

COPY ./web_start.sh ./web_start.sh

RUN chmod +x ./web_start.sh

EXPOSE 8080

CMD ["/GreaterWMS/templates/web_start.sh"]

