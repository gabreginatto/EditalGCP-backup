#\!/bin/bash
set -e

COMPANY_ID=${1:-"SANEAGO-TUBOS"}
KEYWORDS=${2:-"polietileno tubo PEAD"}

echo "🧪 Testing container locally for $COMPANY_ID..."

# Extract base company for environment variables
BASE_COMPANY=$(echo $COMPANY_ID | cut -d'-' -f1)

docker run --rm \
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
  --keywords $KEYWORDS
EOF < /dev/null