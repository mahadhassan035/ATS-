"""
Resume parsing service using Groq LLM (llama-3.3-70b-versatile) for intelligent text extraction
"""

import json
import re
import os
from typing import Dict, List, Optional, Any
from pathlib import Path
import logging
from datetime import datetime

# Document processing
try:
    import PyPDF2
except ImportError:
    PyPDF2 = None

try:
    from docx import Document
except ImportError:
    Document = None

# AI/ML
try:
    from groq import Groq
except ImportError:
    Groq = None

try:
    import spacy
    from spacy.matcher import Matcher
except ImportError:
    spacy = None
    Matcher = None

# Setup logging
logger = logging.getLogger(__name__)

class ResumeParsingError(Exception):
    """Custom exception for resume parsing errors"""
    pass

class ResumeParser:
    """
    Advanced resume parser using Groq LLM for structured data extraction
    """
    
    def __init__(self):
        # Check if Groq is available
        if Groq is None:
            raise ImportError("Groq library not installed. Install with: pip install groq")
        
        # Hard-coded API key as requested
        self.groq_api_key = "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"
            
        self.client = Groq(api_key=self.groq_api_key)
        self.model = "llama-3.3-70b-versatile"
        
        # Initialize spaCy model for hybrid parsing
        self.nlp = None
        if spacy is not None:
            try:
                # Try to load English model (install with: python -m spacy download en_core_web_sm)
                self.nlp = spacy.load("en_core_web_sm")
            except OSError:
                logger.warning("spaCy English model not found. Install with: python -m spacy download en_core_web_sm")
                self.nlp = None
        else:
            logger.warning("spaCy not installed. Install with: pip install spacy")
        
        # Configure parsing prompts
        self.extraction_prompt = """
You are an expert ATS resume parser. Extract structured information from the resume text below.

IMPORTANT: You must return ONLY a valid JSON object, nothing else. No explanations, no markdown formatting, just the JSON.

Return a JSON object with exactly this structure:
{
    "personal_info": {
        "name": "Full Name",
        "email": "email@example.com",
        "phone": "phone number",
        "location": "city, state/country",
        "linkedin": "linkedin url if present",
        "website": "personal website if present"
    },
    "skills": [
        "skill1", "skill2", "skill3"
    ],
    "experience": [
        {
            "company": "Company Name",
            "role": "Job Title", 
            "start_date": "YYYY-MM or YYYY",
            "end_date": "YYYY-MM or YYYY or Present",
            "duration_months": 24,
            "description": "Brief description of role and achievements",
            "technologies": ["tech1", "tech2"]
        }
    ],
    "education": [
        {
            "degree": "Degree Name",
            "field": "Field of Study",
            "institution": "University/College Name",
            "graduation_year": "YYYY",
            "gpa": "3.8"
        }
    ],
    "certifications": [
        {
            "name": "Certification Name",
            "issuer": "Issuing Organization",
            "year": "YYYY",
            "expiry": "YYYY"
        }
    ],
    "total_experience_years": 5.5,
    "education_level": "bachelor|master|phd|associate|high_school|other",
    "languages": ["English", "Spanish"],
    "summary": "Brief professional summary based on the resume"
}

Important guidelines:
1. Extract actual information only - don't make up data
2. For missing fields, use null or empty arrays
3. Calculate total experience by summing all job durations
4. Normalize skill names (e.g., "JavaScript" not "javascript")
5. For dates, try to extract month and year when possible
6. Education level should be the highest degree mentioned
7. Include technical skills, soft skills, and domain expertise
8. Be accurate with company names and job titles

Resume Text:
{resume_text}

CRITICAL: Return ONLY the JSON object starting with {{ and ending with }}. No other text, explanations, or formatting.
"""

    def extract_text_from_pdf(self, file_path: str) -> str:
        """
        Extract text content from PDF files
        
        Args:
            file_path: Path to the PDF file
            
        Returns:
            Extracted text content
            
        Raises:
            ResumeParsingError: If PDF extraction fails
        """
        try:
            if PyPDF2 is None:
                raise ResumeParsingError("PyPDF2 library not installed. Install with: pip install PyPDF2")
                
            text = ""
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                
                for page_num in range(len(pdf_reader.pages)):
                    page = pdf_reader.pages[page_num]
                    page_text = page.extract_text()
                    if page_text:  # Guard against None
                        text += page_text + "\n"
            
            if not text.strip():
                raise ResumeParsingError("No text could be extracted from PDF")
                
            return text.strip()
            
        except Exception as e:
            logger.error(f"PDF text extraction failed for {file_path}: {e}")
            raise ResumeParsingError(f"Failed to extract text from PDF: {str(e)}")

    def extract_text_from_docx(self, file_path: str) -> str:
        """
        Extract text content from DOCX files
        
        Args:
            file_path: Path to the DOCX file
            
        Returns:
            Extracted text content
            
        Raises:
            ResumeParsingError: If DOCX extraction fails
        """
        try:
            if Document is None:
                raise ResumeParsingError("python-docx library not installed. Install with: pip install python-docx")
                
            doc = Document(file_path)
            text = ""
            
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
                
            # Also extract text from tables
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        text += cell.text + "\n"
            
            if not text.strip():
                raise ResumeParsingError("No text could be extracted from DOCX")
                
            return text.strip()
            
        except Exception as e:
            logger.error(f"DOCX text extraction failed for {file_path}: {e}")
            raise ResumeParsingError(f"Failed to extract text from DOCX: {str(e)}")

    def extract_text_from_resume(self, file_path: str) -> str:
        """
        Extract text from resume file (supports PDF and DOCX)
        
        Args:
            file_path: Path to the resume file
            
        Returns:
            Extracted text content
            
        Raises:
            ResumeParsingError: If file type is unsupported or extraction fails
        """
        file_path_obj = Path(file_path)
        file_extension = file_path_obj.suffix.lower()
        
        if file_extension == '.pdf':
            return self.extract_text_from_pdf(str(file_path))
        elif file_extension == '.docx':
            return self.extract_text_from_docx(str(file_path))
        else:
            raise ResumeParsingError(f"Unsupported file type: {file_extension}")

    def extract_with_spacy(self, text: str) -> Dict[str, Any]:
        """
        Extract information using spaCy NLP
        
        Args:
            text: Raw resume text
            
        Returns:
            Dictionary with extracted information
        """
        if self.nlp is None:
            return {"entities": [], "persons": [], "organizations": [], "locations": []}
        
        try:
            doc = self.nlp(text)
            
            # Extract entities
            entities = []
            persons = []
            organizations = []
            locations = []
            
            for ent in doc.ents:
                entity_info = {
                    "text": ent.text,
                    "label": ent.label_,
                    "start": ent.start_char,
                    "end": ent.end_char
                }
                entities.append(entity_info)
                
                # Categorize entities
                if ent.label_ in ["PERSON"]:
                    persons.append(ent.text)
                elif ent.label_ in ["ORG"]:
                    organizations.append(ent.text)
                elif ent.label_ in ["GPE", "LOC"]:
                    locations.append(ent.text)
            
            return {
                "entities": entities,
                "persons": list(set(persons))[:5],  # Dedupe and limit
                "organizations": list(set(organizations))[:10],
                "locations": list(set(locations))[:5]
            }
            
        except Exception as e:
            logger.warning(f"spaCy extraction failed: {e}")
            return {"entities": [], "persons": [], "organizations": [], "locations": []}

    def clean_text(self, text: str) -> str:
        """
        Clean and preprocess extracted text
        
        Args:
            text: Raw extracted text
            
        Returns:
            Cleaned text
        """
        # Remove excessive whitespace
        text = re.sub(r'\s+', ' ', text)
        
        # Remove common extraction artifacts but preserve important tech characters
        text = re.sub(r'[^\w\s@.\-(),/:#+&]', ' ', text)
        
        # Remove multiple consecutive spaces
        text = re.sub(r'\s{2,}', ' ', text)
        
        return text.strip()

    def parse_resume_hybrid(self, resume_text: str) -> Dict[str, Any]:
        """
        Hybrid parsing using LLM + spaCy + Regex
        
        Args:
            resume_text: Raw text extracted from resume
            
        Returns:
            Structured resume data as dictionary
        """
        # Clean the text first
        cleaned_text = self.clean_text(resume_text)
        
        # 1. Extract with spaCy (fast, reliable for basic entities)
        spacy_data = self.extract_with_spacy(cleaned_text)
        
        # 2. Extract with regex (reliable for structured data)
        regex_data = {
            "email": extract_email_regex(cleaned_text),
            "phone": extract_phone_regex(cleaned_text),
            "experience_years": extract_years_experience(cleaned_text)
        }
        
        # 3. Try LLM parsing (comprehensive but can fail)
        llm_data = None
        try:
            llm_data = self.parse_resume_with_llm(cleaned_text)
        except Exception as e:
            logger.warning(f"LLM parsing failed, using hybrid fallback: {e}")
        
        # 4. Merge all data sources (hybrid approach)
        return self.merge_parsing_results(llm_data, spacy_data, regex_data, cleaned_text)

    def merge_parsing_results(self, llm_data: Dict[str, Any], spacy_data: Dict[str, Any], 
                            regex_data: Dict[str, Any], raw_text: str) -> Dict[str, Any]:
        """
        Merge results from LLM, spaCy, and regex parsing
        """
        # Start with LLM data if available, otherwise use fallback structure
        if llm_data and isinstance(llm_data, dict):
            result = llm_data.copy()
        else:
            result = self.create_fallback_resume_data(raw_text)
        
        # Enhance personal info with regex and spaCy data
        personal_info = result.get("personal_info", {})
        
        # Use regex data for reliable email/phone extraction
        if regex_data["email"] and not personal_info.get("email"):
            personal_info["email"] = regex_data["email"]
        if regex_data["phone"] and not personal_info.get("phone"):
            personal_info["phone"] = regex_data["phone"]
        
        # Use spaCy for name extraction if LLM didn't get it
        if not personal_info.get("name") or personal_info.get("name") == "Unknown":
            if spacy_data["persons"]:
                personal_info["name"] = spacy_data["persons"][0]
        
        # Use spaCy for location if not found
        if not personal_info.get("location") and spacy_data["locations"]:
            personal_info["location"] = spacy_data["locations"][0]
        
        result["personal_info"] = personal_info
        
        # Enhance experience calculation
        if regex_data["experience_years"] > result.get("total_experience_years", 0):
            result["total_experience_years"] = regex_data["experience_years"]
        
        # Add spaCy organizations to experience if LLM didn't find companies
        experience_list = result.get("experience", [])
        if not experience_list and spacy_data["organizations"]:
            # Create basic experience entries from organizations
            for org in spacy_data["organizations"][:3]:  # Limit to top 3
                experience_list.append({
                    "company": org,
                    "role": "Unknown",
                    "start_date": None,
                    "end_date": None,
                    "duration_months": 0,
                    "description": "Extracted from text",
                    "technologies": []
                })
            result["experience"] = experience_list
        
        # Enhance skills with tech keywords if sparse
        skills = result.get("skills", [])
        if len(skills) < 3:
            tech_skills = extract_tech_skills_regex(raw_text)
            for skill in tech_skills:
                if skill not in skills:
                    skills.append(skill)
            result["skills"] = skills[:15]  # Limit to 15 skills
        
        return result

    def parse_resume_with_llm(self, resume_text: str) -> Dict[str, Any]:
        """
        Use Groq LLM to extract structured data from resume text
        
        Args:
            resume_text: Raw text extracted from resume
            
        Returns:
            Structured resume data as dictionary
            
        Raises:
            ResumeParsingError: If LLM parsing fails
        """
        try:
            # Clean the text before sending to LLM
            cleaned_text = self.clean_text(resume_text)
            
            # Prepare the prompt
            full_prompt = self.extraction_prompt.format(resume_text=cleaned_text)
            
            # Call Groq API with timeout and retry logic
            max_retries = 3
            response = None
            
            for attempt in range(max_retries):
                try:
                    response = self.client.chat.completions.create(
                        messages=[
                            {
                                "role": "user",
                                "content": full_prompt
                            }
                        ],
                        model=self.model,
                        temperature=0.1,  # Low temperature for consistent parsing
                        max_tokens=4000,  # Increased token limit
                        top_p=1,
                        frequency_penalty=0,
                        presence_penalty=0
                    )
                    break  # Success, exit retry loop
                except Exception as api_error:
                    logger.warning(f"Groq API attempt {attempt + 1} failed: {api_error}")
                    if attempt == max_retries - 1:  # Last attempt
                        logger.error(f"Groq API failed after {max_retries} attempts, falling back to regex parsing")
                        # Return fallback data instead of raising exception
                        return self.create_fallback_resume_data(cleaned_text)
                    # Simple backoff - wait longer for each retry
                    import time
                    time.sleep(2 ** attempt)
            
            if response is None:
                logger.error("No response received from Groq API, using fallback parsing")
                return self.create_fallback_resume_data(cleaned_text)
            
            # Extract the response content
            llm_response = response.choices[0].message.content.strip()
            logger.info(f"LLM response received: {llm_response[:200]}...")
            
            # Try to parse as JSON with improved error handling
            parsed_data = None
            try:
                parsed_data = json.loads(llm_response)
            except json.JSONDecodeError as e:
                logger.warning(f"Initial JSON parsing failed: {e}")
                
                # Try to extract and fix JSON from response
                cleaned_response = llm_response.strip()
                
                # Remove any leading/trailing text that's not JSON
                json_start = cleaned_response.find('{')
                json_end = cleaned_response.rfind('}') + 1
                
                if json_start >= 0 and json_end > json_start:
                    json_str = cleaned_response[json_start:json_end]
                    
                    # Fix common JSON issues
                    try:
                        # Remove trailing commas
                        json_str = re.sub(r',(\s*[}\]])', r'\1', json_str)
                        # Fix newlines in strings
                        json_str = re.sub(r'"\s*\n\s*"', '" "', json_str)
                        # Remove control characters
                        json_str = re.sub(r'[\x00-\x1f\x7f]', '', json_str)
                        
                        parsed_data = json.loads(json_str)
                        logger.info("Successfully parsed JSON after cleanup")
                    except json.JSONDecodeError as fix_error:
                        logger.warning(f"JSON fix attempt failed: {fix_error}")
                        
                        # Last resort: try to extract just the structure we need
                        try:
                            # Create a minimal valid structure
                            parsed_data = {
                                "personal_info": {},
                                "skills": [],
                                "experience": [],
                                "education": [],
                                "certifications": [],
                                "total_experience_years": 0.0,
                                "education_level": "other",
                                "languages": ["English"],
                                "summary": "LLM parsing partially failed"
                            }
                            logger.info("Created minimal structure due to JSON parsing issues")
                        except Exception:
                            parsed_data = None
                
                # If still no valid data, raise exception to trigger fallback
                if parsed_data is None:
                    logger.error(f"Could not extract valid JSON from response: {llm_response[:300]}")
                    raise ResumeParsingError("Failed to parse LLM JSON response")
            
            # Validate and clean the parsed data
            validated_data = self.validate_parsed_data(parsed_data)
            
            return validated_data
            
        except Exception as e:
            logger.error(f"LLM resume parsing failed: {e}")
            raise ResumeParsingError(f"Failed to parse resume with LLM: {str(e)}")

    def validate_parsed_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and clean parsed resume data
        
        Args:
            data: Raw parsed data from LLM
            
        Returns:
            Validated and cleaned data
        """
        # Ensure required top-level keys exist
        required_keys = ['personal_info', 'skills', 'experience', 'education', 'certifications']
        for key in required_keys:
            if key not in data:
                data[key] = [] if key in ['skills', 'experience', 'education', 'certifications'] else {}
        
        # Clean and validate skills
        if isinstance(data['skills'], list):
            data['skills'] = [skill.strip() for skill in data['skills'] if isinstance(skill, str) and skill.strip()]
        else:
            data['skills'] = []
        
        # Ensure numeric fields are properly typed
        if 'total_experience_years' in data:
            try:
                data['total_experience_years'] = float(data['total_experience_years']) if data['total_experience_years'] else 0.0
            except (ValueError, TypeError):
                data['total_experience_years'] = 0.0
        else:
            data['total_experience_years'] = 0.0
        
        # Set default education level
        if 'education_level' not in data or not data['education_level']:
            data['education_level'] = 'other'
        
        # Ensure personal_info has basic structure
        if not isinstance(data['personal_info'], dict):
            data['personal_info'] = {}
        
        return data

    def create_fallback_resume_data(self, text: str) -> Dict[str, Any]:
        """
        Create fallback resume data when LLM parsing fails
        
        Args:
            text: Raw resume text
            
        Returns:
            Basic structured resume data
        """
        # Extract basic information using regex
        email = extract_email_regex(text)
        phone = extract_phone_regex(text)
        experience_years = extract_years_experience(text)
        
        # Simple skill extraction (look for common tech keywords)
        tech_skills = []
        skill_keywords = [
            'python', 'java', 'javascript', 'react', 'nodejs', 'sql', 'aws', 'docker',
            'kubernetes', 'git', 'machine learning', 'data science', 'tensorflow',
            'pandas', 'numpy', 'django', 'flask', 'fastapi', 'postgresql', 'mongodb',
            'html', 'css', 'typescript', 'angular', 'vue', 'bootstrap'
        ]
        
        text_lower = text.lower()
        for skill in skill_keywords:
            if skill in text_lower:
                tech_skills.append(skill.title())
        
        return {
            "personal_info": {
                "name": "Unknown",
                "email": email,
                "phone": phone,
                "location": None,
                "linkedin": None,
                "website": None
            },
            "skills": tech_skills,
            "experience": [],
            "education": [],
            "certifications": [],
            "total_experience_years": experience_years,
            "education_level": "other",
            "languages": ["English"],
            "summary": "Resume parsing failed - manual review required"
        }

    def calculate_confidence_score(self, parsed_data: Dict[str, Any], original_text: str) -> float:
        """
        Calculate a confidence score for the parsing results
        
        Args:
            parsed_data: Parsed structured data
            original_text: Original resume text
            
        Returns:
            Confidence score between 0.0 and 1.0
        """
        score = 0.0
        max_score = 0.0
        
        # Check if personal info was extracted
        personal_info = parsed_data.get('personal_info', {})
        if personal_info.get('name'):
            score += 20
        if personal_info.get('email'):
            score += 15
        if personal_info.get('phone'):
            score += 10
        max_score += 45
        
        # Check skills extraction
        skills = parsed_data.get('skills', [])
        if len(skills) > 0:
            score += min(len(skills) * 2, 20)  # Up to 20 points for skills
        max_score += 20
        
        # Check experience extraction  
        experience = parsed_data.get('experience', [])
        if len(experience) > 0:
            score += min(len(experience) * 10, 25)  # Up to 25 points for experience
        max_score += 25
        
        # Check education extraction
        education = parsed_data.get('education', [])
        if len(education) > 0:
            score += 10
        max_score += 10
        
        return min(score / max_score, 1.0) if max_score > 0 else 0.0

    def parse_resume(self, file_path: str) -> Dict[str, Any]:
        """
        Complete resume parsing pipeline
        
        Args:
            file_path: Path to the resume file
            
        Returns:
            Complete parsed resume data including metadata
            
        Raises:
            ResumeParsingError: If parsing fails at any stage
        """
        try:
            logger.info(f"Starting resume parsing for: {file_path}")
            
            # Extract text from file
            raw_text = self.extract_text_from_resume(file_path)
            logger.info(f"Extracted {len(raw_text)} characters from resume")
            
            # Parse with hybrid approach (LLM + spaCy + Regex)
            parsed_data = self.parse_resume_hybrid(raw_text)
            
            # Calculate confidence score
            confidence_score = self.calculate_confidence_score(parsed_data, raw_text)
            
            # Prepare final result
            result = {
                'raw_text': raw_text,
                'original_filename': Path(file_path).name,
                'parsed_data': parsed_data,
                'processing_metadata': {
                    'processed_at': datetime.utcnow().isoformat(),
                    'processing_model': self.model,
                    'confidence_score': confidence_score,
                    'file_size_bytes': os.path.getsize(file_path),
                    'text_length': len(raw_text)
                }
            }
            
            logger.info(f"Resume parsing completed with confidence score: {confidence_score:.2f}")
            return result
            
        except Exception as e:
            logger.error(f"Complete resume parsing failed for {file_path}: {e}")
            raise ResumeParsingError(f"Resume parsing pipeline failed: {str(e)}")

# Utility functions for common parsing tasks
def extract_email_regex(text: str) -> Optional[str]:
    """Extract email using regex as fallback"""
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    matches = re.findall(email_pattern, text)
    return matches[0] if matches else None

def extract_phone_regex(text: str) -> Optional[str]:
    """Extract phone number using regex as fallback"""
    # Common US phone patterns
    phone_patterns = [
        r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b',
        r'\(\d{3}\)\s*\d{3}[-.]?\d{4}',
        r'\b\d{3}\s\d{3}\s\d{4}\b'
    ]
    
    for pattern in phone_patterns:
        matches = re.findall(pattern, text)
        if matches:
            return matches[0]
    return None

def extract_tech_skills_regex(text: str) -> List[str]:
    """Extract technical skills using enhanced regex patterns"""
    tech_skills = []
    
    # Comprehensive tech skills list
    skill_keywords = [
        # Programming Languages
        'python', 'java', 'javascript', 'typescript', 'c++', 'c#', 'ruby', 'go', 'rust',
        'php', 'swift', 'kotlin', 'scala', 'r', 'matlab', 'perl', 'shell', 'bash',
        
        # Web Technologies  
        'html', 'css', 'react', 'vue', 'angular', 'node.js', 'nodejs', 'express',
        'django', 'flask', 'fastapi', 'bootstrap', 'jquery', 'webpack', 'sass', 'scss',
        
        # Databases
        'sql', 'mysql', 'postgresql', 'mongodb', 'redis', 'elasticsearch', 'sqlite',
        'oracle', 'cassandra', 'dynamodb', 'neo4j',
        
        # Cloud & DevOps
        'aws', 'azure', 'gcp', 'docker', 'kubernetes', 'jenkins', 'terraform',
        'ansible', 'puppet', 'chef', 'nginx', 'apache',
        
        # Data Science & AI
        'machine learning', 'deep learning', 'tensorflow', 'pytorch', 'keras',
        'pandas', 'numpy', 'scikit-learn', 'opencv', 'nlp', 'data science',
        'artificial intelligence', 'neural networks',
        
        # Tools & Frameworks
        'git', 'github', 'gitlab', 'jira', 'confluence', 'slack', 'figma',
        'adobe', 'photoshop', 'illustrator'
    ]
    
    text_lower = text.lower()
    for skill in skill_keywords:
        if skill in text_lower:
            # Normalize skill name
            if skill == 'nodejs':
                tech_skills.append('Node.js')
            elif skill == 'machine learning':
                tech_skills.append('Machine Learning')
            elif skill == 'deep learning':
                tech_skills.append('Deep Learning')
            elif skill == 'artificial intelligence':
                tech_skills.append('Artificial Intelligence')
            elif skill == 'data science':
                tech_skills.append('Data Science')
            else:
                tech_skills.append(skill.title())
    
    return list(set(tech_skills))  # Remove duplicates

def extract_years_experience(text: str) -> float:
    """Extract years of experience using regex patterns"""
    # Common experience patterns
    patterns = [
        r'(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\s*(?:of\s*)?experience',
        r'(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)',
        r'experience.*?(\d+(?:\.\d+)?)\s*(?:years?|yrs?)'
    ]
    
    total_years = 0.0
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        for match in matches:
            try:
                years = float(match)
                total_years = max(total_years, years)  # Take the maximum mentioned
            except ValueError:
                continue
    
    return total_years