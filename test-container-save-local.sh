#!/bin/bash
set -e

COMPANY_ID=${1:-"CAGECE-MEDIDORES"}
KEYWORDS=${2:-"medidor hidrômetro hidrometro"}

echo "🧪 Testing container locally for $COMPANY_ID with selector log extraction..."

# Create local output directory 
LOCAL_OUTPUT_DIR="/Users/gabrielreginatto/Desktop/Code/EditalGCP/local_test_results"
mkdir -p "$LOCAL_OUTPUT_DIR"

# Extract base company for environment variables
BASE_COMPANY=$(echo $COMPANY_ID | cut -d'-' -f1)

# Clear persistent state first
echo "🗑️  Clearing persistent state for $BASE_COMPANY..."
COMPANY_LOWER=$(echo "$BASE_COMPANY" | tr '[:upper:]' '[:lower:]')
rm -rf utils/persistent_state/${COMPANY_LOWER}/*

# Run container with volume mount to save results locally
CONTAINER_ID=$(docker run -d \
  -v $(pwd)/credentials/service-account-key.json:/secrets/gdrive/service-account-key.json \
  -v $(pwd)/credentials/vertex-ai-key.json:/secrets/vertex/vertex-ai-key.json \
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
  --keywords $KEYWORDS)

echo "📋 Container ID: $CONTAINER_ID"
echo "📺 Following container logs and extracting selectors..."

# Capture all container logs to a file
LOGS_FILE="/Users/gabrielreginatto/Desktop/Code/EditalGCP/cagece_selector_logs.txt"
docker logs -f $CONTAINER_ID > "$LOGS_FILE" 2>&1 &
LOGS_PID=$!

# Wait for container to finish
docker wait $CONTAINER_ID

# Stop following logs
kill $LOGS_PID 2>/dev/null

echo ""
echo "📁 Extracting files from container before cleanup..."

# Copy all results from container to local machine
docker cp $CONTAINER_ID:/app/test_output/. "$LOCAL_OUTPUT_DIR/" 2>/dev/null || echo "No test_output directory found"

# Get the final logs and append to file
echo ""
echo "📋 Capturing final container logs..."
docker logs $CONTAINER_ID >> "$LOGS_FILE" 2>&1

# Extract selector-specific logs from the complete log file
SELECTOR_LOGS_FILE="/Users/gabrielreginatto/Desktop/Code/EditalGCP/cagece_selectors_only.txt"
echo "🔍 Extracting selector usage from logs..."
echo "CAGECE Handler Selector Usage Report" > "$SELECTOR_LOGS_FILE"
echo "Generated: $(date)" >> "$SELECTOR_LOGS_FILE"
echo "=========================================" >> "$SELECTOR_LOGS_FILE"
echo "" >> "$SELECTOR_LOGS_FILE"

# Search for common selector patterns in the logs
grep -i "selector\|click\|wait_for\|locator\|query_selector\|css\|xpath\|find_element" "$LOGS_FILE" >> "$SELECTOR_LOGS_FILE" 2>/dev/null || echo "No selector patterns found in logs"

# Also search for specific Playwright method calls
echo "" >> "$SELECTOR_LOGS_FILE"
echo "Playwright Method Calls:" >> "$SELECTOR_LOGS_FILE"
echo "========================" >> "$SELECTOR_LOGS_FILE"
grep -i "page\.\|element\.\|browser\.\|context\." "$LOGS_FILE" >> "$SELECTOR_LOGS_FILE" 2>/dev/null || echo "No Playwright method calls found"

# Clean up container
docker rm $CONTAINER_ID

echo ""
echo "🎯 SELECTOR EXTRACTION COMPLETE:"
echo "================================="
echo "📋 Full logs saved to: $LOGS_FILE"
echo "🔍 Selector-only logs saved to: $SELECTOR_LOGS_FILE"
echo "📁 Local output directory: $LOCAL_OUTPUT_DIR"
echo ""
echo "📊 Quick preview of selector logs:"
echo "-----------------------------------"
head -20 "$SELECTOR_LOGS_FILE"