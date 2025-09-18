
"""
Celery tasks for automated email sequences
"""

import logging
from typing import Optional
from datetime import datetime
from celery import Celery
from sqlalchemy.orm import Session
from database import get_database_url
from celery_app import app
from services.email_service import email_service
from models import Application, User, Job
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)

# Database setup for tasks
engine = create_engine(get_database_url())
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_task_db():
    """Get database session for tasks"""
    return SessionLocal()

@app.task(bind=True, name='ats_email_tasks.send_welcome_email')
def send_welcome_email_task(self, application_id: int):
    """
    Send welcome email when candidate applies for a job
    """
    logger.info(f"Sending welcome email for application {application_id}")
    
    db = get_task_db()
    try:
        application = db.query(Application).filter(Application.id == application_id).first()
        if not application:
            logger.error(f"Application {application_id} not found")
            return {"error": "Application not found"}
        
        candidate = application.candidate
        job = application.job
        
        success = email_service.send_welcome_email(
            candidate_name=candidate.name,
            candidate_email=candidate.email,
            job_title=job.title,
            company_name="ATS Company"
        )
        
        if success:
            logger.info(f"Welcome email sent successfully for application {application_id}")
            return {"status": "success", "application_id": application_id}
        else:
            logger.error(f"Failed to send welcome email for application {application_id}")
            return {"error": "Email sending failed"}
            
    except Exception as e:
        logger.error(f"Error sending welcome email: {e}")
        return {"error": f"Welcome email task failed: {str(e)}"}
    finally:
        db.close()

@app.task(bind=True, name='ats_email_tasks.send_status_update_email')
def send_status_update_email_task(self, application_id: int, new_status: str):
    """
    Send email when application status changes
    """
    logger.info(f"Sending status update email for application {application_id}, status: {new_status}")
    
    db = get_task_db()
    try:
        application = db.query(Application).filter(Application.id == application_id).first()
        if not application:
            logger.error(f"Application {application_id} not found")
            return {"error": "Application not found"}
        
        candidate = application.candidate
        job = application.job
        
        success = email_service.send_status_update_email(
            candidate_name=candidate.name,
            candidate_email=candidate.email,
            job_title=job.title,
            status=new_status
        )
        
        if success:
            logger.info(f"Status update email sent successfully for application {application_id}")
            return {"status": "success", "application_id": application_id, "new_status": new_status}
        else:
            logger.error(f"Failed to send status update email for application {application_id}")
            return {"error": "Email sending failed"}
            
    except Exception as e:
        logger.error(f"Error sending status update email: {e}")
        return {"error": f"Status update email task failed: {str(e)}"}
    finally:
        db.close()

@app.task(bind=True, name='ats_email_tasks.send_interview_reminder')
def send_interview_reminder_task(self, application_id: int, interview_datetime: str, interview_type: str = "interview", additional_details: str = ""):
    """
    Send interview reminder email
    """
    logger.info(f"Sending interview reminder for application {application_id}")
    
    db = get_task_db()
    try:
        application = db.query(Application).filter(Application.id == application_id).first()
        if not application:
            logger.error(f"Application {application_id} not found")
            return {"error": "Application not found"}
        
        candidate = application.candidate
        job = application.job
        
        # Parse datetime string
        interview_date = datetime.fromisoformat(interview_datetime)
        
        success = email_service.send_interview_reminder(
            candidate_name=candidate.name,
            candidate_email=candidate.email,
            job_title=job.title,
            interview_date=interview_date,
            interview_type=interview_type,
            additional_details=additional_details
        )
        
        if success:
            logger.info(f"Interview reminder sent successfully for application {application_id}")
            return {"status": "success", "application_id": application_id}
        else:
            logger.error(f"Failed to send interview reminder for application {application_id}")
            return {"error": "Email sending failed"}
            
    except Exception as e:
        logger.error(f"Error sending interview reminder: {e}")
        return {"error": f"Interview reminder task failed: {str(e)}"}
    finally:
        db.close()

@app.task(bind=True, name='ats_email_tasks.send_rejection_email')
def send_rejection_email_task(self, application_id: int, personalized_message: Optional[str] = None):
    """
    Send rejection notification email
    """
    logger.info(f"Sending rejection email for application {application_id}")
    
    db = get_task_db()
    try:
        application = db.query(Application).filter(Application.id == application_id).first()
        if not application:
            logger.error(f"Application {application_id} not found")
            return {"error": "Application not found"}
        
        candidate = application.candidate
        job = application.job
        
        success = email_service.send_rejection_email(
            candidate_name=candidate.name,
            candidate_email=candidate.email,
            job_title=job.title,
            personalized_message=personalized_message
        )
        
        if success:
            logger.info(f"Rejection email sent successfully for application {application_id}")
            return {"status": "success", "application_id": application_id}
        else:
            logger.error(f"Failed to send rejection email for application {application_id}")
            return {"error": "Email sending failed"}
            
    except Exception as e:
        logger.error(f"Error sending rejection email: {e}")
        return {"error": f"Rejection email task failed: {str(e)}"}
    finally:
        db.close()

@app.task(bind=True, name='ats_email_tasks.send_bulk_interview_reminders')
def send_bulk_interview_reminders_task(self, application_ids: list, interview_datetime: str, interview_type: str = "interview", additional_details: str = ""):
    """
    Send interview reminders to multiple candidates
    """
    logger.info(f"Sending bulk interview reminders for {len(application_ids)} applications")
    
    results = []
    for app_id in application_ids:
        try:
            result = send_interview_reminder_task(None, app_id, interview_datetime, interview_type, additional_details)
            results.append({"application_id": app_id, "result": result})
        except Exception as e:
            logger.error(f"Failed to send reminder for application {app_id}: {e}")
            results.append({"application_id": app_id, "result": {"error": str(e)}})
    
    return {
        "status": "completed",
        "total_applications": len(application_ids),
        "results": results
    }
