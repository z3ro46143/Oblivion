import os
import json
import shutil
import subprocess
import threading
from datetime import datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import psutil
import tkinter as tk
import ttkbootstrap as ttk
from ttkbootstrap import Window
from ttkbootstrap.constants import *
from tkinter import ttk as tkcore
from tkinter import messagebox

# -----------------------------
# Settings helpers and defaults
# -----------------------------
SETTINGS_PATH = "C:/ITSEC/Script/settings.json"
os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)

DEFAULT_SETTINGS = {
    "backup_directory": "C:/Backups",
    "logs_directory": "C:/Logs",
    # This should point to the drive you want to use for system images
    "system_image_directory": "D:/SystemImages",
}

def load_settings(path: str) -> dict:
    if os.path.exists(path):
        try:
            with open(path, "r") as f:
                s = json.load(f)
                return {
                    "backup_directory": s.get("backup_directory", DEFAULT_SETTINGS["backup_directory"]),
                    "logs_directory": s.get("logs_directory", DEFAULT_SETTINGS["logs_directory"]),
                    "system_image_directory": s.get("system_image_directory", DEFAULT_SETTINGS["system_image_directory"]),
                }
        except Exception:
            return DEFAULT_SETTINGS.copy()
    return DEFAULT_SETTINGS.copy()

def save_settings(path: str, settings: dict) -> None:
    with open(path, "w") as f:
        json.dump(settings, f, indent=4)

settings = load_settings(SETTINGS_PATH)
backup_directory = settings["backup_directory"]
logs_directory = settings["logs_directory"]
system_image_directory = settings["system_image_directory"]

# -----------------------------
# App setup and common utilities
# -----------------------------
app = Window(themename="darkly")
app.title("Oblivion")
app.geometry("800x400")
app.resizable(False, False)

style = ttk.Style()
style.configure("Centered.TCombobox", justify="center")

ttk.Label(app, text="Oblivion", font=("Segoe UI", 24, "bold"), bootstyle="primary").pack(pady=(20, 5))
ttk.Label(app, text="Made by Mandingo Mike", font=("Segoe UI", 10), bootstyle="secondary").pack(pady=(0, 10))

dropdown_frame = ttk.Frame(app)
dropdown_frame.pack(pady=10)

# -----------------------------
# Console (thread-safe appends)
# -----------------------------
console_frame = ttk.Frame(app)
console_frame.pack(fill="both", expand=True, padx=20, pady=(10, 20))

console = ttk.Text(console_frame, height=10, wrap="word")
console.pack(fill="both", expand=True)
console.insert("end", "Pending...\n")
console.config(state="disabled")

def append_console(messages):
    if not messages:
        return

    def _append():
        console.config(state="normal")
        console.insert("end", "".join(messages))
        console.see("end")
        console.config(state="disabled")

    app.after(0, _append)

def run_in_background(target, *args, **kwargs):
    t = threading.Thread(target=target, args=args, kwargs=kwargs, daemon=True)
    t.start()
    return t

# -----------------------------
# Thread-safe helpers
# -----------------------------
executor = ThreadPoolExecutor(max_workers=4)

def ask_yes_no_ui_thread(title, message):
    """Thread-safe yes/no dialog. Returns a bool."""
    result = {"value": None}

    def _ask():
        result["value"] = messagebox.askyesno(title=title, message=message)

    app.after(0, _ask)

    while result["value"] is None:
        app.update()

    return result["value"]

def rmtree_and_recreate(path: Path):
    """Delete a directory and recreate it asynchronously to keep UI responsive."""
    def _worker():
        try:
            if path.exists():
                shutil.rmtree(path, ignore_errors=True)
            path.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

    executor.submit(_worker)

def load_json_safe(raw):
    """Safely parse PowerShell JSON output that may contain extra noise."""
    if not raw:
        return {}

    raw = raw.strip()

    start_brace = raw.find("{") if "{" in raw else None
    start_bracket = raw.find("[") if "[" in raw else None

    starts = [i for i in [start_brace, start_bracket] if i is not None]
    if not starts:
        return {}

    start = min(starts)
    json_part = raw[start:]

    try:
        return json.loads(json_part)
    except json.JSONDecodeError:
        return {}

# -----------------------------
# Audit section
# -----------------------------
audit_frame = ttk.Frame(dropdown_frame)
audit_frame.grid(row=0, column=0, padx=20)

ttk.Label(audit_frame, text="Audit:", font=("Segoe UI", 10)).pack(anchor="center")

AUDIT_FILE_PATH = r"C:\ITSEC"

def open_audit_file():
    try:
        os.startfile(AUDIT_FILE_PATH)
        append_console([f"Opened: {AUDIT_FILE_PATH}\n"])
    except Exception as e:
        append_console([f"Failed to open path: {e}\n"])

audit_controls = ttk.Frame(audit_frame)
audit_controls.pack()

audit_icon_btn = ttk.Button(
    audit_controls,
    text="📂",
    width=3,
    bootstyle="secondary",
    command=open_audit_file
)
audit_icon_btn.pack(side="left", padx=(0, 5))

audit_dropdown = ttk.Combobox(
    audit_controls,
    values=[option.title() for option in ["save logs", "backup logs", "user review"]],
    bootstyle="warning",
    style="Centered.TCombobox",
    width=20
)
audit_dropdown.pack(side="left")
audit_dropdown.set("Select Audit")

def save_logs_task():
    msgs = ["Executing audit: Save Logs\n"]
    try:
        os.makedirs(logs_directory, exist_ok=True)
        date_stamp = datetime.now().strftime("%m%d")
        logs = {
            "Application": f"{date_stamp}AppLogs.evtx",
            "Security": f"{date_stamp}SecLogs.evtx",
            "System": f"{date_stamp}SysLogs.evtx",
        }

        for log_name, filename in logs.items():
            path = os.path.join(logs_directory, filename)
            try:
                subprocess.run(["wevtutil", "epl", log_name, path], check=True, capture_output=True)
                msgs.append(f"Saved {log_name} to {path}\n")
            except subprocess.CalledProcessError as e:
                msgs.append(f"Failed to save {log_name} log: {e}\n")

        try:
            os.startfile(logs_directory)
            msgs.append(f"Opened log directory: {logs_directory}\n")
        except Exception as e:
            msgs.append(f"Failed to open log directory: {e}\n")

        append_console(msgs)

        answer = ask_yes_no_ui_thread(
            "Clear Event Logs",
            "Event logs have been saved.\n\nWould you like to clear the logs?"
        )
        if answer:
            clear_msgs = ["Clearing event logs...\n"]
            for log_name in ["Application", "Security", "System"]:
                try:
                    subprocess.run(["wevtutil", "cl", log_name], check=True, capture_output=True)
                    clear_msgs.append(f"Cleared {log_name} log.\n")
                except subprocess.CalledProcessError as e:
                    clear_msgs.append(f"Failed to clear {log_name}: {e}\n")
            append_console(clear_msgs)
        else:
            append_console(["Event logs were not cleared.\n"])

    except Exception as e:
        append_console([f"Unexpected error during log save: {e}\n"])

from tkinter import filedialog

def backup_logs_task():
    msgs = ["Executing audit: Backup Logs\n"]

    # Ask user to choose a folder
    selected_folder = filedialog.askdirectory(
        title="Select Folder to Back Up"
    )

    if not selected_folder:
        append_console(["Backup canceled: No folder selected.\n"])
        return

    try:
        os.makedirs(backup_directory, exist_ok=True)

        src = Path(selected_folder)
        dst = Path(backup_directory)

        if src.exists() and src.is_dir():
            target = dst / src.name
            shutil.copytree(src, target, dirs_exist_ok=True)
            msgs.append(f"Backed up files from {selected_folder} to {target}\n")
        else:
            msgs.append(f"Selected folder not found or invalid: {selected_folder}\n")

    except Exception as e:
        msgs.append(f"Failed to back up logs: {e}\n")

    append_console(msgs)

def user_review_task():
    msgs = ["Executing audit: User Review\n"]
    try:
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                (
                    "Get-LocalUser | Select-Object Name, FullName, Enabled, "
                    "@{Name='LastLogon';Expression={$_.LastLogon.ToString('g')}}, "
                    "@{Name='PasswordLastSet';Expression={$_.PasswordLastSet.ToString('g')}} | ConvertTo-Json"
                ),
            ],
            capture_output=True,
            text=True,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )

        users = load_json_safe(result.stdout)
        if isinstance(users, dict):
            users = [users]

        def show_users_table(data):
            table_win = ttk.Toplevel(app)
            table_win.title("User Review")
            table_win.geometry("800x400")
            table_win.resizable(True, True)

            container = ttk.Frame(table_win, padding=10)
            container.pack(fill="both", expand=True)

            ttk.Label(
                container,
                text="Local User Accounts",
                font=("Segoe UI", 14, "bold"),
                bootstyle="primary"
            ).pack(pady=(0, 10))

            table_frame = ttk.Frame(container)
            table_frame.pack(fill="both", expand=True)

            y_scroll = ttk.Scrollbar(table_frame, orient="vertical")
            y_scroll.pack(side="right", fill="y")

            x_scroll = ttk.Scrollbar(table_frame, orient="horizontal")
            x_scroll.pack(side="bottom", fill="x")

            columns = ("Name", "FullName", "Enabled", "LastLogon", "PasswordLastSet")

            tree = ttk.Treeview(
                table_frame,
                columns=columns,
                show="headings",
                bootstyle="dark",
                yscrollcommand=y_scroll.set,
                xscrollcommand=x_scroll.set
            )

            y_scroll.config(command=tree.yview)
            x_scroll.config(command=tree.xview)

            col_widths = {
                "Name": 150,
                "FullName": 200,
                "Enabled": 80,
                "LastLogon": 150,
                "PasswordLastSet": 150,
            }

            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=col_widths[col], anchor="center")

            for i, user in enumerate(data):
                values = (
                    user.get("Name", ""),
                    user.get("FullName", ""),
                    user.get("Enabled", ""),
                    user.get("LastLogon", ""),
                    user.get("PasswordLastSet", ""),
                )
                tag = "evenrow" if i % 2 == 0 else "oddrow"
                tree.insert("", "end", values=values, tags=(tag,))

            # Use ttkbootstrap's native dark theme colors
            tree.tag_configure("evenrow", background=style.colors.dark)
            tree.tag_configure("oddrow", background=style.colors.secondary)

            tree.pack(fill="both", expand=True)

        app.after(0, show_users_table, users)
        msgs.append("User review retrieved.\n")
    except subprocess.CalledProcessError as e:
        msgs.append(f"Failed to retrieve user review: {e}\n")

    append_console(msgs)

def execute_audit():
    selection = audit_dropdown.get().lower()
    actions = {
        "save logs": save_logs_task,
        "backup logs": backup_logs_task,
        "user review": user_review_task,
    }
    task = actions.get(selection)
    if task is None:
        append_console([f"Executing audit: {selection}\n", "Audit option not implemented yet.\n"])
        return
    run_in_background(task)

ttk.Button(audit_frame, text="Execute", bootstyle="warning-outline", command=execute_audit).pack(pady=5)

# -----------------------------
# Compliance section
# -----------------------------
compliance_frame = ttk.Frame(dropdown_frame)
compliance_frame.grid(row=0, column=1, padx=20)

ttk.Label(compliance_frame, text="Compliance:", font=("Segoe UI", 10)).pack(anchor="center")

compliance_dropdown = ttk.Combobox(
    compliance_frame,
    values=[option.title() for option in [
        "bitlocker status check",
        "microsoft defender check",
        "patch status",
        "group policy status",
        "installed software inventory",
    ]],
    bootstyle="info",
    style="Centered.TCombobox",
    width=30
)
compliance_dropdown.pack()
compliance_dropdown.set("Select Compliance")


# -----------------------------
# BitLocker Status
# -----------------------------
def bitlocker_status_task():
    msgs = ["Executing compliance check: Bitlocker Status Check\n"]
    try:
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-BitLockerVolume | Select-Object MountPoint, VolumeStatus, ProtectionStatus | ConvertTo-Json",
            ],
            capture_output=True,
            text=True,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )

        volumes = load_json_safe(result.stdout)
        if isinstance(volumes, dict):
            volumes = [volumes]

        protection_map = {0: "No", 1: "Yes"}
        status_map = {
            0: "Fully Decrypted",
            1: "Fully Encrypted",
            2: "Encryption In Progress",
            3: "Decryption In Progress",
            4: "Encryption Paused",
            5: "Decryption Paused",
        }

        for vol in volumes:
            mount = vol.get("MountPoint", "Unknown")
            status = status_map.get(vol.get("VolumeStatus"), "Unknown")
            protection = protection_map.get(vol.get("ProtectionStatus"), "Unknown")
            msgs.append(f"Drive {mount}: Encrypted = {protection}, Status = {status}\n")

    except Exception as e:
        msgs.append(f"Failed to retrieve BitLocker status: {e}\n")

    append_console(msgs)


# -----------------------------
# Microsoft Defender Update Status
# -----------------------------
def defender_update_task():
    msgs = ["Executing compliance check: Microsoft Defender Check\n"]
    try:
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-MpComputerStatus | Select-Object "
                "@{Name='LastUpdate';Expression={$_.AntivirusSignatureLastUpdated.ToString('g')}} | ConvertTo-Json",
            ],
            capture_output=True,
            text=True,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )

        data = load_json_safe(result.stdout)
        if isinstance(data, list) and data:
            data = data[0]

        msgs.append(f"Microsoft Defender last updated: {data.get('LastUpdate', 'Unknown')}\n")

    except Exception as e:
        msgs.append(f"Failed to retrieve Microsoft Defender update status: {e}\n")

    append_console(msgs)


# -----------------------------
# Patch Status (Windows Version)
# -----------------------------
def patch_status_task():
    msgs = ["Executing compliance check: Windows Version\n"]
    try:
        pwsh64 = os.path.join(
            os.environ.get("SystemRoot", r"C:\Windows"),
            r"Sysnative\WindowsPowerShell\v1.0\powershell.exe"
        )
        pwsh = pwsh64 if os.path.exists(pwsh64) else "powershell"

        ps_script = r"""
$cv = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'

$edition = (Get-ItemProperty -Path $cv -Name 'EditionID' -ErrorAction SilentlyContinue).EditionID
$build   = (Get-ItemProperty -Path $cv -Name 'CurrentBuild' -ErrorAction SilentlyContinue).CurrentBuild
$ubr     = (Get-ItemProperty -Path $cv -Name 'UBR' -ErrorAction SilentlyContinue).UBR
$disp    = (Get-ItemProperty -Path $cv -Name 'DisplayVersion' -ErrorAction SilentlyContinue).DisplayVersion

if ([int]$build -ge 22000) {
    $product = "Windows 11 $edition"
}
else {
    $product = "Windows 10 $edition"
}

$fullBuild = if ($build -and $ubr -ne $null) { "$build.$ubr" } else { $build }

[PSCustomObject]@{
    WindowsProductName = $product
    WindowsVersion     = $disp
    OsBuildNumber      = $fullBuild
} | ConvertTo-Json
"""

        result = subprocess.run(
            [pwsh, "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )

        data = load_json_safe(result.stdout)
        if isinstance(data, list) and data:
            data = data[0]

        msgs.append(f"Product: {data.get('WindowsProductName', 'Unknown')}\n")
        msgs.append(f"Version: {data.get('WindowsVersion', 'Unknown')}\n")
        msgs.append(f"Build: {data.get('OsBuildNumber', 'Unknown')}\n")

    except Exception as e:
        msgs.append(f"Failed to retrieve Windows version: {e}\n")

    append_console(msgs)


# -----------------------------
# Group Policy Status
# -----------------------------
def group_policy_status_task():
    append_console(["Executing compliance check: Group Policy Status\n"])

    try:
        result = subprocess.run(
            ["gpresult", "/r"],
            capture_output=True,
            text=True,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        output = result.stdout
    except Exception as e:
        append_console([f"Failed to run gpresult: {e}\n"])
        return

    computer_gpos, user_gpos, errors = [], [], []
    mode = None

    for line in output.splitlines():
        stripped = line.strip()

        if "Applied Group Policy Objects" in stripped and "Computer" in stripped:
            mode = "computer"
            continue
        if "Applied Group Policy Objects" in stripped and "User" in stripped:
            mode = "user"
            continue

        if mode == "computer" and stripped and not stripped.startswith("-----"):
            computer_gpos.append(stripped)
        elif mode == "user" and stripped and not stripped.startswith("-----"):
            user_gpos.append(stripped)

        if "error" in stripped.lower() or "warning" in stripped.lower():
            errors.append(stripped)

    # Build UI window
    win = ttk.Toplevel(app)
    win.title("Group Policy Status")
    win.geometry("900x600")
    win.resizable(True, True)

    container = ttk.Frame(win, padding=10)
    container.pack(fill="both", expand=True)

    ttk.Label(container, text="Group Policy Status", font=("Segoe UI", 16, "bold"), bootstyle="primary").pack(pady=(0, 10))

    # Computer GPOs
    ttk.Label(container, text="Applied Computer GPOs", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    comp_tree = ttk.Treeview(container, columns=("GPO",), show="headings", height=5, bootstyle="dark")
    comp_tree.heading("GPO", text="GPO Name")
    comp_tree.column("GPO", width=400, anchor="w")
    for gpo in computer_gpos:
        comp_tree.insert("", "end", values=(gpo,))
    comp_tree.pack(fill="x", pady=5)

    # User GPOs
    ttk.Label(container, text="Applied User GPOs", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(10, 0))
    user_tree = ttk.Treeview(container, columns=("GPO",), show="headings", height=5, bootstyle="dark")
    user_tree.heading("GPO", text="GPO Name")
    user_tree.column("GPO", width=400, anchor="w")
    for gpo in user_gpos:
        user_tree.insert("", "end", values=(gpo,))
    user_tree.pack(fill="x", pady=5)

    # Errors
    ttk.Label(container, text="Errors / Warnings", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(10, 0))
    err_box = ttk.Text(container, height=4, wrap="word")
    err_box.insert("end", "\n".join(errors) if errors else "No errors detected.\n")
    err_box.config(state="disabled")
    err_box.pack(fill="x")

    # Raw output
    ttk.Label(container, text="Raw gpresult Output", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(10, 0))
    raw_text = ttk.Text(container, wrap="none")
    raw_text.insert("end", output)
    raw_text.config(state="disabled")
    raw_text.pack(fill="both", expand=True)


# -----------------------------
# Installed Software Inventory
# -----------------------------
def installed_software_inventory_task():
    append_console(["Executing compliance check: Installed Software Inventory\n"])

    ps_command = r"""
$paths = @(
  'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
  'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
)

Get-ItemProperty -Path $paths |
Where-Object { $_.DisplayName -ne $null } |
Select-Object DisplayName, DisplayVersion, Publisher |
Sort-Object DisplayName |
ConvertTo-Json -Depth 4
"""

    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_command],
            capture_output=True,
            text=True,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )

        data = load_json_safe(result.stdout)
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list):
            data = []

    except Exception as e:
        append_console([f"Failed to retrieve installed software: {e}\n"])
        return

    # Build UI window (MAIN THREAD ONLY)
    win = ttk.Toplevel(app)
    win.title("Installed Software Inventory")
    win.geometry("900x600")
    win.resizable(True, True)

    container = ttk.Frame(win, padding=10)
    container.pack(fill="both", expand=True)

    ttk.Label(container, text="Installed Software Inventory", font=("Segoe UI", 16, "bold"), bootstyle="primary").pack(pady=(0, 10))

    # Table
    table_frame = ttk.Frame(container)
    table_frame.pack(fill="both", expand=True)

    y_scroll = ttk.Scrollbar(table_frame, orient="vertical")
    y_scroll.pack(side="right", fill="y")

    x_scroll = ttk.Scrollbar(table_frame, orient="horizontal")
    x_scroll.pack(side="bottom", fill="x")

    columns = ("Name", "Version", "Publisher")

    tree = ttk.Treeview(
        table_frame,
        columns=columns,
        show="headings",
        bootstyle="dark",
        yscrollcommand=y_scroll.set,
        xscrollcommand=x_scroll.set
    )

    y_scroll.config(command=tree.yview)
    x_scroll.config(command=tree.xview)

    # Sorting
    sort_state = {"column": None, "descending": False}

    def sort_by(col_index):
        col_id = columns[col_index]
        items = list(tree.get_children())
        data_list = []

        for item_id in items:
            values = tree.item(item_id, "values")
            val = values[col_index] if col_index < len(values) else ""
            data_list.append((val.lower(), item_id))

        if sort_state["column"] == col_id:
            sort_state["descending"] = not sort_state["descending"]
        else:
            sort_state["column"] = col_id
            sort_state["descending"] = False

        data_list.sort(reverse=sort_state["descending"], key=lambda x: x[0])

        for index, (_, item_id) in enumerate(data_list):
            tree.move(item_id, "", index)

    for idx, col in enumerate(columns):
        tree.heading(col, text=col, command=lambda i=idx: sort_by(i))
        tree.column(col, width=250, anchor="w")

    # Populate table
    def populate_table(items):
        tree.delete(*tree.get_children())
        for i, item in enumerate(items):
            values = (
                item.get("DisplayName", ""),
                item.get("DisplayVersion", ""),
                item.get("Publisher", ""),
            )
            tag = "evenrow" if i % 2 == 0 else "oddrow"
            tree.insert("", "end", values=values, tags=(tag,))

    populate_table(data)

    tree.tag_configure("evenrow", background=style.colors.dark)
    tree.tag_configure("oddrow", background=style.colors.secondary)

    tree.pack(fill="both", expand=True)

    # Live search
    search_var = tk.StringVar()

    def filter_table(*args):
        query = search_var.get().lower()
        filtered = [
            item for item in data
            if query in item.get("DisplayName", "").lower()
            or query in item.get("DisplayVersion", "").lower()
            or query in item.get("Publisher", "").lower()
        ]
        populate_table(filtered)

    search_var.trace_add("write", filter_table)

    # Export CSV
    def export_csv():
        from tkinter import filedialog
        file_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv")],
            title="Save Installed Software List"
        )
        if not file_path:
            return

        try:
            import csv
            with open(file_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(columns)
                for row in tree.get_children():
                    writer.writerow(tree.item(row)["values"])
            append_console([f"Exported software list to: {file_path}\n"])
        except Exception as e:
            append_console([f"Failed to export CSV: {e}\n"])

    ttk.Button(container, text="Export to CSV", bootstyle="info", command=export_csv).pack(pady=10)


# -----------------------------
# Execute Compliance
# -----------------------------
def execute_compliance():
    selection = compliance_dropdown.get().lower()

    if selection == "bitlocker status check":
        run_in_background(bitlocker_status_task)
    elif selection == "microsoft defender check":
        run_in_background(defender_update_task)
    elif selection == "patch status":
        run_in_background(patch_status_task)
    elif selection == "group policy status":
        run_in_background(group_policy_status_task)
    elif selection == "installed software inventory":
        app.after(0, installed_software_inventory_task)
    else:
        append_console([f"Executing compliance check: {selection}\n", "Compliance option not implemented yet.\n"])

ttk.Button(
    compliance_frame,
    text="Execute",
    bootstyle="info-outline",
    command=execute_compliance
).pack(pady=5)

# -----------------------------
# Tools section
# -----------------------------
tools_frame = ttk.Frame(dropdown_frame)
tools_frame.grid(row=0, column=2, padx=20)

ttk.Label(tools_frame, text="Tools:", font=("Segoe UI", 10)).pack(anchor="center")

tools_dropdown = ttk.Combobox(
    tools_frame,
    values=[option.title() for option in [
        "clean machine",
        "system file check",
        "defragment",
        "antivirus scan",
        "create system image",
        "system resource usage",
    ]],
    bootstyle="success",
    style="Centered.TCombobox",
    width=25
)
tools_dropdown.pack()
tools_dropdown.set("Select Tool")

# -----------------------------
# CLEAN MACHINE
# -----------------------------
def clean_machine_task():
    confirm = ask_yes_no_ui_thread(
        "Confirm Cleanup",
        (
            "This will delete temporary files, clear the recycle bin, "
            "Windows update cache, Windows Error Reporting, Prefetch, and browser cache. "
            "It will also clear old Windows Update Backups, orphaned .NET assemblies, "
            "and disable unnecessary startup apps.\n\n"
            "Do you want to continue?"
        )
    )

    if not confirm:
        append_console(["Cleanup canceled by user.\n"])
        return

    msgs = ["Executing tool: Clean Machine\n", "Cleanup started...\n"]

    # TEMP DIRECTORIES
    temp_dirs = []
    if os.environ.get("TEMP"):
        temp_dirs.append(Path(os.environ["TEMP"]))
    temp_dirs.append(Path("C:/Windows/Temp"))

    for temp_dir in temp_dirs:
        try:
            if temp_dir.exists():
                rmtree_and_recreate(temp_dir)
                msgs.append(f"Cleared temp directory: {temp_dir}\n")
        except Exception as e:
            msgs.append(f"Failed to clear temp directory {temp_dir}: {e}\n")

    # RECYCLE BIN
    try:
        subprocess.run(["powershell", "-Command", "Clear-RecycleBin -Force"], check=True, capture_output=True)
        msgs.append("Recycle Bin cleared.\n")
    except Exception as e:
        msgs.append(f"Failed to clear Recycle Bin: {e}\n")

    # WINDOWS UPDATE CACHE
    update_cache = Path("C:/Windows/SoftwareDistribution/Download")
    try:
        if update_cache.exists():
            rmtree_and_recreate(update_cache)
            msgs.append("Windows Update cache cleared.\n")
    except Exception as e:
        msgs.append(f"Failed to clear update cache: {e}\n")

    # BROWSER CACHES
    browser_cache_paths = [
        Path(os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data\Default\Cache")),
        Path(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\User Data\Default\Cache")),
        Path(os.path.expandvars(r"%APPDATA%\Mozilla\Firefox\Profiles")),
    ]
    for path in browser_cache_paths:
        try:
            if path.exists():
                rmtree_and_recreate(path)
                msgs.append(f"Cleared browser cache at: {path}\n")
        except Exception as e:
            msgs.append(f"Failed to clear browser cache at {path}: {e}\n")

    # WINDOWS ERROR REPORTING
    wer_paths = [
        Path(r"C:\ProgramData\Microsoft\Windows\WER\ReportArchive"),
        Path(r"C:\ProgramData\Microsoft\Windows\WER\ReportQueue"),
        Path(r"C:\ProgramData\Microsoft\Windows\WER\Temp"),
    ]
    for path in wer_paths:
        try:
            if path.exists():
                rmtree_and_recreate(path)
                msgs.append(f"Cleared Windows Error Reporting at: {path}\n")
        except Exception as e:
            msgs.append(f"Failed to clear WER path {path}: {e}\n")

    # PREFETCH
    prefetch_path = Path(r"C:\Windows\Prefetch")
    try:
        if prefetch_path.exists():
            rmtree_and_recreate(prefetch_path)
            msgs.append("Cleared Prefetch folder.\n")
    except Exception as e:
        msgs.append(f"Failed to clear Prefetch: {e}\n")

    # DELIVERY OPTIMIZATION
    delivery_opt_path = Path(r"C:\Windows\SoftwareDistribution\DeliveryOptimization")
    try:
        if delivery_opt_path.exists():
            rmtree_and_recreate(delivery_opt_path)
            msgs.append("Cleared Delivery Optimization cache.\n")
    except Exception as e:
        msgs.append(f"Failed to clear Delivery Optimization cache: {e}\n")

    # DATASTORE
    datastore_path = Path(r"C:\Windows\SoftwareDistribution\DataStore")
    try:
        if datastore_path.exists():
            rmtree_and_recreate(datastore_path)
            msgs.append("Cleared Windows Update DataStore.\n")
    except Exception as e:
        msgs.append(f"Failed to clear DataStore: {e}\n")

    # POST REBOOT EVENT CACHE
    postreboot_path = Path(r"C:\Windows\SoftwareDistribution\PostRebootEventCache")
    try:
        if postreboot_path.exists():
            rmtree_and_recreate(postreboot_path)
            msgs.append("Cleared PostRebootEventCache.\n")
    except Exception as e:
        msgs.append(f"Failed to clear PostRebootEventCache: {e}\n")

    # WINSXS BACKUP
    winsxs_backup = Path(r"C:\Windows\WinSxS\Backup")
    try:
        if winsxs_backup.exists():
            rmtree_and_recreate(winsxs_backup)
            msgs.append("Cleared WinSxS Backup folder.\n")
    except Exception as e:
        msgs.append(f"Failed to clear WinSxS Backup: {e}\n")

    # .NET TEMP
    dotnet_temp = Path(r"C:\Windows\Microsoft.NET\assembly\temp")
    try:
        if dotnet_temp.exists():
            rmtree_and_recreate(dotnet_temp)
            msgs.append("Cleared .NET assembly temp folder.\n")
    except Exception as e:
        msgs.append(f"Failed to clear .NET assembly temp: {e}\n")

    msgs.append("Cleanup completed.\n")
    append_console(msgs)


# -----------------------------
# SYSTEM FILE CHECK
# -----------------------------
def system_file_check_task():
    msgs = ["Executing tool: System File Check\n", "Launching System File Checker...\n"]
    try:
        subprocess.Popen(["cmd.exe", "/c", "start", "cmd", "/k", "sfc /scannow"])
    except Exception as e:
        msgs.append(f"Failed to launch System File Checker: {e}\n")
    append_console(msgs)


# -----------------------------
# DEFRAGMENT
# -----------------------------
def defragment_task():
    msgs = ["Executing tool: Defragment\n", "Preparing to run defragmentation...\n"]

    def open_defrag_dialog():
        win = ttk.Toplevel(app)
        win.title("Select Drive")
        win.geometry("300x150")
        win.resizable(False, False)

        ttk.Label(win, text="Enter drive letter (e.g., C):").pack(pady=10)
        entry = ttk.Entry(win, width=10, justify="center")
        entry.pack()

        def run_defrag():
            drive = entry.get().strip().upper()
            if not drive or len(drive) != 1 or not drive.isalpha():
                messagebox.showerror("Invalid Input", "Please enter a valid drive letter.")
                return
            if not os.path.exists(f"{drive}:/"):
                messagebox.showerror("Invalid Drive", f"Drive {drive}: not found.")
                return

            win.destroy()
            append_console([f"Launching defrag on {drive}:\n"])
            try:
                subprocess.Popen(["cmd.exe", "/c", "start", f"defrag {drive}:"])
            except Exception as e:
                append_console([f"Failed to launch defrag: {e}\n"])

        ttk.Button(win, text="Run Defrag", bootstyle="success", command=run_defrag).pack(pady=20)

    app.after(0, open_defrag_dialog)
    append_console(msgs)


# -----------------------------
# ANTIVIRUS SCAN
# -----------------------------
def antivirus_scan_task():
    scan_choice = {"value": None}

    def choose_scan_type():
        win = ttk.Toplevel(app)
        win.title("Antivirus Scan")
        win.geometry("350x180")
        win.resizable(False, False)

        ttk.Label(win, text="Choose scan type:", font=("Segoe UI", 11, "bold")).pack(pady=20)

        frame = ttk.Frame(win)
        frame.pack()

        def set_choice(val):
            scan_choice["value"] = val
            win.destroy()

        ttk.Button(frame, text="Quick", bootstyle="success", width=10,
                   command=lambda: set_choice("Quick")).pack(side="left", padx=10)

        ttk.Button(frame, text="Full", bootstyle="warning", width=10,
                   command=lambda: set_choice("Full")).pack(side="left", padx=10)

        ttk.Button(win, text="Cancel", bootstyle="secondary",
                   command=lambda: set_choice(None)).pack(pady=10)

    app.after(0, choose_scan_type)

    while scan_choice["value"] is None:
        app.update()

    if scan_choice["value"] is None:
        append_console(["Antivirus scan canceled.\n"])
        return

    scan_type = scan_choice["value"]
    append_console([f"Starting {scan_type} scan...\n"])

    progress_win = {"win": None}

    def show_progress():
        win = ttk.Toplevel(app)
        win.title("Scanning...")
        win.geometry("350x120")
        win.resizable(False, False)

        ttk.Label(win, text=f"{scan_type} Scan in Progress...", font=("Segoe UI", 11, "bold")).pack(pady=10)

        pb = ttk.Progressbar(win, mode="indeterminate", bootstyle="info-striped")
        pb.pack(fill="x", padx=20, pady=10)
        pb.start(15)

        progress_win["win"] = win

    app.after(0, show_progress)

    while progress_win["win"] is None:
        app.update()

    try:
        ps_cmd = "Start-MpScan -ScanType QuickScan" if scan_type == "Quick" else "Start-MpScan -ScanType FullScan"

        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )

        append_console([f"{scan_type} scan completed.\n"])

    except Exception as e:
        append_console([f"Antivirus scan failed: {e}\n"])

    if progress_win["win"]:
        progress_win["win"].destroy()

    try:
        subprocess.Popen(["cmd", "/c", "start", "windowsdefender://threat"])
        append_console(["Opened Windows Security.\n"])
    except Exception as e:
        append_console([f"Failed to open Windows Security: {e}\n"])


# -----------------------------
# CREATE SYSTEM IMAGE
# -----------------------------
def create_system_image_task():
    global system_image_directory

    confirm = ask_yes_no_ui_thread(
        "Create System Image",
        (
            "This will create a system image using wbAdmin.\n\n"
            "Requirements:\n"
            " - Must be run as Administrator\n"
            " - Backup target must NOT be the system drive\n"
            " - Target drive must have enough free space\n\n"
            "Continue?"
        )
    )

    if not confirm:
        append_console(["System image creation canceled.\n"])
        return

    msgs = ["Executing tool: Create System Image\n"]

    try:
        target_path = Path(system_image_directory)
        backup_drive = target_path.drive.rstrip("\\/")

        system_drive = os.environ.get("SystemDrive", "C:").rstrip("\\/")
        if backup_drive.upper() == system_drive.upper():
            msgs.append("Backup target cannot be the system drive.\n")
            append_console(msgs)
            return

        target_path.mkdir(parents=True, exist_ok=True)
        msgs.append(f"System image directory verified: {target_path}\n")
        append_console(msgs)

        append_console([f"Starting wbAdmin backup to {backup_drive}...\n"])

        result = subprocess.run(
            [
                "wbAdmin", "start", "backup",
                f"-backupTarget:{backup_drive}",
                "-include:C:",
                "-allCritical",
                "-quiet",
            ],
            capture_output=True,
            text=True,
            check=True,
        )

        if result.stdout:
            append_console([result.stdout + "\n"])
        if result.stderr:
            append_console(["wbAdmin reported:\n", result.stderr + "\n"])

        append_console([
            "System image backup completed.\n",
            f"Backup stored on drive {backup_drive}.\n"
        ])

    except Exception as e:
        append_console([f"System image backup failed: {e}\n"])


# -----------------------------
# SYSTEM RESOURCE USAGE
# -----------------------------
def system_resource_usage_task():
    append_console(["Executing tool: System Resource Usage\n"])

    win = ttk.Toplevel(app)
    win.title("System Resource Usage")
    win.geometry("400x260")
    win.resizable(False, False)

    container = ttk.Frame(win, padding=15)
    container.pack(fill="both", expand=True)

    ttk.Label(container, text="System Resource Usage", font=("Segoe UI", 14, "bold")).pack(pady=(0, 10))

    # CPU
    cpu_frame = ttk.Frame(container)
    cpu_frame.pack(fill="x", pady=5)
    ttk.Label(cpu_frame, text="CPU Usage", font=("Segoe UI", 10, "bold")).pack(anchor="w")
    cpu_value = ttk.Label(cpu_frame, text="0%")
    cpu_value.pack(anchor="e")
    cpu_bar = ttk.Progressbar(cpu_frame, maximum=100, bootstyle="info-striped")
    cpu_bar.pack(fill="x")

    # Memory
    mem_frame = ttk.Frame(container)
    mem_frame.pack(fill="x", pady=5)
    ttk.Label(mem_frame, text="Memory Usage", font=("Segoe UI", 10, "bold")).pack(anchor="w")
    mem_value = ttk.Label(mem_frame, text="0%")
    mem_value.pack(anchor="e")
    mem_bar = ttk.Progressbar(mem_frame, maximum=100, bootstyle="warning-striped")
    mem_bar.pack(fill="x")

    # Disk
    disk_frame = ttk.Frame(container)
    disk_frame.pack(fill="x", pady=5)
    ttk.Label(disk_frame, text="Disk Usage (System Drive)", font=("Segoe UI", 10, "bold")).pack(anchor="w")
    disk_value = ttk.Label(disk_frame, text="0%")
    disk_value.pack(anchor="e")
    disk_bar = ttk.Progressbar(disk_frame, maximum=100, bootstyle="danger-striped")
    disk_bar.pack(fill="x")

    running = {"value": True}

    def on_close():
        running["value"] = False
        win.destroy()

    win.protocol("WM_DELETE_WINDOW", on_close)

    def update_stats():
        if not running["value"]:
            return

        try:
            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory().percent
            disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:")).percent

            cpu_bar["value"] = cpu
            mem_bar["value"] = mem
            disk_bar["value"] = disk

            cpu_value.config(text=f"{cpu:.0f}%")
            mem_value.config(text=f"{mem:.0f}%")
            disk_value.config(text=f"{disk:.0f}%")

        except Exception as e:
            append_console([f"Error updating resource usage: {e}\n"])
            running["value"] = False
            return

        win.after(1000, update_stats)

    update_stats()

# -----------------------------
# SNAKE GAME (with high score + restart)
# -----------------------------
def snake_game_task():
    import json
    import random

    # High score file
    SCORE_FILE = "snake_highscore.json"

    # Load high score
    def load_high_score():
        if os.path.exists(SCORE_FILE):
            try:
                with open(SCORE_FILE, "r") as f:
                    return json.load(f).get("high_score", 0)
            except:
                return 0
        return 0

    # Save high score
    def save_high_score(score):
        with open(SCORE_FILE, "w") as f:
            json.dump({"high_score": score}, f)

    high_score = load_high_score()

    # Create game window
    game_win = ttk.Toplevel(app)
    game_win.title("Snake Game")
    game_win.geometry("420x560")
    game_win.resizable(False, False)

    canvas = tk.Canvas(game_win, width=400, height=400, bg="black")
    canvas.pack(pady=10)

    score_label = ttk.Label(game_win, text=f"Score: 0", font=("Segoe UI", 12, "bold"))
    score_label.pack()

    high_score_label = ttk.Label(game_win, text=f"High Score: {high_score}", font=("Segoe UI", 12))
    high_score_label.pack()

    # -----------------------------
    # Restart button (full width + visible text)
    # -----------------------------
    restart_btn = ttk.Button(game_win, text="Restart", bootstyle="info")
    restart_btn.pack(fill="x", padx=20, pady=10) 


    # Game state
    snake = []
    direction = "Right"
    food = None
    score = 0
    running = {"value": True}

    def start_game():
        nonlocal snake, direction, food, score
        snake = [(100, 100), (90, 100), (80, 100)]
        direction = "Right"
        score = 0
        score_label.config(text="Score: 0")
        running["value"] = True
        food = place_food()
        draw()
        move()

    def place_food():
        x = random.randint(0, 19) * 20
        y = random.randint(0, 19) * 20
        return (x, y)

    def draw():
        canvas.delete("all")

        # Draw snake
        for x, y in snake:
            canvas.create_rectangle(x, y, x + 20, y + 20, fill="green")

        # Draw food
        fx, fy = food
        canvas.create_oval(fx, fy, fx + 20, fy + 20, fill="red")

    def move():
        nonlocal food, score, high_score

        if not running["value"]:
            return

        head_x, head_y = snake[0]

        if direction == "Up":
            head_y -= 20
        elif direction == "Down":
            head_y += 20
        elif direction == "Left":
            head_x -= 20
        elif direction == "Right":
            head_x += 20

        new_head = (head_x, head_y)

        # Wall collision
        if head_x < 0 or head_x >= 400 or head_y < 0 or head_y >= 400:
            game_over()
            return

        # Self collision
        if new_head in snake:
            game_over()
            return

        snake.insert(0, new_head)

        # Eat food
        if new_head == food:
            score += 1
            score_label.config(text=f"Score: {score}")

            # Update high score
            if score > high_score:
                high_score = score
                high_score_label.config(text=f"High Score: {high_score}")
                save_high_score(high_score)

            food = place_food()
        else:
            snake.pop()

        draw()
        game_win.after(120, move)

    def game_over():
        running["value"] = False
        canvas.create_text(
            200, 200,
            text="GAME OVER",
            fill="white",
            font=("Segoe UI", 24, "bold")
        )

    def change_direction(event):
        nonlocal direction
        key = event.keysym

        if key == "Up" and direction != "Down":
            direction = "Up"
        elif key == "Down" and direction != "Up":
            direction = "Down"
        elif key == "Left" and direction != "Right":
            direction = "Left"
        elif key == "Right" and direction != "Left":
            direction = "Right"

    restart_btn.config(command=start_game)
    game_win.bind("<KeyPress>", change_direction)

    start_game()


# -----------------------------
# RUN TOOL
# -----------------------------
def run_tool(selection: str):
    actions = {
        "clean machine": clean_machine_task,
        "system file check": system_file_check_task,
        "defragment": defragment_task,
        "antivirus scan": antivirus_scan_task,
        "create system image": create_system_image_task,
        "system resource usage": system_resource_usage_task,
    }

    task = actions.get(selection)
    if not task:
        append_console([f"Tool not implemented: {selection}\n"])
        return

    # Tools that must run in background threads
    if task in (
        clean_machine_task,
        antivirus_scan_task,
        create_system_image_task,
        system_file_check_task,
        system_resource_usage_task,
    ):
        run_in_background(task)
    else:
        task()


# -----------------------------
# EXECUTE TOOL BUTTON
# -----------------------------
def execute_tool():
    selection = tools_dropdown.get().lower()
    run_tool(selection)

ttk.Button(tools_frame, text="Execute", bootstyle="success-outline", command=execute_tool).pack(pady=5)

# -----------------------------
# Settings popup
# -----------------------------
def open_settings():
    global backup_directory, logs_directory, system_image_directory

    settings_win = ttk.Toplevel(app)
    settings_win.title("Settings")
    settings_win.geometry("600x420")
    settings_win.resizable(False, False)

    container = ttk.Frame(settings_win, padding=20)
    container.pack(fill="both", expand=True)

    # -----------------------------
    # PATHS SECTION
    # -----------------------------
    ttk.Label(container, text="Paths", font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(0, 10))

    paths_frame = ttk.Frame(container)
    paths_frame.pack(fill="x", pady=(0, 20))

    # Backup Directory
    ttk.Label(paths_frame, text="Backup Directory:", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w", pady=5)
    backup_entry = ttk.Entry(paths_frame, width=50)
    backup_entry.grid(row=0, column=1, padx=10)
    backup_entry.insert(0, backup_directory)

    # Logs Directory
    ttk.Label(paths_frame, text="Logs Directory:", font=("Segoe UI", 10, "bold")).grid(row=1, column=0, sticky="w", pady=5)
    logs_entry = ttk.Entry(paths_frame, width=50)
    logs_entry.grid(row=1, column=1, padx=10)
    logs_entry.insert(0, logs_directory)

    # System Image Directory
    ttk.Label(paths_frame, text="System Image Directory:", font=("Segoe UI", 10, "bold")).grid(row=2, column=0, sticky="w", pady=5)
    image_entry = ttk.Entry(paths_frame, width=50)
    image_entry.grid(row=2, column=1, padx=10)
    image_entry.insert(0, system_image_directory)

    # -----------------------------
    # APPEARANCE SECTION
    # -----------------------------
    ttk.Label(container, text="Appearance", font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(10, 10))

    appearance_frame = ttk.Frame(container)
    appearance_frame.pack(fill="x", pady=(0, 20))

    ttk.Label(appearance_frame, text="Theme:", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w")

    theme_map = {theme.title(): theme for theme in ttk.Style().theme_names()}
    display_names = list(theme_map.keys())

    theme_selector = ttk.Combobox(
        appearance_frame,
        values=display_names,
        bootstyle="info",
        style="Centered.TCombobox",
        width=30
    )
    theme_selector.grid(row=0, column=1, padx=10)
    theme_selector.set(app.style.theme.name.title())

    # -----------------------------
    # SAVE BUTTON
    # -----------------------------
    def save_path():
        global backup_directory, logs_directory, system_image_directory

        new_backup = backup_entry.get()
        new_logs = logs_entry.get()
        new_image = image_entry.get()
        selected_theme_display = theme_selector.get()
        selected_theme = theme_map.get(selected_theme_display)

        changed = (
            new_backup != backup_directory or
            new_logs != logs_directory or
            new_image != system_image_directory or
            selected_theme != app.style.theme.name
        )

        if changed:
            backup_directory = new_backup
            logs_directory = new_logs
            system_image_directory = new_image

            save_settings(
                SETTINGS_PATH,
                {
                    "backup_directory": backup_directory,
                    "logs_directory": logs_directory,
                    "system_image_directory": system_image_directory,
                }
            )

            if selected_theme:
                app.style.theme_use(selected_theme)

            append_console([
                f"Backup directory set to: {backup_directory}\n",
                f"Logs directory set to: {logs_directory}\n",
                f"System image directory set to: {system_image_directory}\n",
                f"Theme changed to: {selected_theme_display}\n"
            ])

        settings_win.destroy()

    ttk.Button(settings_win, text="Save", bootstyle="success", width=15, command=save_path).pack(pady=10)


# Settings icon button
settings_btn = ttk.Button(app, text="⚙️", width=3, bootstyle="secondary")
settings_btn.place(x=10, y=10)

# Open settings
settings_btn.bind("<Button-1>", lambda e: open_settings())

# Snake Game button
snake_btn = ttk.Button(app, text="🎮", width=1.5, bootstyle="secondary")
snake_btn.place(relx=0.98, y=10, anchor="ne")

snake_btn.bind("<Button-1>", lambda e: snake_game_task())

# -----------------------------
# Run the app
# -----------------------------
app.mainloop()