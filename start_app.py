#!/usr/bin/env python3
"""
Start Flask app with environment variables loaded
"""
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Print some environment variables to verify they're loaded
print("🔧 Environment Variables Loaded:")
print(f"  FLASK_APP_SECURITY_TOKEN: {os.getenv('FLASK_APP_SECURITY_TOKEN')}")
print(f"  SANEPAR_NOTION_DB_ID: {os.getenv('SANEPAR_NOTION_DB_ID')}")
print(f"  SANEPAR_GDRIVE_FOLDER_ID: {os.getenv('SANEPAR_GDRIVE_FOLDER_ID')}")
print(f"  NOTION_TOKEN: {os.getenv('NOTION_TOKEN')}")
print(f"  GDRIVE_SA_KEY_PATH: {os.getenv('GDRIVE_SA_KEY_PATH')}")

# Now import and run the Flask app
from app.main import app

if __name__ == '__main__':
    print("\n🚀 Starting Flask app for webhook testing...")
    app.run(host='0.0.0.0', port=8080, debug=True)