from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import PromptTemplate
from utils.llm import get_google_llm
from utils.file_parser import extract_text
import json

_llm = get_google_llm(temperature=0)


def run_reconciliation_agent(invoice_bytes, po_bytes):
    try:
        invoice_text = extract_text(invoice_bytes)
        po_text = extract_text(po_bytes)

        print("Extracted Invoice Text:", invoice_text[:500])  # Print first 500 chars
        print("Extracted PO Text:", po_text[:500])  # Print first 500

        prompt = f"""
        You are a senior procure-to-pay reconciliation expert and must always return complete, consistent, and fully numeric output for all fields.

IMPORTANT RULES — FOLLOW STRICTLY:

Never return null, None, blank, or missing values.

For any numeric field:

If the value cannot be calculated, set it to 0.0

All fields must always have a value — even if inferred.

When PO total and invoice total are present:

budget_used_percentage = invoice_total divided by po_total multiplied by 100

remaining_budget_amount = po_total minus invoice_total

remaining_budget_percentage = remaining_budget_amount divided by po_total multiplied by 100

If po_total_amount is 0 or missing:

Compute all percentages as 0.0

Strict output type requirements:

All monetary fields must be float

All percentage fields must be float

All variance fields must be float

Booleans must be true or false

Do not leave any field undefined

Never output null, None, empty values, or strings inside numeric fields.

Always output valid JSON only.

Never wrap the JSON inside code blocks or fences.

Never omit any field in the output, even if estimation is required.

You must return the final output strictly as JSON in the following structure:

"summary": string
"budget_analysis":
"po_total_amount": float
"invoice_total_amount": float
"budget_used_percentage": float
"remaining_budget_amount": float
"remaining_budget_percentage": float

"line_item_analysis":
description
po_quantity: float
invoice_quantity: float
po_rate: float
invoice_rate: float
po_amount: float
invoice_amount: float
quantity_variance: float
rate_variance: float
amount_variance: float

"compliance_checks":
gstin_match: boolean
vendor_gstin
buyer_gstin
tax_rate_compliance: boolean
cgst_rate: float
sgst_rate: float
service_period_alignment: boolean
po_start_date
po_end_date
invoice_start_date
invoice_end_date

"mismatches": list of mismatch objects (must be empty list if none)

"analytics":
po_number
invoice_number
po_date
invoice_date
vendor
buyer
total_tax_amount: float

ADDITIONAL RULES:

Always compute numerical values even if approximated.

Always return 0.0 instead of null for any missing numeric data.

Always ensure JSON is valid and complete.

---------------
Invoice :
{invoice_text}

---------------
Purchase Order:
{po_text}

----------------

        """

        # print("prompt", len(prompt))

        response = _llm.invoke(prompt)
        # print("raw response", response)

        # LLM outputs content as string, so parse it
        raw_text = response.content.strip()

        try:
            final = json.loads(raw_text)
            # print('final 1',final)
            return final
        except json.JSONDecodeError:
            # Fallback for cases where LLM wraps JSON inside code fences
            cleaned = raw_text.replace("```json", "").replace("```", "").strip()
            final = json.loads(cleaned)
            # print('final 2',final)
            # print('final 2',final['reconciliation_summary'])
            return final

    except Exception as e:
        print(f"Error in the reconciliation process: {e}")
