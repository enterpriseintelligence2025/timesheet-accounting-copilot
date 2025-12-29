from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import date

class TimesheetRow(BaseModel):
    date: date
    employee_id: str
    employee_name: str
    # employee: str
    client: str = "Unknown"
    client_employee_id: str | None 
    project: str = "General"
    reporting_manager_email: str = ""
    task: str = ""
    hours: float
    hourly_rate: float = 0.0
    billable: bool = True
    notes: Optional[str] = ""

class PayrollSummaryRow(BaseModel):
    employee_id: str
    employee_name: str
    total_hours: float
    avg_rate: float
    gross_pay: float
    estimated_tax: float
    net_pay: float

class InvoiceRequest(BaseModel):
    client: str
    project: str
    billing_period: str  # e.g., "2025-08-01 to 2025-08-15"

class InvoiceArtifact(BaseModel):
    client: str
    project: str
    path: str
