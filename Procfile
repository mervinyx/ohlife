web: gunicorn ohlife.wsgi:application --bind 0.0.0.0:${PORT:-8000} --log-file -
worker: celery -A ohlife worker --loglevel=INFO
beat: celery -A ohlife beat --loglevel=INFO

