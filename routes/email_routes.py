
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
import logging

from database import get_db
from models import Application, User, Job, UserRole
from routes.auth import get_current_recruiter
from tasks.email_tasks import send_interview_reminder_task, send_bulk_interview_reminders_task, send_rejection_email_task
from services.email_service import email_service

logger = logging.getLogger(__name__)
router = APIRouter()

class InterviewReminderRequest(BaseModel):
    application_ids: List[int]
    interview_datetime: str  # ISO format datetime string
    interview_type: str = "interview"
    additional_details: Optional[str] = ""

class BulkRejectionRequest(BaseModel):
    application_ids: List[int]
    personalized_message: Optional[str] = None

class TestEmailRequest(BaseModel):
    email_type: str  # "welcome", "status_update", "interview_reminder", "rejection"
    recipient_email: str
    test_data: dict = {}

@router.post("/send-interview-reminders")
async def send_interview_reminders(
    request: InterviewReminderRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    """Send interview reminders to selected candidates"""
    try:
        # Validate that all applications belong to current recruiter's jobs
        applications = db.query(Application).join(Job).filter(
            Application.id.in_(request.application_ids),
            Job.recruiter_id == current_user.id
        ).all()
        
        if len(applications) != len(request.application_ids):
            raise HTTPException(status_code=403, detail="Some applications don't belong to your jobs")
        
        # Parse datetime
        try:
            interview_date = datetime.fromisoformat(request.interview_datetime)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid datetime format. Use ISO format.")
        
        # Send bulk reminders
        background_tasks.add_task(
            lambda: send_bulk_interview_reminders_task(
                request.application_ids,
                request.interview_datetime,
                request.interview_type,
                request.additional_details
            )
        )
        
        return {
            "message": "Interview reminders queued successfully",
            "application_count": len(request.application_ids),
            "interview_datetime": request.interview_datetime
        }
        
    except Exception as e:
        logger.error(f"Error sending interview reminders: {e}")
        raise HTTPException(status_code=500, detail="Failed to send interview reminders")

@router.post("/send-bulk-rejections")
async def send_bulk_rejections(
    request: BulkRejectionRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    """Send rejection emails to selected candidates"""
    try:
        # Validate that all applications belong to current recruiter's jobs
        applications = db.query(Application).join(Job).filter(
            Application.id.in_(request.application_ids),
            Job.recruiter_id == current_user.id
        ).all()
        
        if len(applications) != len(request.application_ids):
            raise HTTPException(status_code=403, detail="Some applications don't belong to your jobs")
        
        # Send rejection emails
        for app_id in request.application_ids:
            background_tasks.add_task(
                lambda aid=app_id: send_rejection_email_task(aid, request.personalized_message)
            )
        
        return {
            "message": "Rejection emails queued successfully",
            "application_count": len(request.application_ids)
        }
        
    except Exception as e:
        logger.error(f"Error sending bulk rejections: {e}")
        raise HTTPException(status_code=500, detail="Failed to send rejection emails")

@router.post("/send-individual-reminder/{application_id}")
async def send_individual_reminder(
    application_id: int,
    interview_datetime: str,
    interview_type: str = "interview",
    additional_details: str = "",
    background_tasks: BackgroundTasks = None,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    """Send interview reminder to individual candidate"""
    try:
        # Validate application belongs to current recruiter
        application = db.query(Application).join(Job).filter(
            Application.id == application_id,
            Job.recruiter_id == current_user.id
        ).first()
        
        if not application:
            raise HTTPException(status_code=404, detail="Application not found or not authorized")
        
        # Parse datetime
        try:
            interview_date = datetime.fromisoformat(interview_datetime)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid datetime format. Use ISO format.")
        
        # Send reminder
        if background_tasks:
            background_tasks.add_task(
                lambda: send_interview_reminder_task(application_id, interview_datetime, interview_type, additional_details)
            )
            return {"message": "Interview reminder queued successfully"}
        else:
            # Send immediately
            result = send_interview_reminder_task(application_id, interview_datetime, interview_type, additional_details)
            return {"message": "Interview reminder sent", "result": result}
        
    except Exception as e:
        logger.error(f"Error sending individual reminder: {e}")
        raise HTTPException(status_code=500, detail="Failed to send interview reminder")

@router.post("/test-email")
async def test_email(
    request: TestEmailRequest,
    current_user: User = Depends(get_current_recruiter)
):
    """Send test email to verify email configuration"""
    try:
        if request.email_type == "welcome":
            success = email_service.send_welcome_email(
                candidate_name=request.test_data.get("candidate_name", "Test Candidate"),
                candidate_email=request.recipient_email,
                job_title=request.test_data.get("job_title", "Test Position"),
                company_name="ATS Company"
            )
        elif request.email_type == "status_update":
            success = email_service.send_status_update_email(
                candidate_name=request.test_data.get("candidate_name", "Test Candidate"),
                candidate_email=request.recipient_email,
                job_title=request.test_data.get("job_title", "Test Position"),
                status=request.test_data.get("status", "shortlisted")
            )
        elif request.email_type == "interview_reminder":
            interview_date = datetime.now().replace(hour=14, minute=0, second=0, microsecond=0)
            success = email_service.send_interview_reminder(
                candidate_name=request.test_data.get("candidate_name", "Test Candidate"),
                candidate_email=request.recipient_email,
                job_title=request.test_data.get("job_title", "Test Position"),
                interview_date=interview_date,
                interview_type="video call"
            )
        elif request.email_type == "rejection":
            success = email_service.send_rejection_email(
                candidate_name=request.test_data.get("candidate_name", "Test Candidate"),
                candidate_email=request.recipient_email,
                job_title=request.test_data.get("job_title", "Test Position")
            )
        else:
            raise HTTPException(status_code=400, detail="Invalid email type")
        
        if success:
            return {"message": f"Test {request.email_type} email sent successfully"}
        else:
            raise HTTPException(status_code=500, detail="Failed to send test email")
            
    except Exception as e:
        logger.error(f"Error sending test email: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to send test email: {str(e)}")

@router.get("/email-stats")
async def get_email_stats(
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    """Get email statistics for recruiter's jobs"""
    try:
        # Get all applications for recruiter's jobs
        applications = db.query(Application).join(Job).filter(
            Job.recruiter_id == current_user.id
        ).all()
        
        total_applications = len(applications)
        status_counts = {}
        
        for app in applications:
            status = app.status.value
            status_counts[status] = status_counts.get(status, 0) + 1
        
        return {
            "total_applications": total_applications,
            "status_breakdown": status_counts,
            "email_automation": {
                "welcome_emails": total_applications,  # All applications get welcome emails
                "status_updates": sum(1 for app in applications if app.status.value != "applied"),
                "potential_interview_reminders": status_counts.get("interview", 0),
                "potential_rejections": status_counts.get("rejected", 0)
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting email stats: {e}")
        raise HTTPException(status_code=500, detail="Failed to get email statistics")
