#!/bin/bash
# A/B Test Runner for EditalGCP Model Comparison
# Usage: ./run_ab_test.sh compesa-tubos

set -e

WEBHOOK_ID=${1:-"compesa-tubos"}

echo "🧪 Starting A/B Test for webhook: $WEBHOOK_ID"
echo "================================================"

# Check if virtual environment exists and activate it
if [ -d "venv" ]; then
    echo "📦 Activating virtual environment..."
    source venv/bin/activate
elif [ -d ".venv" ]; then
    echo "📦 Activating virtual environment..."
    source .venv/bin/activate
fi

# Check required environment variables
echo "🔐 Checking environment variables..."
required_vars=(
    "GOOGLE_CLOUD_PROJECT_ID"
    "GDRIVE_SA_KEY_PATH"
    "GOOGLE_APPLICATION_CREDENTIALS"
    "NOTION_TOKEN"
)

missing_vars=()
for var in "${required_vars[@]}"; do
    if [ -z "${!var}" ]; then
        missing_vars+=("$var")
    fi
done

if [ ${#missing_vars[@]} -ne 0 ]; then
    echo "❌ Missing required environment variables:"
    printf "   - %s\n" "${missing_vars[@]}"
    echo "   Please set these variables in your .env file or environment"
    exit 1
fi

echo "✅ All required environment variables are set"

# Run the A/B test
echo "🚀 Running A/B test..."
python ab_test_models.py --webhook "$WEBHOOK_ID"

# Show results directory
if [ -d "ab_test_results" ]; then
    latest_result=$(ls -1t ab_test_results/ | head -n 1)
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

echo "✅ A/B Test completed successfully!"