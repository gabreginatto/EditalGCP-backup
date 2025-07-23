#!/usr/bin/env python3
"""
Test script to verify monitor fixes are working
"""

import os
import sys
import json
from datetime import datetime, timezone

# Add project root to path
sys.path.insert(0, '/Users/gabrielreginatto/Desktop/Code/EditalGCP')

def test_job_status_tracking():
    """Test that job status tracking works"""
    print("🧪 Testing job status tracking...")
    
    try:
        from utils.job_status import create_bucket_if_not_exists, update_job_status, get_recent_jobs
        
        # Test bucket creation
        print("1. Testing bucket creation...")
        success = create_bucket_if_not_exists()
        print(f"   Bucket creation: {'✅ Success' if success else '❌ Failed'}")
        
        # Test job status update
        print("2. Testing job status update...")
        test_job_id = f"TEST_{int(datetime.now().timestamp())}"
        success = update_job_status(
            test_job_id, 
            "started", 
            company_id="TEST-COMPANY", 
            log_entry="🧪 Test job started"
        )
        print(f"   Status update: {'✅ Success' if success else '❌ Failed'}")
        
        # Test getting recent jobs
        print("3. Testing recent jobs retrieval...")
        jobs = get_recent_jobs(1)  # Last 1 hour
        print(f"   Found {len(jobs)} recent jobs")
        if jobs and len(jobs) > 0:
            print(f"   Latest job: {jobs[0].get('job_id', 'N/A')} - {jobs[0].get('status', 'N/A')}")
        
        # Clean up test job
        if success:
            update_job_status(test_job_id, "completed", company_id="TEST-COMPANY", log_entry="🧪 Test completed")
        
        return True
        
    except Exception as e:
        print(f"❌ Job status tracking test failed: {e}")
        return False

def test_monitor_import():
    """Test that monitor can import job status"""
    print("\n🧪 Testing monitor imports...")
    
    try:
        # Test the import path that monitor uses
        sys.path.insert(0, '/Users/gabrielreginatto/Desktop/Code/EditalGCP')
        from utils.job_status import get_recent_jobs, get_job_logs
        
        jobs = get_recent_jobs(1)
        print(f"✅ Monitor can import and get jobs: {len(jobs)} found")
        
        return True
        
    except Exception as e:
        print(f"❌ Monitor import test failed: {e}")
        return False

def main():
    print("🔧 EditalGCP Monitor Fix Verification")
    print("=" * 50)
    
    # Set up environment
    os.environ.setdefault("GOOGLE_CLOUD_PROJECT_ID", "editalgcp")
    
    all_tests_passed = True
    
    # Run tests
    all_tests_passed &= test_job_status_tracking()
    all_tests_passed &= test_monitor_import()
    
    print("\n" + "=" * 50)
    if all_tests_passed:
        print("🎉 All tests passed! Monitor should now work properly.")
        print("\nNext steps:")
        print("1. Deploy the updated job processor")
        print("2. Run the monitor: python monitor/main.py")
        print("3. Test with a real job execution")
    else:
        print("❌ Some tests failed. Check the errors above.")
    
    return 0 if all_tests_passed else 1

if __name__ == "__main__":
    sys.exit(main())