1) Delete existing Cloud Run job edital-gcp-processor in us-central1 (quiet):
   gcloud run jobs delete edital-gcp-processor --region=us-central1 --quiet
2) Deploy/update the job from jobs/job-config.yaml:
   gcloud run jobs replace jobs/job-config.yaml --region=us-central1
3) Describe the job to confirm new image is in use:
   gcloud run jobs describe edital-gcp-processor --region=us-central1
4) Report status and any errors.
