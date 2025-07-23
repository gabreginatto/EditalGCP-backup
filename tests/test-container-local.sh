#!/bin/bash
set -e

COMPANY_ID=${1:-"SANEPAR-MEDIDORES"}
KEYWORDS=${2:-"medidor hidrômetro hidrometro"}

echo "🧪 Testing container locally for $COMPANY_ID..."

# Verify required files exist
if [[ ! -f ".env" ]]; then
    echo "❌ Error: .env file not found"
    exit 1
fi

if [[ ! -f "credentials/service-account-key.json" ]]; then
    echo "❌ Error: credentials/service-account-key.json not found"
    exit 1
fi

if [[ ! -f "credentials/vertex-ai-key.json" ]]; then
    echo "❌ Error: credentials/vertex-ai-key.json not found"
    exit 1
fi

# Check if container exists
if ! docker image inspect edital-gcp-local:latest >/dev/null 2>&1; then
    echo "❌ Error: Container edital-gcp-local:latest not found. Build it first with:"
    echo "docker build --platform linux/arm64 -t edital-gcp-local:latest -f jobs/Dockerfile ."
    exit 1
fi

# Extract base company for environment variables
BASE_COMPANY=$(echo $COMPANY_ID | cut -d'-' -f1)

echo "📋 Running container with exact GCP environment simulation (15 min timeout)..."

# Clear any existing SANEPAR persistent state to allow reprocessing
if [[ -d "utils/persistent_state/sanepar/state" ]]; then
    echo "🧹 Clearing SANEPAR persistent state for fresh test..."
    rm -f utils/persistent_state/sanepar/state/processed_sanepar*.json
fi

# Run container (15 minute timeout handled by docker if needed)
docker run --rm \
  -v $(pwd)/credentials/service-account-key.json:/secrets/gdrive/service-account-key.json \
  -v $(pwd)/credentials/vertex-ai-key.json:/secrets/vertex/vertex-ai-key.json \
  -v $(pwd)/utils/persistent_state:/app/utils/persistent_state \
  -e "GOOGLE_CLOUD_PROJECT_ID=editalgcp" \
  -e "GDRIVE_SA_KEY_PATH=/secrets/gdrive/service-account-key.json" \
  -e "GOOGLE_APPLICATION_CREDENTIALS=/secrets/vertex/vertex-ai-key.json" \
  -e "NOTION_TOKEN=$(grep '^NOTION_TOKEN=' .env | cut -d'=' -f2)" \
  -e "SANEPAR_NOTION_DB_ID=$(grep '^SANEPAR_NOTION_DB_ID=' .env | cut -d'=' -f2)" \
  -e "SANEPAR_GDRIVE_FOLDER_ID=$(grep '^SANEPAR_GDRIVE_FOLDER_ID=' .env | cut -d'=' -f2)" \
  -e "COPASA_NOTION_DB_ID=$(grep '^COPASA_NOTION_DB_ID=' .env | cut -d'=' -f2)" \
  -e "COPASA_GDRIVE_FOLDER_ID=$(grep '^COPASA_GDRIVE_FOLDER_ID=' .env | cut -d'=' -f2)" \
  -e "COMPESA_NOTION_DB_ID=$(grep '^COMPESA_NOTION_DB_ID=' .env | cut -d'=' -f2)" \
  -e "COMPESA_GDRIVE_FOLDER_ID=$(grep '^COMPESA_GDRIVE_FOLDER_ID=' .env | cut -d'=' -f2)" \
  -e "CAGECE_NOTION_DB_ID=$(grep '^CAGECE_NOTION_DB_ID=' .env | cut -d'=' -f2)" \
  -e "CAGECE_GDRIVE_FOLDER_ID=$(grep '^CAGECE_GDRIVE_FOLDER_ID=' .env | cut -d'=' -f2)" \
  -e "CESAN_NOTION_DB_ID=$(grep '^CESAN_NOTION_DB_ID=' .env | cut -d'=' -f2)" \
  -e "CESAN_GDRIVE_FOLDER_ID=$(grep '^CESAN_GDRIVE_FOLDER_ID=' .env | cut -d'=' -f2)" \
  -e "SANEAGO_NOTION_DB_ID=$(grep '^SANEAGO_NOTION_DB_ID=' .env | cut -d'=' -f2)" \
  -e "SANEAGO_GDRIVE_FOLDER_ID=$(grep '^SANEAGO_GDRIVE_FOLDER_ID=' .env | cut -d'=' -f2)" \
  edital-gcp-local:latest \
  --company-id "$COMPANY_ID" \
  --notion-db-id "$(grep "^${BASE_COMPANY}_NOTION_DB_ID=" .env | cut -d'=' -f2)" \
  --keywords $KEYWORDS

# Check exit code
EXIT_CODE=$?
if [ $EXIT_CODE -eq 0 ]; then
    echo "✅ Container test completed successfully"
    echo "📊 Check the logs above for processed tenders and downloads"
    echo "🗂️ Checking persistent state creation..."
    if [ -d "utils/persistent_state/sanepar" ]; then
        find utils/persistent_state/sanepar -name "*.json" -exec echo "📄 Found state file: {}" \; -exec cat {} \;
    else
        echo "❌ No persistent state directory found"
    fi
else
    echo "❌ Container test failed with exit code $EXIT_CODE"
fi