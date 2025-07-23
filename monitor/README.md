# 📊 EditalGCP Monitor

Real-time monitoring dashboard for EditalGCP job executions. Access from any browser (mobile or desktop) to track job progress, view tender counts, and monitor processing phases.

## 🚀 Quick Start

### Deploy Monitor Service
```bash
cd monitor/
./deploy.sh
```

### Setup Cost-Optimized 24-Hour Log Retention
```bash
./setup-log-retention.sh
```

### Access Monitor
1. Open the provided URL in any browser
2. Enter auth token: `monitor-secret-2025` (default)
3. Switch between "Recent (2h)" and "History (24h)" views
4. Click any job to monitor in real-time

## 📱 Features

- **Real-time Job Monitoring**: Live progress tracking with Server-Sent Events
- **24-Hour Job History**: Review completed jobs with detailed execution data
- **Unified Cloud Logging**: Same rich data source for real-time and historical views
- **Mobile-Responsive**: Works perfectly on phones, tablets, and desktop
- **Cost-Effective**: Scales to zero when not in use (~$0/month with optimized retention)
- **No Setup Required**: Just open in browser, no installations needed
- **Dark Mode UI**: Battery-friendly design for mobile use
- **Smart Auto-Refresh**: Jobs list updates automatically (recent view only)

## 🔧 Configuration

### Custom Auth Token
```bash
echo -n 'your-custom-token' | gcloud secrets versions add monitor-auth-token --data-file=-
```

### Environment Variables
- `GOOGLE_CLOUD_PROJECT_ID`: GCP project (default: editalgcp)
- `REGION`: Cloud Run region (default: us-central1)
- `JOB_NAME`: Job to monitor (default: edital-gcp-processor)
- `MONITOR_AUTH_TOKEN`: Auth token from Secret Manager

## 📊 Usage

### View Recent Jobs
- Shows last 2 hours of job executions
- Color-coded status indicators
- Company and tender count display

### Monitor Live Jobs
- Click any job card to start monitoring
- Real-time log streaming
- Progress bar showing current phase
- Error detection and alerts

### Mobile Experience
- Touch-friendly interface
- Responsive design
- Auto-scroll log viewer
- Connection status indicator

## 🏗️ Architecture

```
Browser ──SSE──► Cloud Run ──API──► Cloud Logging
   ↑                ↓
   └── HTTPS ──── Monitor Service
```

### Cost Breakdown (Optimized)
| Component | Usage | Monthly Cost |
|-----------|-------|--------------|
| Cloud Run | 10 hrs/month | $0.05 |
| Cloud Logging Storage | 0.01GB (24h retention) | $0.00 (free tier) |
| Cloud Logging API | 0.1GB reads | $0.00 (free tier) |
| Bandwidth | 10MB egress | $0.00 |
| **Total** | | **~$0.05/month** |

**With 24-hour log retention**: Job logs stay well within the 50GB/month free tier!

## 🔒 Security

- Bearer token authentication
- HTTPS only (enforced by Cloud Run)
- Read-only access to logs
- No sensitive data exposure
- Non-root container user

## 🛠️ Development

### Local Testing
```bash
cd monitor/
pip install -r requirements.txt
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account-key.json
export GOOGLE_CLOUD_PROJECT_ID=editalgcp
export MONITOR_AUTH_TOKEN=test-token
python main.py
```

### File Structure
```
monitor/
├── main.py              # Flask app with SSE endpoints
├── requirements.txt     # Python dependencies
├── Dockerfile          # Container definition
├── deploy.yaml         # Cloud Run service config
├── deploy.sh           # Deployment script
├── static/
│   ├── style.css       # Mobile-responsive styles
│   └── app.js          # Frontend JavaScript
└── templates/
    └── index.html      # Single-page dashboard
```

## 📋 API Endpoints

- `GET /` - Dashboard HTML
- `POST /auth` - Authentication check
- `GET /api/jobs` - List recent jobs
- `GET /api/jobs/:id/stream` - SSE log stream
- `GET /api/health` - Health check

## 🔍 Troubleshooting

### Service Won't Start
- Check Cloud Logging permissions
- Verify service account has `roles/logging.viewer`
- Check container logs: `gcloud run services logs read edital-monitor-service`

### No Jobs Showing
- **Recent View**: Ensure jobs ran in the last 2 hours
- **History View**: Check if jobs ran in the last 24 hours
- Verify log retention bucket: `gcloud logging buckets describe edital-monitor-logs --location=us-central1`
- Check Cloud Logging filters and project ID/region settings

### Authentication Failed
- Check secret value: `gcloud secrets versions access latest --secret=monitor-auth-token`
- Update token if needed

### 24-Hour History Issues
- Run log retention setup: `./setup-log-retention.sh`
- Verify log sink: `gcloud logging sinks describe edital-monitor-sink`
- Check bucket retention: Should be 1 day for cost optimization

### Mobile Issues
- Ensure HTTPS connection
- Clear browser cache
- Check network connectivity

### Cost Concerns
- Verify 24-hour retention is active (keeps you in free tier)
- Check current usage: `gcloud logging buckets describe edital-monitor-logs --location=us-central1`
- Logs should auto-delete after 24 hours

## 🎯 Current Features ✅

- ✅ **Real-time Monitoring**: Live job progress with SSE
- ✅ **24-Hour History**: Complete job execution history  
- ✅ **Mobile-Responsive**: Works on any device
- ✅ **Cost-Optimized**: ~$0.05/month with log retention
- ✅ **Rich Job Details**: Duration, errors, keywords, tender counts
- ✅ **Unified Data Source**: Cloud Logging for consistency

## 🎯 Future Enhancements

1. **Custom Alerts**: Browser notifications on job completion
2. **Metrics Dashboard**: Success rates and performance analytics
3. **Multi-Project**: Support monitoring multiple GCP projects
4. **Export Features**: Download job execution reports

---

**Perfect for:** Sporadic monitoring needs without ongoing infrastructure costs!
**Current Status:** Complete and production-ready! 🚀