// Candidate Dashboard JavaScript
const API_BASE = '';

let currentUser = null;

document.addEventListener('DOMContentLoaded', function() {
    // Check if user is logged in and is a candidate
    const user = getCurrentUser();
    if (!user || user.role !== 'candidate') {
        window.location.href = '/login';
        return;
    }
    
    currentUser = user;
    document.getElementById('userGreeting').textContent = `Welcome, ${user.name}!`;
    
    // Load initial data
    loadProfile();
    loadJobs();
    loadApplications();
});

// Navigation
function showSection(sectionName) {
    // Hide all sections
    document.querySelectorAll('.dashboard-section').forEach(section => {
        section.classList.remove('active');
    });
    
    // Remove active class from all sidebar links
    document.querySelectorAll('.sidebar-link').forEach(link => {
        link.classList.remove('active');
    });
    
    // Show selected section
    document.getElementById(sectionName + 'Section').classList.add('active');
    
    // Add active class to clicked link
    event.target.classList.add('active');
    
    // Load section data
    if (sectionName === 'jobs') {
        loadJobs();
    } else if (sectionName === 'applications') {
        loadApplications();
    }
}

// Profile management
async function loadProfile() {
    try {
        const response = await fetch(`${API_BASE}/profile/me`, {
            headers: getAuthHeaders()
        });
        
        if (response.ok) {
            const profile = await response.json();
            displayProfile(profile);
        } else {
            console.error('Failed to load profile');
        }
    } catch (error) {
        console.error('Error loading profile:', error);
    }
}

function displayProfile(profile) {
    document.getElementById('profileName').textContent = profile.name;
    document.getElementById('profileEmail').textContent = profile.email;
    document.getElementById('profileSkills').textContent = profile.skills || 'Not specified';
    document.getElementById('profileExperience').textContent = profile.experience || 'Not specified';
}

function editProfile() {
    const profileView = document.getElementById('profileView');
    const profileEdit = document.getElementById('profileEdit');
    
    // Fill form with current data
    document.getElementById('editName').value = currentUser.name;
    document.getElementById('editSkills').value = document.getElementById('profileSkills').textContent === 'Not specified' ? '' : document.getElementById('profileSkills').textContent;
    document.getElementById('editExperience').value = document.getElementById('profileExperience').textContent === 'Not specified' ? '' : document.getElementById('profileExperience').textContent;
    
    profileView.style.display = 'none';
    profileEdit.style.display = 'block';
}

function cancelEdit() {
    document.getElementById('profileView').style.display = 'block';
    document.getElementById('profileEdit').style.display = 'none';
}

document.getElementById('profileForm')?.addEventListener('submit', async function(e) {
    e.preventDefault();
    
    const formData = new FormData(e.target);
    const profileData = {
        name: formData.get('name') || document.getElementById('editName').value,
        skills: formData.get('skills') || document.getElementById('editSkills').value,
        experience: formData.get('experience') || document.getElementById('editExperience').value
    };
    
    try {
        const response = await fetch(`${API_BASE}/profile/me`, {
            method: 'PUT',
            headers: getAuthHeaders(),
            body: JSON.stringify(profileData)
        });
        
        if (response.ok) {
            const updatedProfile = await response.json();
            displayProfile(updatedProfile);
            cancelEdit();
            showSuccess('Profile updated successfully!');
        } else {
            const error = await response.json();
            showError(error.detail || 'Failed to update profile');
        }
    } catch (error) {
        showError('Network error. Please try again.');
        console.error('Profile update error:', error);
    }
});

// Jobs management
async function loadJobs(searchTerm = '') {
    try {
        const params = searchTerm ? `?search=${encodeURIComponent(searchTerm)}` : '';
        const response = await fetch(`${API_BASE}/jobs/${params}`);
        
        if (response.ok) {
            const jobs = await response.json();
            displayJobs(jobs);
        } else {
            console.error('Failed to load jobs');
        }
    } catch (error) {
        console.error('Error loading jobs:', error);
    }
}

function displayJobs(jobs) {
    const jobsList = document.getElementById('dashboardJobsList');
    
    if (jobs.length === 0) {
        jobsList.innerHTML = '<div class="no-jobs">No jobs found</div>';
        return;
    }
    
    const jobsHTML = jobs.map(job => `
        <div class="job-card">
            <h3>${escapeHtml(job.title)}</h3>
            <div class="job-meta">
                <span>📍 ${escapeHtml(job.location || 'Remote')}</span>
                <span>💰 ${escapeHtml(job.salary_range || 'Competitive')}</span>
                <span>👤 ${escapeHtml(job.recruiter_name)}</span>
            </div>
            <div class="job-description">
                ${escapeHtml(job.description.substring(0, 150))}...
            </div>
            <a href="/job/${job.id}" class="btn btn-primary">View & Apply</a>
        </div>
    `).join('');
    
    jobsList.innerHTML = jobsHTML;
}

function searchDashboardJobs() {
    const searchInput = document.getElementById('jobSearchInput');
    const searchTerm = searchInput.value.trim();
    loadJobs(searchTerm);
}

// Applications management
async function loadApplications() {
    try {
        const response = await fetch(`${API_BASE}/applications/my-applications`, {
            headers: getAuthHeaders()
        });
        
        if (response.ok) {
            const applications = await response.json();
            displayApplications(applications);
        } else {
            console.error('Failed to load applications');
        }
    } catch (error) {
        console.error('Error loading applications:', error);
    }
}

function displayApplications(applications) {
    const applicationsList = document.getElementById('applicationsList');
    
    if (applications.length === 0) {
        applicationsList.innerHTML = '<div class="no-applications">No applications yet. Start applying to jobs!</div>';
        return;
    }
    
    const applicationsHTML = applications.map(app => `
        <div class="application-card">
            <div class="application-info">
                <h4>${escapeHtml(app.job_title)}</h4>
                <p><strong>Recruiter:</strong> ${escapeHtml(app.recruiter_name)}</p>
                <p><strong>Applied:</strong> ${formatDate(app.applied_at)}</p>
                ${app.cover_letter ? `<p><strong>Cover Letter:</strong> ${escapeHtml(app.cover_letter.substring(0, 100))}...</p>` : ''}
                <div class="application-meta">
                    <span class="status-badge status-${app.status}">${app.status.replace('_', ' ')}</span>
                </div>
            </div>
        </div>
    `).join('');
    
    applicationsList.innerHTML = applicationsHTML;
}

// Utility functions
function formatDate(dateString) {
    return new Date(dateString).toLocaleDateString();
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function showError(message) {
    // You can implement a toast notification system here
    alert('Error: ' + message);
}

function showSuccess(message) {
    // You can implement a toast notification system here
    alert('Success: ' + message);
}

// Logout function (imported from auth.js)
function logout() {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    window.location.href = '/';
}

function getCurrentUser() {
    const userStr = localStorage.getItem('user');
    return userStr ? JSON.parse(userStr) : null;
}

function getAuthHeaders() {
    const token = localStorage.getItem('token');
    return {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
    };
}