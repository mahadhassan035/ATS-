# ATS - Applicant Tracking System

## Overview

The ATS (Applicant Tracking System) is a comprehensive web application that connects job seekers with recruiters. The platform allows candidates to browse and apply for jobs with resume uploads, while recruiters can post positions, manage applications, and rank candidates using AI-powered matching algorithms. The system features role-based authentication, automated resume parsing using Groq LLM, and intelligent candidate scoring based on job requirements.

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Backend Architecture
The application uses FastAPI as the web framework with a modular architecture:
- **API Layer**: RESTful endpoints organized in separate route modules (auth, jobs, applications, profile)
- **Authentication**: JWT-based authentication with bcrypt password hashing and role-based access control
- **Database Layer**: SQLAlchemy ORM with PostgreSQL, featuring comprehensive models for users, jobs, applications, and resume data
- **Background Processing**: Celery with Redis for asynchronous resume parsing and candidate scoring
- **AI Integration**: Groq LLM for intelligent resume parsing and sentence transformers for semantic matching

### Frontend Architecture
Traditional server-side rendered HTML templates with vanilla JavaScript:
- **Template Engine**: Jinja2 templates served by FastAPI
- **Client-Side Logic**: Modular JavaScript files for different pages (auth, dashboards, job details)
- **Responsive Design**: CSS with mobile-first approach and dashboard-specific styling
- **Role-Based UI**: Different dashboard interfaces for candidates and recruiters

### Data Storage Design
PostgreSQL database with well-structured relationships:
- **User Management**: Role-based user system (candidates vs recruiters)
- **Job Lifecycle**: Job postings linked to recruiters with application tracking
- **Resume Processing**: Structured storage of parsed resume data with AI-generated embeddings
- **Ranking System**: Candidate scoring and ranking based on job-resume matching

### Authentication & Authorization
JWT-based security implementation:
- **Token Management**: Secure token generation with configurable expiration
- **Role-Based Access**: Endpoint protection based on user roles (candidate/recruiter)
- **Password Security**: bcrypt hashing with strong session secrets
- **Session Handling**: Client-side token storage with automatic redirection

### Background Job Processing
Celery-based asynchronous task system:
- **Resume Parsing**: AI-powered extraction of skills, experience, and contact information
- **Candidate Scoring**: Semantic similarity matching between resumes and job requirements
- **Queue Management**: Separate queues for different task types (parsing, matching)
- **Error Handling**: Robust error handling with status tracking

## External Dependencies

### Core Framework & Database
- **FastAPI**: Modern Python web framework for API development
- **SQLAlchemy**: Database ORM for PostgreSQL integration
- **PostgreSQL**: Primary database for structured data storage
- **Pydantic**: Data validation and serialization

### Authentication & Security
- **python-jose**: JWT token handling and validation
- **bcrypt**: Password hashing and verification
- **python-multipart**: File upload handling for resumes

### Background Processing
- **Celery**: Distributed task queue for background processing
- **Redis**: Message broker and result backend for Celery

### AI/ML Services
- **Groq API**: LLM service for intelligent resume parsing and data extraction
- **sentence-transformers**: Semantic embedding generation for job-resume matching
- **scikit-learn**: Cosine similarity calculations for candidate ranking
- **spaCy**: Natural language processing for text analysis

### Document Processing
- **PyPDF2**: PDF resume parsing and text extraction
- **python-docx**: Microsoft Word document processing
- **python-magic**: File type detection for uploaded documents

### Development & Deployment
- **uvicorn**: ASGI server for FastAPI application
- **python-dotenv**: Environment variable management
- **pathlib**: Modern file path handling

The system is designed to be scalable with clear separation of concerns, allowing for easy maintenance and feature additions. The AI-powered matching system provides intelligent candidate recommendations while the background processing ensures responsive user experience during resume uploads and analysis.