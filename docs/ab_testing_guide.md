# A/B Testing Guide: Gemini 2.0 Flash vs 2.5 Flash-Lite

This guide explains how to run A/B tests comparing Gemini models for EditalGCP document analysis.

## Overview

The A/B testing framework allows you to:
1. **Run any handler** with a webhook ID (e.g., `compesa-tubos`)
2. **Process exactly 2 tenders** from the chosen company
3. **Analyze each ZIP file** with both Gemini 2.0 Flash and 2.5 Flash-Lite
4. **Generate comparison files** for human evaluation

## Quick Start

### 1. Run the Test

```bash
# Test COMPESA with TUBOS keywords
./run_ab_test.sh compesa-tubos

# Test SANEPAR with MEDIDORES keywords  
./run_ab_test.sh sanepar-medidores

# Test COPASA with default keywords
./run_ab_test.sh copasa-default
```

### 2. Review Results

Results are saved to `ab_test_results/[webhook]_[timestamp]/`:

```
ab_test_results/compesa-tubos_20250103_143022/
├── comparison_summary.md           # Overall comparison report
├── handler_output/                 # Raw handler output
├── tender1_gemini_2_0_flash.md    # Analysis with 2.0 Flash
├── tender1_gemini_2_5_flash_lite.md # Analysis with 2.5 Flash-Lite  
├── tender2_gemini_2_0_flash.md    # Analysis with 2.0 Flash
└── tender2_gemini_2_5_flash_lite.md # Analysis with 2.5 Flash-Lite
```

## Supported Webhook IDs

### Format: `{company}-{keyword_type}`

| Webhook ID | Company | Keywords | Description |
|------------|---------|----------|-------------|
| `compesa-tubos` | COMPESA | polietileno, tubo, PEAD, conexões, tubulação | Pipes and connections |
| `compesa-medidores` | COMPESA | medidor, hidrômetro, hidrometro | Water meters |
| `compesa-polimeros` | COMPESA | polímero, PAM, acrilamida | Chemical polymers |
| `sanepar-tubos` | SANEPAR | polietileno, tubo, PEAD, conexões, tubulação | Pipes and connections |
| `sanepar-medidores` | SANEPAR | medidor, hidrômetro, hidrometro | Water meters |
| `copasa-tubos` | COPASA | polietileno, tubo, PEAD, conexões, tubulação | Pipes and connections |
| `copasa-medidores` | COPASA | medidor, hidrômetro, hidrometro | Water meters |
| `cagece-default` | CAGECE | edital, licitacao | General procurement |
| `cesan-default` | CESAN | edital, licitacao | General procurement |
| `saneago-default` | SANEAGO | edital, licitacao | General procurement |

## What the Test Does

### Step 1: Model Availability Check
- Tests if Gemini 2.0 Flash is available
- Tests if Gemini 2.5 Flash-Lite is available  
- Reports which models can be used

### Step 2: Handler Execution
- Runs the appropriate company handler
- Downloads tender ZIP files based on keywords
- Selects the first 2 ZIP files for analysis

### Step 3: Dual Model Analysis
- Analyzes each ZIP file with Gemini 2.0 Flash
- Analyzes each ZIP file with Gemini 2.5 Flash-Lite
- Measures analysis time for each model

### Step 4: Comparison File Generation
- Creates individual analysis markdown files
- Generates a summary comparison report
- Provides evaluation guidelines

## Evaluation Criteria

When comparing the generated analysis files, consider:

### 1. **Accuracy**
- ✅ Did the model correctly extract tender details?
- ✅ Are financial values accurate?
- ✅ Are item descriptions correct?

### 2. **Completeness**  
- ✅ Did one model extract more relevant information?
- ✅ Are all lots/items captured?
- ✅ Are technical specifications included?

### 3. **Structure**
- ✅ Is the JSON output well-formatted?
- ✅ Are sections clearly organized?
- ✅ Is the analysis easy to read?

### 4. **Performance**
- ⏱️ Which model was faster?
- 💰 Consider cost implications of response length
- 🔄 Which model would scale better?

## Expected Results

Based on research, you should expect:

| Metric | Gemini 2.0 Flash | Gemini 2.5 Flash-Lite |
|--------|------------------|------------------------|
| **Speed** | Baseline | 20-30% faster |
| **Cost** | Baseline | 30-50% cheaper |
| **Accuracy** | High | Similar or better |
| **Content Length** | Variable | May be more concise |

## Troubleshooting

### Model Unavailable Error
```
❌ gemini_2_5_flash_lite failed to initialize
```

**Solutions:**
1. Check if 2.5 Flash-Lite is available in your region
2. Verify your Vertex AI project has access to preview models
3. Try running with only 2.0 Flash by modifying the script

### Handler Execution Error
```
Handler execution failed: No handler found for company: XXX
```

**Solutions:**
1. Check supported webhook IDs above
2. Ensure the company handler exists in `handlers/`
3. Verify company configuration in `config/app_config.py`

### No ZIP Files Found
```
No ZIP files found in archives directory
```

**Solutions:**
1. Check if the website has active tenders
2. Verify your keywords match available documents
3. Try a different webhook ID with more active tenders

### Environment Variables Missing
```
❌ Missing required environment variables
```

**Solutions:**
1. Ensure your `.env` file is properly configured
2. Check that all required credentials are available
3. Source your environment: `source .env`

## Manual Testing

If you prefer to run tests manually:

```bash
# Step 1: Test model availability
python -c "
import asyncio
from ab_test_models import ModelComparisonTester
async def test():
    tester = ModelComparisonTester('compesa-tubos')
    availability = await tester.test_model_availability()
    print(availability)
asyncio.run(test())
"

# Step 2: Run full A/B test
python ab_test_models.py --webhook compesa-tubos
```

## Advanced Configuration

### Custom Model IDs

Edit `ab_test_models.py` to test different models:

```python
self.models = {
    "gemini_2_0_flash": "gemini-2.0-flash-001",
    "gemini_2_5_flash_lite": "gemini-2.5-flash-lite",
    "custom_model": "your-custom-model-id"  # Add custom models
}
```

### More Tenders

Modify the script to process more than 2 tenders:

```python
# In run_handler_for_2_tenders(), change:
selected_zips = zip_files[:2]  # Change 2 to desired number
```

### Different Keywords

Test with custom keywords by modifying `KEYWORD_TYPES` in `config/app_config.py`.

## Results Analysis

The generated comparison files will help you decide which model to use in production:

- **Choose 2.5 Flash-Lite** if: Cost savings are important and accuracy is maintained
- **Stick with 2.0 Flash** if: You need maximum accuracy or 2.5 isn't available
- **Consider hybrid approach** if: Different models excel at different document types

The A/B test provides data-driven insights to make the best choice for your specific use case.