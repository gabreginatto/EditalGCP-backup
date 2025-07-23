1) Tag the local image for GCR:
   docker tag edital-gcp-job:latest gcr.io/editalgcp/edital-gcp-job:latest
2) Push to Google Container Registry:
   docker push gcr.io/editalgcp/edital-gcp-job:latest
3) Confirm successful push with image digest.
