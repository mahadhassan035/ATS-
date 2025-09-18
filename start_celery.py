
#!/usr/bin/env python3
"""
Start Celery worker for background task processing
"""

import os
import subprocess
import sys
from pathlib import Path

def start_celery_worker():
    """Start Celery worker with proper configuration"""
    
    # Set environment variables for Celery
    os.environ['CELERY_BROKER_URL'] = 'redis://localhost:6379/0'
    os.environ['CELERY_RESULT_BACKEND'] = 'redis://localhost:6379/0'
    
    # Change to the correct directory
    os.chdir(Path(__file__).parent)
    
    # Start Celery worker
    cmd = [
        sys.executable, '-m', 'celery', 
        'worker', '-A', 'celery_app.app',
        '--loglevel=info',
        '--concurrency=2',
        '--pool=solo'  # Use solo pool for compatibility
    ]
    
    print("Starting Celery worker...")
    print(f"Command: {' '.join(cmd)}")
    
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as e:
        print(f"Celery worker failed to start: {e}")
        sys.exit(1)

if __name__ == "__main__":
    start_celery_worker()
