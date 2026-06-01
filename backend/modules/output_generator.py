"""
Output generator.

Creates Excel reports and JSON exports from analysis results.
"""

import json
import os
from datetime import datetime
from typing import List

from models import RepoAnalysis, FeasibilityStatus

try:
    import openpyxl
    from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.chart import BarChart, Reference

    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False


# Colour palette

NAVY        = "0F3460"
NAVY_MID    = "16213E"
NAVY_DARK   = "1A1A2E"
WHITE       = "FFFFFF"
OFF_WHITE   = "F8F9FA"
BORDER_CLR  = "CED4DA"

# Solid status colours for the Status column
STATUS_SOLID = {
    FeasibilityStatus.BUILDABLE:            "27AE60",
    FeasibilityStatus.BUILDABLE_WITH_FIXES: "E67E22",
    FeasibilityStatus.NON_BUILDABLE:        "E74C3C",
    FeasibilityStatus.ERROR:                "7F8C8D",
    FeasibilityStatus.PENDING:              "BDC3C7",
}

# Light row tints for each status
ROW_TINTS = {
    FeasibilityStatus.BUILDABLE:            "EAFAF1",
    FeasibilityStatus.BUILDABLE_WITH_FIXES: "FEF5E7",
    FeasibilityStatus.NON_BUILDABLE:        "FDEDEC",
    FeasibilityStatus.ERROR:                "F2F3F4",
    FeasibilityStatus.PENDING:              "FDFEFE",
}

STATUS_LABELS = {
    FeasibilityStatus.BUILDABLE:            "✅ Buildable",
    FeasibilityStatus.BUILDABLE_WITH_FIXES: "⚠️  Buildable with Fixes",
    FeasibilityStatus.NON_BUILDABLE:        "❌ Non-Buildable",
    FeasibilityStatus.ERROR:                "🔴 Error",
    FeasibilityStatus.PENDING:              "⏳ Pending",
}

HEADERS = [
    "Repository URL", "Owner", "Repo Name", "Status", "Score (/100)",
    "Category", "Primary Language", "Frontend", "Backend", "Database",
    "DevOps", "Build Type", "Stars", "Forks", "Last Commit",
    "Dockerfile", "README", "CI/CD", "Top Gaps",
    "Top Recommendations", "Est. Effort", "Analyzed At",
]

COL_WIDTHS = [
    44, 16, 22, 24, 11, 13, 16,
    26, 28, 22, 22, 12, 8, 8, 14,
    10, 8, 8, 46, 46, 12, 22,
]


# Helpers

def _fill(hex6: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex6)


def _font(bold=False, size=10, color=NAVY_DARK, name="Calibri") -> Font:
    return Font(name=name, bold=bold, size=size, color=color)


def _border(color=BORDER_CLR) -> Border:
    s = Side(style="thin", color=color)
    return Border(left=s, right=s, top=s, bottom=s)


def _center() -> Alignment:
    return Alignment(horizontal="center", vertical="center")


def _vcenter() -> Alignment:
    return Alignment(vertical="center")


# Row data builder

def _row_from_analysis(r: RepoAnalysis) -> List:
    return [
        r.repo_url,
        r.owner,
        r.repo_name,
        r.feasibility_status.value,
        r.feasibility_score,
        r.category,
        r.tech_stack.primary_language or "",
        ", ".join(r.tech_stack.frontend[:3]),
        ", ".join(r.tech_stack.backend[:3]),
        ", ".join(r.tech_stack.database[:2]),
        ", ".join(r.tech_stack.devops[:2]),
        r.build_type or "",
        r.stars,
        r.forks,
        (r.last_commit or "")[:10],
        "Yes" if r.has_dockerfile else "No",
        "Yes" if r.has_readme else "No",
        "Yes" if r.ci_configs else "No",
        " | ".join(r.gaps[:2]),
        " | ".join(rec.title for rec in r.recommendations[:2]),
        r.estimated_effort,
        (r.analyzed_at or "")[:19],
    ]


# Excel export

def export_excel(results: List[RepoAnalysis], output_path: str) -> str:
    if not OPENPYXL_AVAILABLE:
        raise RuntimeError("openpyxl is not installed")

    wb = openpyxl.Workbook()
    total = len(results)
    by_status = {s: sum(1 for r in results if r.feasibility_status == s)
                 for s in FeasibilityStatus}
    avg_score = round(sum(r.feasibility_score for r in results) / max(total, 1), 1)

    # Summary sheet
    ws_sum = wb.active
    ws_sum.title = "Summary"

    # Title row
    ws_sum.merge_cells("A1:G1")
    tc = ws_sum["A1"]
    tc.value = "AutoDev Intelligence — Analysis Report"
    tc.font = Font(name="Calibri", bold=True, size=16, color=WHITE)
    tc.fill = _fill(NAVY_DARK)
    tc.alignment = Alignment(horizontal="center", vertical="center")
    ws_sum.row_dimensions[1].height = 40

    # Metadata rows
    for row_i, (label, value) in enumerate([
        ("Generated",                datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")),
        ("Total Repositories",       total),
        ("Average Feasibility Score", f"{avg_score} / 100"),
    ], start=3):
        ws_sum.cell(row=row_i, column=1, value=label).font = Font(
            bold=True, color=NAVY, name="Calibri")
        ws_sum.cell(row=row_i, column=2, value=value).font = Font(
            name="Calibri", color=NAVY_DARK)

    # Status breakdown header
    for col, heading in enumerate(["Status", "Count", "%"], start=1):
        cell = ws_sum.cell(row=7, column=col, value=heading)
        cell.font = Font(bold=True, color=WHITE, name="Calibri")
        cell.fill = _fill(NAVY_MID)
        cell.alignment = _center()
        cell.border = _border()

    # Status breakdown rows
    status_order = [
        FeasibilityStatus.BUILDABLE,
        FeasibilityStatus.BUILDABLE_WITH_FIXES,
        FeasibilityStatus.NON_BUILDABLE,
        FeasibilityStatus.ERROR,
    ]
    for row_i, status in enumerate(status_order, start=8):
        count = by_status[status]
        pct   = f"{round(count / max(total, 1) * 100, 1)}%"
        tint  = ROW_TINTS[status]
        solid = STATUS_SOLID[status]

        lc = ws_sum.cell(row=row_i, column=1, value=STATUS_LABELS[status])
        lc.fill = _fill(tint); lc.border = _border()
        lc.font = Font(name="Calibri", bold=True, color=solid)

        cc = ws_sum.cell(row=row_i, column=2, value=count)
        cc.fill = _fill(tint); cc.border = _border()
        cc.font = Font(name="Calibri", bold=True, color=solid)
        cc.alignment = _center()

        pc = ws_sum.cell(row=row_i, column=3, value=pct)
        pc.fill = _fill(tint); pc.border = _border()
        pc.alignment = _center()
        pc.font = Font(name="Calibri", color=NAVY_DARK)

    # Feasibility chart
    chart = BarChart()
    chart.type  = "col"
    chart.title = "Feasibility Distribution"
    chart.y_axis.title = "Repositories"
    chart.style = 10
    chart.width = 18
    chart.height = 12
    chart.add_data(Reference(ws_sum, min_col=2, min_row=7, max_row=11),
                   titles_from_data=True)
    chart.set_categories(Reference(ws_sum, min_col=1, min_row=8, max_row=11))
    ws_sum.add_chart(chart, "E2")

    # Summary column widths
    ws_sum.column_dimensions["A"].width = 32
    ws_sum.column_dimensions["B"].width = 14
    ws_sum.column_dimensions["C"].width = 10

    # Details sheet
    ws = wb.create_sheet("Repository Details")

    # Header row
    for col_i, header in enumerate(HEADERS, 1):
        cell = ws.cell(row=1, column=col_i, value=header)
        cell.font      = Font(name="Calibri", bold=True, color=WHITE, size=10)
        cell.fill      = _fill(NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center",
                                   wrap_text=True)
        cell.border    = _border()
    ws.row_dimensions[1].height = 32

    # Data rows
    for row_i, result in enumerate(results, start=2):
        row_data = _row_from_analysis(result)
        tint  = ROW_TINTS.get(result.feasibility_status, OFF_WHITE)
        solid = STATUS_SOLID.get(result.feasibility_status, "AAAAAA")
        ws.row_dimensions[row_i].height = 20

        for col_i, value in enumerate(row_data, start=1):
            cell          = ws.cell(row=row_i, column=col_i, value=value)
            cell.border   = _border()

            # Column-specific styling

            if col_i == 1:
                # URL: add a hyperlink and blue underline
                if isinstance(value, str) and value.startswith("http"):
                    cell.hyperlink = value
                    cell.font = Font(name="Calibri", color="0563C1",
                                     underline="single", size=9)
                cell.fill      = _fill(tint)
                cell.alignment = _vcenter()

            elif col_i == 4:
                # Status: solid fill with white bold text
                cell.fill      = _fill(solid)
                cell.font      = Font(name="Calibri", bold=True,
                                      color=WHITE, size=9)
                cell.alignment = _center()

            elif col_i == 5:
                # Score: green, amber, or red depending on value
                score = value if isinstance(value, (int, float)) else 0
                if score >= 70:
                    score_hex = "27AE60"
                elif score >= 40:
                    score_hex = "E67E22"
                else:
                    score_hex = "E74C3C"
                cell.fill           = _fill(score_hex)
                cell.font           = Font(name="Calibri", bold=True,
                                           color=WHITE, size=10)
                cell.alignment      = _center()
                cell.number_format  = "0.0"

            elif col_i in (13, 14):
                # Stars and forks: right-aligned numbers
                cell.fill          = _fill(tint)
                cell.font          = _font(size=9)
                cell.alignment     = Alignment(horizontal="right",
                                               vertical="center")
                cell.number_format = "#,##0"

            elif col_i in (19, 20):
                # Gaps and recommendations: wrap text
                cell.fill      = _fill(tint)
                cell.font      = _font(size=8)
                cell.alignment = Alignment(vertical="center", wrap_text=True)

            else:
                cell.fill      = _fill(tint)
                cell.font      = _font(size=9)
                cell.alignment = _vcenter()

    # Column widths
    for i, w in enumerate(COL_WIDTHS, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}1"

    wb.save(output_path)
    return output_path


# JSON export

def export_json(results: List[RepoAnalysis], output_path: str) -> str:
    data = [r.model_dump() for r in results]
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)
    return output_path
