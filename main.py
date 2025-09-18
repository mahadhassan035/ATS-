from fastapi import FastAPI, Depends, HTTPException, status, File, UploadFile, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError, OperationalError
import uvicorn
import os
import logging
from pathlib import Path

# Import our modules
from database import init_db
from models import User, Job, Application
from auth import AuthHandler
from routes import auth_router, jobs_router, applications_router, profile_router
from routes.email_routes import router as email_router

# Create FastAPI app
app = FastAPI(title="ATS - Applicant Tracking System")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global exception handlers
@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
    """Handle database errors gracefully"""
    logger.error(f"Database error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Database operation failed. Please try again later."}
    )

@app.exception_handler(OperationalError)
async def operational_error_handler(request: Request, exc: OperationalError):
    """Handle database connection errors"""
    logger.error(f"Database connection error: {exc}")
    return JSONResponse(
        status_code=503,
        content={"detail": "Database service is temporarily unavailable. Please try again later."}
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle request validation errors"""
    logger.warning(f"Validation error: {exc}")
    return JSONResponse(
        status_code=422,
        content={"detail": "Invalid request data", "errors": exc.errors()}
    )

@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle all other exceptions"""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Please try again later."}
    )

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database
init_db()

# Create upload directory
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

# Mount static files with no caching for development
app.mount("/static", StaticFiles(directory="static", html=False), name="static")

# Include routers
app.include_router(auth_router, prefix="/auth", tags=["Authentication"])
app.include_router(jobs_router, prefix="/jobs", tags=["Jobs"])
app.include_router(applications_router, prefix="/applications", tags=["Applications"])
app.include_router(profile_router, prefix="/profile", tags=["Profile"])
app.include_router(email_router, prefix="/emails", tags=["Email Automation"])

# Serve HTML pages
@app.get("/", response_class=HTMLResponse)
async def home():
    with open("templates/index.html") as f:
        return HTMLResponse(f.read())

@app.get("/login", response_class=HTMLResponse)
async def login_page():
    with open("templates/login.html") as f:
        return HTMLResponse(f.read())

@app.get("/signup", response_class=HTMLResponse)
async def signup_page():
    with open("templates/signup.html") as f:
        return HTMLResponse(f.read())

@app.get("/candidate-dashboard", response_class=HTMLResponse)
async def candidate_dashboard():
    with open("templates/candidate_dashboard.html") as f:
        return HTMLResponse(f.read())

@app.get("/recruiter-dashboard", response_class=HTMLResponse)
async def recruiter_dashboard():
    with open("templates/recruiter_dashboard.html") as f:
        return HTMLResponse(f.read())

@app.get("/job/{job_id}", response_class=HTMLResponse)
async def job_detail(job_id: int):
    with open("templates/job_detail.html") as f:
        return HTMLResponse(f.read())

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=5000, reload=True)