// Main JavaScript for homepage
const API_BASE = '';

// Load jobs on page load
document.addEventListener('DOMContentLoaded', function() {
    loadJobs();
});

async function loadJobs(searchTerm = '', location = '') {
    try {
        const params = new URLSearchParams();
        if (searchTerm) params.append('search', searchTerm);
        if (location) params.append('location', location);
        
        const response = await fetch(`${API_BASE}/jobs/?${params.toString()}`);
        const jobs = await response.json();
        
        displayJobs(jobs);
    } catch (error) {
        console.error('Error loading jobs:', error);
        document.getElementById('jobsList').innerHTML = '<div class="error">Failed to load jobs</div>';
    }
}

function displayJobs(jobs) {
    const jobsList = document.getElementById('jobsList');
    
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
            <a href="/job/${job.id}" class="btn btn-primary">View Details</a>
        </div>
    `).join('');
    
    jobsList.innerHTML = jobsHTML;
}

function searchJobs() {
    const searchInput = document.getElementById('searchInput');
    const searchTerm = searchInput.value.trim();
    loadJobs(searchTerm);
}

// Allow search on Enter key
document.getElementById('searchInput')?.addEventListener('keypress', function(e) {
    if (e.key === 'Enter') {
        searchJobs();
    }
});

// Utility function to escape HTML
function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}