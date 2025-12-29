from typing import Any, Dict
import pandas as pd

from agents import email_agent, timesheet_agent, payroll_agent, invoice_agent

class MultiAgentOrchestrator:
    def __init__(self):
        pass

    def pull_timesheets_from_email(self, subject_query='subject:"To Agent"') -> Dict[str, Any]:
        blobs = email_agent.fetch_timesheet_blobs(subject_query)
        # print("blobs: ", blobs)
        df = timesheet_agent.extract_timesheet_rows_from_blobs(blobs)
        # print("df: ", df)
        return {"blobs": blobs, "timesheets": df}

    def build_payroll(self, timesheet_df: pd.DataFrame) -> pd.DataFrame:
        return payroll_agent.build_payroll_input_report(timesheet_df)

    def create_invoices(self, annexure:bool, timesheet_df: pd.DataFrame, billing_period: str)-> pd.DataFrame:
        return invoice_agent.generate_invoices(annexure, timesheet_df, billing_period)