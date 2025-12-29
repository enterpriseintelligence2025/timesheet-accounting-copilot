import pandas as pd

DEFAULT_TAX_RATE = 0.20

def build_payroll_input_report(timesheet_df: pd.DataFrame, tax_rate: float = DEFAULT_TAX_RATE) -> pd.DataFrame:
    if timesheet_df.empty:
        return pd.DataFrame(columns=["employee_id", "employee_name", "total_hours","avg_rate","gross_pay","estimated_tax(20%)","net_pay"])

    # print("timesheet_df: ",timesheet_df)
    ts = timesheet_df.copy()
    ts["row_gross"] = ts["hours"].astype(float) * ts["hourly_rate"].astype(float)

    grouped = ts.groupby(["employee_id","employee_name"], as_index=False).agg(
        total_hours=("hours", "sum"),
        gross_pay=("row_gross", "sum"),
        avg_rate=("hourly_rate", "mean"),
    ).reset_index()

    grouped["estimated_tax(20%)"] = grouped["gross_pay"] * tax_rate
    grouped["net_pay"] = grouped["gross_pay"] - grouped["estimated_tax(20%)"]

    # print("grouped: ",grouped)

    return grouped[["employee_id","employee_name","total_hours","avg_rate","gross_pay","estimated_tax(20%)","net_pay"]]