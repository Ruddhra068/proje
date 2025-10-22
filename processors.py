# processors.py
import pandas as pd
import numpy as np
import logging

ALLOWED_EXTENSIONS = {'xlsx'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def norm(val):
    try:
        return str(val).strip().lower() if pd.notna(val) else ""
    except Exception:
        return ""

def process_zoho(report_path, extra_path, debug=False):
    keyColReport = "Email id"
    keyColExtra = "Email id"
    headerName = "L2 Or above manager"
    gradeNameExtra = "Employee grade"
    gradeNameReport = "Job Grade"
    managerColReport = "Manager Name"
    pasteCol = 4

    report_df = pd.read_excel(report_path)
    extra_df = pd.read_excel(extra_path)

    extra_df[keyColExtra] = extra_df[keyColExtra].map(norm)
    extra_df[gradeNameExtra] = extra_df[gradeNameExtra].map(norm)
    extra_df[headerName] = extra_df[headerName].map(norm)

    report_df[keyColReport] = report_df[keyColReport].map(norm)
    report_df[gradeNameReport] = report_df[gradeNameReport].map(norm)
    report_df[managerColReport] = report_df[managerColReport].map(norm)
    report_df["Manager Email"] = report_df["Manager Email"].map(norm)

    extra_df = extra_df.drop_duplicates(subset=[keyColExtra])
    lookup = extra_df.set_index(keyColExtra)[[headerName, gradeNameExtra]].to_dict("index")

    def resolve_chain(mgr_email):
        visited = set()
        current = norm(mgr_email)
        while current and current not in visited:
            visited.add(current)
            info = lookup.get(current)
            if not info:
                return current
            grade = info.get(gradeNameExtra, "")
            l2mgr = info.get(headerName, "")
            if grade in ["l1", "l2", "lc"]:
                return current
            if not l2mgr or l2mgr.strip().lower() == current:
                return current
            current = l2mgr.strip().lower()
        return current

    new_vals = []
    for _, row in report_df.iterrows():
        emp = row.get(keyColReport)
        if emp and emp in lookup:
            info = lookup[emp]
            grade0 = info.get(gradeNameExtra, "")
            mgr0 = info.get(headerName, "")
            result = "" if grade0 in ["l1", "l2", "lc"] else mgr0
        else:
            mgr_email = row.get("Manager Email", "")
            result = resolve_chain(mgr_email)
        new_vals.append(result if result else "")

    report_df.insert(pasteCol - 1, headerName, new_vals)

    job_grades_normalized = report_df[gradeNameReport].astype(str).str.strip().str.lower()
    clear_mask = job_grades_normalized.isin(["l1", "l2", "lc"])

    if debug:
        logging.info(f"[DEBUG] Found {clear_mask.sum()} rows with Job Grade in ['l1', 'l2', 'lc']")
        logging.info(report_df.loc[clear_mask, [gradeNameReport, headerName]].head().to_string())

    report_df.loc[clear_mask, headerName] = np.nan

    if debug:
        logging.info("[DEBUG] Sample after clearing:")
        logging.info(report_df.loc[clear_mask, [gradeNameReport, headerName]].head().to_string())

    return report_df, headerName

def process_concur(report_path, extra_path):
    keyColReport = "Email id"
    keyColExtra = "Email id"
    headerName = "L3 Or above manager"
    gradeNameExtra = "Employee grade"
    gradeNameReport = "Job Grade"
    pasteCol = 4

    report_df = pd.read_excel(report_path, sheet_name=0, engine="openpyxl")
    extra_df = pd.read_excel(extra_path, sheet_name=0, engine="openpyxl")

    report_df.columns = report_df.columns.str.strip()
    extra_df.columns = extra_df.columns.str.strip()

    required_cols_extra = [
        keyColExtra, headerName, gradeNameExtra,
        "Department", "Reporting manager", "Reporting manager mail id"
    ]
    required_cols_report = [
        keyColReport, gradeNameReport, "Department Name", "Manager Name", "Manager Email"
    ]

    for col in required_cols_extra:
        if col not in extra_df.columns:
            raise ValueError(f"Missing column '{col}' in extra file.")
    for col in required_cols_report:
        if col not in report_df.columns:
            raise ValueError(f"Missing column '{col}' in report file.")

    extra_df = extra_df.drop_duplicates(subset=[keyColExtra])
    extra_df[keyColExtra] = extra_df[keyColExtra].astype(str).str.lower().str.strip()
    report_df[keyColReport] = report_df[keyColReport].astype(str).str.lower().str.strip()

    lookup = extra_df.set_index(keyColExtra)[[headerName, gradeNameExtra]].to_dict("index")
    extra_df["_grade_clean"] = extra_df[gradeNameExtra].astype(str).str.lower().str.strip()
    extra_df["_dept_clean"] = extra_df["Department"].astype(str).str.lower().str.strip()
    extra_df["_manager_clean"] = extra_df["Reporting manager"].astype(str).str.lower().str.strip()

    new_col = []

    for idx, email in enumerate(report_df[keyColReport]):
        result = ""

        if email in lookup:
            result = lookup[email].get(headerName, "")
        else:
            job_grade = str(report_df.at[idx, gradeNameReport]).strip().lower()
            dept_name = str(report_df.at[idx, "Department Name"]).strip().lower()
            mgr_name = str(report_df.at[idx, "Manager Name"]).strip().lower()

            matches = extra_df[
                (extra_df["_grade_clean"] == job_grade) &
                (extra_df["_dept_clean"] == dept_name) &
                (extra_df["_manager_clean"] == mgr_name)
            ]

            if not matches.empty:
                if job_grade == "l6":
                    result = matches.iloc[0].get("Reporting manager mail id", "")
                else:
                    result = matches.iloc[0].get(headerName, "")
            else:
                result = report_df.at[idx, "Manager Email"] if pd.notna(report_df.at[idx, "Manager Email"]) else ""

        new_col.append(result if pd.notna(result) else "")

    report_df.insert(pasteCol - 1, headerName, new_col)
    return report_df, headerName
