1) Verify .env, credentials/service-account-key.json, credentials/vertex-ai-key.json, and .dockerignore exist.
2) Build the Docker image for AMD64 with a 5-minute timeout:
   docker build --platform linux/amd64 \\
     --timeout 300000 \\
     -t gcr.io/editalgcp/edital-gcp-job:latest \\
     -f jobs/Dockerfile .
3) Report build start time, end time, and size of the resulting image.
