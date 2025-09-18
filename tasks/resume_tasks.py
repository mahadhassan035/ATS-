"""
Celery tasks for background resume processing, parsing, and candidate scoring
"""

import os
import logging
from typing import Dict, Any, List
from celery import Celery
from sqlalchemy.orm import Session
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Import our models and services
from models import Application, ResumeData, Job, User, CandidateRanking, JobEmbedding, ProcessingStatus
from services.resume_parser import ResumeParser, ResumeParsingError
from database import get_database_url
from celery_app import app

# Import AI/ML libraries
try:
    from sentence_transformers import SentenceTransformer
    import numpy as np
    from sklearn.metrics.pairwise import cosine_similarity
except ImportError:
    SentenceTransformer = None
    np = None
    cosine_similarity = None

# Setup logging
logger = logging.getLogger(__name__)

# Database setup for tasks
engine = create_engine(get_database_url())
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_task_db():
    """Get database session for tasks"""
    return SessionLocal()

# Initialize embedding model globally (reuse across tasks)
EMBEDDING_MODEL = None

def get_embedding_model():
    """Lazy load embedding model"""
    global EMBEDDING_MODEL
    if EMBEDDING_MODEL is None:
        if SentenceTransformer is None:
            raise ImportError("sentence-transformers not installed")
        EMBEDDING_MODEL = SentenceTransformer('all-MiniLM-L6-v2')  # Lightweight, fast model
    return EMBEDDING_MODEL

@app.task(bind=True, name='ats_background_tasks.parse_resume')
def parse_resume_task(self, application_id: int):
    """
    Background task to parse uploaded resume and extract structured data
    
    Args:
        application_id: ID of the application with uploaded resume
    """
    logger.info(f"Starting resume parsing task for application {application_id}")
    
    db = get_task_db()
    try:
        # Update processing status
        application = db.query(Application).filter(Application.id == application_id).first()
        if not application:
            logger.error(f"Application {application_id} not found")
            return {"error": "Application not found"}
        
        if not application.resume_path:
            logger.error(f"No resume file found for application {application_id}")
            return {"error": "No resume file found"}
        
        application.processing_status = ProcessingStatus.PROCESSING
        db.commit()
        
        # Initialize resume parser
        try:
            # Hard-coded Groq API key as requested
            groq_api_key = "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"
            
            parser = ResumeParser()
        except Exception as e:
            logger.error(f"Failed to initialize resume parser: {e}")
            application.processing_status = ProcessingStatus.FAILED
            db.commit()
            return {"error": f"Parser initialization failed: {str(e)}"}
        
        # Parse the resume with hybrid approach (LLM + spaCy + Regex)
        try:
            parsing_result = parser.parse_resume(application.resume_path)
            logger.info(f"Hybrid resume parsing completed for application {application_id}")
        except ResumeParsingError as e:
            logger.error(f"Resume parsing failed for application {application_id}: {e}")
            application.processing_status = ProcessingStatus.FAILED
            db.commit()
            
            # Try to create basic resume data even if parsing failed
            try:
                basic_resume_data = ResumeData(
                    candidate_id=application.candidate_id,
                    application_id=application.id,
                    raw_text="Resume parsing failed",
                    original_filename=Path(application.resume_path).name if application.resume_path else "unknown",
                    skills=[],
                    experience=[],
                    education=[],
                    personal_info={"name": "Unknown"},
                    work_history=[],
                    certifications=[],
                    total_experience_years=0.0,
                    education_level='other',
                    processed_at=datetime.utcnow(),
                    processing_model="failed",
                    confidence_score=0.0,
                    text_embedding=None,
                    skills_embedding=None
                )
                db.add(basic_resume_data)
                db.commit()
                logger.info(f"Created basic resume data record for failed parsing: application {application_id}")
            except Exception as fallback_error:
                logger.error(f"Failed to create basic resume data: {fallback_error}")
            
            return {"error": f"Resume parsing failed: {str(e)}"}
        
        # Generate embeddings
        try:
            embeddings = generate_resume_embeddings(parsing_result)
            logger.info(f"Embeddings generated for application {application_id}")
        except Exception as e:
            logger.error(f"Embedding generation failed: {e}")
            embeddings = {"text_embedding": None, "skills_embedding": None}
        
        # Save structured data to database
        parsed_data = parsing_result['parsed_data']
        resume_data = ResumeData(
            candidate_id=application.candidate_id,
            application_id=application.id,
            raw_text=parsing_result['raw_text'],
            original_filename=parsing_result['original_filename'],
            skills=parsed_data.get('skills', []),
            experience=parsed_data.get('experience', []),
            education=parsed_data.get('education', []),
            personal_info=parsed_data.get('personal_info', {}),
            work_history=parsed_data.get('experience', []),
            certifications=parsed_data.get('certifications', []),
            total_experience_years=parsed_data.get('total_experience_years', 0.0),
            education_level=parsed_data.get('education_level', 'other'),
            processed_at=parsing_result['processing_metadata']['processed_at'],
            processing_model=parsing_result['processing_metadata']['processing_model'],
            confidence_score=parsing_result['processing_metadata']['confidence_score'],
            text_embedding=embeddings.get('text_embedding'),
            skills_embedding=embeddings.get('skills_embedding')
        )
        
        db.add(resume_data)
        
        # Update application status
        application.processing_status = ProcessingStatus.COMPLETED
        application.parsed_at = resume_data.processed_at
        
        db.commit()
        
        # Trigger scoring task
        calculate_match_scores_task.delay(application_id)
        
        logger.info(f"Resume parsing task completed successfully for application {application_id}")
        return {
            "status": "success",
            "application_id": application_id,
            "confidence_score": parsing_result['processing_metadata']['confidence_score']
        }
        
    except Exception as e:
        logger.error(f"Unexpected error in resume parsing task: {e}")
        if application:
            application.processing_status = ProcessingStatus.FAILED
            db.commit()
        return {"error": f"Unexpected error: {str(e)}"}
    finally:
        db.close()

def generate_resume_embeddings(parsing_result: Dict[str, Any]) -> Dict[str, List[float]]:
    """
    Generate embeddings for resume text and skills
    
    Args:
        parsing_result: Result from resume parsing
        
    Returns:
        Dictionary with embeddings
    """
    try:
        model = get_embedding_model()
        parsed_data = parsing_result['parsed_data']
        
        # Create text for embedding
        full_text = parsing_result['raw_text'][:1000]  # Limit text length
        
        # Skills text
        skills = parsed_data.get('skills', [])
        skills_text = ' '.join(skills) if skills else ""
        
        # Generate embeddings
        embeddings = {}
        
        if full_text.strip():
            text_embedding = model.encode([full_text])[0].tolist()
            embeddings['text_embedding'] = text_embedding
        else:
            embeddings['text_embedding'] = None
            
        if skills_text.strip():
            skills_embedding = model.encode([skills_text])[0].tolist()
            embeddings['skills_embedding'] = skills_embedding
        else:
            embeddings['skills_embedding'] = None
            
        return embeddings
        
    except Exception as e:
        logger.error(f"Embedding generation failed: {e}")
        return {"text_embedding": None, "skills_embedding": None}

@app.task(bind=True, name='ats_background_tasks.calculate_match_scores')
def calculate_match_scores_task(self, application_id: int):
    """
    Calculate match scores between candidate resume and job requirements
    
    Args:
        application_id: ID of the application to score
    """
    logger.info(f"Starting match score calculation for application {application_id}")
    
    db = get_task_db()
    try:
        # Get application with related data
        application = db.query(Application).filter(Application.id == application_id).first()
        if not application:
            logger.error(f"Application {application_id} not found")
            return {"error": "Application not found"}
        
        resume_data = db.query(ResumeData).filter(ResumeData.application_id == application_id).first()
        if not resume_data:
            logger.error(f"Resume data not found for application {application_id}")
            return {"error": "Resume data not found"}
        
        job = application.job
        
        # Get or create job embedding
        job_embedding = get_or_create_job_embedding(job, db)
        
        # Calculate various match scores
        scores = calculate_comprehensive_match_scores(resume_data, job, job_embedding)
        
        # Update application with scores
        application.match_score = scores['overall_score']
        application.skill_match_score = scores['skill_score']
        application.experience_match_score = scores['experience_score']
        application.semantic_similarity_score = scores['semantic_score']
        
        db.commit()
        
        # Update candidate rankings for this job
        update_candidate_rankings_task.delay(job.id)
        
        logger.info(f"Match scores calculated for application {application_id}: {scores['overall_score']:.2f}")
        return {
            "status": "success",
            "application_id": application_id,
            "scores": scores
        }
        
    except Exception as e:
        logger.error(f"Error calculating match scores: {e}")
        return {"error": f"Match score calculation failed: {str(e)}"}
    finally:
        db.close()

def get_or_create_job_embedding(job: Job, db: Session) -> JobEmbedding:
    """Get existing job embedding or create new one"""
    job_embedding = db.query(JobEmbedding).filter(JobEmbedding.job_id == job.id).first()
    
    if not job_embedding:
        # Create new job embedding
        try:
            model = get_embedding_model()
            
            # Process job text
            job_text = f"{job.title} {job.description} {job.requirements}"
            processed_text = job_text[:1000]  # Limit length
            
            # Generate embeddings
            description_embedding = model.encode([processed_text])[0].tolist()
            requirements_embedding = model.encode([job.requirements[:500]])[0].tolist()
            
            # Extract skills (simple keyword extraction)
            required_skills = extract_job_skills(job.requirements)
            preferred_skills = extract_job_skills(job.description)
            
            job_embedding = JobEmbedding(
                job_id=job.id,
                processed_text=processed_text,
                required_skills=required_skills,
                preferred_skills=preferred_skills,
                description_embedding=description_embedding,
                requirements_embedding=requirements_embedding,
                processing_model="all-MiniLM-L6-v2"
            )
            
            db.add(job_embedding)
            db.commit()
            
        except Exception as e:
            logger.error(f"Failed to create job embedding: {e}")
            # Create minimal embedding object
            job_embedding = JobEmbedding(
                job_id=job.id,
                processed_text=job.description[:500],
                required_skills=[],
                preferred_skills=[],
                description_embedding=None,
                requirements_embedding=None,
                processing_model="failed"
            )
            db.add(job_embedding)
            db.commit()
    
    return job_embedding

def extract_job_skills(text: str) -> List[str]:
    """Extract skills from job description using simple keyword matching"""
    # Common tech skills (this could be expanded)
    tech_skills = [
        'python', 'java', 'javascript', 'react', 'node.js', 'sql', 'aws', 'docker',
        'kubernetes', 'git', 'machine learning', 'data science', 'tensorflow',
        'pandas', 'numpy', 'django', 'flask', 'fastapi', 'postgresql', 'mongodb',
        'redis', 'microservices', 'api', 'rest', 'graphql', 'typescript', 'angular',
        'vue.js', 'bootstrap', 'css', 'html', 'scss', 'webpack', 'jest', 'testing'
    ]
    
    found_skills = []
    text_lower = text.lower()
    
    for skill in tech_skills:
        if skill in text_lower:
            found_skills.append(skill)
    
    return found_skills

def process_resume_directly(application_id: int):
    """
    Direct resume processing without Celery for fallback
    """
    from datetime import datetime
    from pathlib import Path
    
    db = get_task_db()
    application = None
    try:
        application = db.query(Application).filter(Application.id == application_id).first()
        if not application or not application.resume_path:
            print(f"Application {application_id} or resume path not found")
            return
        
        application.processing_status = ProcessingStatus.PROCESSING
        db.commit()
        
        # Initialize parser and process
        from services.resume_parser import ResumeParser
        parser = ResumeParser()
        
        try:
            parsing_result = parser.parse_resume(application.resume_path)
            print(f"Resume parsing completed for application {application_id}")
        except Exception as parse_error:
            print(f"Resume parsing failed, creating basic data: {parse_error}")
            # Create basic resume data even if parsing fails
            parsing_result = {
                'raw_text': 'Resume parsing failed',
                'original_filename': Path(application.resume_path).name if application.resume_path else 'unknown',
                'parsed_data': {
                    'personal_info': {'name': 'Unknown'},
                    'skills': [],
                    'experience': [],
                    'education': [],
                    'certifications': [],
                    'total_experience_years': 0.0,
                    'education_level': 'other'
                },
                'processing_metadata': {
                    'processing_model': 'fallback',
                    'confidence_score': 0.0
                }
            }
        
        # Generate simple embeddings (without sentence-transformers for now)
        embeddings = {"text_embedding": None, "skills_embedding": None}
        
        # Save to database
        parsed_data = parsing_result['parsed_data']
        resume_data = ResumeData(
            candidate_id=application.candidate_id,
            application_id=application.id,
            raw_text=parsing_result['raw_text'],
            original_filename=parsing_result['original_filename'],
            skills=parsed_data.get('skills', []),
            experience=parsed_data.get('experience', []),
            education=parsed_data.get('education', []),
            personal_info=parsed_data.get('personal_info', {}),
            work_history=parsed_data.get('experience', []),
            certifications=parsed_data.get('certifications', []),
            total_experience_years=parsed_data.get('total_experience_years', 0.0),
            education_level=parsed_data.get('education_level', 'other'),
            processed_at=datetime.utcnow(),
            processing_model=parsing_result['processing_metadata']['processing_model'],
            confidence_score=parsing_result['processing_metadata']['confidence_score'],
            text_embedding=embeddings.get('text_embedding'),
            skills_embedding=embeddings.get('skills_embedding')
        )
        
        db.add(resume_data)
        
        # Calculate basic match scores
        job = application.job
        scores = calculate_basic_match_scores(resume_data, job)
        
        application.match_score = scores['overall_score']
        application.skill_match_score = scores['skill_score'] 
        application.experience_match_score = scores['experience_score']
        application.semantic_similarity_score = scores['semantic_score']
        application.processing_status = ProcessingStatus.COMPLETED
        application.parsed_at = datetime.utcnow()
        
        db.commit()
        print(f"Resume processed directly for application {application_id} with score {scores['overall_score']:.1f}")
        
    except Exception as e:
        print(f"Direct processing error: {e}")
        if application:
            application.processing_status = ProcessingStatus.FAILED
            db.commit()
    finally:
        db.close()

def calculate_basic_match_scores(resume_data: ResumeData, job: Job) -> Dict[str, float]:
    """
    Calculate comprehensive match scores with improved skill and experience matching
    """
    scores = {
        'skill_score': 0.0,
        'experience_score': 0.0,
        'semantic_score': 0.0,
        'overall_score': 0.0
    }
    
    # Get resume text for analysis
    resume_text = resume_data.raw_text.lower() if resume_data.raw_text else ""
    job_text = f"{job.title} {job.description} {job.requirements}".lower()
    
    # Extract comprehensive skills from both structured data and resume text
    candidate_skills = set()
    
    # Add skills from structured data
    if resume_data.skills:
        for skill in resume_data.skills:
            if skill and isinstance(skill, str):
                candidate_skills.add(skill.lower().strip())
    
    # Enhanced AI/ML keyword extraction from resume text
    ai_ml_keywords = {
        # Programming Languages
        'python': ['python', 'py'],
        'java': ['java'],
        'javascript': ['javascript', 'js'],
        'typescript': ['typescript', 'ts'],
        'c++': ['c++', 'cpp'],
        'c#': ['c#', 'csharp'],
        'r': [' r ', 'r programming'],
        'sql': ['sql', 'mysql', 'postgresql'],
        
        # AI/ML Frameworks & Libraries
        'machine learning': ['machine learning', 'ml', 'artificial intelligence', 'ai'],
        'deep learning': ['deep learning', 'dl'],
        'tensorflow': ['tensorflow', 'tf'],
        'pytorch': ['pytorch', 'torch'],
        'scikit-learn': ['scikit-learn', 'sklearn', 'sci-kit'],
        'keras': ['keras'],
        'pandas': ['pandas'],
        'numpy': ['numpy', 'np'],
        'opencv': ['opencv', 'cv2'],
        'nltk': ['nltk'],
        'spacy': ['spacy'],
        
        # Data Science
        'data science': ['data science', 'data scientist', 'data analysis'],
        'data analysis': ['data analysis', 'data analyst'],
        'statistics': ['statistics', 'statistical'],
        'mathematics': ['mathematics', 'math', 'mathematical'],
        'algorithms': ['algorithms', 'algorithm'],
        
        # Specialized AI
        'computer vision': ['computer vision', 'cv', 'image processing'],
        'nlp': ['nlp', 'natural language processing', 'text processing'],
        'neural networks': ['neural networks', 'neural network', 'nn'],
        'reinforcement learning': ['reinforcement learning', 'rl'],
        
        # Cloud & Infrastructure
        'aws': ['aws', 'amazon web services'],
        'azure': ['azure', 'microsoft azure'],
        'gcp': ['gcp', 'google cloud'],
        'docker': ['docker', 'containerization'],
        'kubernetes': ['kubernetes', 'k8s'],
        
        # Development Tools
        'git': ['git', 'github', 'gitlab'],
        'jupyter': ['jupyter', 'notebook'],
        'api': ['api', 'rest api', 'restful'],
        'linux': ['linux', 'unix'],
        
        # Web Technologies
        'react': ['react', 'reactjs'],
        'node.js': ['node.js', 'nodejs', 'node'],
        'django': ['django'],
        'flask': ['flask'],
        'html': ['html', 'html5'],
        'css': ['css', 'css3']
    }
    
    # Extract skills from resume text using keyword matching
    for skill_category, keywords in ai_ml_keywords.items():
        for keyword in keywords:
            if keyword in resume_text:
                candidate_skills.add(skill_category)
                break  # Found one variant, move to next skill
    
    # Extract skills from job requirements
    job_required_skills = set()
    for skill_category, keywords in ai_ml_keywords.items():
        for keyword in keywords:
            if keyword in job_text:
                job_required_skills.add(skill_category)
                break
    
    # Calculate skill match score
    if job_required_skills:
        matching_skills = candidate_skills.intersection(job_required_skills)
        skill_match_ratio = len(matching_skills) / len(job_required_skills)
        scores['skill_score'] = skill_match_ratio * 100
        
        # Debug logging
        print(f"Job required skills: {job_required_skills}")
        print(f"Candidate skills found: {candidate_skills}")
        print(f"Matching skills: {matching_skills}")
        print(f"Skill score: {scores['skill_score']:.1f}")
    else:
        # If no specific requirements found, check for general tech presence
        general_tech_keywords = ['programming', 'software', 'development', 'technical', 'coding']
        tech_matches = sum(1 for keyword in general_tech_keywords if keyword in resume_text and keyword in job_text)
        scores['skill_score'] = min(tech_matches * 20, 100)  # Up to 100% for general tech
    
    # Enhanced experience scoring with multiple detection methods
    total_experience = resume_data.total_experience_years or 0
    
    # Extract experience from text using improved patterns
    if resume_data.raw_text:
        import re
        exp_patterns = [
            r'(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s*(?:of\s*)?(?:experience|exp)',
            r'(?:experience|exp).*?(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)',
            r'(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)',
            r'(\d+)\s*-\s*(\d+)\s*(?:years?|yrs?)',  # Range like "2-4 years"
            r'over\s+(\d+)\s*(?:years?|yrs?)',
            r'more than\s+(\d+)\s*(?:years?|yrs?)'
        ]
        
        max_years = 0
        for pattern in exp_patterns:
            matches = re.findall(pattern, resume_data.raw_text.lower())
            for match in matches:
                try:
                    if isinstance(match, tuple):  # Range pattern
                        years = float(match[1])  # Take higher end of range
                    else:
                        years = float(match)
                    max_years = max(max_years, years)
                except (ValueError, IndexError):
                    continue
        
        # Also check for job positions and estimate experience
        job_titles = ['engineer', 'developer', 'analyst', 'scientist', 'manager', 'lead', 'senior']
        job_count = sum(1 for title in job_titles if title in resume_text)
        estimated_exp = job_count * 1.5  # Rough estimate: 1.5 years per role
        
        total_experience = max(total_experience, max_years, estimated_exp)
    
    # Experience scoring with more granular and realistic levels
    if total_experience >= 8:
        scores['experience_score'] = 100.0
    elif total_experience >= 5:
        scores['experience_score'] = 90.0
    elif total_experience >= 3:
        scores['experience_score'] = 75.0
    elif total_experience >= 2:
        scores['experience_score'] = 60.0
    elif total_experience >= 1:
        scores['experience_score'] = 45.0
    elif total_experience >= 0.5:  # 6+ months
        scores['experience_score'] = 30.0
    else:
        # Check for educational background and internships
        education_indicators = ['intern', 'internship', 'graduate', 'university', 'college', 'degree', 'bachelor', 'master', 'phd']
        if any(word in resume_text for word in education_indicators):
            scores['experience_score'] = 25.0  # Fresh graduate bonus
        else:
            scores['experience_score'] = 10.0
    
    # Enhanced semantic scoring with contextual matching
    semantic_score = 0
    
    # High-value technical terms with context
    ai_context_terms = {
        'machine learning': 15,
        'deep learning': 15,
        'artificial intelligence': 12,
        'neural network': 12,
        'computer vision': 10,
        'natural language processing': 10,
        'data science': 10,
        'tensorflow': 8,
        'pytorch': 8,
        'python programming': 8,
        'algorithm development': 8
    }
    
    for term, weight in ai_context_terms.items():
        if term in job_text and term in resume_text:
            semantic_score += weight
    
    # Medium-value general tech terms
    general_tech_terms = {
        'software development': 6,
        'programming': 5,
        'technical': 4,
        'computer science': 6,
        'system design': 5,
        'data analysis': 5
    }
    
    for term, weight in general_tech_terms.items():
        if term in job_text and term in resume_text:
            semantic_score += weight
    
    scores['semantic_score'] = min(semantic_score, 100)  # Cap at 100
    
    # Enhanced overall weighted score with better balance
    scores['overall_score'] = (
        scores['skill_score'] * 0.4 +        # Skills are most important
        scores['experience_score'] * 0.35 +   # Experience is very important
        scores['semantic_score'] * 0.25       # Semantic match for context
    )
    
    # Add bonus for education level but more conservatively
    education_bonus = 0
    if resume_data.education_level:
        if resume_data.education_level in ['master', 'phd']:
            education_bonus = 3
        elif resume_data.education_level == 'bachelor':
            education_bonus = 2
    
    scores['overall_score'] = min(scores['overall_score'] + education_bonus, 100)
    
    # Debug logging
    print(f"Final scores - Skill: {scores['skill_score']:.1f}, Experience: {scores['experience_score']:.1f}, Semantic: {scores['semantic_score']:.1f}, Overall: {scores['overall_score']:.1f}")
    
    return scores

def calculate_comprehensive_match_scores(resume_data: ResumeData, job: Job, job_embedding: JobEmbedding) -> Dict[str, float]:
    """Calculate comprehensive match scores with enhanced algorithm"""
    scores = {
        'skill_score': 0.0,
        'experience_score': 0.0,
        'semantic_score': 0.0,
        'overall_score': 0.0
    }
    
    try:
        # 1. Enhanced skill matching score
        candidate_skills = [skill.lower().strip() for skill in (resume_data.skills or [])]
        required_skills = [skill.lower().strip() for skill in (job_embedding.required_skills or [])]
        
        # If no skills extracted, try to extract from resume text
        if not candidate_skills and resume_data.raw_text:
            ai_keywords = [
                'python', 'machine learning', 'deep learning', 'tensorflow', 'pytorch', 
                'scikit-learn', 'artificial intelligence', 'ai', 'ml', 'data science',
                'neural networks', 'computer vision', 'nlp', 'java', 'c++', 'algorithms'
            ]
            resume_text_lower = resume_data.raw_text.lower()
            candidate_skills = [keyword for keyword in ai_keywords if keyword in resume_text_lower]
        
        if required_skills and candidate_skills:
            # Direct skill matching
            matching_skills = set(candidate_skills) & set(required_skills)
            skill_match_ratio = len(matching_skills) / len(required_skills)
            
            # Fuzzy matching for similar skills
            fuzzy_matches = 0
            for req_skill in required_skills:
                for cand_skill in candidate_skills:
                    if (req_skill in cand_skill or cand_skill in req_skill or 
                        any(word in req_skill for word in cand_skill.split()) or
                        any(word in cand_skill for word in req_skill.split())):
                        fuzzy_matches += 1
                        break
            
            fuzzy_ratio = fuzzy_matches / len(required_skills)
            scores['skill_score'] = max(skill_match_ratio, fuzzy_ratio) * 100
            
        elif required_skills:
            # Fallback: check resume text for required skills
            resume_text_lower = resume_data.raw_text.lower() if resume_data.raw_text else ""
            text_matches = sum(1 for skill in required_skills if skill in resume_text_lower)
            scores['skill_score'] = (text_matches / len(required_skills)) * 100
        else:
            # No specific requirements, use general AI skill assessment
            job_text = f"{job.title} {job.description} {job.requirements}".lower()
            ai_keywords = ['python', 'machine learning', 'ai', 'data science', 'algorithm']
            resume_text_lower = resume_data.raw_text.lower() if resume_data.raw_text else ""
            
            keyword_matches = sum(1 for keyword in ai_keywords if keyword in resume_text_lower and keyword in job_text)
            job_keywords = sum(1 for keyword in ai_keywords if keyword in job_text)
            scores['skill_score'] = (keyword_matches / job_keywords * 100) if job_keywords > 0 else 40.0
        
        # 2. Enhanced experience score
        total_experience = resume_data.total_experience_years or 0
        
        # Extract experience from text if not calculated
        if total_experience == 0 and resume_data.raw_text:
            import re
            exp_patterns = [
                r'(\d+)\+?\s*(?:years?|yrs?)\s*(?:of\s*)?(?:experience|exp)',
                r'(?:experience|exp).*?(\d+)\+?\s*(?:years?|yrs?)'
            ]
            
            max_years = 0
            for pattern in exp_patterns:
                matches = re.findall(pattern, resume_data.raw_text.lower())
                for match in matches:
                    try:
                        years = int(match)
                        max_years = max(max_years, years)
                    except ValueError:
                        continue
            total_experience = max(total_experience, max_years)
        
        # More granular experience scoring
        if total_experience >= 5:
            scores['experience_score'] = 100.0
        elif total_experience >= 3:
            scores['experience_score'] = 85.0
        elif total_experience >= 2:
            scores['experience_score'] = 70.0
        elif total_experience >= 1:
            scores['experience_score'] = 55.0
        elif total_experience >= 0.5:
            scores['experience_score'] = 40.0
        else:
            # Check for education/projects as experience substitute
            resume_text_lower = resume_data.raw_text.lower() if resume_data.raw_text else ""
            if any(word in resume_text_lower for word in ['intern', 'project', 'graduate', 'university']):
                scores['experience_score'] = 35.0
            else:
                scores['experience_score'] = 20.0
        
        # 3. Enhanced semantic similarity score
        if (resume_data.text_embedding and job_embedding.description_embedding and 
            np is not None and cosine_similarity is not None):
            try:
                candidate_emb = np.array(resume_data.text_embedding).reshape(1, -1)
                job_emb = np.array(job_embedding.description_embedding).reshape(1, -1)
                similarity = cosine_similarity(candidate_emb, job_emb)[0][0]
                scores['semantic_score'] = max(0, similarity * 100)
            except Exception as e:
                logger.warning(f"Semantic similarity calculation failed: {e}")
                # Fallback to keyword-based semantic scoring
                scores['semantic_score'] = calculate_keyword_semantic_score(resume_data, job)
        else:
            scores['semantic_score'] = calculate_keyword_semantic_score(resume_data, job)
        
        # 4. Overall score with updated weights
        scores['overall_score'] = (
            scores['skill_score'] * 0.5 +      # Increased skill importance
            scores['experience_score'] * 0.3 +  # Keep experience weight
            scores['semantic_score'] * 0.2      # Reduced semantic weight
        )
        
        # Education bonus
        if resume_data.education_level in ['master', 'phd']:
            scores['overall_score'] = min(scores['overall_score'] + 5, 100)
        elif resume_data.education_level == 'bachelor':
            scores['overall_score'] = min(scores['overall_score'] + 3, 100)
        
    except Exception as e:
        logger.error(f"Error in comprehensive score calculation: {e}")
        # Fallback to basic calculation
        return calculate_basic_match_scores(resume_data, job)
        
    return scores

def calculate_keyword_semantic_score(resume_data: ResumeData, job: Job) -> float:
    """Calculate semantic score based on keyword matching"""
    resume_text = resume_data.raw_text.lower() if resume_data.raw_text else ""
    job_text = f"{job.title} {job.description} {job.requirements}".lower()
    
    # AI/ML specific terms with weights
    important_terms = {
        'machine learning': 15,
        'deep learning': 15,
        'artificial intelligence': 12,
        'neural network': 10,
        'tensorflow': 8,
        'pytorch': 8,
        'python': 10,
        'algorithm': 8,
        'data science': 12,
        'computer vision': 10,
        'nlp': 8
    }
    
    score = 0
    for term, weight in important_terms.items():
        if term in job_text and term in resume_text:
            score += weight
    
    # General technical terms
    general_terms = ['software', 'development', 'programming', 'technical', 'system', 'analysis']
    for term in general_terms:
        if term in job_text and term in resume_text:
            score += 3
    
    return min(score, 100)

@app.task(bind=True, name='ats_background_tasks.update_candidate_rankings')
def update_candidate_rankings_task(self, job_id: int):
    """
    Update candidate rankings for a specific job
    
    Args:
        job_id: ID of the job to update rankings for
    """
    logger.info(f"Updating candidate rankings for job {job_id}")
    
    db = get_task_db()
    try:
        # Get all applications for this job with scores
        applications = db.query(Application).filter(
            Application.job_id == job_id,
            Application.match_score.isnot(None)
        ).order_by(Application.match_score.desc()).all()
        
        if not applications:
            logger.info(f"No scored applications found for job {job_id}")
            return {"status": "success", "ranked_candidates": 0}
        
        # Delete existing rankings for this job
        db.query(CandidateRanking).filter(CandidateRanking.job_id == job_id).delete()
        
        # Create new rankings
        total_applications = len(applications)
        
        for rank, application in enumerate(applications, 1):
            resume_data = db.query(ResumeData).filter(
                ResumeData.application_id == application.id
            ).first()
            
            # Calculate detailed metrics
            skill_match_count = 0
            if resume_data and resume_data.skills:
                job_embedding = db.query(JobEmbedding).filter(JobEmbedding.job_id == job_id).first()
                if job_embedding and job_embedding.required_skills:
                    candidate_skills = set(skill.lower() for skill in resume_data.skills)
                    required_skills = set(skill.lower() for skill in job_embedding.required_skills)
                    skill_match_count = len(candidate_skills & required_skills)
            
            ranking = CandidateRanking(
                job_id=job_id,
                application_id=application.id,
                overall_rank=rank,
                percentile_rank=((total_applications - rank + 1) / total_applications) * 100,
                skill_match_count=skill_match_count,
                required_skills_matched=skill_match_count,
                total_required_skills=len(job_embedding.required_skills) if job_embedding and job_embedding.required_skills else 0,
                experience_gap=0.0,  # Could calculate based on job requirements
                technical_score=application.skill_match_score or 0,
                experience_score=application.experience_match_score or 0,
                education_score=50.0,  # Default education score
                overall_fit_score=application.match_score or 0,
                is_current=True
            )
            
            db.add(ranking)
        
        db.commit()
        
        logger.info(f"Updated rankings for {total_applications} candidates in job {job_id}")
        return {
            "status": "success",
            "job_id": job_id,
            "ranked_candidates": total_applications
        }
        
    except Exception as e:
        logger.error(f"Error updating candidate rankings: {e}")
        return {"error": f"Ranking update failed: {str(e)}"}
    finally:
        db.close()

@app.task(bind=True, name='ats_background_tasks.process_job_embedding')
def process_job_embedding_task(self, job_id: int):
    """
    Background task to process job posting and create embeddings
    
    Args:
        job_id: ID of the job to process
    """
    logger.info(f"Processing job embedding for job {job_id}")
    
    db = get_task_db()
    try:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            return {"error": "Job not found"}
        
        # Create job embedding
        job_embedding = get_or_create_job_embedding(job, db)
        
        logger.info(f"Job embedding processed for job {job_id}")
        return {"status": "success", "job_id": job_id}
        
    except Exception as e:
        logger.error(f"Error processing job embedding: {e}")
        return {"error": f"Job embedding processing failed: {str(e)}"}
    finally:
        db.close()

@app.task(bind=True, name='ats_background_tasks.recalculate_all_scores')
def recalculate_all_scores_task(self, job_id: int = None):
    """
    Recalculate match scores for all applications (or specific job)
    
    Args:
        job_id: Optional job ID to recalculate scores for specific job only
    """
    logger.info(f"Recalculating match scores for job {job_id if job_id else 'all jobs'}")
    
    db = get_task_db()
    try:
        # Get applications to recalculate
        query = db.query(Application).join(ResumeData, Application.id == ResumeData.application_id)
        if job_id:
            query = query.filter(Application.job_id == job_id)
        
        applications = query.all()
        recalculated_count = 0
        
        for application in applications:
            try:
                resume_data = db.query(ResumeData).filter(
                    ResumeData.application_id == application.id
                ).first()
                
                if not resume_data:
                    continue
                
                job = application.job
                
                # Recalculate scores with improved algorithm
                if SentenceTransformer and np and cosine_similarity:
                    job_embedding = get_or_create_job_embedding(job, db)
                    scores = calculate_comprehensive_match_scores(resume_data, job, job_embedding)
                else:
                    scores = calculate_basic_match_scores(resume_data, job)
                
                # Update application with new scores
                application.match_score = scores['overall_score']
                application.skill_match_score = scores['skill_score']
                application.experience_match_score = scores['experience_score']
                application.semantic_similarity_score = scores['semantic_score']
                
                recalculated_count += 1
                
            except Exception as e:
                logger.error(f"Error recalculating scores for application {application.id}: {e}")
                continue
        
        db.commit()
        
        # Update rankings for affected jobs
        if job_id:
            update_candidate_rankings_task.delay(job_id)
        else:
            # Update rankings for all jobs
            jobs = db.query(Job).all()
            for job in jobs:
                update_candidate_rankings_task.delay(job.id)
        
        logger.info(f"Recalculated scores for {recalculated_count} applications")
        return {
            "status": "success",
            "recalculated_count": recalculated_count,
            "job_id": job_id
        }
        
    except Exception as e:
        logger.error(f"Error recalculating scores: {e}")
        return {"error": f"Score recalculation failed: {str(e)}"}
    finally:
        db.close()