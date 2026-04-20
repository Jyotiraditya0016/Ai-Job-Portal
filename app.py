# app.py - Complete Flask Backend for CareerAI Nexus

import os
import re
import sqlite3
import hashlib
import secrets
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, request, jsonify, session
from flask_cors import CORS
from flask_mail import Mail, Message
import jwt
from werkzeug.utils import secure_filename
import PyPDF2
import docx
from typing import Dict, List, Any

app = Flask(__name__)
CORS(app, origins=["http://localhost:5001", "http://127.0.0.1:5001", "*"], supports_credentials=True)

# Configuration
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'your-super-secret-key-change-in-production-2026')
app.config['JWT_EXPIRATION_DELTA'] = timedelta(hours=24)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['ALLOWED_EXTENSIONS'] = {'pdf', 'docx'}

# Email Configuration (Update with your SMTP settings)
app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.environ.get('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = os.environ.get('MAIL_USE_TLS', 'True') == 'True'
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME', 'your-email@gmail.com')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD', 'your-app-password')
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_DEFAULT_SENDER', 'noreply@careerai-nexus.com')

mail = Mail(app)

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# ============ DATABASE SETUP ============

def get_db():
    """Get database connection"""
    conn = sqlite3.connect('careerai.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize database tables"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP
        )
    ''')
    
    # Resumes table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            file_name TEXT NOT NULL,
            file_path TEXT,
            extracted_text TEXT,
            extracted_skills TEXT,
            experience_level TEXT,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')
    
    # Job applications table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            job_id INTEGER NOT NULL,
            job_title TEXT NOT NULL,
            company TEXT NOT NULL,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'pending',
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')
    
    # Jobs table (master job listings)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            company TEXT NOT NULL,
            description TEXT,
            required_skills TEXT,
            experience_level TEXT,
            salary_range TEXT,
            location TEXT,
            apply_url TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    
    # Insert sample jobs if table is empty
    cursor.execute("SELECT COUNT(*) FROM jobs")
    if cursor.fetchone()[0] == 0:
        sample_jobs = [
            ("Senior Frontend Architect", "Nexus UI", "Lead frontend development using React, Next.js, TypeScript. Optimize performance and mentor team.",
             "react,typescript,next.js,javascript,css,html,frontend", "senior", "$140k-180k", "Remote/US", "https://www.linkedin.com/jobs"),
            ("Full Stack Engineer", "StackStream", "Build scalable MERN applications, design REST APIs.",
             "react,node.js,express,mongodb,javascript,full stack", "mid", "$110k-145k", "Remote", "https://indeed.com"),
            ("Data Scientist", "AnalytixAI", "Develop ML models, analyze large datasets using Python.",
             "python,machine learning,sql,pandas,scikit-learn,tensorflow,data science", "senior", "$130k-175k", "NY/Remote", "https://glassdoor.com"),
            ("DevOps Engineer", "SkyCloud", "Manage AWS infrastructure, Kubernetes clusters, CI/CD pipelines.",
             "aws,docker,kubernetes,ci/cd,terraform,jenkins,linux", "senior", "$125k-165k", "Remote", "https://dice.com"),
            ("Backend Java Developer", "FinCore", "Design microservices with Spring Boot, integrate Kafka.",
             "java,spring boot,microservices,postgresql,kafka,rest", "mid", "$105k-140k", "Austin", "https://monster.com"),
            ("Cybersecurity Analyst", "SecureShield", "Implement security protocols, risk assessment, SIEM monitoring.",
             "cybersecurity,network security,siem,firewall,risk assessment", "mid", "$115k-155k", "DC", "https://cybersecurityjobs.com"),
            ("React Native Developer", "AppCraft", "Build cross-platform mobile apps with React Native.",
             "react native,mobile,ios,android,javascript,redux", "mid", "$100k-135k", "Global Remote", "https://remoteok.com"),
            ("AI Engineer", "DeepMind AI", "Research and implement large language models, transformers.",
             "python,nlp,transformers,pytorch,huggingface,deep learning", "senior", "$160k-220k", "SF", "https://levels.fyi"),
            ("Product Manager", "InnovateHub", "Lead product strategy, agile ceremonies, roadmap planning.",
             "product management,agile,scrum,jira,analytics,roadmap", "senior", "$130k-170k", "Remote", "https://producthunt.com"),
            ("IT Support Engineer", "GlobalTech", "Provide technical support, manage Linux servers.",
             "linux,troubleshooting,bash,networking,customer support", "entry", "$55k-75k", "Chicago", "https://careerbuilder.com")
        ]
        
        for job in sample_jobs:
            cursor.execute('''
                INSERT INTO jobs (title, company, description, required_skills, experience_level, salary_range, location, apply_url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', job)
        conn.commit()
    
    conn.close()
    print("✅ Database initialized successfully")

# ============ HELPER FUNCTIONS ============

def allowed_file(filename):
    """Check if file extension is allowed"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def extract_text_from_pdf(file_path):
    """Extract text from PDF file"""
    text = ""
    try:
        with open(file_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            for page in pdf_reader.pages:
                text += page.extract_text() + "\n"
    except Exception as e:
        print(f"PDF extraction error: {e}")
    return text

def extract_text_from_docx(file_path):
    """Extract text from DOCX file"""
    text = ""
    try:
        doc = docx.Document(file_path)
        for paragraph in doc.paragraphs:
            text += paragraph.text + "\n"
    except Exception as e:
        print(f"DOCX extraction error: {e}")
    return text

def extract_skills_from_resume(text):
    """Extract skills from resume text"""
    skills_list = [
        'python', 'java', 'javascript', 'react', 'angular', 'vue', 'node.js', 'express',
        'mongodb', 'postgresql', 'mysql', 'sql', 'aws', 'docker', 'kubernetes', 'terraform',
        'jenkins', 'ci/cd', 'linux', 'git', 'typescript', 'html', 'css', 'frontend', 'backend',
        'full stack', 'machine learning', 'data science', 'tensorflow', 'pytorch', 'pandas',
        'scikit-learn', 'nlp', 'deep learning', 'spring boot', 'microservices', 'kafka',
        'cybersecurity', 'network security', 'firewall', 'react native', 'flutter', 'mobile',
        'product management', 'agile', 'scrum', 'jira', 'leadership', 'rest api', 'graphql'
    ]
    
    text_lower = text.lower()
    found_skills = []
    
    for skill in skills_list:
        if re.search(r'\b' + re.escape(skill) + r'\b', text_lower):
            found_skills.append(skill)
    
    return list(set(found_skills))

def extract_experience_level(text):
    """Extract experience level from resume text"""
    text_lower = text.lower()
    
    if re.search(r'(senior|lead|principal|architect|staff|\b5\+ years\b|\b6\+ years\b|\b7\+ years\b|\b8\+ years\b|\b10\+ years\b)', text_lower):
        return "senior"
    elif re.search(r'(mid\-level|mid level|\b2\+ years\b|\b3\+ years\b|\b4\+ years\b)', text_lower):
        return "mid"
    else:
        return "entry"

def hash_password(password):
    """Hash password using SHA256"""
    return hashlib.sha256((password + app.config['SECRET_KEY']).encode()).hexdigest()

def verify_password(password, password_hash):
    """Verify password against hash"""
    return hash_password(password) == password_hash

def generate_token(user_id, email):
    """Generate JWT token"""
    payload = {
        'user_id': user_id,
        'email': email,
        'exp': datetime.utcnow() + app.config['JWT_EXPIRATION_DELTA']
    }
    return jwt.encode(payload, app.config['SECRET_KEY'], algorithm='HS256')

def decode_token(token):
    """Decode JWT token"""
    try:
        payload = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

def login_required(f):
    """Decorator to require authentication"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        auth_header = request.headers.get('Authorization')
        if not auth_header:
            return jsonify({'error': 'Missing authorization header'}), 401
        
        try:
            token = auth_header.split(' ')[1]
            payload = decode_token(token)
            if not payload:
                return jsonify({'error': 'Invalid or expired token'}), 401
            request.user_id = payload['user_id']
            request.user_email = payload['email']
        except IndexError:
            return jsonify({'error': 'Invalid token format'}), 401
        
        return f(*args, **kwargs)
    return decorated_function

def send_email_notification(to_email, user_name, job_title, company):
    """Send email notification for job application"""
    try:
        subject = f"Application Confirmation: {job_title} at {company}"
        body = f"""
        Dear {user_name},
        
        Thank you for applying for the position of {job_title} at {company} through CareerAI Nexus.
        
        Your application has been successfully submitted. The employer will review your resume 
        and contact you if your profile matches their requirements.
        
        Application Details:
        - Job Title: {job_title}
        - Company: {company}
        - Applied On: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        
        Best of luck with your application!
        
        Best regards,
        CareerAI Nexus Team
        """
        
        msg = Message(subject=subject, recipients=[to_email], body=body)
        mail.send(msg)
        return True
    except Exception as e:
        print(f"Email sending error: {e}")
        return False

# ============ API ENDPOINTS ============

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({'status': 'healthy', 'timestamp': datetime.now().isoformat()})

@app.route('/api/auth/register', methods=['POST'])
def register():
    """User registration endpoint"""
    data = request.get_json()
    name = data.get('name')
    email = data.get('email')
    password = data.get('password')
    
    if not all([name, email, password]):
        return jsonify({'error': 'Name, email, and password are required'}), 400
    
    # Validate email format
    if not re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', email):
        return jsonify({'error': 'Invalid email format'}), 400
    
    # Check password strength
    if len(password) < 6:
        return jsonify({'error': 'Password must be at least 6 characters'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    # Check if user exists
    cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
    if cursor.fetchone():
        conn.close()
        return jsonify({'error': 'Email already registered'}), 409
    
    # Create new user
    password_hash = hash_password(password)
    cursor.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        (name, email, password_hash)
    )
    conn.commit()
    user_id = cursor.lastrowid
    
    # Generate token
    token = generate_token(user_id, email)
    
    conn.close()
    
    return jsonify({
        'message': 'Registration successful',
        'token': token,
        'user': {
            'id': user_id,
            'name': name,
            'email': email
        }
    }), 201

@app.route('/api/auth/login', methods=['POST'])
def login():
    """User login endpoint"""
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')
    
    if not all([email, password]):
        return jsonify({'error': 'Email and password are required'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, name, email, password_hash FROM users WHERE email = ?", (email,))
    user = cursor.fetchone()
    
    if not user or not verify_password(password, user['password_hash']):
        conn.close()
        return jsonify({'error': 'Invalid email or password'}), 401
    
    # Update last login
    cursor.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?", (user['id'],))
    conn.commit()
    
    # Generate token
    token = generate_token(user['id'], user['email'])
    
    conn.close()
    
    return jsonify({
        'message': 'Login successful',
        'token': token,
        'user': {
            'id': user['id'],
            'name': user['name'],
            'email': user['email']
        }
    }), 200

@app.route('/api/auth/me', methods=['GET'])
@login_required
def get_current_user():
    """Get current user info"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, email, created_at, last_login FROM users WHERE id = ?", (request.user_id,))
    user = cursor.fetchone()
    conn.close()
    
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    return jsonify({
        'id': user['id'],
        'name': user['name'],
        'email': user['email'],
        'created_at': user['created_at'],
        'last_login': user['last_login']
    })

@app.route('/api/resume/upload', methods=['POST'])
@login_required
def upload_resume():
    """Upload and parse resume file"""
    if 'resume' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    
    file = request.files['resume']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if not allowed_file(file.filename):
        return jsonify({'error': 'Only PDF and DOCX files are allowed'}), 400
    
    # Save file
    filename = secure_filename(f"{request.user_id}_{datetime.now().timestamp()}_{file.filename}")
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(file_path)
    
    # Extract text based on file type
    if filename.endswith('.pdf'):
        extracted_text = extract_text_from_pdf(file_path)
    else:
        extracted_text = extract_text_from_docx(file_path)
    
    # Extract skills and experience level
    skills = extract_skills_from_resume(extracted_text)
    experience_level = extract_experience_level(extracted_text)
    
    # Save to database
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO resumes (user_id, file_name, file_path, extracted_text, extracted_skills, experience_level)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (request.user_id, file.filename, file_path, extracted_text[:10000], ','.join(skills), experience_level))
    conn.commit()
    resume_id = cursor.lastrowid
    conn.close()
    
    return jsonify({
        'message': 'Resume uploaded and parsed successfully',
        'resume_id': resume_id,
        'skills': skills,
        'experience_level': experience_level,
        'skill_count': len(skills)
    }), 200

@app.route('/api/resume/analyze', methods=['POST'])
@login_required
def analyze_resume_text():
    """Analyze resume text directly (without file upload)"""
    data = request.get_json()
    resume_text = data.get('resume_text', '')
    
    if not resume_text:
        return jsonify({'error': 'Resume text is required'}), 400
    
    skills = extract_skills_from_resume(resume_text)
    experience_level = extract_experience_level(resume_text)
    
    return jsonify({
        'skills': skills,
        'experience_level': experience_level,
        'skill_count': len(skills)
    }), 200

@app.route('/api/jobs', methods=['GET'])
def get_jobs():
    """Get all jobs with optional filtering"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Get query parameters
    skill_filter = request.args.get('skill', '')
    level_filter = request.args.get('level', '')
    
    query = "SELECT * FROM jobs WHERE is_active = 1"
    params = []
    
    if skill_filter:
        query += " AND required_skills LIKE ?"
        params.append(f"%{skill_filter}%")
    
    if level_filter:
        query += " AND experience_level = ?"
        params.append(level_filter)
    
    query += " ORDER BY id"
    
    cursor.execute(query, params)
    jobs = cursor.fetchall()
    conn.close()
    
    return jsonify({
        'jobs': [dict(job) for job in jobs],
        'total': len(jobs)
    }), 200

@app.route('/api/jobs/<int:job_id>', methods=['GET'])
def get_job_by_id(job_id):
    """Get job details by ID"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM jobs WHERE id = ? AND is_active = 1", (job_id,))
    job = cursor.fetchone()
    conn.close()
    
    if not job:
        return jsonify({'error': 'Job not found'}), 404
    
    return jsonify(dict(job)), 200

@app.route('/api/jobs/match', methods=['POST'])
@login_required
def match_jobs():
    """Match jobs based on user's resume skills"""
    data = request.get_json()
    user_skills = data.get('skills', [])
    user_experience = data.get('experience_level', 'entry')
    
    if not user_skills:
        return jsonify({'error': 'Skills are required for matching'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM jobs WHERE is_active = 1")
    jobs = cursor.fetchall()
    conn.close()
    
    # Calculate match scores
    level_scores = {'entry': 1, 'mid': 2, 'senior': 3}
    user_level_score = level_scores.get(user_experience, 1)
    
    matched_jobs = []
    for job in jobs:
        job_skills = job['required_skills'].split(',') if job['required_skills'] else []
        job_skills = [s.strip().lower() for s in job_skills]
        
        # Calculate skill match percentage
        matching_skills = [s for s in user_skills if s.lower() in job_skills]
        skill_match_percentage = (len(matching_skills) / len(job_skills) * 100) if job_skills else 0
        
        # Experience level bonus
        job_level_score = level_scores.get(job['experience_level'], 2)
        exp_bonus = 12 if user_level_score >= job_level_score else 0
        
        total_match = min(100, round(skill_match_percentage + exp_bonus))
        
        # Determine match category
        if total_match >= 75:
            match_category = "perfect"
        elif total_match >= 55:
            match_category = "good"
        elif total_match >= 35:
            match_category = "potential"
        else:
            match_category = "low"
        
        matched_jobs.append({
            'id': job['id'],
            'title': job['title'],
            'company': job['company'],
            'description': job['description'],
            'required_skills': job_skills,
            'experience_level': job['experience_level'],
            'salary_range': job['salary_range'],
            'location': job['location'],
            'apply_url': job['apply_url'],
            'match_score': total_match,
            'match_category': match_category,
            'matching_skills': matching_skills,
            'matching_skills_count': len(matching_skills),
            'total_skills_required': len(job_skills)
        })
    
    # Sort by match score descending
    matched_jobs.sort(key=lambda x: x['match_score'], reverse=True)
    
    return jsonify({
        'matched_jobs': matched_jobs,
        'user_skills': user_skills,
        'user_experience': user_experience
    }), 200

@app.route('/api/applications/apply', methods=['POST'])
@login_required
def apply_for_job():
    """Apply for a job and send email notification"""
    data = request.get_json()
    job_id = data.get('job_id')
    job_title = data.get('job_title')
    company = data.get('company')
    
    if not all([job_id, job_title, company]):
        return jsonify({'error': 'Job ID, title, and company are required'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    # Check if already applied
    cursor.execute(
        "SELECT id FROM applications WHERE user_id = ? AND job_id = ?",
        (request.user_id, job_id)
    )
    if cursor.fetchone():
        conn.close()
        return jsonify({'error': 'Already applied for this job'}), 409
    
    # Save application
    cursor.execute('''
        INSERT INTO applications (user_id, job_id, job_title, company)
        VALUES (?, ?, ?, ?)
    ''', (request.user_id, job_id, job_title, company))
    conn.commit()
    application_id = cursor.lastrowid
    
    # Get user email
    cursor.execute("SELECT name, email FROM users WHERE id = ?", (request.user_id,))
    user = cursor.fetchone()
    conn.close()
    
    # Send email notification
    email_sent = send_email_notification(user['email'], user['name'], job_title, company)
    
    return jsonify({
        'message': 'Application submitted successfully',
        'application_id': application_id,
        'email_sent': email_sent
    }), 201

@app.route('/api/applications/my', methods=['GET'])
@login_required
def get_my_applications():
    """Get user's job applications"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, job_id, job_title, company, applied_at, status
        FROM applications
        WHERE user_id = ?
        ORDER BY applied_at DESC
    ''', (request.user_id,))
    applications = cursor.fetchall()
    conn.close()
    
    return jsonify({
        'applications': [dict(app) for app in applications]
    }), 200

@app.route('/api/resumes/my', methods=['GET'])
@login_required
def get_my_resumes():
    """Get user's uploaded resumes"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, file_name, extracted_skills, experience_level, uploaded_at
        FROM resumes
        WHERE user_id = ?
        ORDER BY uploaded_at DESC
    ''', (request.user_id,))
    resumes = cursor.fetchall()
    conn.close()
    
    return jsonify({
        'resumes': [dict(resume) for resume in resumes]
    }), 200

@app.route('/api/contact', methods=['POST'])
def contact_form():
    """Handle contact form submission"""
    data = request.get_json()
    name = data.get('name')
    email = data.get('email')
    message = data.get('message')
    
    if not all([name, email, message]):
        return jsonify({'error': 'Name, email, and message are required'}), 400
    
    # Send email to admin (optional)
    try:
        admin_subject = f"New Contact Form Submission from {name}"
        admin_body = f"""
        Name: {name}
        Email: {email}
        Message: {message}
        """
        msg = Message(subject=admin_subject, recipients=['admin@careerai-nexus.com'], body=admin_body)
        mail.send(msg)
    except Exception as e:
        print(f"Contact email error: {e}")
    
    return jsonify({'message': 'Message sent successfully. We will get back to you soon!'}), 200

@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Get platform statistics"""
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM applications")
    total_applications = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM jobs WHERE is_active = 1")
    total_jobs = cursor.fetchone()[0]
    
    conn.close()
    
    return jsonify({
        'total_users': total_users,
        'total_applications': total_applications,
        'total_jobs': total_jobs
    }), 200

# ============ ERROR HANDLERS ============

@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Endpoint not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({'error': 'Internal server error'}), 500

# ============ MAIN ============

if __name__ == '__main__':
    # Initialize database
    init_db()
    
    # Run Flask app
    app.run(debug=True, host='0.0.0.0', port=5000)