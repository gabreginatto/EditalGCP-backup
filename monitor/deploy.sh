#!/bin/bash
set -e

# EditalGCP Monitor - Deployment Script
# Builds and deploys the monitor service to Google Cloud Run

PROJECT_ID="editalgcp"
REGION="us-central1"
SERVICE_NAME="edital-monitor-service"
IMAGE_NAME="gcr.io/${PROJECT_ID}/monitor-service:latest"

echo "🚀 Starting EditalGCP Monitor deployment..."

# Check if gcloud is authenticated
if ! gcloud auth list --filter=status:ACTIVE --format="value(account)" | grep -q .; then
    echo "❌ Please authenticate with gcloud first: gcloud auth login"
    exit 1
fi

# Set project
echo "📋 Setting project to ${PROJECT_ID}..."
gcloud config set project ${PROJECT_ID}

# Create secret for monitor auth token if it doesn't exist
echo "🔐 Setting up authentication secret..."
if ! gcloud secrets describe monitor-auth-token >/dev/null 2>&1; then
    echo "Creating monitor auth token secret..."
    echo -n "monitor-secret-2025" | gcloud secrets create monitor-auth-token --data-file=-
else
    echo "Monitor auth token secret already exists"
fi

# Build the container
echo "🔨 Building container image..."
docker build --platform linux/amd64 -t ${IMAGE_NAME} .

# Push to Container Registry
echo "📤 Pushing to Container Registry..."
docker push ${IMAGE_NAME}

# Deploy to Cloud Run
echo "🚀 Deploying to Cloud Run..."
gcloud run services replace deploy.yaml --region=${REGION}

# Get service URL
SERVICE_URL=$(gcloud run services describe ${SERVICE_NAME} --region=${REGION} --format="value(status.url)")

echo ""
echo "✅ Deployment complete!"
echo ""
echo "📊 Monitor URL: ${SERVICE_URL}"
echo "🔐 Default Auth Token: monitor-secret-2025"
echo ""
echo "💡 To customize the auth token:"
echo "   echo -n 'your-custom-token' | gcloud secrets versions add monitor-auth-token --data-file=-"
echo ""
echo "📱 Access the monitor from any browser (mobile or desktop)!"
echo ""

# Check if service is accessible
echo "🔍 Testing service health..."
sleep 10
if curl -s "${SERVICE_URL}/api/health" >/dev/null; then
    echo "✅ Service is healthy and ready!"
else
    echo "⚠️  Service might still be starting up. Check ${SERVICE_URL}/api/health in a few minutes."
fi