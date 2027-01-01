"""Single source of truth for all Custom Fields added to existing DocTypes."""

CUSTOM_FIELDS = {
    # ------------------------------------------------------------------
    # Project — Event Details tab (visible only when department == Events - EMC)
    # ------------------------------------------------------------------
    "Project": [
        # Closing: Status is the delivered work, these two add the money (commercial/services/closing.py)
        {
            "fieldname": "ep_closing_status",
            "fieldtype": "Select",
            "label": "Closing Status",
            "options": "\nSettling\nReady to close\nClosed",
            "insert_after": "status",
            "read_only": 1,
            "no_copy": 1,
            "in_standard_filter": 1,
        },
        {
            "fieldname": "ep_closing_progress",
            "fieldtype": "Data",
            "label": "Closing Checks",
            "insert_after": "ep_closing_status",
            "read_only": 1,
            "no_copy": 1,
            "depends_on": "ep_closing_progress",
        },
        {
            "fieldname": "ep_event_details_tab",
            "fieldtype": "Tab Break",
            "label": "Event Details",
            "insert_after": "notes",
            "depends_on": "eval:doc.department && doc.department.toLowerCase().includes('event')",
        },
        {
            "fieldname": "ep_schedule_status",
            "fieldtype": "Select",
            "label": "Schedule Status",
            "options": "Scheduled\nIn Progress\nOn Hold\nComplete\nCancelled",
            "default": "Scheduled",
            "insert_after": "ep_event_details_tab",
        },
        {
            "fieldname": "ep_location",
            "fieldtype": "Data",
            "label": "Location",
            "insert_after": "ep_schedule_status",
        },
        {
            "fieldname": "ep_schedule_title",
            "fieldtype": "Data",
            "label": "Schedule Title",
            "insert_after": "ep_location",
        },
        {
            "fieldname": "ep_schedule_on",
            "fieldtype": "Check",
            "label": "Schedule On",
            "insert_after": "ep_schedule_status",
        },
        {
            "fieldname": "ep_schedule_sent_at",
            "fieldtype": "Datetime",
            "label": "Schedule Sent At",
            "read_only": 1,
            "no_copy": 1,
            "insert_after": "ep_schedule_on",
        },
        {
            "fieldname": "ep_schedule_sent_hash",
            "fieldtype": "Data",
            "label": "Schedule Sent Fingerprint",
            "read_only": 1,
            "hidden": 1,
            "no_copy": 1,
            "insert_after": "ep_schedule_sent_at",
        },
        {
            "fieldname": "ep_time_sec",
            "fieldtype": "Section Break",
            "label": "EMC Time Schedule",
            "insert_after": "ep_location",
        },
        {
            "fieldname": "ep_time_schedule",
            "fieldtype": "Table",
            "label": "EMC Time Schedule",
            "options": "EMC Time Schedule",
            "insert_after": "ep_time_sec",
        },
        {
            "fieldname": "ep_schedule_layout",
            "fieldtype": "Small Text",
            "label": "Schedule Columns and Days",
            "hidden": 1,
            "read_only": 1,
            "insert_after": "ep_time_schedule",
        },
        {
            "fieldname": "ep_equip_sec",
            "fieldtype": "Section Break",
            "label": "EMC Equipment Schedule",
            "insert_after": "ep_schedule_layout",
        },
        {
            "fieldname": "ep_equipment_schedule",
            "fieldtype": "Table",
            "label": "EMC Equipment Schedule",
            "options": "EMC Equipment Schedule",
            "insert_after": "ep_equip_sec",
        },
        # ---- Additional Remarks ----
        {
            "fieldname": "ep_note_sec",
            "fieldtype": "Section Break",
            "label": "Note",
            "collapsible": 1,
            "insert_after": "ep_location",
        },
        {
            "fieldname": "ep_additional_remarks",
            # Markdown. Frappe does not let a Text Editor field become a Markdown Editor field.
            "fieldtype": "Code",
            "options": "Markdown",
            "label": "Additional Remarks",
            "insert_after": "ep_note_sec",
        },
        # ---- Planner v2 ----
        {
            "fieldname": "ep_key",
            "fieldtype": "Data",
            "label": "Planner Key",
            "insert_after": "project_name",
            "unique": 1,
            "no_copy": 1,
            "description": "Prefix of work item IDs in the planner, e.g. EVT for EVT-12.",
        },
        {
            "fieldname": "ep_next_sequence",
            "fieldtype": "Int",
            "label": "Last Work Item Number",
            "insert_after": "ep_key",
            "read_only": 1,
            "hidden": 1,
            "no_copy": 1,
        },
        {
            "fieldname": "ep_access",
            "fieldtype": "Table",
            "label": "Job Access",
            "options": "EMC Planner Job Access",
            "insert_after": "ep_parts",
            "description": "Who may open this job when they use the restricted Planner Department role.",
        },
        {
            "fieldname": "ep_parts",
            "fieldtype": "JSON",
            "label": "Planner Parts",
            "insert_after": "ep_next_sequence",
            "read_only": 1,
            "hidden": 1,
            "no_copy": 1,
            "description": "Parts this project uses (brief, tech BOMs, lists). Empty: not set up in the planner yet.",
        },
        {
            "fieldname": "ep_sidebar",
            "fieldtype": "JSON",
            "label": "Planner Sidebar",
            "insert_after": "ep_parts",
            "read_only": 1,
            "hidden": 1,
            "no_copy": 1,
            "description": "Sidebar order and the shared views hidden from this project.",
        },
        {
            "fieldname": "ep_template",
            "fieldtype": "Link",
            "options": "EMC Planner Template",
            "label": "Made From Template",
            "insert_after": "ep_sidebar",
            "read_only": 1,
            "hidden": 1,
            "no_copy": 1,
            "description": "The planner template this project was made from. Its reset goes back to that layout.",
        },
        {
            "fieldname": "ep_types",
            "fieldtype": "JSON",
            "label": "Planner Work Item Types",
            "insert_after": "ep_template",
            "read_only": 1,
            "hidden": 1,
            "description": "Work item types offered in this project. Empty: all types.",
        },
        {
            "fieldname": "ep_notify_text",
            "fieldtype": "Long Text",
            "label": "Team Notification Text",
            "insert_after": "ep_additional_remarks",
            "read_only": 1,
            "no_copy": 1,
            "description": "At-a-glance summary sent to n8n (Discord/Telegram): status, dates, schedule, tech BOM and the planner link.",
        },
        {
            "fieldname": "ep_notify_html",
            "fieldtype": "Long Text",
            "label": "Team Notification (HTML)",
            "insert_after": "ep_notify_text",
            "read_only": 1,
            "no_copy": 1,
            "description": "The same alert as ep_notify_text, in Telegram-safe HTML for the Telegram webhook.",
        },
        {
            "fieldname": "ep_notify_html",
            "fieldtype": "Long Text",
            "label": "Team Notification (HTML)",
            "insert_after": "ep_notify_text",
            "read_only": 1,
            "no_copy": 1,
            "description": "The same alert as ep_notify_text, in Telegram-safe HTML for the Telegram webhook.",
        },
    ],
    # ------------------------------------------------------------------
    # Task — Action Category + sort order for SPA drag-reorder
    # ------------------------------------------------------------------
    "Task": [
        {
            "fieldname": "ep_action_category",
            "fieldtype": "Link",
            "options": "EMC Action Category",
            "label": "EMC Action Category",
            "insert_after": "subject",
        },
        {
            "fieldname": "ep_sort_order",
            "fieldtype": "Int",
            "label": "EP Sort Order",
            "insert_after": "ep_action_category",
            "hidden": 1,
            "default": "0",
        },
        # ---- Planner v2 ----
        {
            "fieldname": "ep_state",
            "fieldtype": "Link",
            "options": "EMC Planner State",
            "label": "State",
            "insert_after": "status",
            "in_standard_filter": 1,
            "description": "Planner state. It sets Status.",
        },
        {
            "fieldname": "ep_sequence",
            "fieldtype": "Int",
            "label": "Work Item Number",
            "insert_after": "ep_state",
            "read_only": 1,
            "no_copy": 1,
        },
    ],
    "Task Type": [
        {"fieldname": "ep_icon", "fieldtype": "Data", "label": "Planner Icon", "insert_after": "description", "description": "A Lucide icon name, e.g. flag, video, truck."},
        {"fieldname": "ep_color", "fieldtype": "Color", "label": "Planner Color", "insert_after": "ep_icon"},
        {"fieldname": "ep_is_default", "fieldtype": "Check", "label": "Default Work Item Type", "insert_after": "ep_color"},
        {
            "fieldname": "ep_page",
            "fieldtype": "Check",
            "label": "Show Its Own Page",
            "insert_after": "ep_is_default",
            "description": "Lists this type in the sidebar with a page of its own (a list with its filters, views and saved views).",
        },
        {
            "fieldname": "ep_check_clashes",
            "fieldtype": "Check",
            "label": "Warn About Double Bookings",
            "insert_after": "ep_is_default",
            "description": "Flag assignees or vehicles booked on two timed work items of this type at once, across projects.",
        },
    ],
}

# Fieldnames that belong to this app — used in before_uninstall cleanup
PROJECT_FIELDNAMES = [f["fieldname"] for f in CUSTOM_FIELDS["Project"]]
TASK_FIELDNAMES = [f["fieldname"] for f in CUSTOM_FIELDS["Task"]]
TASK_TYPE_FIELDNAMES = [f["fieldname"] for f in CUSTOM_FIELDS["Task Type"]]

# Item Group: the starting cost of a quoted item that has no cost of its own (commercial/services/cost_template.py)
CUSTOM_FIELDS.setdefault("Item Group", []).append(
    {
        "fieldname": "ep_cost_pct",
        "fieldtype": "Percent",
        "label": "Cost % of Price",
        "insert_after": "parent_item_group",
        "description": "Commercial Planner: the cost of an item with no buying price starts at this share of its quoted price. Empty: the parent group's.",
    }
)

# Department: the head who is told when a task is given to the department
CUSTOM_FIELDS.setdefault("Department", []).append(
    {
        "fieldname": "ep_department_head",
        "fieldtype": "Link",
        "label": "Department Head",
        "options": "User",
        "insert_after": "department_name",
    }
)
