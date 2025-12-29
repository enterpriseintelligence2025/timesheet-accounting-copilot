import json
import os
import re
import time
import random
from typing import Dict, List
import pandas as pd
from dotenv import load_dotenv

from utils.llm import get_aws_llm, get_azure_llm, get_google_llm
from langchain.prompts import ChatPromptTemplate
from utils.ts_parser import parse_excel_like, parse_csv_like
from utils.schemas import TimesheetRow

load_dotenv()

# Load your prompt content
with open("prompts/extract_timesheet.md", "r", encoding="utf-8") as f:
    EXTRACT_PROMPT = f.read()

# Initialize your LLM (example using AWS)
# _llm = get_aws_llm(temperature=0)
_llm = get_google_llm(temperature=0)

def _rows_to_df(rows: List[Dict]) -> pd.DataFrame:
    valid = []
    for r in rows:
        try:
            if r["task"]=="Weekly Off" or r["task"]=="Leave" or r["task"]=="Holiday":
                r["hours"]=0.0
                r["billable"]=False
            try:
                obj= TimesheetRow(**r)
            except Exception as e:
                print(f"Validation error: {e} for row: {r}")
            # print("Valid row:", obj)
            valid.append(obj.model_dump())
        except Exception:
            continue
    # print("valid rows:", valid[:100])
    if not valid:
        return pd.DataFrame(columns=list(TimesheetRow.model_fields.keys()))
    return pd.DataFrame(valid)

def extract_timesheet_rows_from_blobs(blobs: List[Dict]) -> pd.DataFrame:
    dfs = []

    for b in blobs:
        # 1) Try structured attachments first
        for (fname, file_bytes, _mt) in b.get("attachments_raw", []):
            ext = fname.lower().split('.')[-1]
            if ext == "xlsx":
                df = parse_excel_like(file_bytes)
                if not df.empty:
                    dfs.append(df)
            elif ext == "csv":
                df = parse_csv_like(file_bytes)
                if not df.empty:
                    dfs.append(df)

        # 2) Prepare combined text for LLM
        combined = f"EMAIL SUBJECT: {b.get('subject','')}\nSENDER: {b.get('sender','')}\nBODY:\n{b.get('body','')}\n\n"
        for att in b.get("attachments_text", []):
            combined += f"\n--- ATTACHMENT: {att['filename']} ---\n{att['content']}\n"

        prompt = ChatPromptTemplate.from_messages([
            ("system", EXTRACT_PROMPT),
            ("user", combined)
        ])

        # Retry logic with exponential backoff
        out = None
        last_exc = None
        for attempt in range(1, 4):
            try:
                resp = _llm.invoke(prompt.format_messages())
                out = getattr(resp, "content", None)
                # print(f"[LLM Response (raw attempt {attempt})]: {out}\n")
                break
            except Exception as e:
                last_exc = e
                print(f"[timesheet_agent] LLM invoke attempt {attempt} failed: {repr(e)}")
                time.sleep(2 ** attempt + random.random())

        if out is None:
            print(f"[timesheet_agent] LLM extraction failed after retries: {repr(last_exc)}")
            continue

        raw_out = out.strip()

        # Strip markdown fences if any
        if raw_out.startswith("```"):
            raw_out = re.sub(r"^```(?:json)?\s*", "", raw_out)
            raw_out = re.sub(r"\s*```$", "", raw_out)

        # print(f"[LLM Response (cleaned)]: {raw_out}\n")

        # Extract JSON array from response
        json_start = raw_out.find("[")
        json_end = raw_out.rfind("]")
        
        if json_start != -1:
            if json_end != -1 and json_end > json_start:
                # Complete array found
                json_candidate = raw_out[json_start:json_end + 1]
            else:
                # Truncated array - take from [ to end
                json_candidate = raw_out[json_start:]
                # print("[Warning: Truncated JSON array detected, attempting recovery]")
            # print(f"[JSON candidate preview]: {json_candidate[:500]}...\n")
        else:
            print("No JSON array found in response.")
            continue

        # Parse the JSON candidate with error handling for incomplete JSON
        try:
            rows = json.loads(json_candidate)
            # print('ROWS',rows[:500],'\n\n')
            # print(f"[Parsed JSON rows]: {rows}")
        except json.JSONDecodeError as e:
            print(f"Failed to parse JSON candidate: {e}")
            # print(f"Raw JSON content: {json_candidate[:1000]}...")
            
            # Use regex to find complete JSON objects
            object_pattern = r'\{(?:[^{}]|\{[^{}]*\})*\}'
            matches = re.findall(object_pattern, json_candidate)
            # print("matches: ", matches[:100],'\n\n')
            objects = []
            for match in matches:
                try:
                    obj = json.loads(match)
                    objects.append(obj)
                except:
                    continue
            # print("objects:", objects[:100])
            if objects:
                rows = objects
                # print(f"[Recovered {len(objects)} complete objects from malformed JSON]")
            else:
                print("Could not recover any complete objects")
                continue

        # Convert to dataframe
        # print("rows to df:", rows[:100])
        df = _rows_to_df(rows)
        if not df.empty:
            dfs.append(df)

    if not dfs:
        # Return empty DataFrame if nothing was parsed
        return pd.DataFrame(columns=list(TimesheetRow.model_fields.keys()))

    final_df = pd.concat(dfs, ignore_index=True).drop_duplicates()
    return final_df
