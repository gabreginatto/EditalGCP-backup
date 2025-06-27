# GCP Deployment Handoff Document

## Context
This document provides complete instructions for deploying EditalGCP to Google Cloud Platform. The previous session encountered shell environment issues, so this handoff ensures continuity.

## Project Status
- **Current Branch**: `docker-blocker-ok` 
- **Working Directory**: `/Users/gabrielreginatto/Desktop/Code/EditalGCP`
- **Configuration Source**: `.env` file contains all required variables
- **Service Account Keys**: Already exist in project directory

## Configuration Variables (from .env file)
```
PROJECT_ID=editalgcp
REGION=us-central1
SERVICE_ACCOUNT_NAME=MasterAccount_EditalGCP
SERVICE_ACCOUNT_EMAIL=MasterAccount_EditalGCP@editalgcp.iam.gserviceaccount.com

# Security Tokens
FLASK_APP_SECURITY_TOKEN=wiftih-Fahcop-qezgo777
NOTION_TOKEN=ntn_D38975520617mj04bX3pWCMhpyDH5tMg1WEBtvFBY4l1vX

# Company-specific Notion Database IDs
COPASA_NOTION_DB_ID=2100e84fecbd808099c2f982d33bafe5
SANEPAR_NOTION_DB_ID=2110e84fecbd80c59835d0d6cc2e7b80
SANEAGO_NOTION_DB_ID=2130e84fecbd80a7b3ecdb3c9043ec72
COMPESA_NOTION_DB_ID=2130e84fecbd808c9153d9068f86ea2f
CAGECE_NOTION_DB_ID=2130e84fecbd80209864c0639772a99a
CESAN_NOTION_DB_ID=2130e84fecbd80159b2bca5ed80d9074

# Company-specific Google Drive Folder IDs
COPASA_GDRIVE_FOLDER_ID=1ezmgTvd5Hhw1Ou2-1sAvUfElYer_tweu
SANEPAR_GDRIVE_FOLDER_ID=15Lko7_q9d9G1m1NFsvzmR1FSKgj-b2tG
SANEAGO_GDRIVE_FOLDER_ID=1H8Avvd9smxSZIOLsC5A7bCXsEG53A5vs
COMPESA_GDRIVE_FOLDER_ID=1ULi0V0-Ev4m0fhFyG-slkbNaKPn4yVgZ
CAGECE_GDRIVE_FOLDER_ID=1RK0BcJFhreA9d_YKpu8j5ndMpJKiQ2yN
CESAN_GDRIVE_FOLDER_ID=1Q7-lBjWGTMEw9ysBuej-ciWHIL-YQM04

# Service Account Key Files (confirmed to exist)
gmail-account-key.json (Google Drive service account)
vertex-ai-key.json (Vertex AI service account)
master-account-key.json (Master service account)
```

## Mission: Complete GCP Deployment

### IMMEDIATE TASK: Execute these commands in sequence

**Prerequisites Check:**
```bash
cd /Users/gabrielreginatto/Desktop/Code/EditalGCP
docker --version
gcloud --version
git --version
gcloud config get-value project
```

**Phase 1: Project Setup**
```bash
gcloud config set project editalgcp

# Enable required APIs
gcloud services enable aiplatform.googleapis.com
gcloud services enable secretmanager.googleapis.com
gcloud services enable run.googleapis.com
gcloud services enable artifactregistry.googleapis.com
gcloud services enable drive.googleapis.com
```

**Phase 2: Create All Secrets**
```bash
# Core secrets
echo "wiftih-Fahcop-qezgo777" | gcloud secrets create flask-token --data-file=-
echo "ntn_D38975520617mj04bX3pWCMhpyDH5tMg1WEBtvFBY4l1vX" | gcloud secrets create notion-token --data-file=-
gcloud secrets create gdrive-sa-key --data-file="gmail-account-key.json"
gcloud secrets create vertex-ai-key --data-file="vertex-ai-key.json"

# Company Notion DB IDs
echo "2100e84fecbd808099c2f982d33bafe5" | gcloud secrets create copasa-notion-db-id --data-file=-
echo "2110e84fecbd80c59835d0d6cc2e7b80" | gcloud secrets create sanepar-notion-db-id --data-file=-
echo "2130e84fecbd80a7b3ecdb3c9043ec72" | gcloud secrets create saneago-notion-db-id --data-file=-
echo "2130e84fecbd808c9153d9068f86ea2f" | gcloud secrets create compesa-notion-db-id --data-file=-
echo "2130e84fecbd80209864c0639772a99a" | gcloud secrets create cagece-notion-db-id --data-file=-
echo "2130e84fecbd80159b2bca5ed80d9074" | gcloud secrets create cesan-notion-db-id --data-file=-

# Company GDrive Folder IDs
echo "1ezmgTvd5Hhw1Ou2-1sAvUfElYer_tweu" | gcloud secrets create copasa-gdrive-folder-id --data-file=-
echo "15Lko7_q9d9G1m1NFsvzmR1FSKgj-b2tG" | gcloud secrets create sanepar-gdrive-folder-id --data-file=-
echo "1H8Avvd9smxSZIOLsC5A7bCXsEG53A5vs" | gcloud secrets create saneago-gdrive-folder-id --data-file=-
echo "1ULi0V0-Ev4m0fhFyG-slkbNaKPn4yVgZ" | gcloud secrets create compesa-gdrive-folder-id --data-file=-
echo "1RK0BcJFhreA9d_YKpu8j5ndMpJKiQ2yN" | gcloud secrets create cagece-gdrive-folder-id --data-file=-
echo "1Q7-lBjWGTMEw9ysBuej-ciWHIL-YQM04" | gcloud secrets create cesan-gdrive-folder-id --data-file=-
```

**Phase 3: Grant Service Account Access**
```bash
SERVICE_ACCOUNT="MasterAccount_EditalGCP@editalgcp.iam.gserviceaccount.com"

# Grant access to core secrets
gcloud secrets add-iam-policy-binding flask-token --member="serviceAccount:$SERVICE_ACCOUNT" --role="roles/secretmanager.secretAccessor"
gcloud secrets add-iam-policy-binding notion-token --member="serviceAccount:$SERVICE_ACCOUNT" --role="roles/secretmanager.secretAccessor"
gcloud secrets add-iam-policy-binding gdrive-sa-key --member="serviceAccount:$SERVICE_ACCOUNT" --role="roles/secretmanager.secretAccessor"
gcloud secrets add-iam-policy-binding vertex-ai-key --member="serviceAccount:$SERVICE_ACCOUNT" --role="roles/secretmanager.secretAccessor"

# Grant access to company-specific secrets
for company in copasa sanepar saneago compesa cagece cesan; do
  gcloud secrets add-iam-policy-binding ${company}-notion-db-id --member="serviceAccount:$SERVICE_ACCOUNT" --role="roles/secretmanager.secretAccessor"
  gcloud secrets add-iam-policy-binding ${company}-gdrive-folder-id --member="serviceAccount:$SERVICE_ACCOUNT" --role="roles/secretmanager.secretAccessor"
done
```

**Phase 4: Container Setup**
```bash
# Create Artifact Registry repository
gcloud artifacts repositories create edital-gcp-repo --repository-format=docker --location=us-central1

# Configure Docker authentication
gcloud auth configure-docker us-central1-docker.pkg.dev

# Build and push image
docker build -t edital-gcp .
docker tag edital-gcp us-central1-docker.pkg.dev/editalgcp/edital-gcp-repo/edital-gcp:latest
docker push us-central1-docker.pkg.dev/editalgcp/edital-gcp-repo/edital-gcp:latest
```

**Phase 5: Cloud Run Deployment**
```bash
gcloud run deploy edital-gcp \
  --image=us-central1-docker.pkg.dev/editalgcp/edital-gcp-repo/edital-gcp:latest \
  --platform=managed \
  --region=us-central1 \
  --service-account=MasterAccount_EditalGCP@editalgcp.iam.gserviceaccount.com \
  --cpu=2 \
  --memory=4Gi \
  --concurrency=1 \
  --timeout=900 \
  --set-env-vars="GOOGLE_CLOUD_PROJECT_ID=editalgcp,PORT=8080" \
  --set-secrets="FLASK_APP_SECURITY_TOKEN=flask-token:latest,NOTION_TOKEN=notion-token:latest" \
  --set-secrets="COPASA_NOTION_DB_ID=copasa-notion-db-id:latest,SANEPAR_NOTION_DB_ID=sanepar-notion-db-id:latest,SANEAGO_NOTION_DB_ID=saneago-notion-db-id:latest,COMPESA_NOTION_DB_ID=compesa-notion-db-id:latest,CAGECE_NOTION_DB_ID=cagece-notion-db-id:latest,CESAN_NOTION_DB_ID=cesan-notion-db-id:latest" \
  --set-secrets="COPASA_GDRIVE_FOLDER_ID=copasa-gdrive-folder-id:latest,SANEPAR_GDRIVE_FOLDER_ID=sanepar-gdrive-folder-id:latest,SANEAGO_GDRIVE_FOLDER_ID=saneago-gdrive-folder-id:latest,COMPESA_GDRIVE_FOLDER_ID=compesa-gdrive-folder-id:latest,CAGECE_GDRIVE_FOLDER_ID=cagece-gdrive-folder-id:latest,CESAN_GDRIVE_FOLDER_ID=cesan-gdrive-folder-id:latest" \
  --set-secrets="GDRIVE_SA_KEY_PATH=/app/service-account-key.json=gdrive-sa-key:latest,GOOGLE_APPLICATION_CREDENTIALS=/app/vertex-ai-key.json=vertex-ai-key:latest" \
  --allow-unauthenticated
```

**Phase 6: Verification**
```bash
# Get service URL and test
SERVICE_URL=$(gcloud run services describe edital-gcp --region=us-central1 --format="value(status.url)")
echo "Service URL: $SERVICE_URL"
curl "$SERVICE_URL/health"

# Show service account email for Drive sharing
echo "Share Google Drive folders with: MasterAccount_EditalGCP@editalgcp.iam.gserviceaccount.com"
```

## Expected Outcomes
1. All secrets created in Secret Manager
2. Docker image built and pushed to Artifact Registry
3. Cloud Run service deployed with webhook locking system
4. Health endpoint responding successfully
5. Service URL available for Notion webhook integration

## Key Features Deployed
- Webhook locking system preventing duplicate processing
- Lazy imports for improved startup performance
- Complete environment variable management via Secret Manager
- All company-specific configurations properly separated

## Human Actions Required After Deployment
1. Share Google Drive folders with service account: `MasterAccount_EditalGCP@editalgcp.iam.gserviceaccount.com`
2. Update Notion webhook URLs to point to new Cloud Run service
3. Test webhook functionality with sample Notion triggers

## Files Modified in Previous Session
- `app/main.py` - Contains working webhook locking system
- `utils/simple_lock.py` - Thread-safe in-memory locking implementation
- Both files are ready for production deployment

## Instructions for New Claude Session
1. Read this handoff document completely
2. Navigate to `/Users/gabrielreginatto/Desktop/Code/EditalGCP`
3. Execute the command phases in sequence
4. Report success/failure for each phase
5. Provide final deployment summary with URLs and next steps