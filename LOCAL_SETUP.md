# Local Docker Setup Instructions

## Prerequisites

1. **Docker and Docker Compose** installed on your machine
2. **Google Drive Service Account Key** (JSON file)
3. **Environment Variables** configured

## Setup Steps

### 1. Environment Configuration

Copy the example environment file and fill in your actual values:

```bash
cp .env.example .env
```

Edit `.env` with your actual credentials:
- `FLASK_APP_SECURITY_TOKEN`: Generate a secure random token
- `NOTION_TOKEN`: Your Notion integration token
- Company-specific database and folder IDs

### 2. Google Drive Service Account

Place your Google Drive service account key file as `service-account-key.json` in the project root:

```
EditalGCP/
├── service-account-key.json  ← Your GDrive key here
├── docker-compose.yml
├── .env
└── ...
```

### 3. Build and Run

Build and start the container:

```bash
# Build the image
docker-compose build

# Start the service
docker-compose up -d

# View logs
docker-compose logs -f
```

The application will be available at: **http://localhost:8080**

## Webhook Testing Options

### Option 1: Local Testing with curl

Test the webhook directly from your machine:

```bash
curl -X POST http://localhost:8080/webhook/trigger-handler \
  -H "Content-Type: application/json" \
  -H "X-Auth-Token: your_security_token_here" \
  -d '{
    "company_id": "COPASA",
    "keywords": ["edital", "licitacao"]
  }'
```

### Option 2: ngrok for External Access

Install ngrok and expose your local server:

```bash
# Install ngrok (if not already installed)
# Download from https://ngrok.com/

# Expose local port 8080
ngrok http 8080
```

Ngrok will provide a public URL like: `https://abc123.ngrok.io`

Use this URL in your Notion webhook: `https://abc123.ngrok.io/webhook/trigger-handler`

### Option 3: Direct Local Network Access

If you're on the same network, you can use your machine's IP address:

```bash
# Find your local IP
ifconfig | grep "inet " | grep -v 127.0.0.1

# Use in webhook (example)
http://192.168.1.100:8080/webhook/trigger-handler
```

## Current Keywords by Company

Based on `config/app_config.py:35`, all companies use the same default keywords:

```json
{
  "COPASA": ["edital", "licitacao"],
  "SANEPAR": ["edital", "licitacao"],
  "SANEAGO": ["edital", "licitacao"],
  "COMPESA": ["edital", "licitacao"],
  "CAGECE": ["edital", "licitacao"],
  "CESAN": ["edital", "licitacao"]
}
```

## Webhook URL Format

For local development:
- **Local**: `http://localhost:8080/webhook/trigger-handler`
- **ngrok**: `https://your-ngrok-url.ngrok.io/webhook/trigger-handler`
- **Local Network**: `http://your-local-ip:8080/webhook/trigger-handler`

## Expected Request Format

```json
{
  "company_id": "COPASA",
  "keywords": ["edital", "licitacao"]
}
```

**Headers Required:**
- `Content-Type: application/json`
- `X-Auth-Token: your_security_token_from_env`

## Output Files

Results will be available in the `./local_output` directory on your host machine, mapped from the container's `/app/output` directory.

## Container Management

```bash
# Start services
docker-compose up -d

# Stop services
docker-compose down

# View logs
docker-compose logs -f edital-gcp

# Rebuild after code changes
docker-compose build --no-cache
docker-compose up -d

# Shell into container for debugging
docker-compose exec edital-gcp bash
```

## Health Check

The container includes a health check endpoint:
- **URL**: `http://localhost:8080/health`
- **Expected Response**: `{"status": "healthy"}`