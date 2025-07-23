1) Run edital-gcp-local:latest with secret mounts and environment variables as in Cloud Run:
   docker run --rm \\
     -v \$(pwd)/credentials/service-account-key.json:/secrets/gdrive/service-account-key.json \\
     -v \$(pwd)/credentials/vertex-ai-key.json:/secrets/vertex/vertex-ai-key.json \\
     -e "GOOGLE_CLOUD_PROJECT_ID=editalgcp" \\
     -e "GDRIVE_SA_KEY_PATH=/secrets/gdrive/service-account-key.json" \\
     -e "GOOGLE_APPLICATION_CREDENTIALS=/secrets/vertex/vertex-ai-key.json" \\
     -e "NOTION_TOKEN=\$(grep '^NOTION_TOKEN=' .env | cut -d'=' -f2)" \\
     edital-gcp-local:latest --company-id "\$ARGUMENTS"
2) Confirm headless browser startup, ZIP download, and state persistence.
3) Return a pass/fail summary.
