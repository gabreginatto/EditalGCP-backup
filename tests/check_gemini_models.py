#!/usr/bin/env python3
"""
Check available Gemini models via API
"""

import google.generativeai as genai

# Configure with the API key
genai.configure(api_key="AIzaSyAfoOZgWUCGlCZAh8ya7XltMZnTb8Rkxa0")

print("🔍 Available Gemini models:")
print("=" * 50)

models = genai.list_models()
for model in models:
    print(f"- {model.name}")
    if hasattr(model, 'display_name'):
        print(f"  Display Name: {model.display_name}")
    if hasattr(model, 'description'):
        print(f"  Description: {model.description}")
    if hasattr(model, 'supported_generation_methods'):
        print(f"  Supported Methods: {model.supported_generation_methods}")
    print()