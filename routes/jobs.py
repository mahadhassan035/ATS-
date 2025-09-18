from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from pydantic import BaseModel
from typing import List, Optional
from database import get_db
from models import Job, User, UserRole, Tag, JobCategory
from routes.auth import get_current_user, get_current_recruiter

router = APIRouter()

# Pydantic models
class JobCreate(BaseModel):
    title: str
    description: str
    requirements: str
    location: Optional[str] = None
    salary_range: Optional[str] = None
    category: JobCategory = JobCategory.OTHER
    tags: Optional[List[str]] = None

class JobUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    requirements: Optional[str] = None
    location: Optional[str] = None
    salary_range: Optional[str] = None
    category: Optional[JobCategory] = None
    tags: Optional[List[str]] = None

class JobResponse(BaseModel):
    id: int
    title: str
    description: str
    requirements: str
    location: Optional[str]
    salary_range: Optional[str]
    category: str
    tags: List[str]
    recruiter_name: str
    created_at: str
    
    class Config:
        from_attributes = True

@router.get("/", response_model=List[JobResponse])
async def get_jobs(
    search: Optional[str] = Query(None, description="Search in title, description, or requirements"),
    location: Optional[str] = Query(None, description="Filter by location"),
    category: Optional[JobCategory] = Query(None, description="Filter by job category"),
    tags: Optional[str] = Query(None, description="Filter by tags (comma-separated)"),
    db: Session = Depends(get_db)
):
    query = db.query(Job).join(User)
    
    if search:
        search_term = f"%{search}%"
        query = query.filter(
            or_(
                Job.title.ilike(search_term),
                Job.description.ilike(search_term),
                Job.requirements.ilike(search_term)
            )
        )
    
    if location:
        query = query.filter(Job.location.ilike(f"%{location}%"))
    
    if category:
        query = query.filter(Job.category == category)
    
    if tags:
        tag_list = [tag.strip() for tag in tags.split(",")]
        query = query.join(Job.tags).filter(Tag.name.in_(tag_list)).distinct()
    
    jobs = query.order_by(Job.created_at.desc()).all()
    
    return [
        JobResponse(
            id=job.id,
            title=job.title,
            description=job.description,
            requirements=job.requirements,
            location=job.location,
            salary_range=job.salary_range,
            category=job.category.value,
            tags=[tag.name for tag in job.tags],
            recruiter_name=job.recruiter.name,
            created_at=job.created_at.isoformat()
        )
        for job in jobs
    ]

@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(Job).join(User).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return JobResponse(
        id=job.id,
        title=job.title,
        description=job.description,
        requirements=job.requirements,
        location=job.location,
        salary_range=job.salary_range,
        category=job.category.value,
        tags=[tag.name for tag in job.tags],
        recruiter_name=job.recruiter.name,
        created_at=job.created_at.isoformat()
    )

def get_or_create_tags(db: Session, tag_names: List[str]) -> List[Tag]:
    """Helper function to get existing tags or create new ones"""
    tags = []
    for tag_name in tag_names:
        tag_name = tag_name.strip().lower()
        if tag_name:
            tag = db.query(Tag).filter(Tag.name == tag_name).first()
            if not tag:
                tag = Tag(name=tag_name)
                db.add(tag)
            tags.append(tag)
    return tags

@router.post("/", response_model=JobResponse)
async def create_job(
    job_data: JobCreate,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    job = Job(
        recruiter_id=current_user.id,
        title=job_data.title,
        description=job_data.description,
        requirements=job_data.requirements,
        location=job_data.location,
        salary_range=job_data.salary_range,
        category=job_data.category
    )
    
    db.add(job)
    db.flush()  # Get the ID without committing
    
    # Handle tags
    if job_data.tags:
        job_tags = get_or_create_tags(db, job_data.tags)
        job.tags.extend(job_tags)
    
    db.commit()
    db.refresh(job)
    
    return JobResponse(
        id=job.id,
        title=job.title,
        description=job.description,
        requirements=job.requirements,
        location=job.location,
        salary_range=job.salary_range,
        category=job.category.value,
        tags=[tag.name for tag in job.tags],
        recruiter_name=current_user.name,
        created_at=job.created_at.isoformat()
    )

@router.put("/{job_id}", response_model=JobResponse)
async def update_job(
    job_id: int,
    job_data: JobUpdate,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    job = db.query(Job).filter(Job.id == job_id, Job.recruiter_id == current_user.id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found or not authorized")
    
    # Update basic fields
    update_data = job_data.dict(exclude_unset=True, exclude={'tags'})
    for field, value in update_data.items():
        setattr(job, field, value)
    
    # Handle tags separately
    if job_data.tags is not None:
        # Clear existing tags
        job.tags.clear()
        if job_data.tags:
            new_tags = get_or_create_tags(db, job_data.tags)
            job.tags.extend(new_tags)
    
    db.commit()
    db.refresh(job)
    
    return JobResponse(
        id=job.id,
        title=job.title,
        description=job.description,
        requirements=job.requirements,
        location=job.location,
        salary_range=job.salary_range,
        category=job.category.value,
        tags=[tag.name for tag in job.tags],
        recruiter_name=current_user.name,
        created_at=job.created_at.isoformat()
    )

@router.delete("/{job_id}")
async def delete_job(
    job_id: int,
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    job = db.query(Job).filter(Job.id == job_id, Job.recruiter_id == current_user.id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found or not authorized")
    
    db.delete(job)
    db.commit()
    
    return {"message": "Job deleted successfully"}

@router.get("/recruiter/my-jobs", response_model=List[JobResponse])
async def get_my_jobs(
    current_user: User = Depends(get_current_recruiter),
    db: Session = Depends(get_db)
):
    jobs = db.query(Job).filter(Job.recruiter_id == current_user.id).order_by(Job.created_at.desc()).all()
    
    return [
        JobResponse(
            id=job.id,
            title=job.title,
            description=job.description,
            requirements=job.requirements,
            location=job.location,
            salary_range=job.salary_range,
            category=job.category.value,
            tags=[tag.name for tag in job.tags],
            recruiter_name=current_user.name,
            created_at=job.created_at.isoformat()
        )
        for job in jobs
    ]