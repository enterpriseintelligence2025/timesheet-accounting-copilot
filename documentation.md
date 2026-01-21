# Time Sheet Handling Multi-Agent System Documentation

## Table of Contents
- [Project Overview](#project-overview)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Core Functionalities & Features](#core-functionalities--features)
- [Code Explanation](#code-explanation)
- [How to Run](#how-to-run)
- [Environment Variables (.env.example)](#environment-variables-envexample)
- [File Descriptions](#file-descriptions)
- [Extending the Project](#extending-the-project)
- [Troubleshooting & FAQ](#troubleshooting--faq)

---

## Project Overview
This project is an **AI-powered multi-agent system** for automating the handling of timesheets, payroll, invoice generation, and reconciliation for accountants. It leverages LLMs (Large Language Models), Gmail API, and Streamlit for a seamless workflow from timesheet ingestion to invoice and payroll processing.

---

## Tech Stack
- **Python 3.11+**
- **Streamlit** (UI)
- **Pandas** (Data processing)
- **Google Gmail API** (Email ingestion)
- **LangChain** (LLM orchestration)
- **OpenAI / Azure OpenAI / Google Gemini** (LLM providers)
- **ReportLab, PyPDF2, python-docx** (PDF/DOCX generation)
- **dotenv** (Environment management)
- **Other libraries:** NumPy, Altair, Plotly, etc.

---

## Project Structure
```
app.py                  # Main Streamlit app
orchestrator.py         # Multi-agent orchestrator logic
agents/
  email_agent.py        # Handles Gmail API, email extraction
  timesheet_agent.py    # Extracts timesheet data using LLMs
  payroll_agent.py      # Payroll calculation logic
  invoice_agent.py      # Invoice generation logic
  reconciliation_agent.py # Reconciliation logic
assets/                 # Static assets (e.g., icons)
prompts/                # LLM prompt templates
utils/                  # Utility modules (file parsing, storage, schemas, LLM wrappers)
requirements.txt        # Python dependencies
.env.example            # Example environment variables
credentials.json        # Gmail API credentials (not included)
token.json              # Gmail API token (generated at runtime)
STEPS TO RUN.txt        # Quick start steps
```

---

## Core Functionalities & Features
- **Timesheet Ingestion:**
  - Fetches timesheets from Gmail (attachments & body)
  - Supports multiple employees per sheet
  - Handles various formats (Excel, CSV, PDF, DOCX)
- **Data Extraction:**
  - Uses LLMs to extract structured timesheet data
  - Handles edge cases (holidays, leaves, missing fields)
- **Payroll Calculation:**
  - Aggregates hours, computes gross/net pay, applies tax
- **Invoice Generation:**
  - Generates invoices (PDF/DOCX) for billing periods
  - Supports annexures, multi-client, multi-employee
- **Email Automation:**
  - Drafts polite replies, sends invoices via Gmail
- **Analytics & Reconciliation:**
  - Visualizes data (Altair, Plotly)
  - Reconciles timesheets, payroll, and invoices
- **Secure & Configurable:**
  - Uses .env for secrets
  - Modular, extensible agent-based design

---

## Code Explanation
- **app.py:** Main entry point. Sets up Streamlit UI, tabs for each workflow (Ingest, Invoices, Analytics, Reconciliation). Handles user interaction and calls the orchestrator.
- **orchestrator.py:** Central controller. Coordinates agents for timesheet extraction, payroll, and invoice generation.
- **agents/email_agent.py:** Handles Gmail API authentication, fetching emails, extracting attachments, and sending/drafting emails.
- **agents/timesheet_agent.py:** Uses LLMs (via LangChain) to parse and extract timesheet data from raw files and email bodies. Handles schema normalization and edge cases.
- **agents/payroll_agent.py:** Aggregates timesheet data, calculates gross/net pay, applies tax rates.
- **agents/invoice_agent.py:** Generates invoices in PDF/DOCX, formats tables, handles multi-client/employee cases.
- **agents/reconciliation_agent.py:** (If implemented) Handles reconciliation logic between timesheets, payroll, and invoices.
- **utils/**: Helper modules for file parsing, LLM wrappers, data storage, and schema definitions.

---

## How to Run
1. **Create a Python virtual environment**
2. **Activate the virtual environment**
3. **Install dependencies:**
   ```
   pip install -r requirements.txt
   ```
4. **Set up Gmail API:**
   - Create a service account JSON key on GCP with Gmail API access
   - Rename it to `credentials.json` and place in the root directory
5. **Configure environment variables:**
   - Copy `.env.example` to `.env` and fill in your secrets
6. **Run the app:**
   ```
   streamlit run app.py
   ```

---

## Environment Variables (.env.example)
```
# Azure OpenAI
AZURE_OPENAI_API_KEY="your-key"
AZURE_OPENAI_ENDPOINT="https://your-endpoint.openai.azure.com"
AZURE_OPENAI_DEPLOYMENT_NAME="gpt-4o-mini"
AZURE_OPENAI_DEPLOYMENT_VERSION="2024-06-01"

# Gmail
GMAIL_TOKEN_FILE="token.json"
GMAIL_CLIENT_SECRETS="credentials.json"

GOOGLE_GEMINI_API_KEY=""

# App
APP_SECRET="change-me"
```

---

## File Descriptions
- **app.py:** Main Streamlit app, UI and workflow logic
- **orchestrator.py:** Orchestrates agent calls
- **agents/email_agent.py:** Gmail API, email/attachment extraction, sending
- **agents/timesheet_agent.py:** LLM-based timesheet extraction
- **agents/payroll_agent.py:** Payroll calculations
- **agents/invoice_agent.py:** Invoice generation
- **utils/**: Utility functions (file parsing, LLM, storage, schemas)
- **prompts/extract_timesheet.md:** LLM prompt for timesheet extraction
- **requirements.txt:** Python dependencies
- **.env.example:** Example environment variables
- **credentials.json:** Gmail API credentials (not included in repo)
- **token.json:** Gmail API token (generated at runtime)
- **STEPS TO RUN.txt:** Quick start steps

---

## Extending the Project
- **Add new agents:** Create a new agent in `agents/` and register in `orchestrator.py`
- **Change LLM provider:** Update utils/llm.py and .env
- **Add new data sources:** Extend email_agent or add new ingestion modules
- **Customize prompts:** Edit `prompts/extract_timesheet.md`

---

## Troubleshooting & FAQ
- **Gmail API errors:** Ensure `credentials.json` is valid and Gmail API is enabled on GCP
- **LLM errors:** Check API keys and quotas in `.env`
- **Missing dependencies:** Run `pip install -r requirements.txt`
- **Streamlit not found:** Install with `pip install streamlit`
- **File parsing issues:** Check file formats and logs for errors

---

For further help, see code comments or contact the project maintainer.
