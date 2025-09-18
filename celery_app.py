"""
Celery application configuration for background task processing
"""

import os
from celery import Celery

# Redis configuration
REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')

# Create Celery instance
app = Celery('ats_background_tasks')

# Configure Celery
app.conf.update(
    broker_url=REDIS_URL,
    result_backend=REDIS_URL,
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    # Task routing
    task_routes={
        'ats_background_tasks.parse_resume': {'queue': 'resume_parsing'},
        'ats_background_tasks.calculate_match_scores': {'queue': 'matching'},
        'ats_email_tasks.send_welcome_email': {'queue': 'emails'},
        'ats_email_tasks.send_status_update_email': {'queue': 'emails'},
        'ats_email_tasks.send_interview_reminder': {'queue': 'emails'},
        'ats_email_tasks.send_rejection_email': {'queue': 'emails'},
        'ats_email_tasks.send_bulk_interview_reminders': {'queue': 'emails'},
    },
    # Task result expiration
    result_expires=3600,
    # Worker configuration
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    worker_max_tasks_per_child=1000,
)

# Auto-discover tasks
app.autodiscover_tasks(['tasks'])

if __name__ == '__main__':
    app.start()