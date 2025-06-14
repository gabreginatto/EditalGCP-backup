#!/usr/bin/env python3
"""
Test script for organized Google Drive folder structure.
Tests the new create_organized_folder_name and upload_with_organized_structure functions.
"""

import os
import sys
from datetime import datetime

# Add project root to path
sys.path.append('/Users/gabrielreginatto/Desktop/Code/EditalGCP')

from utils.gdrive_utils import (
    initialize_gdrive_service, 
    create_organized_folder_name,
    create_folder_in_gdrive,
    upload_with_organized_structure,
    GDriveError
)

def test_folder_naming():
    """Test the folder naming function"""
    print("🧪 Testing folder naming...")
    
    test_cases = [
        ("AQUIS DE HIDROMETROS", "PE-1346/25", "HIDROMETROS_PE-1346-25"),
        ("AQUISIÇÃO DE MATERIAIS HIDRÁULICOS", "PP-2024/001", "MATERIAIS HIDRÁULICOS_PP-2024-001"),
        ("PREGÃO ELETRÔNICO TUBOS E CONEXÕES", "PE-123/2025", "TUBOS E CONEXÕES_PE-123-2025"),
        ("LICITAÇÃO PARA CONTRATAÇÃO DE SERVIÇOS", "TC-2024/15", "PARA CONTRATAÇÃO DE SERVIÇOS_TC-2024-15")
    ]
    
    for tender_title, processo_id, expected in test_cases:
        result = create_organized_folder_name(tender_title, processo_id)
        status = "✅" if result == expected else "❌"
        print(f"  {status} '{tender_title}' + '{processo_id}' → '{result}'")
        if result != expected:
            print(f"      Expected: '{expected}'")

def test_gdrive_integration():
    """Test Google Drive integration with organized folders"""
    print("\n🌐 Testing Google Drive integration...")
    
    try:
        # Initialize service
        service = initialize_gdrive_service()
        print("  ✅ Google Drive service initialized")
        
        # SANEPAR folder ID (from your screenshot)
        sanepar_folder_id = "1U6MQzqCX6bIzBH-7Y8qKq5B_Qy0JXrMZ"  # Replace with actual SANEPAR folder ID
        
        # Test creating a folder (this will create: HIDROMETROS_PE-1346-25)
        folder_name = create_organized_folder_name("AQUIS DE HIDROMETROS", "PE-1346/25")
        folder_id = create_folder_in_gdrive(service, folder_name, sanepar_folder_id)
        
        if folder_id:
            print(f"  ✅ Created/found organized folder: {folder_name}")
            print(f"     Folder ID: {folder_id}")
            
            # Create test files
            test_zip_content = f"Test ZIP file content - {datetime.now()}"
            test_md_content = f"""# Test Analysis Report
            
Generated at: {datetime.now()}
Company: SANEPAR
Process: PE-1346/25
Title: AQUIS DE HIDROMETROS

This is a test analysis file for the organized folder structure.
"""
            
            # Create temporary test files
            test_zip_path = "/tmp/test_sanepar_hidrometros.zip"
            test_md_path = "/tmp/test_analysis_hidrometros.md"
            
            with open(test_zip_path, 'w') as f:
                f.write(test_zip_content)
            with open(test_md_path, 'w') as f:
                f.write(test_md_content)
            
            # Test organized upload
            zip_file_id, organized_folder_id = upload_with_organized_structure(
                service, test_zip_path, sanepar_folder_id, 
                "AQUIS DE HIDROMETROS", "PE-1346/25", 
                file_name="SANEPAR_PE-1346-25_test.zip"
            )
            
            if zip_file_id:
                print(f"  ✅ Uploaded test ZIP to organized folder")
                print(f"     File ID: {zip_file_id}")
                print(f"     Organized folder ID: {organized_folder_id}")
            else:
                print("  ❌ Failed to upload test ZIP")
            
            # Clean up test files
            os.remove(test_zip_path)
            os.remove(test_md_path)
            
        else:
            print("  ❌ Failed to create organized folder")
            
    except ValueError as e:
        print(f"  ❌ Configuration error: {e}")
        print("     Make sure GDRIVE_SA_KEY_PATH environment variable is set")
    except GDriveError as e:
        print(f"  ❌ Google Drive error: {e}")
    except Exception as e:
        print(f"  ❌ Unexpected error: {e}")

def main():
    """Run all tests"""
    print("🚀 Testing Organized Google Drive Structure")
    print("=" * 50)
    
    test_folder_naming()
    
    # Only test GDrive if credentials are available
    if os.getenv("GDRIVE_SA_KEY_PATH"):
        test_gdrive_integration()
    else:
        print("\n⚠️  Skipping Google Drive tests - GDRIVE_SA_KEY_PATH not set")
    
    print("\n✨ Organized folder structure will create:")
    print("   📁 SANEPAR/")
    print("   └── 📁 HIDROMETROS_PE-1346-25/")
    print("       ├── 📄 SANEPAR_PE-1346-25.zip")
    print("       └── 📄 analysis_SANEPAR_PE-1346-25.md")

if __name__ == "__main__":
    main()