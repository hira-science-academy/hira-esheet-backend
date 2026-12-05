FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    poppler-utils fonts-dejavu-core fonts-freefont-ttf libraqm0 libfribidi0 libharfbuzz0b \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV BEHIND_PROXY=1 PORT=10000
CMD gunicorn -w 2 -b 0.0.0.0:${PORT} --timeout 90 app:app
