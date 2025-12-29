import os
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from orchestrator import MultiAgentOrchestrator
from utils.storage import dataframe_to_excel_bytes, files_to_zip_bytes, MemoryStore
from utils.ts_parser import parse_excel_like, parse_csv_like
from agents.email_agent import draft_polite_reply, send_mail_with_attachments, create_reply_draft_with_attachments
from PIL import Image
import altair as alt

import plotly.graph_objects as go

import re
import io

load_dotenv()

st.set_page_config(page_title="AI Copilot • Timesheet → Invoice", layout="wide")
st.title("🧮 AI Copilot for Accountants — Timesheet → Invoice")

if "mem" not in st.session_state:
    st.session_state.mem = MemoryStore()

orch = MultiAgentOrchestrator()

hide_streamlit_style = """
    <style>
        /* Hide the entire toolbar at the top-right */
        #MainMenu {visibility: hidden;}
        header {visibility: hidden;}
        footer {visibility: hidden;}

        /* Hide the deploy button */
        .stAppDeployButton {display: none !important;}

        /* Hide the Run/Stop button area */
        .viewerBadge_container__1QSob {display: none !important;}

        /* Streamlit 1.30+ sometimes uses this runtime toolbar */
        .stToolbar {display: none !important;}
    </style>
"""
st.markdown(hide_streamlit_style, unsafe_allow_html=True)

# with st.sidebar:
#     st.header("⚙️ Settings")
#     subj_query = st.text_input('Gmail search (subject filter)', 'subject:"Timesheet Data"')
#     billing_period = st.text_input("Billing period (for invoices)", "2025-08-01 to 2025-08-15")
#     st.markdown("---")
#     st.caption("Azure OpenAI & Gmail configured via .env")

subj_query = 'subject:"Timesheet Data"'
billing_period = "2025-08-01 to 2026-08-15"

# "📊 Payroll", "Check Payment Status"
tabs = st.tabs(["📥 Ingest", "🧾 Invoices and Replies", "📊Analytics", "✅Reconciliations"])


EMPLOYEES = {
    "T33334": {"name": "Sudarsan Kumar", "role": "Senior Developer", "department": "Engineering", "hourly_rate": 1000, "monthly_salary": 60000},
    "99009636": {"name": "Syed Khaisar", "role": "Data Analyst", "department": "Analytics", "hourly_rate": 900, "monthly_salary": 50000},
}

YEARS = [2023, 2024, 2025]

# ---------------- INTAKE TAB ----------------
with tabs[0]:
    st.subheader("Import Timesheets")

    gmail_icon = Image.open("assets/gmail_icon.jpg")
    # col1, col2 = st.columns([1, 4])
    col1, col2 = st.columns([0.1, 4])

    with col1:
        st.markdown("""
        <style>
        .gmail-icon {
            width: 26px;
            pointer-events: none !important;   /* cannot click */
            cursor: default !important;        /* remove hover-pointer */
        }
        </style>
    """, unsafe_allow_html=True)

    # Wrap image in a non-clickable container
        st.markdown("<div class='non-clickable'>", unsafe_allow_html=True)
        st.image(gmail_icon, width=30)
        st.markdown("</div>", unsafe_allow_html=True)

    with col2:
        st.markdown("**Import From Gmail**")
        if st.button("Fetch & Extract from Email"):
            res = orch.pull_timesheets_from_email(subj_query)
            st.session_state.mem.set("blobs", res["blobs"])
            st.session_state.mem.set("timesheets_email", res["timesheets"])
            st.success(
                f"Fetched {len(res['blobs'])} email(s). "
                f"Extracted {len(res['timesheets'])} rows from email."
            )


    # Combined view
    ts_email = st.session_state.mem.get("timesheets_email", pd.DataFrame())
    # ts_upload = st.session_state.mem.get("timesheets_uploaded", pd.DataFrame())

    merged = pd.concat([ts_email], ignore_index=True).drop_duplicates()


    # Fill missing hourly_rate for new employees
    if "hourly_rate" not in merged.columns:
        merged["hourly_rate"] = 0.0
    else:
        merged["hourly_rate"] = merged["hourly_rate"].fillna(0.0)

    if not merged.empty and "employee_name" in merged.columns:
        employees = merged["employee_name"].dropna().unique()
    else:
        employees = []  # or st.warning("No employees yet")

    role_map = {
        "Sudarsan Kumar": "Senior Developer",
        "Syed Khaisar": "Data Analyst",
    }

    if not merged.empty and "employee_name" in merged.columns:
        merged["role"] = merged["employee_name"].apply(
            lambda e: role_map.get(e, "Unknown")
        )

        cols = list(merged.columns)

        # Remove role and insert at index 2 (third position)
        cols.remove("role")
        cols.insert(2, "role")

        merged = merged[cols]
    else:
        # Do nothing — merged isn't ready yet
        pass

    
    st.markdown("### Set Default Hourly Rate per Employee")
    default_rates = {}

    for emp in employees:
        # print("employee", emp)
        # role=None
        employee_rate=0.0
        # if emp == "Sudarsan Kumar":
        #     role="Senior Developer"
        # elif emp == "Syed Khaisar":
        #     role="Data Analyst"

        default_rates[emp] = st.number_input(
            f"Hourly rate for {emp} ({merged.loc[merged['employee_name']==emp, 'role'].iloc[0]})",
            min_value=0.0,
            value=(
                merged.loc[merged["employee_name"] == emp, "hourly_rate"].iloc[0]
                if not merged.loc[merged["employee_name"] == emp, "hourly_rate"].isna().all()
                else employee_rate
            ),
            step=0.5
        )

    # Apply default rates for missing hourly_rate values
    for emp, rate in default_rates.items():
        merged.loc[(merged["employee_name"]==emp) & (merged["hourly_rate"].isna() | (merged["hourly_rate"]==0)), "hourly_rate"] = rate

    # Editable table for fine-tuning any hourly_rate value
    st.markdown("### Editable Timesheet Table")
    edited_df = st.data_editor(
        merged,
        column_config={
            "hourly_rate": st.column_config.NumberColumn("Hourly Rate", min_value=0.0, step=0.5),
            "role": st.column_config.TextColumn("Role"),
        },
        use_container_width=True
    )

    # Save back to session state
    if st.button("Finalize Timesheet Dataset"):
        st.session_state.mem.set("timesheets_merged", edited_df)
        st.markdown("### ✅ Final Timesheet Dataset")
        st.dataframe(edited_df, use_container_width=True, height=320)
        st.download_button(
            "Download Timesheets (CSV)",
            data=merged.to_csv(index=False).encode("utf-8"),
            file_name="timesheets.csv",
            mime="text/csv",
            disabled=edited_df.empty
        )

# ---------------- INVOICES + EMAIL TAB ----------------
with tabs[1]:
    st.subheader("Generate & Send Client Invoices")

    merged = st.session_state.mem.get("timesheets_merged", pd.DataFrame())
    # print("merged in invoice tab: ", len(merged))
    # Checkbox for annexure (default = False)
    include_annexure = st.checkbox("Include Breakdown (Annexure)", value=False)

    if st.button("Create Invoices"):
        files = orch.create_invoices(
            annexure=include_annexure,
            timesheet_df=merged,
            billing_period=billing_period,
        )
        st.session_state.mem.set("invoices", files)
        st.success(f"Created {len(files)} invoice file(s).")


    invoices = st.session_state.mem.get("invoices", [])
    if invoices:
        st.write("**Invoices**")

        for i, (fname, _bytes) in enumerate(invoices):
            st.markdown(f"### Invoice {i+1}: {fname}")

            # Download option
            st.download_button(
                label=f"Download {fname}",
                data=_bytes,                     # your PDF bytes returned by create_invoice_pdf(...)
                file_name=f"{fname}.pdf",        # ensure it ends with .pdf
                mime="application/pdf"           # PDF MIME type
            )
            # st.download_button(
            #     f"Download {fname}",
            #     data=_bytes,
            #     file_name=fname,
            #     mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            # )

            # Email input for recipient
            c1, c2 = st.columns(2)
            with c1:
                email_to = st.text_input(
                    f"Recipient Email for {fname}",
                    key=f"email_{i}",
                    placeholder="client@example.com"
                )

            # Email body (editable, default message)
            with c2:
                body_text = st.text_area(
                    f"Email Body for {fname}",
                    value="Please find attached invoice.",
                    key=f"body_{i}",
                    height=100
                )

            col1, col2 = st.columns(2)
            with col1:
                if st.button(f"Save Draft for {fname}", key=f"draft_{i}"):
                    if email_to:
                        attachments = [(fname, _bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")]
                        draft_id = create_reply_draft_with_attachments(
                            # service=service,
                            to_email=email_to,
                            cc_list=[],
                            subject=f"Invoice - {fname}",
                            reply_text=body_text,
                            attachments_to_send=attachments
                        )
                        st.success(f"Gmail draft created for {fname}: {draft_id}")
                        with st.popover(f"Show draft text ({fname})"):
                            st.write(body_text)
                    else:
                        st.warning("Please enter a recipient email before saving draft.")

            with col2:
                if st.button(f"Send Email for {fname}", key=f"send_{i}"):
                    if email_to:
                        attachments = [(fname, _bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")]
                        try:
                            sent_id = send_mail_with_attachments(
                                email_to,
                                f"Invoice - {fname}",
                                body_text,
                                attachments
                            )
                            st.success(f"Invoice {fname} sent successfully to {email_to}. (ID: {sent_id})")
                        except Exception as e:
                            st.error(f"Failed to send invoice {fname}: {e}")
                    else:
                        st.warning("Please enter a recipient email before sending.")

        # Zip download option
        st.download_button(
            "Download All Invoices (ZIP)",
            data=files_to_zip_bytes(invoices),
            file_name="invoices.zip",
            mime="application/zip"
        )

    else:
        st.info("No invoices yet. Click 'Create Invoices'.")



#-------------------ANALYTICS PAGE-------------------
# ----------------------------
# EMPLOYEE MASTER (dummy data)
# ----------------------------
import numpy as np


# ----------------------------------------------------
# Helper to generate dummy month-level data
# ----------------------------------------------------
def generate_employee_year_data(employee_id: str, year: int):
    emp = EMPLOYEES[employee_id]

    months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]

    data = []
    for m in months:
        if m in ["Nov", "Dec"] and year==2025:
            hours = None
            revenue = None
            cost = None
            profit = None
            profit_percentage = 0.0
        else:
            hours = np.random.randint(120, 180)  
            revenue = hours * emp["hourly_rate"]
            cost = emp["monthly_salary"]
            profit = revenue - cost
            profit_percentage = round(((revenue - cost) / revenue ) * 100,2)

        data.append({
            "Month": m,
            "Hours": hours,
            "Revenue": revenue,
            "Cost": cost,
            "Profit": profit,
            "Gross Margin %": f'{profit_percentage}%',
        })

    return pd.DataFrame(data)

# ----------------------------------------------------
# EMPLOYEE DETAIL PAGE
# ----------------------------------------------------
def employee_analytics_page(employee_id: str):
    emp = EMPLOYEES[employee_id]

    st.title(f"Employee Analytics: {emp['name']}")

    # Overview
    st.subheader("Employee Information")
    st.write(f"**Employee ID:** {employee_id}")
    st.write(f"**Name:** {emp['name']}")
    st.write(f"**Role:** {emp['role']}")
    st.write(f"**Department:** {emp['department']}")
    st.write(f"**Hourly Rate:** {emp['hourly_rate']}")
    st.write(f"**Monthly Salary:** {emp['monthly_salary']}")

    # Year selection
    selected_year = st.selectbox("Select Year", YEARS, index=YEARS.index(2025))

    # Table data
    merged = generate_employee_year_data(employee_id, selected_year)

    df = merged
    display_df = df.copy()

    # Create Gross Margin column
    display_df["Gross Margin"] = display_df["Profit"].round(2)

    # Drop Profit
    display_df = display_df.drop(columns=["Profit"])
    # Reorder: move "Gross Margin" to second last
    cols = list(display_df.columns)
    cols.remove("Gross Margin")
    cols.insert(-1, "Gross Margin")

    st.dataframe(display_df[cols])

    # avg_rev = df["Revenue"].dropna().mean()
    avg_cost = df["Cost"].dropna().mean()
    avg_profit = df["Profit"].dropna().mean()

    if pd.notna(avg_cost) and pd.notna(avg_profit):
        pie_df = pd.DataFrame({
            "Category": ["Avg Cost", "Avg Gross Margin"],
            "Value": [avg_cost,avg_profit]
        })
        import plotly.express as px

        if pd.notna(avg_cost) and pd.notna(avg_profit):
            pie_df = pd.DataFrame({
                "Category": ["Cost", "Gross Margin"],
                "Value": [avg_cost,avg_profit]
            })

            fig = px.pie(
                pie_df,
                names="Category",
                values="Value",
                title="Total Cost vs Total Gross Margin Distribution"
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Insufficient revenue/cost data to draw pie chart.")
    else:
        st.info("Insufficient revenue/cost data to draw pie chart.")
    
    required_cols = ["Profit", "Cost"]
    if not all(col in merged.columns for col in required_cols):
        st.warning("Missing required columns: Gross Margin or Cost")
    else:
        df = merged.reset_index()[["index", "Profit", "Cost"]]

        # Melt for multi-line Altair chart
        melted = df.melt("index", var_name="Metric", value_name="Value")

        # Color palette
        color_scale = alt.Scale(
            domain=["Profit", "Cost"],
            range=["#4F46E5", "#22C55E"]   # Indigo + Emerald
        )

        alt_legend = alt.Legend(
            title="Metrics",
            labelExpr="datum.label == 'Profit' ? 'Gross Margin' : datum.label"
        )

        month_map = (
            "datum.value == 0 ? 'Jan' : "
            "datum.value == 1 ? 'Feb' : "
            "datum.value == 2 ? 'Mar' : "
            "datum.value == 3 ? 'Apr' : "
            "datum.value == 4 ? 'May' : "
            "datum.value == 5 ? 'Jun' : "
            "datum.value == 6 ? 'Jul' : "
            "datum.value == 7 ? 'Aug' : "
            "datum.value == 8 ? 'Sep' : "
            "datum.value == 9 ? 'Oct' : "
            "datum.value == 10 ? 'Nov' : "
            "datum.value == 11 ? 'Dec' : "
            "''"
        )

        chart = (
            alt.Chart(melted)
            .mark_line(strokeWidth=2)
            .encode(
                x=alt.X(
                    "index:Q",
                    title="Month",
                    axis=alt.Axis(labelExpr=month_map)
                ),
                y=alt.Y(
                    "Value:Q",
                    title="Value"
                ),
                color=alt.Color("Metric:N", scale=color_scale,legend=alt_legend, title="Metric"),
                tooltip=["index", "Metric", "Value"]
            )
            .properties(
                height=350,
                title="Cost vs Gross Margin"
            )
            .interactive()   # zoom + pan
        )

        st.altair_chart(chart, use_container_width=True)


# ----------------------------------------------------
# MAIN DASHBOARD TAB
# ----------------------------------------------------
with tabs[2]:
    st.subheader("Analytics Dashboard")

    merged = st.session_state.mem.get("timesheets_merged", pd.DataFrame())

    # Summary area
    if not merged.empty:
        st.markdown("### Timesheet Summary")
        total_hours = merged.get("hours_worked", pd.Series()).sum()
        unique_employees = merged.get("employee_id", pd.Series()).nunique()

        # st.write(f"**Total Hours Worked:** {total_hours}")
        st.write(f"**Employees:** {unique_employees}")

        col1, col2 = st.columns(2)
# ----------- Chart 1: Hourly Rate Distribution -----------
        with col1:
            st.markdown("#### Hourly Rate Distribution")

            if "hourly_rate" in merged.columns:
                hourly_df = merged.reset_index()[["index", "hourly_rate"]]

                hourly_chart = (
                    alt.Chart(hourly_df)
                    .mark_line(strokeWidth=2)
                    .encode(
                        x=alt.X("index:Q", title="Index"),
                        y=alt.Y("hourly_rate:Q", title="Hourly Rate"),
                        color=alt.value("#4F46E5"),  # Indie Indigo (professional)
                        tooltip=["index", "hourly_rate"]
                    )
                    .properties(height=300)
                    .interactive()
                )

                st.altair_chart(hourly_chart, use_container_width=True)
            else:
                st.info("No 'Hourly Rate' data available for distribution chart.")
            
# ----------- Chart 2: Hours Distribution -----------
        with col2:
            st.markdown("#### Hours Distribution")

            if "hours" in merged.columns:
                hours_df = merged.reset_index()[["index", "hours"]]

                hours_chart = (
                    alt.Chart(hours_df)
                    .mark_line(strokeWidth=2)
                    .encode(
                        x=alt.X("index:Q", title="Index"),
                        y=alt.Y("hours:Q", title="Hours Worked"),
                        color=alt.value("#22C55E"),  # Emerald green (professional)
                        tooltip=["index", "hours"]
                    )
                    .properties(height=300)
                    .interactive()
                )

                st.altair_chart(hours_chart, use_container_width=True)
            else:
                st.info("No 'Hours' data available for distribution chart.")

    # else:
    #     st.info("No timesheet data available for analytics. Please ingest timesheets first.")

        st.markdown("---")
        st.markdown("## Employee List")

        # Employee list UI
        for emp_id, info in EMPLOYEES.items():
            if st.button(f"{info['name']} ({emp_id})"):
                st.session_state.selected_employee = emp_id

        # Navigate to employee detail view
        if "selected_employee" in st.session_state:
            st.markdown("---")
            employee_analytics_page(st.session_state.selected_employee)

with tabs[3]:
    st.subheader("Reconciliations Dashboard")
    st.write("Upload an Invoice and a Purchase Order to perform automated reconciliation using AI.")

    # --- File Upload Section ---
    col1, col2 = st.columns(2)

    with col1:
        invoice_file = st.file_uploader(
            "📄 Upload Invoice Document", 
            type=["pdf", "docx", "txt"]
        )

    with col2:
        po_file = st.file_uploader(
            "🧾 Upload Purchase Order Document", 
            type=["pdf", "docx", "txt"]
        )

    st.markdown("---")

    # --- Run Reconciliation ---
    if st.button("🔍 Run Reconciliation"):
        if not invoice_file or not po_file:
            st.error("Please upload BOTH the Invoice and Purchase Order to continue.")
        else:
            with st.spinner("Performing reconciliation using AI..."):
                try:
                    from agents.reconciliation_agent import run_reconciliation_agent
                    import pandas as pd

                    invoice_bytes = invoice_file.read()
                    po_bytes = po_file.read()

                # --- Call your agent ---
                    result = run_reconciliation_agent(invoice_bytes, po_bytes)

                    st.success("Reconciliation Completed!")

                # ---------------------------------------------------------
                # 🔎 SUMMARY
                # ---------------------------------------------------------
                    st.markdown("## 🔎 Reconciliation Summary")
                    st.write(result.get("summary", "No summary returned."))

                # ---------------------------------------------------------
                # 💰 BUDGET ANALYSIS
                # ---------------------------------------------------------
                    st.markdown("## 💰 Budget Utilization Analysis")

                    budget = result.get("budget_analysis", {})

                    if budget:
                        col1, col2, col3, col4 = st.columns(4)
                    
                        po_total = budget.get("po_total_amount", 0)
                        invoice_total = budget.get("invoice_total_amount", 0)
                        budget_used_percentage = budget.get("budget_used_percentage", 0)
                        remaining_budget = budget.get("remaining_budget_amount", 0)

                        col1.metric("PO Total Amount", f"₹{po_total:,.2f}")
                        col2.metric("Invoice Total Amount", f"₹{invoice_total:,.2f}")
                        col3.metric("Budget Used (%)", f"{budget_used_percentage:,.2f}%")
                        col4.metric("Remaining Budget", f"₹{remaining_budget:,.2f}")

                        st.markdown("<br><br>", unsafe_allow_html=True)

                        chart_col1, chart_col2 = st.columns(2)

                        used = budget.get("budget_used_percentage", 0)
                        remaining = 100 - used

                    
                        pie_fig = go.Figure(
                            data=[go.Pie(
                                labels=["Used", "Remaining"],
                                values=[used, remaining],
                                hole=0.45,
                                marker=dict(colors=["#636EFA", "#A7B1D5"]),  # subtle professional palette
                                textinfo="label+percent"
                            )]
                        )

                        pie_fig.update_layout(
                            title_text="Budget Utilization Breakdown",
                            showlegend=False,
                            margin=dict(l=0, r=0, t=30, b=0),
                            height=300
                        )

                        chart_col1.plotly_chart(pie_fig, use_container_width=True)

                        # -------------------------------------
                        # MINI BAR CHART — PO vs Invoice Amount
                        # -------------------------------------
                        po_amt = budget.get("po_total_amount", 0)
                        invoice_amt = budget.get("invoice_total_amount", 0)

                        bar_fig = go.Figure(
                            data=[
                                go.Bar(
                                    name="PO Total",
                                    x=[po_amt],
                                    y=["Amount"],
                                    orientation='h',
                                    marker=dict(color="#EF553B")  # different subtle professional color
                                ),
                                go.Bar(
                                    name="Invoice Total",
                                    x=[invoice_amt],
                                    y=["Amount"],
                                    orientation='h',
                                    marker=dict(color="#F4A261")
                                )
                            ]
                        )

                        bar_fig.update_layout(
                            title_text="PO vs Invoice Comparison",
                            barmode='group',
                            showlegend=True,
                            margin=dict(l=0, r=0, t=30, b=0),
                            height=300
                        )

                        chart_col2.plotly_chart(bar_fig, use_container_width=True)

                    else:
                        st.info("Budget insights not available.")

                    st.markdown("<br><br>", unsafe_allow_html=True)
                    # ---------------------------------------------------------
                    # 📦 LINE ITEM ANALYSIS
                    # ---------------------------------------------------------
                    st.markdown("## 📦 Line Item Variance Analysis")

                    line_items = result.get("line_item_analysis", [])

                    # Ensure it is always a list
                    if isinstance(line_items, dict):
                        line_items = [line_items]

                    if line_items:
                        df_items = pd.DataFrame(line_items)
                        df_items.index = df_items.index + 1
                        df_items.index.name = "S.No"
                        st.table(df_items)
                    else:
                        st.info("No line item analysis available.")
    
                    # ---------------------------------------------------------
                    # 🛡 COMPLIANCE CHECKS
                    # ---------------------------------------------------------
                    st.markdown("## 🛡 Compliance Checks")
    
                    compliance = result.get("compliance_checks", {})
                    if compliance:
                        st.json(compliance)
                    else:
                        st.info("No compliance data available.")
    
                    # ---------------------------------------------------------
                    # ⚠️ MISMATCHES / ANOMALIES
                    # ---------------------------------------------------------
                    st.markdown("## ⚠️ Anomalies / Mismatches")
    
                    mismatches = result.get("mismatches", [])
    
                    if mismatches:
                        df = pd.DataFrame(mismatches)
                        df.index = df.index + 1
                        df.index.name = "S.No"
                        st.table(df)
                    else:
                        st.success("No mismatches found!")
    
                    # ---------------------------------------------------------
                    # 📊 ANALYTICS
                    # ---------------------------------------------------------
                    st.markdown("## 📊 Analytics Overview")
    
                    analytics = result.get("analytics", {})
    
                    if analytics:
                        st.json(analytics)
                    else:
                        st.info("Analytics data not available.")
    
                except Exception as e:
                    st.error(f"An error occurred: {e}")
