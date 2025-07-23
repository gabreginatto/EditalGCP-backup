// EditalGCP Monitor - Frontend JavaScript
// Handles authentication, job listing, and real-time log streaming

class EditalMonitor {
    constructor() {
        this.authToken = '';
        this.currentEventSource = null;
        this.currentJobId = null;
        this.isMonitoring = false;
        this.progressSteps = [
            'Starting', 'Environment Ready', 'Setting Up', 'Handler Running',
            'Tenders Found', 'AI Analyzing', 'Analysis Done', 'Uploading Files',
            'Upload Complete', 'Creating Notion', 'Notion Complete', 'Job Complete'
        ];
        
        this.init();
    }
    
    init() {
        // Check for saved auth token
        const savedToken = localStorage.getItem('edital_monitor_token');
        if (savedToken) {
            this.authToken = savedToken;
            this.verifyAuth();
        }
        
        // Setup event listeners
        this.setupEventListeners();
        
        // Update connection status
        this.updateConnectionStatus('offline', 'Disconnected');
        
        // Initialize with recent jobs view
        this.currentView = 'recent'; // 'recent' or 'history'
    }
    
    setupEventListeners() {
        // Enter key in auth input
        document.getElementById('authToken').addEventListener('keypress', (e) => {
            if (e.key === 'Enter') {
                this.authenticate();
            }
        });
        
        // Auto-refresh jobs every 60 seconds (only for recent view)
        setInterval(() => {
            if (this.authToken && !this.isMonitoring && this.currentView === 'recent') {
                this.loadJobs();
            }
        }, 60000);
    }
    
    async authenticate() {
        const tokenInput = document.getElementById('authToken');
        const authButton = document.getElementById('authButton');
        const authError = document.getElementById('authError');
        
        const token = tokenInput.value.trim();
        if (!token) {
            this.showAuthError('Please enter a token');
            return;
        }
        
        authButton.disabled = true;
        authButton.textContent = 'Connecting...';
        authError.textContent = '';
        
        try {
            const response = await fetch('/auth', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${token}`
                }
            });
            
            const result = await response.json();
            
            if (result.authenticated) {
                this.authToken = token;
                localStorage.setItem('edital_monitor_token', token);
                this.showDashboard();
                this.loadJobs();
                this.updateConnectionStatus('online', 'Connected');
            } else {
                this.showAuthError('Invalid token');
            }
        } catch (error) {
            this.showAuthError('Connection failed: ' + error.message);
        } finally {
            authButton.disabled = false;
            authButton.textContent = 'Connect';
        }
    }
    
    async verifyAuth() {
        try {
            const response = await fetch('/auth', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${this.authToken}`
                }
            });
            
            const result = await response.json();
            
            if (result.authenticated) {
                this.showDashboard();
                this.loadJobs();
                this.updateConnectionStatus('online', 'Connected');
            } else {
                this.logout();
            }
        } catch (error) {
            console.error('Auth verification failed:', error);
            this.logout();
        }
    }
    
    showAuthError(message) {
        document.getElementById('authError').textContent = message;
    }
    
    showDashboard() {
        document.getElementById('authSection').style.display = 'none';
        document.getElementById('dashboard').style.display = 'flex';
    }
    
    logout() {
        this.authToken = '';
        localStorage.removeItem('edital_monitor_token');
        document.getElementById('authSection').style.display = 'flex';
        document.getElementById('dashboard').style.display = 'none';
        this.stopMonitoring();
        this.updateConnectionStatus('offline', 'Disconnected');
    }
    
    updateConnectionStatus(status, text) {
        const statusDot = document.querySelector('.status-dot');
        const statusText = document.querySelector('.status-text');
        
        statusDot.className = `status-dot ${status}`;
        statusText.textContent = text;
    }
    
    async loadJobs() {
        if (this.currentView === 'recent') {
            await this.loadRecentJobs();
        } else {
            await this.loadJobHistory();
        }
    }
    
    async loadRecentJobs() {
        const jobsList = document.getElementById('jobsList');
        const refreshButton = document.getElementById('refreshButton');
        const refreshIcon = refreshButton.querySelector('.refresh-icon');
        
        refreshIcon.classList.add('spinning');
        
        try {
            const response = await fetch('/api/jobs?hours=2', {
                headers: {
                    'Authorization': `Bearer ${this.authToken}`
                }
            });
            
            if (!response.ok) {
                throw new Error('Failed to load jobs');
            }
            
            const data = await response.json();
            this.renderJobs(data.jobs, 'Recent Jobs (Last 2 Hours)');
            
        } catch (error) {
            console.error('Error loading jobs:', error);
            jobsList.innerHTML = `
                <div class="loading" style="color: var(--error-color);">
                    Error loading jobs: ${error.message}
                </div>
            `;
        } finally {
            refreshIcon.classList.remove('spinning');
        }
    }
    
    async loadJobHistory() {
        const jobsList = document.getElementById('jobsList');
        const refreshButton = document.getElementById('refreshButton');
        const refreshIcon = refreshButton.querySelector('.refresh-icon');
        
        refreshIcon.classList.add('spinning');
        
        try {
            const response = await fetch('/api/jobs?hours=24', {
                headers: {
                    'Authorization': `Bearer ${this.authToken}`
                }
            });
            
            if (!response.ok) {
                throw new Error('Failed to load job history');
            }
            
            const data = await response.json();
            this.renderJobs(data.jobs, `Job History (Last 24 Hours) - ${data.jobs.length} jobs`);
            
        } catch (error) {
            console.error('Error loading job history:', error);
            jobsList.innerHTML = `
                <div class="loading" style="color: var(--error-color);">
                    Error loading job history: ${error.message}
                </div>
            `;
        } finally {
            refreshIcon.classList.remove('spinning');
        }
    }
    
    renderJobs(jobs, title = 'Recent Jobs') {
        const jobsList = document.getElementById('jobsList');
        
        // Add title header
        let content = `
            <div class="jobs-header">
                <h3>${title}</h3>
                <div class="view-toggles">
                    <button class="toggle-btn ${this.currentView === 'recent' ? 'active' : ''}" onclick="switchToRecent()">
                        Recent (2h)
                    </button>
                    <button class="toggle-btn ${this.currentView === 'history' ? 'active' : ''}" onclick="switchToHistory()">
                        History (24h)
                    </button>
                </div>
            </div>
        `;
        
        if (!jobs || jobs.length === 0) {
            content += `
                <div class="loading">
                    No jobs found in this time range.
                </div>
            `;
        } else {
            content += jobs.map(job => this.createJobCard(job)).join('');
        }
        
        jobsList.innerHTML = content;
    }
    
    createJobCard(job) {
        const timeAgo = this.getTimeAgo(job.start_time);
        const statusClass = job.status || 'running';
        const statusText = this.getStatusText(job.status);
        
        // Enhanced job info (now from Cloud Logging with rich details)
        const duration = job.duration_seconds ? Math.round(job.duration_seconds / 60) : null;
        const errors = job.errors_count || 0;
        const keywords = job.keywords || [];
        const isCompleted = job.status !== 'running';
        const progress = job.progress || 0;
        const currentStep = job.current_step || '🔄 Processing';
        
        // Progress bar for running jobs
        let progressInfo = '';
        if (job.status === 'running' || job.status === 'processing' || job.status === 'started') {
            progressInfo = `
                <div class="job-progress">
                    <div class="progress-mini">
                        <div class="progress-mini-fill" style="width: ${progress}%"></div>
                    </div>
                    <div class="progress-mini-text">${currentStep} (${progress}%)</div>
                </div>
            `;
        }
        
        let additionalInfo = '';
        if (isCompleted && (duration || errors > 0 || keywords.length > 0)) {
            additionalInfo = `
                <div class="job-history-info">
                    ${duration ? `<span class="duration">⏱️ ${duration}m</span>` : ''}
                    ${errors > 0 ? `<span class="errors">❌ ${errors}</span>` : ''}
                    ${keywords.length > 0 ? `<span class="keywords">🔍 ${keywords.slice(0, 2).join(', ')}</span>` : ''}
                </div>
            `;
        }
        
        return `
            <div class="job-card" onclick="monitor.startMonitoring('${job.id}')">
                <div class="job-header">
                    <div class="job-id">${job.id}</div>
                    <div class="job-status ${statusClass}">${statusText}</div>
                </div>
                <div class="job-details">
                    <div>
                        <div class="job-company">${job.company_id}</div>
                        <div style="font-size: 0.75rem; color: var(--text-muted);">${timeAgo}</div>
                        ${progressInfo}
                        ${additionalInfo}
                    </div>
                    <div class="job-tenders">
                        ${job.tender_count} tenders
                    </div>
                </div>
            </div>
        `;
    }
    
    getStatusText(status) {
        const statusMap = {
            'completed': 'Complete',
            'completed_with_errors': 'Warning',
            'running': 'Running',
            'error': 'Error',
            'no_new': 'No New'
        };
        return statusMap[status] || 'Unknown';
    }
    
    switchToRecent() {
        this.currentView = 'recent';
        this.loadJobs();
    }
    
    switchToHistory() {
        this.currentView = 'history';
        this.loadJobs();
    }
    
    getTimeAgo(timestamp) {
        const now = new Date();
        const then = new Date(timestamp);
        const diffMs = now - then;
        const diffMins = Math.floor(diffMs / 60000);
        const diffHours = Math.floor(diffMins / 60);
        
        if (diffMins < 1) return 'Just now';
        if (diffMins < 60) return `${diffMins}m ago`;
        if (diffHours < 24) return `${diffHours}h ago`;
        return then.toLocaleDateString();
    }
    
    startMonitoring(jobId) {
        if (this.isMonitoring) {
            this.stopMonitoring();
        }
        
        this.currentJobId = jobId;
        this.isMonitoring = true;
        
        // Show monitor section
        document.getElementById('monitorSection').style.display = 'block';
        document.getElementById('currentJobId').textContent = jobId;
        document.getElementById('currentJobStatus').textContent = 'Connecting...';
        
        // Clear previous logs
        this.clearLogs();
        
        // For completed jobs, fetch historical logs instead of streaming
        this.fetchHistoricalLogs(jobId);
        
        // Scroll to monitor section
        document.getElementById('monitorSection').scrollIntoView({ 
            behavior: 'smooth' 
        });
    }
    
    connectToLogStream(jobId) {
        const url = `/api/jobs/${jobId}/stream?token=${encodeURIComponent(this.authToken)}`;
        
        this.currentEventSource = new EventSource(url);
        
        this.currentEventSource.onopen = () => {
            console.log('SSE connection opened');
            this.updateConnectionStatus('online', 'Streaming');
            document.getElementById('currentJobStatus').textContent = 'Connected';
        };
        
        this.currentEventSource.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);
                
                if (data.error) {
                    this.addLogEntry('error', '❌', data.error, new Date());
                    return;
                }
                
                if (data.status === 'connected') {
                    this.addLogEntry('info', '📡', 'Connected to log stream', new Date());
                    return;
                }
                
                // Add log entry
                this.addLogEntry(
                    data.status || 'info',
                    data.icon || 'ℹ️',
                    data.message || 'No message',
                    new Date(),
                    data.step
                );
                
                // Update progress
                this.updateProgress(data.step, data.progress);
                
            } catch (error) {
                console.error('Error parsing SSE data:', error);
            }
        };
        
        this.currentEventSource.onerror = (error) => {
            console.error('SSE error:', error);
            this.updateConnectionStatus('offline', 'Connection Error');
            
            // Try to reconnect after 5 seconds
            setTimeout(() => {
                if (this.isMonitoring && this.currentJobId) {
                    console.log('Attempting to reconnect...');
                    this.connectToLogStream(this.currentJobId);
                }
            }, 5000);
        };
    }
    
    addLogEntry(status, icon, message, timestamp, step) {
        const logStream = document.getElementById('logStream');
        const timeStr = timestamp.toLocaleTimeString();
        
        const logEntry = document.createElement('div');
        logEntry.className = `log-entry ${status}`;
        logEntry.innerHTML = `
            <span class="log-time">${timeStr}</span>
            <span class="log-icon">${icon}</span>
            <span class="log-message">${this.escapeHtml(message)}</span>
        `;
        
        logStream.appendChild(logEntry);
        
        // Auto-scroll to bottom
        logStream.scrollTop = logStream.scrollHeight;
        
        // Limit log entries to prevent memory issues
        const entries = logStream.querySelectorAll('.log-entry');
        if (entries.length > 100) {
            entries[0].remove();
        }
    }
    
    updateProgress(step, progressPercent = null) {
        if (!step) return;
        
        const progressFill = document.getElementById('progressFill');
        const progressText = document.getElementById('progressText');
        
        let percentage;
        
        if (progressPercent !== null && !isNaN(progressPercent)) {
            // Use provided progress percentage
            percentage = Math.max(0, Math.min(100, progressPercent));
        } else {
            // Fallback to step-based progress
            let stepIndex = this.progressSteps.findIndex(s => 
                s.toLowerCase().includes(step.toLowerCase()) || 
                step.toLowerCase().includes(s.toLowerCase())
            );
            
            if (stepIndex === -1) {
                // Default progress for unknown steps
                stepIndex = Math.min(3, this.progressSteps.length - 1);
            }
            
            percentage = ((stepIndex + 1) / this.progressSteps.length) * 100;
        }
        
        progressFill.style.width = `${percentage}%`;
        progressText.textContent = `${step} (${Math.round(percentage)}%)`;
        
        // Update job status
        if (step.toLowerCase().includes('complete') || step.toLowerCase().includes('success')) {
            document.getElementById('currentJobStatus').textContent = 'Completed';
        } else if (step.toLowerCase().includes('error') || step.toLowerCase().includes('failed')) {
            document.getElementById('currentJobStatus').textContent = 'Error';
        } else {
            document.getElementById('currentJobStatus').textContent = 'Running';
        }
    }
    
    stopMonitoring() {
        if (this.currentEventSource) {
            this.currentEventSource.close();
            this.currentEventSource = null;
        }
        
        this.isMonitoring = false;
        this.currentJobId = null;
        
        document.getElementById('monitorSection').style.display = 'none';
        this.updateConnectionStatus('online', 'Connected');
    }
    
    clearLogs() {
        const logStream = document.getElementById('logStream');
        logStream.innerHTML = `
            <div class="log-entry info">
                <span class="log-time">--:--:--</span>
                <span class="log-icon">📡</span>
                <span class="log-message">Waiting for logs...</span>
            </div>
        `;
        
        // Reset progress
        document.getElementById('progressFill').style.width = '0%';
        document.getElementById('progressText').textContent = 'Connecting...';
    }
    
    async fetchHistoricalLogs(jobId) {
        try {
            this.addLogEntry('info', '📄', 'Loading execution logs...', new Date(), 'Loading');
            
            const response = await fetch(`/api/jobs/${jobId}/logs`, {
                headers: {
                    'Authorization': `Bearer ${this.authToken}`
                }
            });
            
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }
            
            const data = await response.json();
            
            // Clear loading message
            this.clearLogs();
            
            if (data.logs && data.logs.length > 0) {
                document.getElementById('currentJobStatus').textContent = 'Reviewing Logs';
                
                // Add header
                this.addLogEntry('info', '📄', `Found ${data.total_entries} execution log entries`, new Date(), 'Historical');
                
                // Add each historical log entry
                data.logs.forEach(log => {
                    const timestamp = new Date(log.timestamp);
                    const step = log.step || 'Processing';
                    const icon = this.getIconFromStep(step);
                    const status = this.getStatusFromStep(step);
                    
                    this.addLogEntry(status, icon, log.message, timestamp, step);
                    this.updateProgress(step, log.progress);
                });
                
                // Final status update
                document.getElementById('currentJobStatus').textContent = 'Completed';
                this.addLogEntry('info', '🎉', 'Historical log review complete', new Date(), 'Complete');
                
            } else {
                this.addLogEntry('warning', '⚠️', 'No execution logs available for this job', new Date(), 'No Logs');
                document.getElementById('currentJobStatus').textContent = 'No Logs Available';
            }
            
        } catch (error) {
            console.error('Error fetching historical logs:', error);
            this.addLogEntry('error', '❌', `Failed to load logs: ${error.message}`, new Date(), 'Error');
            document.getElementById('currentJobStatus').textContent = 'Error Loading Logs';
        }
    }
    
    getIconFromStep(step) {
        if (step.includes('🚀')) return '🚀';
        if (step.includes('✅')) return '✅';
        if (step.includes('📁')) return '📁';
        if (step.includes('🔄')) return '🔄';
        if (step.includes('🤖')) return '🤖';
        if (step.includes('📊')) return '📊';
        if (step.includes('📝')) return '📝';
        if (step.includes('🎉')) return '🎉';
        if (step.includes('❌')) return '❌';
        if (step.includes('⚠️')) return '⚠️';
        if (step.includes('ℹ️')) return 'ℹ️';
        return '🔄';
    }
    
    getStatusFromStep(step) {
        if (step.includes('❌') || step.includes('Error') || step.includes('Failed')) return 'error';
        if (step.includes('⚠️') || step.includes('Warning')) return 'warning';
        return 'info';
    }
    
    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
}

// Global functions for HTML onclick handlers
function authenticate() {
    monitor.authenticate();
}

function refreshJobs() {
    monitor.loadJobs();
}

function stopMonitoring() {
    monitor.stopMonitoring();
}

function clearLogs() {
    monitor.clearLogs();
}

function switchToRecent() {
    monitor.switchToRecent();
}

function switchToHistory() {
    monitor.switchToHistory();
}

// Initialize monitor when page loads
let monitor;
document.addEventListener('DOMContentLoaded', () => {
    monitor = new EditalMonitor();
});