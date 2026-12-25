FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN DEBUG=1 python manage.py collectstatic --noinput && useradd -r app && install -d -o app -m 700 /data
USER app
CMD ["sh","-c","python manage.py migrate --noinput && python manage.py createcachetable && exec gunicorn config.wsgi -b 0.0.0.0:8000 -w 3"]
