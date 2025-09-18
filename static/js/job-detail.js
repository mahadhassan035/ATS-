// Job Detail Page JavaScript
const API_BASE = '';

let currentJob = null;
let currentUser = null;

document.addEventListener('DOMContentLoaded', function() {
    // Get job ID from URL
    const pathParts = window.location.pathname.split('/');
    const jobId = pathParts[pathParts.length - 1];
    
    // Check if user is logged in
    currentUser = getCurrentUser();
    updateUserInterface();
    
    // Load job details
    loadJobDetails(jobId);
});

function updateUserInterface() {
    const userGreeting = document.getElementById('userGreeting');
    const loginLink = document.getElementById('loginLink');
    const logoutBtn = document.getElementById('logoutBtn');
    const jobActions = document.getElementById('jobActions');
    const loginPrompt = document.getElementById('loginPrompt');
    
    if (currentUser) {
        userGreeting.textContent = `Welcome, ${currentUser.name}!`;
        loginLink.style.display = 'none';
        logoutBtn.style.display = 'inline-block';
        
        if (currentUser.role === 'candidate') {
            jobActions.style.display = 'block';
            loginPrompt.style.display = 'none';
        } else {
            jobActions.style.display = 'none';
            loginPrompt.innerHTML = '<p>Only candidates can apply for jobs.</p>';
            loginPrompt.style.display = 'block';
        }
    } else {
        userGreeting.textContent = 'Welcome!';
        loginLink.style.display = 'inline-block';
        logoutBtn.style.display = 'none';
        jobActions.style.display = 'none';
        loginPrompt.style.display = 'block';
    }
}

async function loadJobDetails(jobId) {
    try {
        const response = await fetch(`${API_BASE}/jobs/${jobId}`);
        
        if (response.ok) {
            currentJob = await response.json();
            displayJobDetails(currentJob);
        } else {
            document.querySelector('.job-detail-card').innerHTML = '<div class="error">Job not found</div>';
        }
    } catch (error) {
        console.error('Error loading job details:', error);
        document.querySelector('.job-detail-card').innerHTML = '<div class="error">Failed to load job details</div>';
    }
}

function displayJobDetails(job) {
    document.getElementById('jobTitle').textContent = job.title;
    document.getElementById('jobLocation').textContent = job.location || 'Remote';
    document.getElementById('jobSalary').textContent = job.salary_range || 'Competitive';
    document.getElementById('recruiterName').textContent = job.recruiter_name;
    document.getElementById('jobDescription').innerHTML = formatText(job.description);
    document.getElementById('jobRequirements').innerHTML = formatText(job.requirements);
    
    // Update page title
    document.title = `${job.title} - ATS`;
}

function showApplicationForm() {
    document.getElementById('applySection').style.display = 'block';
    document.getElementById('jobActions').style.display = 'none';
}

function hideApplicationForm() {
    document.getElementById('applySection').style.display = 'none';
    document.getElementById('jobActions').style.display = 'block';
}

document.getElementById('applicationForm')?.addEventListener('submit', async function(e) {
    e.preventDefault();
    
    if (!currentUser || currentUser.role !== 'candidate') {
        showError('Please login as a candidate to apply');
        return;
    }
    
    const formData = new FormData();
    const coverLetter = document.getElementById('coverLetter').value;
    const resumeFile = document.getElementById('resume').files[0];
    
    // Add cover letter if provided
    if (coverLetter.trim()) {
        formData.append('cover_letter', coverLetter);
    }
    
    // Add resume if provided
    if (resumeFile) {
        formData.append('resume', resumeFile);
    }
    
    try {
        const response = await fetch(`${API_BASE}/applications/apply/${currentJob.id}`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${localStorage.getItem('token')}`
            },
            body: formData
        });
        
        if (response.ok) {
            showSuccess('Application submitted successfully!');
            hideApplicationForm();
            
            // Disable apply button
            document.getElementById('jobActions').innerHTML = '<p class="application-success">✅ Application submitted successfully!</p>';
        } else {
            const error = await response.json();
            showError(error.detail || 'Failed to submit application');
        }
    } catch (error) {
        showError('Network error. Please try again.');
        console.error('Application submission error:', error);
    }
});

// Utility functions
function formatText(text) {
    if (!text) return '';
    return text.replace(/\n/g, '<br>');
}

function showError(message) {
    alert('Error: ' + message);
}

function showSuccess(message) {
    alert('Success: ' + message);
}

function logout() {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    window.location.href = '/';
}

function getCurrentUser() {
    const userStr = localStorage.getItem('user');
    return userStr ? JSON.parse(userStr) : null;
}