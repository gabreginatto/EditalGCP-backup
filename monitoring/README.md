# EditalGCP Monitoring Suite

Comprehensive monitoring tools for the EditalGCP Cloud Run container.

## 🛠️ Setup

1. **Install dependencies:**
   ```bash
   cd monitoring
   pip install -r requirements.txt
   ```

2. **Ensure gcloud is configured:**
   ```bash
   gcloud auth login
   gcloud config set project editalgcp
   ```

## 📊 Monitoring Scripts

### 1. `gcp_monitor.py` - Full Monitoring Dashboard
**Comprehensive monitoring with stats, metrics, and webhook testing**

```bash
python monitoring/gcp_monitor.py
```

**Features:**
- ✅ Continuous health monitoring
- 📊 Performance metrics collection
- 🔄 Webhook activity tracking
- 📈 Statistics dashboard
- 🧪 Webhook endpoint testing
- 📁 Data export functionality
- ⚠️ Error detection and logging

**Dashboard shows:**
- Service status and health
- Request/response statistics
- Company activity summary
- Recent webhook calls
- Error logs and warnings
- Performance metrics

### 2. `live_logs.py` - Real-time Log Streaming
**Live log monitoring with color-coded display**

```bash
python monitoring/live_logs.py
```

**Features:**
- 📡 Real-time log streaming
- 🎨 Color-coded log levels
- 🔍 Event pattern recognition
- 📋 Recent logs review
- 📨 Webhook event highlighting

**Event Detection:**
- 📨 Webhook received
- ✅ Processing success
- ❌ Errors and failures
- 🔓 Lock acquisition/release
- 🔄 Background processing
- 📋 Tender processing
- 📊 Notion integration
- 📁 Google Drive uploads

### 3. `quick_test.py` - Fast Health Check
**Quick testing for immediate feedback**

```bash
python monitoring/quick_test.py
```

**Features:**
- ⚡ Fast health check
- 🧪 Webhook testing
- 📊 Summary results
- 🎯 Specific endpoint testing

## 🎯 Usage Examples

### Monitor Container Activity
```bash
# Start full monitoring dashboard
python monitoring/gcp_monitor.py
# Choose option 1 for continuous monitoring

# In another terminal, watch real-time logs
python monitoring/live_logs.py
# Choose option 1 for live streaming
```

### Test All Webhooks
```bash
python monitoring/gcp_monitor.py
# Choose option 2 to test all 18 webhook endpoints
```

### Quick Health Check
```bash
python monitoring/quick_test.py
# Choose option 1 for complete quick test
```

### View Recent Activity
```bash
python monitoring/live_logs.py
# Choose option 2 to show recent logs
```

## 📊 Monitoring Dashboard

The monitoring dashboard provides real-time insights:

```
📊 EDITAL GCP MONITORING DASHBOARD - 2025-06-27 15:30:00
================================================================================
🎯 Service URL: https://edital-gcp-yxhwik2rea-uc.a.run.app
📍 Status: 🟢 HEALTHY
⏰ Last Activity: 2025-06-27T15:29:45.123Z

📈 REQUEST STATISTICS:
   Total Requests: 156
   Successful: 142 (91.0%)
   Failed: 14 (9.0%)
   Avg Response Time: 245.7ms

🏢 COMPANY ACTIVITY:
   COPASA: ✅ (3 recent)
   SANEPAR: ✅ (2 recent)
   COMPESA: ❌ (1 recent)

🔄 RECENT WEBHOOK ACTIVITY:
   ✅ 2025-06-27T15:29:45 | COPASA-TUBOS | /webhook/copasa-tubos | 234.5ms
   ✅ 2025-06-27T15:28:12 | HEALTH_CHECK | /health | 45.2ms
   ❌ 2025-06-27T15:27:33 | COMPESA-MEDIDORES | /webhook/compesa-medidores | 0.0ms

⚠️ RECENT ERRORS:
   [2025-06-27T15:27:33] ERROR: Connection timeout for COMPESA-MEDIDORES
================================================================================
```

## 🔗 All Webhook Endpoints Monitored

The monitoring tools track all 18 company webhook endpoints:

**COPASA:**
- `/webhook/copasa-tubos`
- `/webhook/copasa-medidores`
- `/webhook/copasa-polimeros`

**SANEPAR:**
- `/webhook/sanepar-tubos`
- `/webhook/sanepar-medidores`
- `/webhook/sanepar-polimeros`

**SANEAGO:**
- `/webhook/saneago-tubos`
- `/webhook/saneago-medidores`
- `/webhook/saneago-polimeros`

**COMPESA:**
- `/webhook/compesa-tubos`
- `/webhook/compesa-medidores`
- `/webhook/compesa-polimeros`

**CAGECE:**
- `/webhook/cagece-tubos`
- `/webhook/cagece-medidores`
- `/webhook/cagece-polimeros`

**CESAN:**
- `/webhook/cesan-tubos`
- `/webhook/cesan-medidores`
- `/webhook/cesan-polimeros`

## 📁 Data Export

Monitor data can be exported to JSON for analysis:

```bash
python monitoring/gcp_monitor.py
# Choose option 4 to export data
```

Export includes:
- Webhook activity logs
- Performance metrics
- Error logs
- Statistics summary
- Timestamps and metadata

## 🚨 Alert Conditions

The monitoring system tracks these conditions:

- **Service Down**: Health check failures
- **High Error Rate**: >10% failed requests
- **Slow Response**: >5000ms average response time
- **Processing Failures**: Background processing errors
- **Lock Timeouts**: Webhook locking issues

## 💡 Tips

1. **Run monitoring continuously** in production
2. **Check logs regularly** for error patterns
3. **Test webhooks** after deployments
4. **Export data** for historical analysis
5. **Monitor during peak hours** for performance insights

## 🔧 Troubleshooting

**Common Issues:**

1. **"gcloud command not found"**
   - Install Google Cloud SDK
   - Run `gcloud auth login`

2. **"Permission denied"**
   - Check project permissions
   - Verify service account access

3. **"No logs found"**
   - Ensure correct project ID
   - Check Cloud Run service name
   - Verify logging is enabled

4. **"Connection timeout"**
   - Check internet connection
   - Verify service URL
   - Check container status in GCP console