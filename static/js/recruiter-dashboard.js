// Recruiter Dashboard JavaScript
const API_BASE = '';

let currentUser = null;

document.addEventListener('DOMContentLoaded', function() {
    // Check if user is logged in and is a recruiter
    const user = getCurrentUser();
    if (!user || user.role !== 'recruiter') {
        window.location.href = '/login';
        return;
    }

    currentUser = user;
    document.getElementById('userGreeting').textContent = `Welcome, ${user.name}!`;

    // Load initial data
    loadOverview();
    loadMyJobs();
    loadAllApplications();

    // Add event listener for job selector
    const jobSelect = document.getElementById('jobSelect');
    if (jobSelect) {
        jobSelect.addEventListener('change', function(e) {
            const jobId = e.target.value;
            loadCandidateRankings(jobId);
        });
    }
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
        loadMyJobs();
    } else if (sectionName === 'applications') {
        loadAllApplications();
    } else if (sectionName === 'rankings') {
        loadJobsForRanking();
        // Reset the rankings display when switching sections
        document.getElementById('candidateRankingsList').innerHTML = '<div class="no-rankings">Select a job to view candidate rankings and scores</div>';
        document.getElementById('rankingStats').style.display = 'none';
    }
}

// Overview/Stats
async function loadOverview() {
    try {
        const [jobsResponse, applicationsResponse] = await Promise.all([
            fetch(`${API_BASE}/jobs/recruiter/my-jobs`, { headers: getAuthHeaders() }),
            fetch(`${API_BASE}/applications/recruiter/all-applications`, { headers: getAuthHeaders() })
        ]);

        if (jobsResponse.ok && applicationsResponse.ok) {
            const jobs = await jobsResponse.json();
            const applications = await applicationsResponse.json();

            updateStats(jobs, applications);
        }
    } catch (error) {
        console.error('Error loading overview:', error);
    }
}

function updateStats(jobs, applications) {
    document.getElementById('totalJobs').textContent = jobs.length;
    document.getElementById('totalApplications').textContent = applications.length;

    const pendingCount = applications.filter(app => app.status === 'applied').length;
    const hiredCount = applications.filter(app => app.status === 'hired').length;

    document.getElementById('pendingApplications').textContent = pendingCount;
    document.getElementById('hiredCandidates').textContent = hiredCount;
}

// Job management
async function loadMyJobs() {
    try {
        const response = await fetch(`${API_BASE}/jobs/recruiter/my-jobs`, {
            headers: getAuthHeaders()
        });

        if (response.ok) {
            const jobs = await response.json();
            displayMyJobs(jobs);
        } else {
            console.error('Failed to load jobs');
        }
    } catch (error) {
        console.error('Error loading jobs:', error);
    }
}

function displayMyJobs(jobs) {
    const jobsList = document.getElementById('recruiterJobsList');

    if (jobs.length === 0) {
        jobsList.innerHTML = '<div class="no-jobs">No jobs posted yet. Create your first job posting!</div>';
        return;
    }

    const jobsHTML = jobs.map(job => `
        <div class="job-card">
            <h3>${escapeHtml(job.title)}</h3>
            <div class="job-meta">
                <span>📍 ${escapeHtml(job.location || 'Remote')}</span>
                <span>💰 ${escapeHtml(job.salary_range || 'Competitive')}</span>
                <span>📅 ${formatDate(job.created_at)}</span>
            </div>
            <div class="job-description">
                ${escapeHtml(job.description.substring(0, 150))}...
            </div>
            <div class="job-actions-dashboard">
                <button onclick="viewJobApplications(${job.id})" class="btn btn-primary">View Applications</button>
                <button onclick="editJob(${job.id})" class="btn btn-secondary">Edit</button>
                <button onclick="deleteJob(${job.id})" class="btn btn-secondary">Delete</button>
            </div>
        </div>
    `).join('');

    jobsList.innerHTML = jobsHTML;
}

function showCreateJobForm() {
    document.getElementById('createJobForm').style.display = 'block';
}

function hideCreateJobForm() {
    document.getElementById('createJobForm').style.display = 'none';
    document.getElementById('jobForm').reset();
}

document.getElementById('jobForm')?.addEventListener('submit', async function(e) {
    e.preventDefault();

    const formData = new FormData(e.target);
    const jobData = {
        title: formData.get('title') || document.getElementById('jobTitle').value,
        description: formData.get('description') || document.getElementById('jobDescription').value,
        requirements: formData.get('requirements') || document.getElementById('jobRequirements').value,
        location: formData.get('location') || document.getElementById('jobLocation').value,
        salary_range: formData.get('salary_range') || document.getElementById('jobSalary').value
    };

    try {
        const response = await fetch(`${API_BASE}/jobs/`, {
            method: 'POST',
            headers: getAuthHeaders(),
            body: JSON.stringify(jobData)
        });

        if (response.ok) {
            hideCreateJobForm();
            loadMyJobs();
            loadOverview(); // Refresh stats
            showSuccess('Job posted successfully! New applications will receive welcome emails automatically.');
        } else {
            const error = await response.json();
            showError(error.detail || 'Failed to create job');
        }
    } catch (error) {
        showError('Network error. Please try again.');
        console.error('Job creation error:', error);
    }
});

async function deleteJob(jobId) {
    if (!confirm('Are you sure you want to delete this job? This will also delete all applications.')) {
        return;
    }

    try {
        const response = await fetch(`${API_BASE}/jobs/${jobId}`, {
            method: 'DELETE',
            headers: getAuthHeaders()
        });

        if (response.ok) {
            loadMyJobs();
            loadOverview(); // Refresh stats
            showSuccess('Job deleted successfully!');
        } else {
            const error = await response.json();
            showError(error.detail || 'Failed to delete job');
        }
    } catch (error) {
        showError('Network error. Please try again.');
        console.error('Job deletion error:', error);
    }
}

function viewJobApplications(jobId) {
    // Switch to applications section and filter by job
    showSection('applications');
    // You could implement filtering here
}

// Applications management
async function loadAllApplications() {
    try {
        const response = await fetch(`${API_BASE}/applications/recruiter/all-applications`, {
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
    const applicationsList = document.getElementById('recruiterApplicationsList');

    if (applications.length === 0) {
        applicationsList.innerHTML = '<div class="no-applications">No applications yet. Create job postings to receive applications!</div>';
        return;
    }

    const applicationsHTML = applications.map(app => `
        <div class="application-card">
            <div class="application-info">
                <h4>${escapeHtml(app.candidate_name)}</h4>
                <p><strong>Email:</strong> ${escapeHtml(app.candidate_email)}</p>
                <p><strong>Job:</strong> ${escapeHtml(app.job_title)}</p>
                <p><strong>Applied:</strong> ${formatDate(app.applied_at)}</p>
                ${app.cover_letter ? `<p><strong>Cover Letter:</strong> ${escapeHtml(app.cover_letter.substring(0, 100))}...</p>` : ''}
                <div class="application-meta">
                    <span class="status-badge status-${app.status}">${app.status.replace('_', ' ')}</span>
                </div>
            </div>
            <div class="application-actions">
                <select onchange="updateApplicationStatus(${app.id}, this.value)" class="status-select">
                    <option value="applied" ${app.status === 'applied' ? 'selected' : ''}>Applied</option>
                    <option value="shortlisted" ${app.status === 'shortlisted' ? 'selected' : ''}>Shortlisted</option>
                    <option value="interview" ${app.status === 'interview' ? 'selected' : ''}>Interview</option>
                    <option value="hired" ${app.status === 'hired' ? 'selected' : ''}>Hired</option>
                    <option value="rejected" ${app.status === 'rejected' ? 'selected' : ''}>Rejected</option>
                </select>
                ${app.resume_path ? `
                    <button onclick="viewResume(${app.id})" class="btn btn-secondary">View Resume</button>
                    <button onclick="downloadResume(${app.id})" class="btn btn-outline">Download Resume</button>
                ` : ''}
            </div>
        </div>
    `).join('');

    applicationsList.innerHTML = applicationsHTML;
}

async function updateApplicationStatus(applicationId, newStatus) {
    try {
        const response = await fetch(`${API_BASE}/applications/${applicationId}/status`, {
            method: 'PUT',
            headers: getAuthHeaders(),
            body: JSON.stringify({ status: newStatus })
        });

        if (response.ok) {
            loadAllApplications();
            loadOverview(); // Refresh stats
            showSuccess(`Application status updated to ${newStatus}! Email notification sent to candidate.`);
        } else {
            const error = await response.json();
            showError(error.detail || 'Failed to update status');
        }
    } catch (error) {
        showError('Network error. Please try again.');
        console.error('Status update error:', error);
    }
}

window.viewResume = async function(applicationId) {
    try {
        const response = await fetch(`${API_BASE}/applications/download-resume/${applicationId}`, {
            headers: getAuthHeaders()
        });

        if (response.ok) {
            // Get the blob data
            const blob = await response.blob();

            // Create blob URL and open in new tab for viewing
            const url = window.URL.createObjectURL(blob);
            const newTab = window.open(url, '_blank');

            // Clean up the blob URL after some time (when the tab has loaded)
            setTimeout(() => {
                window.URL.revokeObjectURL(url);
            }, 1000);
        } else if (response.status === 401) {
            showError('You are not authorized to view this resume. Please log in again.');
            logout();
        } else if (response.status === 403) {
            showError('You do not have permission to view this resume.');
        } else if (response.status === 404) {
            showError('Resume not found. The file may have been deleted.');
        } else {
            const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
            showError(error.detail || 'Failed to view resume');
        }
    } catch (error) {
        showError('Network error. Please try again.');
        console.error('Resume view error:', error);
    }
}

window.downloadResume = async function(applicationId) {
    try {
        const response = await fetch(`${API_BASE}/applications/download-resume/${applicationId}`, {
            headers: getAuthHeaders()
        });

        if (response.ok) {
            // Get the blob data
            const blob = await response.blob();

            // Get filename from Content-Disposition header or create a default one
            const contentDisposition = response.headers.get('Content-Disposition');
            let filename = 'resume.pdf';
            if (contentDisposition) {
                const filenameMatch = contentDisposition.match(/filename="?([^"]+)"?/);
                if (filenameMatch) {
                    filename = filenameMatch[1];
                }
            }

            // Create download link and trigger download
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
        } else if (response.status === 401) {
            showError('You are not authorized to download this resume. Please log in again.');
            logout();
        } else if (response.status === 403) {
            showError('You do not have permission to download this resume.');
        } else if (response.status === 404) {
            showError('Resume not found. The file may have been deleted.');
        } else {
            const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
            showError(error.detail || 'Failed to download resume');
        }
    } catch (error) {
        showError('Network error. Please try again.');
        console.error('Resume download error:', error);
    }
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
    showNotification(message, 'error');
}

function showSuccess(message) {
    showNotification(message, 'success');
}

function showNotification(message, type = 'info') {
    // Remove any existing notifications
    const existingNotifications = document.querySelectorAll('.notification');
    existingNotifications.forEach(notification => notification.remove());

    // Create notification element
    const notification = document.createElement('div');
    notification.className = `notification notification-${type}`;
    notification.innerHTML = `
        <div class="notification-content">
            <span class="notification-icon">${type === 'success' ? '✓' : type === 'error' ? '✗' : 'ℹ'}</span>
            <span class="notification-message">${message}</span>
            <button class="notification-close" onclick="this.parentElement.parentElement.remove()">×</button>
        </div>
    `;

    // Add to page
    document.body.appendChild(notification);

    // Auto-remove after 5 seconds
    setTimeout(() => {
        if (notification.parentElement) {
            notification.remove();
        }
    }, 5000);

    // Add click to dismiss
    notification.addEventListener('click', () => {
        notification.remove();
    });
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

function getAuthHeaders() {
    const token = localStorage.getItem('token');
    return {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`
    };
}

// Candidate Rankings & Scoring
async function loadJobsForRanking() {
    try {
        const response = await fetch(`${API_BASE}/jobs/recruiter/my-jobs`, {
            headers: getAuthHeaders()
        });

        if (response.ok) {
            const jobs = await response.json();
            console.log('Loaded jobs for ranking:', jobs); // Debug log
            populateJobSelector(jobs);
        } else {
            console.error('Failed to load jobs for ranking', response.status);
            const jobSelect = document.getElementById('jobSelect');
            jobSelect.innerHTML = '<option value="">Error loading jobs</option>';
        }
    } catch (error) {
        console.error('Error loading jobs for ranking:', error);
        const jobSelect = document.getElementById('jobSelect');
        jobSelect.innerHTML = '<option value="">Network error - try refresh</option>';
    }
}

function populateJobSelector(jobs) {
    const jobSelect = document.getElementById('jobSelect');

    if (!jobs || jobs.length === 0) {
        jobSelect.innerHTML = '<option value="">No jobs found - create a job first</option>';
        return;
    }

    jobSelect.innerHTML = '<option value="">Choose a job to see rankings...</option>';

    jobs.forEach(job => {
        const option = document.createElement('option');
        option.value = job.id;
        option.textContent = `${job.title} (${formatDate(job.created_at)})`;
        jobSelect.appendChild(option);
    });

    console.log(`Populated job selector with ${jobs.length} jobs`); // Debug log
}

async function loadCandidateRankings(jobId) {
    if (!jobId) {
        document.getElementById('rankingStats').style.display = 'none';
        document.getElementById('candidateRankingsList').innerHTML = '<div class="no-rankings">Select a job to view candidate rankings and scores</div>';
        return;
    }

    try {
        document.getElementById('candidateRankingsList').innerHTML = '<div class="loading">Loading candidate rankings...</div>';

        const response = await fetch(`${API_BASE}/applications/job/${jobId}/ranked-candidates`, {
            headers: getAuthHeaders()
        });

        if (response.ok) {
            const data = await response.json();
            console.log('Ranking data received:', data); // Debug log
            
            if (data && typeof data === 'object') {
                displayCandidateRankings(data);
            } else {
                console.error('Invalid data format received:', data);
                document.getElementById('candidateRankingsList').innerHTML = '<div class="no-rankings">Invalid data format received</div>';
            }
        } else {
            const errorText = await response.text();
            console.error('Failed to load rankings:', response.status, errorText);
            document.getElementById('candidateRankingsList').innerHTML = `<div class="no-rankings">Failed to load rankings (${response.status})</div>`;
        }
    } catch (error) {
        console.error('Error loading candidate rankings:', error);
        document.getElementById('candidateRankingsList').innerHTML = '<div class="no-rankings">Network error loading rankings</div>';
    }
}

function displayCandidateRankings(data) {
    // Validate data structure
    if (!data || !data.ranked_candidates) {
        console.error('Invalid data structure:', data);
        document.getElementById('candidateRankingsList').innerHTML = '<div class="no-rankings">Invalid data received from server</div>';
        return;
    }

    const { job_title, total_candidates, ranked_candidates, scored_candidates, pending_scoring } = data;

    // Update stats
    if (ranked_candidates && ranked_candidates.length > 0) {
        const scoredCandidates = ranked_candidates.filter(c => c.overall_score > 0);
        if (scoredCandidates.length > 0) {
            const scores = scoredCandidates.map(c => c.overall_score);
            const avgScore = scores.reduce((a, b) => a + b, 0) / scores.length;
            const topScore = Math.max(...scores);

            document.getElementById('totalCandidates').textContent = total_candidates || ranked_candidates.length;
            document.getElementById('averageScore').textContent = avgScore.toFixed(1);
            document.getElementById('topScore').textContent = topScore.toFixed(1);
            document.getElementById('rankingStats').style.display = 'block';
        } else {
            document.getElementById('rankingStats').style.display = 'none';
        }
    } else {
        document.getElementById('rankingStats').style.display = 'none';
    }

    // Display ranked candidates
    const rankingsList = document.getElementById('candidateRankingsList');

    if (ranked_candidates.length === 0) {
        rankingsList.innerHTML = `
            <div class="no-rankings">
                <h3>No Candidates Yet</h3>
                <p>No applications found for "${job_title}". Once candidates apply, they will appear here.</p>
                <button class="btn btn-primary recalculate-btn" onclick="recalculateScores(${data.job.id})">
                    <i class="fas fa-calculator"></i> Recalculate Scores
                </button>
            </div>
        `;
        return;
    }

    const rankingsHTML = ranked_candidates.map(candidate => {
        const scoreColor = getScoreColor(candidate.overall_score);
        const skillsDisplay = candidate.skills.slice(0, 5).join(', ') + (candidate.skills.length > 5 ? '...' : '');

        // Processing status indicator
        let processingIndicator = '';
        if (!candidate.has_resume) {
            processingIndicator = '<span class="processing-status no-resume">No Resume</span>';
        } else if (candidate.processing_status === 'processing') {
            processingIndicator = '<span class="processing-status processing">Processing...</span>';
        } else if (candidate.processing_status === 'failed') {
            processingIndicator = '<span class="processing-status failed">Processing Failed</span>';
        } else if (candidate.overall_score === 0) {
            processingIndicator = '<span class="processing-status pending">Scoring Pending</span>';
        }

        return `
            <div class="ranking-card ${candidate.overall_score === 0 ? 'unscored' : ''}">
                <div class="ranking-header">
                    <div class="rank-badge">#${candidate.rank}</div>
                    <div class="candidate-info">
                        <h4>${escapeHtml(candidate.candidate_name)}</h4>
                        <p class="candidate-email">${escapeHtml(candidate.candidate_email)}</p>
                        ${processingIndicator}
                    </div>
                    <div class="overall-score" style="color: ${scoreColor}">
                        <span class="score-value">${candidate.overall_score}</span>
                        <span class="score-label">Overall Score</span>
                    </div>
                </div>

                <div class="scoring-details">
                    <div class="score-breakdown">
                        <div class="score-item">
                            <span class="score-name">Skills Match</span>
                            <div class="score-bar">
                                <div class="score-fill" style="width: ${candidate.skill_score}%"></div>
                            </div>
                            <span class="score-number">${candidate.skill_score}</span>
                        </div>
                        <div class="score-item">
                            <span class="score-name">Experience</span>
                            <div class="score-bar">
                                <div class="score-fill" style="width: ${candidate.experience_score}%"></div>
                            </div>
                            <span class="score-number">${candidate.experience_score}</span>
                        </div>
                        <div class="score-item">
                            <span class="score-name">Semantic Match</span>
                            <div class="score-bar">
                                <div class="score-fill" style="width: ${candidate.semantic_score}%"></div>
                            </div>
                            <span class="score-number">${candidate.semantic_score}</span>
                        </div>
                    </div>

                    <div class="candidate-details">
                        <div class="detail-row">
                            <span class="detail-label">Experience:</span>
                            <span class="detail-value">${candidate.total_experience_years} years</span>
                        </div>
                        <div class="detail-row">
                            <span class="detail-label">Education:</span>
                            <span class="detail-value">${candidate.education_level}</span>
                        </div>
                        <div class="detail-row">
                            <span class="detail-label">Status:</span>
                            <span class="status-badge status-${candidate.status}">${candidate.status.replace('_', ' ')}</span>
                        </div>
                        <div class="detail-row">
                            <span class="detail-label">Top Skills:</span>
                            <span class="detail-value">${skillsDisplay}</span>
                        </div>
                        <div class="detail-row">
                            <span class="detail-label">Applied:</span>
                            <span class="detail-value">${formatDate(candidate.applied_at)}</span>
                        </div>
                        <div class="detail-row">
                            <span class="detail-label">Confidence:</span>
                            <span class="detail-value">${candidate.confidence_score}%</span>
                        </div>
                    </div>
                </div>

                <div class="ranking-actions">
                    <button onclick="viewResume(${candidate.application_id})" class="btn btn-primary">View Resume</button>
                    <button onclick="downloadResume(${candidate.application_id})" class="btn btn-secondary">Download</button>
                    <select onchange="updateApplicationStatus(${candidate.application_id}, this.value)" class="status-select">
                        <option value="applied" ${candidate.status === 'applied' ? 'selected' : ''}>Applied</option>
                        <option value="shortlisted" ${candidate.status === 'shortlisted' ? 'selected' : ''}>Shortlisted</option>
                        <option value="interview" ${candidate.status === 'interview' ? 'selected' : ''}>Interview</option>
                        <option value="hired" ${candidate.status === 'hired' ? 'selected' : ''}>Hired</option>
                        <option value="rejected" ${candidate.status === 'rejected' ? 'selected' : ''}>Rejected</option>
                    </select>
                </div>
            </div>
        `;
    }).join('');

    // Add processing status summary
    let statusSummary = '';
    if (pending_scoring && pending_scoring > 0) {
        statusSummary = `
            <div class="processing-summary">
                <p><strong>Processing Status:</strong> ${scored_candidates || 0} candidates scored, ${pending_scoring} pending processing. Scores will update automatically.</p>
            </div>
        `;
    }

    rankingsList.innerHTML = `
        <div class="rankings-header">
            <div class="ranking-title">
                <h3>Ranked Candidates for "${job_title}"</h3>
                <p>Candidates are ranked by overall match score combining skills, experience, and semantic similarity</p>
                ${statusSummary}
            </div>
            <div class="ranking-actions">
                <button class="btn btn-secondary recalculate-btn" onclick="recalculateScores(${data.job.id})">
                    <i class="fas fa-calculator"></i> Recalculate Scores
                </button>
            </div>
        </div>
        ${rankingsHTML}
    `;
}

function getScoreColor(score) {
    if (score >= 80) return '#4CAF50'; // Green
    if (score >= 60) return '#FF9800'; // Orange
    if (score >= 40) return '#FFC107'; // Yellow
    return '#F44336'; // Red
}

async function recalculateScores(jobId) {
    console.log('Recalculating scores for job:', jobId);

    try {
        // Show loading state
        const button = document.querySelector('.recalculate-btn');
        if (button) {
            button.disabled = true;
            button.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Recalculating...';
        }

        const response = await fetch(`${API_BASE}/applications/job/${jobId}/recalculate-scores`, {
            method: 'POST',
            headers: {
                'Authorization': `Bearer ${localStorage.getItem('token')}`,
                'Content-Type': 'application/json'
            }
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const data = await response.json();
        console.log('Recalculation response:', data);

        // Show success message
        showSuccessMessage('Scores recalculated successfully! Refreshing rankings...');

        // Refresh the rankings after a short delay
        setTimeout(() => {
            loadCandidateRankings(jobId);
        }, 2000);

    } catch (error) {
        console.error('Error recalculating scores:', error);
        showErrorMessage('Failed to recalculate scores');
    } finally {
        // Reset button state
        const button = document.querySelector('.recalculate-btn');
        if (button) {
            button.disabled = false;
            button.innerHTML = '<i class="fas fa-calculator"></i> Recalculate Scores';
        }
    }
}

function showSuccessMessage(message) {
    const container = document.querySelector('.ranking-section');
    const alert = document.createElement('div');
    alert.className = 'alert alert-success';
    alert.innerHTML = `<i class="fas fa-check-circle"></i> ${message}`;

    container.insertBefore(alert, container.firstChild);

    // Remove after 5 seconds
    setTimeout(() => {
        alert.remove();
    }, 5000);
}

function showErrorMessage(message) {
    const container = document.querySelector('.ranking-section');
    const alert = document.createElement('div');
    alert.className = 'alert alert-danger';
    alert.innerHTML = `<i class="fas fa-exclamation-circle"></i> ${message}`;

    container.insertBefore(alert, container.firstChild);

    // Remove after 5 seconds
    setTimeout(() => {
        alert.remove();
    }, 5000);
}