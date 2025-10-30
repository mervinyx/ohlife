"""Celery application configuration for the OhLife project."""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ohlife.settings")


app = Celery("ohlife")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


@app.task(bind=True)
def debug_task(self):
    """Simple debug task to verify Celery wiring."""
    print(f"Request: {self.request!r}")

