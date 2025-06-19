#!/usr/bin/env python3
"""
Quick test to verify prompt externalization works correctly
"""

import sys
sys.path.append('/Users/gabrielreginatto/Desktop/Code/EditalGCP')

from prompt_store import get_prompt

def test_prompt_loading():
    """Test that all externalized prompts load correctly"""
    
    prompts_to_test = [
        "analyze_default",
        "consolidate", 
        "analyze_budget_chunk",
        "item_extraction"
    ]
    
    print("Testing externalized prompts...")
    
    for prompt_name in prompts_to_test:
        try:
            prompt = get_prompt(prompt_name)
            print(f"✅ {prompt_name}: Loaded ({len(prompt)} chars)")
            
            # Basic validation
            if prompt_name == "analyze_default":
                assert "{{DOCUMENT_TEXT}}" in prompt, f"Missing placeholder in {prompt_name}"
                assert "JSON" in prompt, f"Missing JSON instruction in {prompt_name}"
            elif prompt_name == "consolidate":
                assert "{{DOCUMENTS}}" in prompt, f"Missing placeholder in {prompt_name}"
            elif prompt_name in ["analyze_budget_chunk", "item_extraction"]:
                assert "{{DOCUMENT_TEXT}}" in prompt, f"Missing placeholder in {prompt_name}"
                
        except Exception as e:
            print(f"❌ {prompt_name}: Failed - {e}")
            return False
    
    print("\n🎉 All prompt externalization tests passed!")
    return True

if __name__ == "__main__":
    success = test_prompt_loading()
    sys.exit(0 if success else 1)