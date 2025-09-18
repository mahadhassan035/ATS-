from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Enum, JSON, Float, Boolean, UniqueConstraint, Index, Table
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

Base = declarative_base()

class UserRole(str, enum.Enum):
    CANDIDATE = "candidate"
    RECRUITER = "recruiter"

class ApplicationStatus(str, enum.Enum):
    APPLIED = "applied"
    SHORTLISTED = "shortlisted"
    INTERVIEW = "interview"
    REJECTED = "rejected"
    HIRED = "hired"

class ProcessingStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class JobCategory(str, enum.Enum):
    IT = "it"
    FINANCE = "finance"
    MARKETING = "marketing"
    SALES = "sales"
    HEALTHCARE = "healthcare"
    EDUCATION = "education"
    ENGINEERING = "engineering"
    DESIGN = "design"
    OPERATIONS = "operations"
    HR = "hr"
    OTHER = "other"

# Many-to-many table for jobs and tags
job_tags_table = Table(
    'job_tags', Base.metadata,
    Column('job_id', Integer, ForeignKey('jobs.id'), primary_key=True),
    Column('tag_id', Integer, ForeignKey('tags.id'), primary_key=True)
)

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(Enum(UserRole), nullable=False)
    skills = Column(Text)  # For candidates
    experience = Column(Text)  # For candidates
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    jobs_posted = relationship("Job", back_populates="recruiter", cascade="all, delete-orphan")
    applications = relationship("Application", back_populates="candidate", cascade="all, delete-orphan")
    resume_data = relationship("ResumeData", back_populates="candidate", cascade="all, delete-orphan")

class Tag(Base):
    __tablename__ = "tags"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    jobs = relationship("Job", secondary=job_tags_table, back_populates="tags")

class Job(Base):
    __tablename__ = "jobs"
    
    id = Column(Integer, primary_key=True, index=True)
    recruiter_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    requirements = Column(Text, nullable=False)
    location = Column(String(100))
    salary_range = Column(String(50))
    category = Column(Enum(JobCategory), default=JobCategory.OTHER, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    recruiter = relationship("User", back_populates="jobs_posted")
    applications = relationship("Application", back_populates="job", cascade="all, delete-orphan")
    tags = relationship("Tag", secondary=job_tags_table, back_populates="jobs")
    # New: Job embeddings for semantic matching
    job_embedding = relationship("JobEmbedding", back_populates="job", uselist=False, cascade="all, delete-orphan")

class Application(Base):
    __tablename__ = "applications"
    
    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    candidate_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    resume_path = Column(String(255))
    cover_letter = Column(Text)
    status = Column(Enum(ApplicationStatus), default=ApplicationStatus.APPLIED)
    applied_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # New fields for enhanced ATS functionality
    processing_status = Column(Enum(ProcessingStatus), default=ProcessingStatus.PENDING)
    match_score = Column(Float)  # Precomputed match score (0-100)
    skill_match_score = Column(Float)  # Skills-specific match score
    experience_match_score = Column(Float)  # Experience-specific match score
    semantic_similarity_score = Column(Float)  # Embedding-based similarity
    parsed_at = Column(DateTime)  # When resume parsing was completed
    
    # Relationships
    job = relationship("Job", back_populates="applications")
    candidate = relationship("User", back_populates="applications")
    resume_data = relationship("ResumeData", back_populates="application", uselist=False, cascade="all, delete-orphan")

class ResumeData(Base):
    """Stores structured data extracted from resume parsing"""
    __tablename__ = "resume_data"
    
    id = Column(Integer, primary_key=True, index=True)
    candidate_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    application_id = Column(Integer, ForeignKey("applications.id"))  # Optional: specific to application
    
    # Raw content
    raw_text = Column(Text)  # Extracted text from PDF/DOCX
    original_filename = Column(String(255))
    
    # Parsed structured data (JSON fields)
    skills = Column(JSON)  # ["Python", "Machine Learning", ...]
    experience = Column(JSON)  # [{"company": "...", "role": "...", "years": 2}, ...]
    education = Column(JSON)  # [{"degree": "...", "university": "...", "year": 2020}, ...]
    personal_info = Column(JSON)  # {"name": "...", "email": "...", "phone": "..."}
    work_history = Column(JSON)  # Detailed work history
    certifications = Column(JSON)  # Professional certifications
    
    # Computed metrics
    total_experience_years = Column(Float)
    education_level = Column(String(50))  # "bachelor", "master", "phd", etc.
    
    # Processing metadata
    processed_at = Column(DateTime, default=datetime.utcnow)
    processing_model = Column(String(100))  # Which LLM model was used
    confidence_score = Column(Float)  # Overall parsing confidence
    
    # Embedding storage
    text_embedding = Column(JSON)  # Serialized embedding vector
    skills_embedding = Column(JSON)  # Skills-specific embedding
    
    # Relationships
    candidate = relationship("User", back_populates="resume_data")
    application = relationship("Application", back_populates="resume_data")
    
    # Table indexes for performance
    __table_args__ = (
        Index('idx_resume_data_candidate', 'candidate_id'),
        Index('idx_resume_data_application', 'application_id'),
    )

class JobEmbedding(Base):
    """Stores job description embeddings for semantic matching"""
    __tablename__ = "job_embeddings"
    
    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False, unique=True)
    
    # Job processing data
    processed_text = Column(Text)  # Cleaned and processed job description
    required_skills = Column(JSON)  # Extracted required skills
    preferred_skills = Column(JSON)  # Extracted preferred skills
    
    # Embeddings
    description_embedding = Column(JSON)  # Job description embedding
    requirements_embedding = Column(JSON)  # Requirements-specific embedding
    
    # Processing metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    processing_model = Column(String(100))
    
    # Relationships
    job = relationship("Job", back_populates="job_embedding")

class CandidateRanking(Base):
    """Stores precomputed candidate rankings for jobs"""
    __tablename__ = "candidate_rankings"
    
    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    application_id = Column(Integer, ForeignKey("applications.id"), nullable=False)
    
    # Ranking metrics
    overall_rank = Column(Integer)  # 1, 2, 3, ... within this job
    percentile_rank = Column(Float)  # 0-100 percentile
    
    # Detailed scoring breakdown
    skill_match_count = Column(Integer)  # Number of matching skills
    required_skills_matched = Column(Integer)
    total_required_skills = Column(Integer)
    experience_gap = Column(Float)  # Years difference from requirement
    
    # Composite scores
    technical_score = Column(Float)
    experience_score = Column(Float)
    education_score = Column(Float)
    overall_fit_score = Column(Float)
    
    # Metadata
    computed_at = Column(DateTime, default=datetime.utcnow)
    is_current = Column(Boolean, default=True)  # For tracking ranking updates
    
    # Relationships
    job = relationship("Job")
    application = relationship("Application")
    
    # Table constraints and indexes
    __table_args__ = (
        UniqueConstraint('job_id', 'application_id', name='unique_job_application_ranking'),
        Index('idx_candidate_rankings_job_id', 'job_id'),
        Index('idx_candidate_rankings_job_rank', 'job_id', 'overall_rank'),
        Index('idx_candidate_rankings_job_score', 'job_id', 'overall_fit_score')
    )