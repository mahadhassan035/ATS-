from fastapi import APIRouter, Depends, HTTPException, status, File, UploadFile, BackgroundTasks, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
import shutil
import os
import uuid
import magic
from pathlib import Path
from database import get_db
from models import Application, ApplicationStatus, Job, User, UserRole, ResumeData, CandidateRanking, ProcessingStatus
from routes.auth import get_current_user, get_current_candidate, get_current_recruiter
# Import background tasks
from tasks.resume_tasks import parse_resume_task
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

# Pydantic models
class ApplicationCreate(BaseModel):
    job_id: int
    cover_letter: Optional[str] = None

class ApplicationResponse(BaseModel):
    id: int
    job_id: int
    job_title: str
    recruiter_name: str
    candidate_name: str
    candidate_email: str
    status: str
    cover_letter: Optional[str]
    resume_path: Optional[str]
    applied_at: str
    updated_at: str

    class Config:
        from_attributes = True

class StatusUpdate(BaseModel):
    status: ApplicationStatus

@router.post("/apply/{job_id}", response_model=ApplicationResponse)
async def apply_to_job(
    job_id: int,
    background_tasks: BackgroundTasks,
    cover_letter: Optional[str] = None,
    resume: Optional[UploadFile] = File(None),
    current_user: User = Depends(get_current_candidate),
    db: Session = Depends(get_db)
):
    # Check if job exists
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Check if already applied
    existing_application = db.query(Application).filter(
        Application.job_id == job_id,
        Application.candidate_id == current_user.id
    ).first()
    if existing_application:
        raise HTTPException(status_code=400, detail="Already applied to this job")

    # Handle resume upload
    resume_path = None
    if resume:
        # File size validation (10MB max)
        MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
        file_content = await resume.read()
        if len(file_content) > MAX_FILE_SIZE:
            raise HTTPException(status_code=400, detail="File size exceeds 10MB limit")

        # Reset file pointer for further reading
        await resume.seek(0)

        # Validate file type by content (not just extension)
        allowed_types = ["application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"]
        if resume.content_type not in allowed_types:
            raise HTTPException(status_code=400, detail="Only PDF and DOCX files are allowed")

        # Additional validation using python-magic for file content
        file_magic = magic.from_buffer(file_content, mime=True)
        if file_magic not in allowed_types:
            raise HTTPException(status_code=400, detail="File content does not match allowed types")

        # Create uploads directory
        upload_dir = Path("uploads")
        upload_dir.mkdir(exist_ok=True)

        # Generate secure, random filename
        file_extension = os.path.splitext(resume.filename)[1].lower()
        if file_extension not in [".pdf", ".docx"]:
            raise HTTPException(status_code=400, detail="Invalid file extension")

        secure_filename = f"{uuid.uuid4().hex}{file_extension}"
        resume_path = upload_dir / secure_filename

        # Save file
        with open(resume_path, "wb") as buffer:
            buffer.write(file_content)

        resume_path = str(resume_path)

    # Create application
    application = Application(
        job_id=job_id,
        candidate_id=current_user.id,
        cover_letter=cover_letter,
        resume_path=resume_path,
        status=ApplicationStatus.APPLIED
    )

    db.add(application)
    db.commit()
    db.refresh(application)

    # Trigger background resume parsing if resume was uploaded
    if resume_path:
        try:
            # Use FastAPI BackgroundTasks for reliable processing
            from tasks.resume_tasks import process_resume_directly
            background_tasks.add_task(process_resume_directly, application.id)
            print(f"Resume processing queued for application {application.id}")
        except Exception as e:
            print(f"Failed to queue resume processing: {e}")
            # Try immediate processing as last resort
            try:
                from tasks.resume_tasks import process_resume_directly
                process_resume_directly(application.id)
            except Exception as direct_error:
                print(f"Immediate processing also failed: {direct_error}")

    # Send welcome email
    try:
        from tasks.email_tasks import send_welcome_email_task
        background_tasks.add_task(lambda: send_welcome_email_task(application.id))
        logger.info(f"Welcome email queued for application {application.id}")
    except Exception as e:
        logger.error(f"Failed to queue welcome email: {e}")
        # Try sending immediately as fallback
        try:
            from services.email_service import email_service
            email_service.send_welcome_email(
                candidate_name=current_user.name,
                candidate_email=current_user.email,
                job_title=job.title,
                company_name="ATS Company"
            )
        except Exception as email_error:
            logger.error(f"Failed to send welcome email immediately: {email_error}")

    # Load related data for response
    db.refresh(application)

    return ApplicationResponse(
        id=application.id,
        job_id=application.job_id,
        job_title=application.job.title,
        recruiter_name=application.job.recruiter.name,
        candidate_name=application.candidate.name,
        candidate_email=application.candidate.email,
        status=application.status.value,
        cover_letter=application.cover_letter,
        resume_path=application.resume_path,
        applied_at=application.applied_at.isoformat(),
        updated_at=application.updated_at.isoformat()
    )

@router.get("/my-applications", response_model=List[ApplicationResponse])
async def get_my_applications(
    current_user: User = Depends(get_current_candidate),
    db: Session = Depends(get_db)
):
    applications = db.query(Application).join(Job).join(User).filter(
        Application.candidate_id == current_user.id
    ).order_by(Application.applied_at.desc()).all()

    return [
        ApplicationResponse(
            id=app.id,
            job_id=app.job_id,
            job_title=app.job.title,
            recruiter_name=app.job.recruiter.name,
            candidate_name=app.candidate.name,
            candidate_email=app.candidate.email,
            status=app.status.value,
            cover_letter=app.cover_letter,
            resume_path=app.resume_path,
            applied_at=app.applied_at.isoformat(),
            updated_at=app.updated_at.isoformat()
        )
        for app in applications
    ]

@router.get("/job/{job_id}/applications", response_model=List[ApplicationResponse])
async def get_job_applications(
    job_id: int,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    # Check if job belongs to current recruiter
    job = db.query(Job).filter(Job.id == job_id, Job.recruiter_id == current_user.id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found or not authorized")

    applications = db.query(Application).join(User).filter(
        Application.job_id == job_id
    ).order_by(Application.applied_at.desc()).all()

    return [
        ApplicationResponse(
            id=app.id,
            job_id=app.job_id,
            job_title=job.title,
            recruiter_name=current_user.name,
            candidate_name=app.candidate.name,
            candidate_email=app.candidate.email,
            status=app.status.value,
            cover_letter=app.cover_letter,
            resume_path=app.resume_path,
            applied_at=app.applied_at.isoformat(),
            updated_at=app.updated_at.isoformat()
        )
        for app in applications
    ]

@router.get("/recruiter/all-applications", response_model=List[ApplicationResponse])
async def get_all_applications_for_recruiter(
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    applications = db.query(Application).join(Job).join(User).filter(
        Job.recruiter_id == current_user.id
    ).order_by(Application.applied_at.desc()).all()

    return [
        ApplicationResponse(
            id=app.id,
            job_id=app.job_id,
            job_title=app.job.title,
            recruiter_name=current_user.name,
            candidate_name=app.candidate.name,
            candidate_email=app.candidate.email,
            status=app.status.value,
            cover_letter=app.cover_letter,
            resume_path=app.resume_path,
            applied_at=app.applied_at.isoformat(),
            updated_at=app.updated_at.isoformat()
        )
        for app in applications
    ]

@router.put("/{application_id}/status", response_model=ApplicationResponse)
async def update_application_status(
    application_id: int,
    status_update: StatusUpdate,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    # Find application and verify recruiter owns the job
    application = db.query(Application).join(Job).filter(
        Application.id == application_id,
        Job.recruiter_id == current_user.id
    ).first()

    if not application:
        raise HTTPException(status_code=404, detail="Application not found or not authorized")

    # Update status
    old_status = application.status
    application.status = status_update.status
    db.commit()
    db.refresh(application)

    # Send status update email if status changed
    if old_status != status_update.status:
        try:
            from tasks.email_tasks import send_status_update_email_task
            # Use background task for email sending
            import threading
            email_thread = threading.Thread(
                target=lambda: send_status_update_email_task(application.id, status_update.status.value)
            )
            email_thread.start()
            logger.info(f"Status update email queued for application {application.id}")
        except Exception as e:
            logger.error(f"Failed to queue status update email: {e}")
            # Try sending immediately as fallback
            try:
                from services.email_service import email_service
                email_service.send_status_update_email(
                    candidate_name=application.candidate.name,
                    candidate_email=application.candidate.email,
                    job_title=application.job.title,
                    status=status_update.status.value
                )
            except Exception as email_error:
                logger.error(f"Failed to send status update email immediately: {email_error}")

    return ApplicationResponse(
        id=application.id,
        job_id=application.job_id,
        job_title=application.job.title,
        recruiter_name=current_user.name,
        candidate_name=application.candidate.name,
        candidate_email=application.candidate.email,
        status=application.status.value,
        cover_letter=application.cover_letter,
        resume_path=application.resume_path,
        applied_at=application.applied_at.isoformat(),
        updated_at=application.updated_at.isoformat()
    )

@router.get("/download-resume/{application_id}")
async def download_resume(
    application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Authenticated endpoint to download resume files"""
    # Find the application
    application = db.query(Application).join(Job).filter(
        Application.id == application_id
    ).first()

    if not application:
        raise HTTPException(status_code=404, detail="Application not found")

    # Check authorization: candidate can download their own resume, recruiter can download resumes for their jobs
    if current_user.role == UserRole.CANDIDATE:
        if application.candidate_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized to download this resume")
    elif current_user.role == UserRole.RECRUITER:
        if application.job.recruiter_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized to download this resume")
    else:
        raise HTTPException(status_code=403, detail="Invalid user role")

    # Check if resume exists
    if not application.resume_path:
        raise HTTPException(status_code=404, detail="No resume found for this application")

    resume_path = Path(application.resume_path)
    if not resume_path.exists():
        raise HTTPException(status_code=404, detail="Resume file not found on disk")

    # Determine content type and filename for download
    file_extension = resume_path.suffix.lower()
    if file_extension == ".pdf":
        media_type = "application/pdf"
    elif file_extension == ".docx":
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        media_type = "application/octet-stream"

    # Generate a clean filename for download
    candidate_name = application.candidate.name.replace(" ", "_")
    job_title = application.job.title.replace(" ", "_")
    download_filename = f"{candidate_name}_{job_title}_resume{file_extension}"

    return FileResponse(
        path=str(resume_path),
        media_type=media_type,
        filename=download_filename
    )

@router.get("/job/{job_id}/ranked-candidates")
async def get_ranked_candidates(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_recruiter)
):
    """Get ranked candidates for a specific job"""
    try:
        # Get job
        job = db.query(Job).filter(Job.id == job_id, Job.recruiter_id == current_user.id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        # Get all applications for this job
        applications = db.query(Application).filter(Application.job_id == job_id).all()
        
        total_candidates = len(applications)
        scored_candidates = 0
        pending_scoring = 0
        
        # Get ranked candidates from CandidateRanking table
        rankings = db.query(CandidateRanking).filter(
            CandidateRanking.job_id == job_id,
            CandidateRanking.is_current == True
        ).order_by(CandidateRanking.overall_rank).all()

        ranked_candidates = []
        
        if rankings:
            # Use data from rankings table
            for ranking in rankings:
                application = db.query(Application).filter(Application.id == ranking.application_id).first()
                if application:
                    candidate = application.candidate
                    resume_data = db.query(ResumeData).filter(ResumeData.application_id == application.id).first()

                    # Determine processing status
                    has_resume = bool(application.resume_path)
                    processing_status = "completed"
                    if not has_resume:
                        processing_status = "no_resume"
                    elif application.processing_status:
                        processing_status = application.processing_status.value

                    candidate_info = {
                        "rank": ranking.overall_rank,
                        "candidate_name": candidate.name,
                        "candidate_email": candidate.email,
                        "application_id": application.id,
                        "overall_score": round(ranking.overall_fit_score or 0, 1),
                        "skill_score": round(ranking.technical_score or 0, 1),
                        "experience_score": round(ranking.experience_score or 0, 1),
                        "semantic_score": round(application.semantic_similarity_score or 0, 1),
                        "total_experience_years": resume_data.total_experience_years if resume_data else 0,
                        "education_level": resume_data.education_level if resume_data else "other",
                        "status": application.status.value,
                        "applied_at": application.applied_at.isoformat(),
                        "confidence_score": round((resume_data.confidence_score or 0) * 100, 0) if resume_data else 0,
                        "skills": resume_data.skills if resume_data and resume_data.skills else [],
                        "has_resume": has_resume,
                        "processing_status": processing_status
                    }
                    ranked_candidates.append(candidate_info)
                    if ranking.overall_fit_score and ranking.overall_fit_score > 0:
                        scored_candidates += 1
        else:
            # Fallback: use applications directly if no rankings exist
            for i, application in enumerate(applications, 1):
                candidate = application.candidate
                resume_data = db.query(ResumeData).filter(ResumeData.application_id == application.id).first()
                
                # Determine processing status
                has_resume = bool(application.resume_path)
                processing_status = "pending"
                if not has_resume:
                    processing_status = "no_resume"
                elif application.processing_status:
                    processing_status = application.processing_status.value

                overall_score = application.match_score or 0
                
                candidate_info = {
                    "rank": i,
                    "candidate_name": candidate.name,
                    "candidate_email": candidate.email,
                    "application_id": application.id,
                    "overall_score": round(overall_score, 1),
                    "skill_score": round(application.skill_match_score or 0, 1),
                    "experience_score": round(application.experience_match_score or 0, 1),
                    "semantic_score": round(application.semantic_similarity_score or 0, 1),
                    "total_experience_years": resume_data.total_experience_years if resume_data else 0,
                    "education_level": resume_data.education_level if resume_data else "other",
                    "status": application.status.value,
                    "applied_at": application.applied_at.isoformat(),
                    "confidence_score": round((resume_data.confidence_score or 0) * 100, 0) if resume_data else 0,
                    "skills": resume_data.skills if resume_data and resume_data.skills else [],
                    "has_resume": has_resume,
                    "processing_status": processing_status
                }
                ranked_candidates.append(candidate_info)
                if overall_score > 0:
                    scored_candidates += 1

        # Calculate pending scoring
        pending_scoring = total_candidates - scored_candidates

        return {
            "job_title": job.title,
            "job": {
                "id": job.id,
                "title": job.title
            },
            "total_candidates": total_candidates,
            "scored_candidates": scored_candidates,
            "pending_scoring": pending_scoring,
            "ranked_candidates": ranked_candidates
        }

    except Exception as e:
        logger.error(f"Error getting ranked candidates for job {job_id}: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to get ranked candidates: {str(e)}")


@router.post("/job/{job_id}/recalculate-scores")
async def recalculate_job_scores(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_recruiter)
):
    """Recalculate match scores for all applications to a specific job"""
    try:
        # Verify job ownership
        job = db.query(Job).filter(Job.id == job_id, Job.recruiter_id == current_user.id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        # Import the task functions
        from tasks.resume_tasks import calculate_basic_match_scores, update_candidate_rankings_task

        # Get all applications for this job that have resume data
        applications = db.query(Application).filter(Application.job_id == job_id).all()
        recalculated_count = 0
        
        for application in applications:
            resume_data = db.query(ResumeData).filter(ResumeData.application_id == application.id).first()
            if not resume_data:
                continue
                
            try:
                # Recalculate scores with new algorithm
                scores = calculate_basic_match_scores(resume_data, job)
                
                # Update application with new scores
                application.match_score = scores['overall_score']
                application.skill_match_score = scores['skill_score']
                application.experience_match_score = scores['experience_score']
                application.semantic_similarity_score = scores['semantic_score']
                
                recalculated_count += 1
                
            except Exception as score_error:
                logger.error(f"Error recalculating scores for application {application.id}: {score_error}")
                continue
        
        db.commit()
        
        # Update rankings
        try:
            update_candidate_rankings_task(None, job_id)  # self=None for direct call
        except Exception as ranking_error:
            logger.warning(f"Ranking update failed: {ranking_error}")

        return {
            "message": "Score recalculation completed",
            "job_id": job_id,
            "recalculated_count": recalculated_count
        }

    except Exception as e:
        logger.error(f"Error recalculating scores: {e}")
        raise HTTPException(status_code=500, detail="Failed to recalculate scores")

# Pydantic models for candidate search
class CandidateSearchResponse(BaseModel):
    candidate_id: int
    name: str
    email: str
    skills: List[str]
    total_experience_years: Optional[float]
    education_level: Optional[str]
    applications_count: int
    latest_application_date: Optional[str]
    
    class Config:
        from_attributes = True

@router.get("/search-candidates", response_model=List[CandidateSearchResponse])
async def search_candidates(
    skills: Optional[str] = Query(None, description="Search by skills (comma-separated)"),
    min_experience: Optional[float] = Query(None, description="Minimum years of experience"),
    max_experience: Optional[float] = Query(None, description="Maximum years of experience"), 
    education_level: Optional[str] = Query(None, description="Filter by education level (bachelor, master, phd, other)"),
    location: Optional[str] = Query(None, description="Search by location (from user profile)"),
    has_resume: Optional[bool] = Query(None, description="Filter candidates with/without resumes"),
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    """Search for candidates based on skills, experience, and other criteria"""
    try:
        # Start with base query - get all candidates with their latest resume data
        query = db.query(User).filter(User.role == UserRole.CANDIDATE)
        
        # Join with resume data if we need to filter by resume fields
        need_resume_join = any([skills, min_experience, max_experience, education_level, has_resume])
        
        if need_resume_join:
            # Get candidates with resume data
            query = query.join(ResumeData, User.id == ResumeData.candidate_id)
            
            if has_resume is False:
                # If filtering for candidates WITHOUT resumes, use a different approach
                query = db.query(User).filter(
                    User.role == UserRole.CANDIDATE,
                    ~User.id.in_(db.query(ResumeData.candidate_id).distinct())
                )
        elif has_resume is False:
            # Filter for candidates without any resume data
            query = query.filter(
                ~User.id.in_(db.query(ResumeData.candidate_id).distinct())
            )
        
        # Apply filters
        if skills and need_resume_join:
            skill_list = [skill.strip().lower() for skill in skills.split(",")]
            # Search in JSON skills field - this works for both PostgreSQL and SQLite
            skill_filters = []
            for skill in skill_list:
                skill_filters.append(ResumeData.skills.cast(Text).ilike(f"%{skill}%"))
            query = query.filter(or_(*skill_filters))
        
        if min_experience is not None and need_resume_join:
            query = query.filter(ResumeData.total_experience_years >= min_experience)
            
        if max_experience is not None and need_resume_join:
            query = query.filter(ResumeData.total_experience_years <= max_experience)
            
        if education_level and need_resume_join:
            query = query.filter(ResumeData.education_level.ilike(f"%{education_level}%"))
        
        # Search in user profile skills/experience for candidates without parsed resumes
        if skills and not need_resume_join:
            skill_list = [skill.strip() for skill in skills.split(",")]
            skill_filters = []
            for skill in skill_list:
                skill_filters.append(or_(
                    User.skills.ilike(f"%{skill}%"),
                    User.experience.ilike(f"%{skill}%")
                ))
            if skill_filters:
                query = query.filter(or_(*skill_filters))
        
        if location:
            # This would require adding location to User model or searching in resume data
            pass  # For now, skip location filtering
        
        # Get unique candidates (in case of multiple resume entries)
        if need_resume_join and has_resume is not False:
            candidates = query.distinct().all()
        else:
            candidates = query.all()
        
        # Build response with additional data
        response_data = []
        for candidate in candidates:
            # Get latest resume data for this candidate
            latest_resume = db.query(ResumeData).filter(
                ResumeData.candidate_id == candidate.id
            ).order_by(ResumeData.processed_at.desc()).first()
            
            # Get applications count and latest application
            applications = db.query(Application).filter(
                Application.candidate_id == candidate.id
            ).order_by(Application.applied_at.desc()).all()
            
            latest_application_date = None
            if applications:
                latest_application_date = applications[0].applied_at.isoformat()
            
            # Extract skills from resume data or user profile
            candidate_skills = []
            if latest_resume and latest_resume.skills:
                candidate_skills = latest_resume.skills if isinstance(latest_resume.skills, list) else []
            elif candidate.skills:
                # Parse skills from text field (simple comma-separated)
                candidate_skills = [skill.strip() for skill in candidate.skills.split(',') if skill.strip()]
            
            response_data.append(CandidateSearchResponse(
                candidate_id=candidate.id,
                name=candidate.name,
                email=candidate.email,
                skills=candidate_skills,
                total_experience_years=latest_resume.total_experience_years if latest_resume else None,
                education_level=latest_resume.education_level if latest_resume else None,
                applications_count=len(applications),
                latest_application_date=latest_application_date
            ))
        
        # Sort by relevance (candidates with more applications first, then by latest activity)
        response_data.sort(key=lambda x: (x.applications_count, x.latest_application_date or ""), reverse=True)
        
        return response_data
        
    except Exception as e:
        logger.error(f"Error searching candidates: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to search candidates: {str(e)}")

@router.get("/available-skills")
async def get_available_skills(
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    """Get a list of all available skills from candidate profiles and resumes for search suggestions"""
    try:
        all_skills = set()
        
        # Get skills from resume data
        resume_data_entries = db.query(ResumeData).filter(ResumeData.skills.isnot(None)).all()
        for entry in resume_data_entries:
            if entry.skills and isinstance(entry.skills, list):
                all_skills.update(entry.skills)
        
        # Get skills from user profiles
        candidates = db.query(User).filter(
            User.role == UserRole.CANDIDATE,
            User.skills.isnot(None)
        ).all()
        
        for candidate in candidates:
            if candidate.skills:
                profile_skills = [skill.strip() for skill in candidate.skills.split(',') if skill.strip()]
                all_skills.update(profile_skills)
        
        # Convert to sorted list and limit to top 100 most common skills
        skills_list = sorted(list(all_skills))[:100]
        
        return {
            "skills": skills_list,
            "total_unique_skills": len(skills_list)
        }
        
    except Exception as e:
        logger.error(f"Error getting available skills: {e}")
        raise HTTPException(status_code=500, detail="Failed to get available skills")