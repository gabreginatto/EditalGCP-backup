import os
import time
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, List
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

# Define the scopes needed for Google Drive API access
SCOPES = ['https://www.googleapis.com/auth/drive']

class GDriveError(Exception):
    """Custom exception for Google Drive API errors."""
    pass

def initialize_gdrive_service(key_path: str = None):
    """
    Initializes and returns the Google Drive API service client
    using credentials from a service account JSON file.
    The path to the JSON file can be provided directly or via 'GDRIVE_SA_KEY_PATH' environment variable.

    Args:
        key_path: Optional path to service account JSON file. If not provided, uses GDRIVE_SA_KEY_PATH env var.

    Returns:
        A Google Drive API service object.

    Raises:
        ValueError: If the key path is not provided and environment variable is not set or the file doesn't exist.
        GDriveError: If there's an issue building the service.
    """
    if not key_path:
        key_path = os.getenv("GDRIVE_SA_KEY_PATH")
        if not key_path:
            raise ValueError("Key path not provided and GDRIVE_SA_KEY_PATH environment variable not set.")
    
    if not os.path.exists(key_path):
        raise ValueError(f"Service account key file not found at: {key_path}")

    try:
        creds = service_account.Credentials.from_service_account_file(
            key_path, scopes=SCOPES)
        service = build('drive', 'v3', credentials=creds, cache_discovery=False)
        return service
    except Exception as e:
        raise GDriveError(f"Failed to initialize Google Drive service: {e}") from e

def upload_file_to_gdrive(service, file_path: str, folder_id: str, file_name: str | None = None) -> str | None:
    """
    Uploads a file to a specified Google Drive folder.

    Args:
        service: Authorized Google Drive API service instance.
        file_path: The local path to the file to be uploaded.
        folder_id: The ID of the Google Drive folder where the file will be uploaded.
        file_name: Optional. The name the file should have on Google Drive. 
                   If None, uses the local file's name.

    Returns:
        The file ID of the uploaded file, or None if upload fails.
    
    Raises:
        FileNotFoundError: If the local file_path does not exist.
        GDriveError: If the API request fails.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File to upload not found: {file_path}")

    if file_name is None:
        file_name = os.path.basename(file_path)

    # Clean folder ID of any trailing newlines or whitespace
    clean_folder_id = folder_id.strip() if folder_id else folder_id

    file_metadata = {
        'name': file_name,
        'parents': [clean_folder_id]
    }
    media = MediaFileUpload(file_path, resumable=True)
    
    try:
        file = service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id',
            supportsAllDrives=True
        ).execute()
        return file.get('id')
    except HttpError as error:
        raise GDriveError(f"An API error occurred during file upload: {error}") from error
    except Exception as e:
        raise GDriveError(f"An unexpected error occurred during file upload: {e}") from e

def create_folder(service, folder_name: str, parent_folder_id: str) -> str:
    """
    Creates a new folder in Google Drive.

    Args:
        service: Authorized Google Drive API service instance.
        folder_name: Name of the folder to create.
        parent_folder_id: ID of the parent folder where the new folder will be created.

    Returns:
        The folder ID of the created folder.

    Raises:
        GDriveError: If the API request fails.
    """
    try:
        # Clean parent folder ID of any trailing newlines or whitespace
        clean_parent_id = parent_folder_id.strip() if parent_folder_id else parent_folder_id
        
        folder_metadata = {
            'name': folder_name,
            'mimeType': 'application/vnd.google-apps.folder',
            'parents': [clean_parent_id]
        }
        folder = service.files().create(
            body=folder_metadata,
            fields='id',
            supportsAllDrives=True
        ).execute()
        return folder.get('id')
    except HttpError as error:
        raise GDriveError(f"An API error occurred while creating folder: {error}") from error
    except Exception as e:
        raise GDriveError(f"An unexpected error occurred while creating folder: {e}") from e

def create_shareable_link(service, file_id: str, role: str = 'reader', type: str = 'anyone') -> str | None:
    """
    Creates a shareable link for a file in Google Drive, making it publicly readable.

    Args:
        service: Authorized Google Drive API service instance.
        file_id: The ID of the file in Google Drive.
        role: The role to grant. Defaults to 'reader'. Other options: 'writer', 'commenter'.
        type: The type of permission. Defaults to 'anyone'. Other options: 'user', 'group', 'domain'.

    Returns:
        The webViewLink (shareable URL) of the file, or None if it fails.

    Raises:
        GDriveError: If the API request fails.
    """
    try:
        permission = {
            'type': type,
            'role': role
        }
        service.permissions().create(fileId=file_id, body=permission, supportsAllDrives=True).execute()
        
        # Retrieve the file metadata to get the webViewLink
        file_metadata = service.files().get(fileId=file_id, fields='webViewLink', supportsAllDrives=True).execute()
        return file_metadata.get('webViewLink')
    except HttpError as error:
        raise GDriveError(f"An API error occurred while creating shareable link: {error}") from error
    except Exception as e:
        raise GDriveError(f"An unexpected error occurred while creating shareable link: {e}") from e

def create_organized_folder_name(company: str, title: str, process_id: str) -> str:
    """
    Create a sanitized folder name for organized storage.
    
    Args:
        company: Company name (e.g., "SANEAGO")
        title: Tender title/object
        process_id: Process ID (e.g., "11207")
        
    Returns:
        Sanitized folder name
    """
    # Clean and sanitize the title - remove ALL invalid characters including forward slashes
    # Google Drive folder names cannot contain: / \ : * ? " < > |
    clean_title = re.sub(r'[/\\:*?"<>|]', '', title.upper())
    # Remove other non-alphanumeric characters except spaces and hyphens
    clean_title = re.sub(r'[^\w\s-]', '', clean_title)
    clean_title = re.sub(r'\s+', '_', clean_title.strip())
    
    # Truncate if too long
    if len(clean_title) > 30:
        clean_title = clean_title[:30]
    
    # Create descriptive folder name
    folder_name = f"{company}_{clean_title}_{process_id}"
    
    return folder_name

def create_folder_in_gdrive(service, folder_name: str, parent_folder_id: str) -> str:
    """
    Create or find existing folder in Google Drive.
    
    Args:
        service: Authorized Google Drive API service instance
        folder_name: Name of the folder to create/find
        parent_folder_id: ID of the parent folder
        
    Returns:
        Folder ID of created or existing folder
        
    Raises:
        GDriveError: If folder operations fail
    """
    try:
        # Clean parent folder ID of any trailing newlines or whitespace
        clean_parent_id = parent_folder_id.strip() if parent_folder_id else parent_folder_id
        
        # First, check if folder already exists
        query = f"name='{folder_name}' and parents in '{clean_parent_id}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
        results = service.files().list(q=query, fields="files(id, name)", supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
        items = results.get('files', [])
        
        if items:
            return items[0]['id']
        
        # If not found, create new folder
        return create_folder(service, folder_name, clean_parent_id)
        
    except Exception as e:
        raise GDriveError(f"Failed to create/find folder '{folder_name}': {e}") from e

def upload_with_retry(service, file_path: str, folder_id: str, file_name: str, max_retries: int = 3) -> Optional[str]:
    """
    Upload file with retry logic for robustness.
    
    Args:
        service: Authorized Google Drive API service instance
        file_path: Path to file to upload
        folder_id: Target folder ID
        file_name: Name for the file on Drive
        max_retries: Maximum number of retry attempts
        
    Returns:
        File ID if successful, None if all retries failed
        
    Raises:
        GDriveError: If upload fails after all retries
    """
    for attempt in range(max_retries):
        try:
            return upload_file_to_gdrive(service, file_path, folder_id, file_name)
        except GDriveError as e:
            if attempt == max_retries - 1:
                raise GDriveError(f"Upload failed after {max_retries} attempts: {e}") from e
            
            # Wait before retry
            time.sleep(2 ** attempt)  # Exponential backoff
            continue
    
    return None

def upload_process_outputs(
    zip_path: str,
    md_path: str,
    json_path: Optional[str] = None,
    company_name: Optional[str] = None,
    process_id: Optional[str] = None,
    title: Optional[str] = None,
    parent_folder_id: Optional[str] = None
) -> Dict[str, any]:
    """
    Upload all analysis output files to Google Drive with organized folder structure.
    
    This function:
    1. Determines target parent folder (company-specific)
    2. Creates or finds process subfolder
    3. Uploads ZIP, markdown, and JSON files sequentially with retry logic
    4. Generates shareable public links for all files
    5. Returns structured results with detailed logs
    
    Args:
        zip_path: Path to the original ZIP file
        md_path: Path to the analysis markdown file
        json_path: Optional path to the analysis JSON file
        company_name: Company name (defaults to COMPANY_NAME env var)
        process_id: Process ID for folder naming (extracted from filename if not provided)
        title: Tender title for folder naming (defaults to "ANALYSIS")
        parent_folder_id: Parent Drive folder ID (defaults to company-specific env var)
        
    Returns:
        Dictionary containing:
        - zip_link: Shareable URL for ZIP file
        - md_link: Shareable URL for markdown file
        - json_link: Shareable URL for JSON file (if provided)
        - upload_log: Detailed log of each upload operation
        - folder_id: ID of the created process folder
        - folder_name: Name of the created process folder
        
    Raises:
        FileNotFoundError: If required files don't exist
        GDriveError: If Drive operations fail
        ValueError: If required configuration is missing
    """
    # Step 1: Validate required files exist
    if not os.path.exists(zip_path):
        raise FileNotFoundError(f"ZIP file not found: {zip_path}")
    if not os.path.exists(md_path):
        raise FileNotFoundError(f"Markdown file not found: {md_path}")
    if json_path and not os.path.exists(json_path):
        raise FileNotFoundError(f"JSON file not found: {json_path}")
    
    # Step 2: Determine configuration from environment or parameters
    # Extract base company name for keyword-specific company IDs (e.g., COPASA-TUBOS -> COPASA)
    if not company_name:
        # Try to infer from ZIP filename if available
        zip_name = Path(zip_path).name.upper()
        if "COPASA" in zip_name:
            company_name = "COPASA"
        elif "SANEPAR" in zip_name:
            company_name = "SANEPAR"
        elif "SANEAGO" in zip_name:
            company_name = "SANEAGO"
        elif "COMPESA" in zip_name:
            company_name = "COMPESA"
        elif "CAGECE" in zip_name:
            company_name = "CAGECE"
        elif "CESAN" in zip_name:
            company_name = "CESAN"
        else:
            # Default fallback
            company_name = "ANALYSIS"
    
    if not parent_folder_id:
        # Extract base company for environment variable lookup (handles COPASA-TUBOS -> COPASA)
        base_company = company_name.split('-')[0] if '-' in company_name else company_name
        folder_env_var = f"{base_company.upper()}_GDRIVE_FOLDER_ID"
        parent_folder_id = os.getenv(folder_env_var) or os.getenv("GDRIVE_PARENT_FOLDER_ID")
        if not parent_folder_id:
            raise ValueError(f"parent_folder_id not provided and {folder_env_var} or GDRIVE_PARENT_FOLDER_ID environment variable not set")
    
    # Clean parent folder ID of any trailing newlines or whitespace
    parent_folder_id = parent_folder_id.strip() if parent_folder_id else None
    
    # Extract process ID from filename if not provided
    if not process_id:
        zip_name = Path(zip_path).stem
        # Try to extract process ID from various filename patterns
        patterns = [
            r'_(\d{4,})',  # _12345
            r'-(\d{4,})',  # -12345
            r'([A-Z]+\d+)',  # ABC123
        ]
        for pattern in patterns:
            match = re.search(pattern, zip_name)
            if match:
                process_id = match.group(1)
                break
        
        if not process_id:
            process_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    if not title:
        title = "ANALYSIS"
    
    # Initialize upload log
    upload_log = {}
    
    try:
        # Step 3: Initialize Google Drive service
        service = initialize_gdrive_service()
        upload_log["service"] = "initialized successfully"
        
        # Step 4: Create organized folder structure
        # Use base company name for folder creation (COPASA-TUBOS -> COPASA)
        base_company = company_name.split('-')[0] if '-' in company_name else company_name
        folder_name = create_organized_folder_name(base_company, title, process_id)
        folder_id = create_folder_in_gdrive(service, folder_name, parent_folder_id)
        upload_log["folder"] = f"created/found folder '{folder_name}' (ID: {folder_id})"
        
        # Step 5: Sequential upload of files with retry logic
        results = {"folder_id": folder_id, "folder_name": folder_name, "upload_log": upload_log}
        
        # Upload ZIP file
        try:
            base_company = company_name.split('-')[0] if '-' in company_name else company_name
            zip_filename = f"{base_company}_{process_id}.zip"
            zip_file_id = upload_with_retry(service, zip_path, folder_id, zip_filename)
            upload_log["zip"] = f"uploaded successfully (ID: {zip_file_id})"
            
            # Generate shareable link
            zip_link = create_shareable_link(service, zip_file_id)
            results["zip_link"] = zip_link
            results["zip_file_id"] = zip_file_id
            
        except Exception as e:
            upload_log["zip"] = f"upload failed: {str(e)}"
            raise GDriveError(f"Failed to upload ZIP file: {e}") from e
        
        # Upload Markdown file
        try:
            base_company = company_name.split('-')[0] if '-' in company_name else company_name
            md_filename = f"analysis_{base_company}_{process_id}.md"
            md_file_id = upload_with_retry(service, md_path, folder_id, md_filename)
            upload_log["markdown"] = f"uploaded successfully (ID: {md_file_id})"
            
            # Generate shareable link
            md_link = create_shareable_link(service, md_file_id)
            results["md_link"] = md_link
            results["markdown_file_id"] = md_file_id
            
        except Exception as e:
            upload_log["markdown"] = f"upload failed: {str(e)}"
            raise GDriveError(f"Failed to upload markdown file: {e}") from e
        
        # Upload JSON file (optional)
        if json_path:
            try:
                base_company = company_name.split('-')[0] if '-' in company_name else company_name
                json_filename = f"data_{base_company}_{process_id}.json"
                json_file_id = upload_with_retry(service, json_path, folder_id, json_filename)
                upload_log["json"] = f"uploaded successfully (ID: {json_file_id})"
                
                # Generate shareable link
                json_link = create_shareable_link(service, json_file_id)
                results["json_link"] = json_link
                
            except Exception as e:
                upload_log["json"] = f"upload failed: {str(e)}"
                # JSON upload failure is not critical
                results["json_link"] = None
        else:
            upload_log["json"] = "not provided"
            results["json_link"] = None
        
        return results
        
    except Exception as e:
        upload_log["error"] = str(e)
        raise

def batch_upload_and_register(folder_path: str, company_name: Optional[str] = None) -> List[Dict[str, any]]:
    """
    Batch process multiple tenders: upload to Drive and register in Notion.
    
    Args:
        folder_path: Directory containing ZIP files and analysis outputs
        company_name: Company identifier (defaults to COMPANY_NAME env var)
        
    Returns:
        List of results for each processed tender
    """
    if not company_name:
        company_name = os.getenv("COMPANY_NAME")
        if not company_name:
            raise ValueError("company_name not provided and COMPANY_NAME environment variable not set")
    
    folder = Path(folder_path)
    if not folder.exists():
        raise FileNotFoundError(f"Folder not found: {folder_path}")
    
    results = []
    
    # Find all ZIP files in the folder
    zip_files = list(folder.glob("*.zip"))
    
    for zip_file in zip_files:
        try:
            # Derive corresponding file names
            base_name = zip_file.stem
            md_file = folder / f"{base_name}_analysis.md"
            json_file = folder / f"{base_name}_analysis.json"
            
            if not md_file.exists():
                print(f"⚠️  Skipping {zip_file.name}: markdown file not found")
                continue
            
            print(f"\n📦 Processing {zip_file.name}...")
            
            # Upload to Google Drive
            drive_result = upload_process_outputs(
                zip_path=str(zip_file),
                md_path=str(md_file),
                json_path=str(json_file) if json_file.exists() else None,
                company_name=company_name
            )
            
            # Create Notion entry (assuming notion_utils is available)
            from .notion_utils import create_notion_entry
            
            notion_result = create_notion_entry(
                md_path=str(md_file),
                zip_link=drive_result["zip_link"],
                md_link=drive_result["md_link"]
            )
            
            result = {
                "tender_file": zip_file.name,
                "drive_upload": drive_result,
                "notion_entry": notion_result,
                "status": "success" if notion_result.get("notion_url") else "partial"
            }
            
            print(f"✔️ {base_name}: registered at {notion_result.get('notion_url', 'N/A')}")
            
        except Exception as e:
            result = {
                "tender_file": zip_file.name,
                "status": "error",
                "error": str(e)
            }
            print(f"❌ Error processing {zip_file.name}: {e}")
        
        results.append(result)
    
    return results

def upload_tender_files(zip_path: str, markdown_path: str, object_name: str, process_number: str, 
                       parent_folder_id: str = None,
                       key_path: str = None) -> dict:
    """
    Legacy function for backward compatibility.
    Uploads ZIP and markdown files for a tender to Google Drive, creating a subfolder.
    
    NOTE: This function is deprecated. Use upload_process_outputs() instead.
    """
    # Delegate to new function with appropriate parameters
    try:
        # Extract company name from object_name or ZIP filename for proper handling
        company_name = None
        if "COPASA" in (object_name.upper() if object_name else ""):
            company_name = "COPASA"
        elif "SANEPAR" in (object_name.upper() if object_name else ""):
            company_name = "SANEPAR"
        elif "SANEAGO" in (object_name.upper() if object_name else ""):
            company_name = "SANEAGO"
        elif "COMPESA" in (object_name.upper() if object_name else ""):
            company_name = "COMPESA"
        elif "CAGECE" in (object_name.upper() if object_name else ""):
            company_name = "CAGECE"
        elif "CESAN" in (object_name.upper() if object_name else ""):
            company_name = "CESAN"
        
        result = upload_process_outputs(
            zip_path=zip_path,
            md_path=markdown_path,
            title=object_name,
            process_id=process_number,
            parent_folder_id=parent_folder_id,
            company_name=company_name
        )
        
        # Transform result to match legacy format
        return {
            "success": True,
            "folder_id": result["folder_id"],
            "folder_name": result["folder_name"],
            "zip_file_id": result.get("zip_file_id"),
            "zip_link": result["zip_link"],
            "markdown_file_id": result.get("markdown_file_id"),
            "markdown_link": result["md_link"]
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }

if __name__ == '__main__':
    # Example Usage: python -m utils.gdrive_utils
    # Ensure .env file has GDRIVE_SA_KEY_PATH="/path/to/your/service_account.json"
    
    print("Attempting to initialize Google Drive service...")
    try:
        drive_service = initialize_gdrive_service()
        print("Google Drive service initialized successfully.")
    except (ValueError, GDriveError) as e:
        print(f"Error initializing GDrive service: {e}")
        exit(1)

    print("\nFinished gdrive_utils.py example execution.")