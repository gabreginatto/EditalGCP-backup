#!/bin/bash
# Local A/B Test Runner for EditalGCP Model Comparison
# Usage: ./run_local_ab_test.sh

set -e

ZIP_DIR="/Users/gabrielreginatto/Desktop/Code/EditalGCP/tests/ab_test_results/compesa-tubos_20250703_002719/handler_output/compesa_acompanhamento/archives"
COMPANY="compesa"
MAX_FILES=2

echo "🧪 Starting Local A/B Test"
echo "================================================"
echo "📁 ZIP Directory: $ZIP_DIR"
echo "🏢 Company: $COMPANY"
echo "📦 Max Files: $MAX_FILES"

# Check if ZIP directory exists
if [ ! -d "$ZIP_DIR" ]; then
    echo "❌ ZIP directory not found: $ZIP_DIR"
    echo "Available directories in tests/ab_test_results:"
    ls -la tests/ab_test_results/ 2>/dev/null || echo "No tests/ab_test_results directory found"
    exit 1
fi

# Count ZIP files
ZIP_COUNT=$(find "$ZIP_DIR" -name "*.zip" | wc -l)
echo "📊 Found $ZIP_COUNT ZIP files in directory"

if [ $ZIP_COUNT -eq 0 ]; then
    echo "❌ No ZIP files found in directory"
    exit 1
fi

# Set up environment variables
export GOOGLE_CLOUD_PROJECT_ID="editalgcp"
export GDRIVE_SA_KEY_PATH="../credentials/service-account-key.json"
export GOOGLE_APPLICATION_CREDENTIALS="../credentials/vertex-ai-key.json"
export NOTION_TOKEN="ntn_D38975520617mj04bX3pWCMhpyDH5tMg1WEBtvFBY4l1vX"
export COMPESA_NOTION_DB_ID="2130e84fecbd808c9153d9068f86ea2f"
export COMPESA_GDRIVE_FOLDER_ID="1ULi0V0-Ev4m0fhFyG-slkbNaKPn4yVgZ"

echo "🔐 Environment variables set"

# Check if virtual environment exists and activate it
if [ -d "../venv" ]; then
    echo "📦 Activating virtual environment..."
    source ../venv/bin/activate
elif [ -d "../.venv" ]; then
    echo "📦 Activating virtual environment..."
    source ../.venv/bin/activate
fi

# Run the local A/B test
echo "🚀 Running local A/B test..."
python ab_test_local_files.py \
    --zip-dir "$ZIP_DIR" \
    --company "$COMPANY" \
    --max-files $MAX_FILES

# Show results directory
if [ -d "ab_test_results" ]; then
    latest_result=$(ls -1t ab_test_results/ | grep "local_test_" | head -n 1)
    if [ -n "$latest_result" ]; then
        echo ""
        echo "📊 Test completed! Results saved to:"
        echo "   ab_test_results/$latest_result/"
        echo ""
        echo "📄 Generated files:"
        ls -la "ab_test_results/$latest_result/"
        echo ""
        echo "🔍 To view the comparison summary:"
        echo "   cat ab_test_results/$latest_result/comparison_summary.md"
        echo ""
        echo "📖 To view individual analysis files:"
        echo "   ls ab_test_results/$latest_result/*.md"
    fi
fi

echo "✅ Local A/B Test completed successfully!"