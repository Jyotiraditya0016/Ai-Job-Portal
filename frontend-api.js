// frontend-api.js - Frontend integration for the backend

// API Configuration
const API_BASE_URL = 'http://localhost:5000/api';

// Store auth token
let authToken = localStorage.getItem('auth_token');

// API Helper function
async function apiRequest(endpoint, method = 'GET', data = null, requiresAuth = true) {
    const headers = {
        'Content-Type': 'application/json'
    };
    
    if (requiresAuth && authToken) {
        headers['Authorization'] = `Bearer ${authToken}`;
    }
    
    const config = {
        method,
        headers,
        body: data ? JSON.stringify(data) : undefined
    };
    
    const response = await fetch(`${API_BASE_URL}${endpoint}`, config);
    const result = await response.json();
    
    if (!response.ok) {
        throw new Error(result.error || 'API request failed');
    }
    
    return result;
}

// Authentication Functions
async function registerUser(name, email, password) {
    const result = await apiRequest('/auth/register', 'POST', { name, email, password }, false);
    if (result.token) {
        authToken = result.token;
        localStorage.setItem('auth_token', authToken);
        localStorage.setItem('user', JSON.stringify(result.user));
    }
    return result;
}

async function loginUser(email, password) {
    const result = await apiRequest('/auth/login', 'POST', { email, password }, false);
    if (result.token) {
        authToken = result.token;
        localStorage.setItem('auth_token', authToken);
        localStorage.setItem('user', JSON.stringify(result.user));
    }
    return result;
}

function logoutUser() {
    authToken = null;
    localStorage.removeItem('auth_token');
    localStorage.removeItem('user');
}

// Resume Functions
async function uploadResume(file) {
    const formData = new FormData();
    formData.append('resume', file);
    
    const response = await fetch(`${API_BASE_URL}/resume/upload`, {
        method: 'POST',
        headers: {
            'Authorization': `Bearer ${authToken}`
        },
        body: formData
    });
    
    return await response.json();
}

async function analyzeResumeText(resumeText) {
    return await apiRequest('/resume/analyze', 'POST', { resume_text: resumeText });
}

// Job Functions
async function getAllJobs(skill = '', level = '') {
    let url = '/jobs';
    const params = new URLSearchParams();
    if (skill) params.append('skill', skill);
    if (level) params.append('level', level);
    if (params.toString()) url += `?${params.toString()}`;
    return await apiRequest(url, 'GET', null, false);
}

async function matchJobs(skills, experienceLevel) {
    return await apiRequest('/jobs/match', 'POST', { skills, experience_level: experienceLevel });
}

// Application Functions
async function applyForJob(jobId, jobTitle, company) {
    return await apiRequest('/applications/apply', 'POST', { job_id: jobId, job_title: jobTitle, company });
}

async function getMyApplications() {
    return await apiRequest('/applications/my');
}

// Stats Function
async function getPlatformStats() {
    return await apiRequest('/stats', 'GET', null, false);
}

// Contact Function
async function sendContactMessage(name, email, message) {
    return await apiRequest('/contact', 'POST', { name, email, message }, false);
}

// Export for use in frontend
window.CareerAPI = {
    register: registerUser,
    login: loginUser,
    logout: logoutUser,
    uploadResume,
    analyzeResume: analyzeResumeText,
    getJobs: getAllJobs,
    matchJobs,
    apply: applyForJob,
    getApplications: getMyApplications,
    getStats: getPlatformStats,
    contact: sendContactMessage,
    getToken: () => authToken,
    isLoggedIn: () => !!authToken
};