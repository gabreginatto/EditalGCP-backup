#!/bin/bash
set -e

# Setup 24-hour log retention for EditalGCP Monitor
# This keeps costs at $0/month by staying within free tier

PROJECT_ID="editalgcp"
REGION="us-central1"
JOB_NAME="edital-gcp-processor"

echo "🔧 Setting up cost-optimized 24-hour log retention..."

# Check if gcloud is authenticated
if ! gcloud auth list --filter=status:ACTIVE --format="value(account)" | grep -q .; then
    echo "❌ Please authenticate with gcloud first: gcloud auth login"
    exit 1
fi

# Set project
echo "📋 Setting project to ${PROJECT_ID}..."
gcloud config set project ${PROJECT_ID}

# Create custom log bucket with 1-day retention
BUCKET_NAME="edital-monitor-logs"
echo "📦 Creating log bucket with 24-hour retention..."

# Check if bucket already exists
if gcloud logging buckets describe ${BUCKET_NAME} --location=${REGION} >/dev/null 2>&1; then
    echo "✅ Log bucket ${BUCKET_NAME} already exists"
else
    echo "Creating new log bucket..."
    gcloud logging buckets create ${BUCKET_NAME} \
        --location=${REGION} \
        --retention-days=1 \
        --description="EditalGCP Monitor - 24-hour retention for cost optimization"
fi

# Create log sink to route Cloud Run job logs to custom bucket
SINK_NAME="edital-monitor-sink"
echo "🔗 Creating log sink for Cloud Run job logs..."

# Check if sink already exists
if gcloud logging sinks describe ${SINK_NAME} >/dev/null 2>&1; then
    echo "✅ Log sink ${SINK_NAME} already exists"
else
    echo "Creating new log sink..."
    gcloud logging sinks create ${SINK_NAME} \
        logging.googleapis.com/projects/${PROJECT_ID}/locations/${REGION}/buckets/${BUCKET_NAME} \
        --log-filter="resource.type=\"cloud_run_job\" AND resource.labels.job_name=\"${JOB_NAME}\" AND resource.labels.location=\"${REGION}\""
fi

echo ""
echo "✅ Log retention setup complete!"
echo ""
echo "📊 Configuration:"
echo "   • Bucket: ${BUCKET_NAME}"
echo "   • Retention: 1 day (24 hours)"
echo "   • Location: ${REGION}"
echo "   • Target: Cloud Run job '${JOB_NAME}'"
echo ""
echo "💰 Cost Impact:"
echo "   • Retention: 24 hours (vs 30 days default)"
echo "   • Storage: ~0.01 GiB/month (vs ~0.3 GiB default)"
echo "   • Result: Stays within 50 GiB free tier = $0/month"
echo ""
echo "🔍 To verify setup:"
echo "   gcloud logging buckets describe ${BUCKET_NAME} --location=${REGION}"
echo "   gcloud logging sinks describe ${SINK_NAME}"
echo ""