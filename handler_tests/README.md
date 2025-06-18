# Handler-Specific Smart Analyzer Tests

This directory contains comprehensive test suites for the Smart Analyzer with each company's specific requirements and keywords.

## 📁 Directory Structure

```
handler_tests/
├── README.md
├── sanepar/
│   ├── zip_files/          # Place SANEPAR ZIP files here
│   └── output/             # Test results and analysis outputs
├── copasa/
│   ├── zip_files/          # Place COPASA ZIP files here
│   └── output/             # Test results and analysis outputs
├── saneago/
│   ├── zip_files/          # Place SANEAGO ZIP files here
│   └── output/             # Test results and analysis outputs
├── cagece/
│   ├── zip_files/          # Place CAGECE ZIP files here
│   └── output/             # Test results and analysis outputs
└── cesan/
    ├── zip_files/          # Place CESAN ZIP files here
    └── output/             # Test results and analysis outputs
```

## 🎯 Company-Specific Keywords

Each test suite focuses on specific keywords relevant to each company:

- **SANEPAR**: `reagentes`
- **COPASA**: `motobomba`
- **SANEAGO**: `reagentes`
- **CAGECE**: `PEAD`
- **CESAN**: `abraçadeiras`

## 🧪 Test Files

### Main Test Scripts
- `test_smart_analyzer_sanepar.py` - SANEPAR tests
- `test_smart_analyzer_copasa.py` - COPASA tests
- `test_smart_analyzer_saneago.py` - SANEAGO tests
- `test_smart_analyzer_cagece.py` - CAGECE tests
- `test_smart_analyzer_cesan.py` - CESAN tests
- `test_smart_analyzer_compesa.py` - COMPESA tests (existing)

## 🚀 Usage

### Prerequisites
1. Ensure `.env` file is properly configured with Google Cloud credentials
2. Smart analyzer is installed and working (`analyzers/edital_analyzer.py`)
3. Required Python packages are installed
4. Handler system is functional for each company

### Running Tests

#### Automated End-to-End Testing
Each test now runs the complete workflow:
1. **Handler Execution**: Downloads ZIP files with specific keywords
2. **Smart Analysis**: Processes downloaded files with AI prioritization
3. **Results Generation**: Creates comprehensive reports

#### Run Company-Specific Tests
```bash
# SANEPAR tests
python test_smart_analyzer_sanepar.py

# COPASA tests
python test_smart_analyzer_copasa.py

# SANEAGO tests
python test_smart_analyzer_saneago.py

# CAGECE tests
python test_smart_analyzer_cagece.py

# CESAN tests
python test_smart_analyzer_cesan.py

# COMPESA tests (existing)
python test_smart_analyzer_compesa.py
```

#### 3. Run All Tests
```bash
# Run all company tests sequentially
for company in sanepar copasa saneago cagece cesan compesa; do
    echo "Testing $company..."
    python test_smart_analyzer_$company.py
done
```

## 📊 Output Files

Each test generates:

### Markdown Analysis Files
- `{COMPANY}_{ZIP_NAME}_smart_analysis.md` - Individual analysis results
- `{COMPANY}_SMART_ANALYZER_SUMMARY.md` - Summary report

### JSON Data Files
- `json_outputs/{COMPANY}_{ZIP_NAME}_smart_data.json` - Structured data

### Log Files
- `test_smart_analyzer_{company}.log` - Test execution logs

## 🎯 Features

### Smart Filtering
- Two-step triage (preview → relevance classification)
- Automatic irrelevant document filtering
- Cost optimization (60-80% token reduction)

### Keyword Tracking
- Automatic detection of company-specific keywords
- Match rate reporting in summary
- Keyword effectiveness analysis

### Performance Metrics
- Processing time tracking
- Success rate monitoring
- Files per second calculation
- Comprehensive error reporting

## 📈 Interpreting Results

### Success Metrics
- **Success Rate**: Percentage of files analyzed successfully
- **Keyword Match Rate**: Percentage of successful analyses containing target keywords
- **Processing Speed**: Average time per file and files per second

### Quality Indicators
- Files extracted vs. analyzed (smart filtering effectiveness)
- Lotes and items found (content extraction success)
- Error patterns (common failure modes)

## 🔧 Configuration

Each test script uses:
- Environment variables from `.env`
- Company-specific keywords
- Gemini 2.0 Flash model
- Smart analyzer with relevance classification

## 📝 Example Test Run

```bash
$ python test_smart_analyzer_sanepar.py

🚀 Starting SANEPAR Complete Testing Suite
📂 ZIP files directory: /Users/.../handler_tests/sanepar/zip_files
📄 Output directory: /Users/.../handler_tests/sanepar/output
🔍 Target keywords: reagentes

🚀 Step 1: Running SANEPAR handler to download ZIP files
🔍 Searching for keyword: reagentes
📡 Running handler: python -m handlers --company-id SANEPAR --output-dir ...
✅ Handler completed successfully
🎯 Downloaded 2 ZIP files:
   - SANEPAR_ANEXOS_REAGENTES_QUIMICOS_PE_001_2025
   - SANEPAR_EDITAL_REAGENTES_TRATAMENTO_PE_003_2025

📦 Moved SANEPAR_ANEXOS_REAGENTES_QUIMICOS_PE_001_2025.zip to analysis directory
📦 Moved SANEPAR_EDITAL_REAGENTES_TRATAMENTO_PE_003_2025.zip to analysis directory

🔬 Step 3: Analyzing 2 downloaded ZIP files

🔧 Initializing Smart Analyzer...
✅ Analyzer initialized successfully

🧪 Analysis 1/2
============================================================
🧪 Testing SANEPAR ZIP: SANEPAR_ANEXOS_REAGENTES_QUIMICOS_PE_001_2025.zip
📁 Size: 3.2 MB
🔍 Keywords: reagentes
============================================================

📁 Total extracted: 14 files
🚀 High priority: 6 files
⚖️  Medium priority: 3 files
⏩ Skipped (low priority): 5 files
✅ Selected for analysis: 9 files
📈 Processing efficiency: 35.7% reduction in files to analyze

✅ Analysis completed successfully in 34.2s
🎯 Keyword matches found: reagentes
📁 Extracted files: 14
📊 Successful analyses: 9
📦 Lotes found: 3
📋 Total items: 67
💰 Estimated value: R$ 285.000,00

🎉 Complete SANEPAR test suite finished in 78.5s
📦 Handler downloaded 2 files
📊 Analysis success rate: 2/2
🎯 Keyword 'reagentes' found in: 2/2 analyses
```

## 🛠️ Troubleshooting

### Common Issues
1. **No ZIP files found**: Ensure files are in the correct `zip_files` directory
2. **Authentication errors**: Check `.env` Google Cloud credentials
3. **Import errors**: Verify smart analyzer is properly installed

### Debug Mode
Add `--debug` flag or modify logging level in test scripts for verbose output.

---

*Generated for EditalGCP Smart Analyzer Testing Suite*