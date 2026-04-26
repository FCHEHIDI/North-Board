"""Reporting API endpoints — P&L, balance sheet, tax remittance, CSV/XLSX export."""
import csv
import io
import logging
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.rbac import Role, require_role
from app.core.db.session import get_db
from app.core.db.tenant import get_tenant_id
from app.modules.reporting.schemas import (
    BalanceSheet,
    ProfitAndLoss,
    TaxRemittanceSummary,
)
from app.modules.reporting.service import ReportingService

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_service(
    db: AsyncSession = Depends(get_db),
    tenant_id: str = Depends(get_tenant_id),
) -> ReportingService:
    return ReportingService(db=db, tenant_id=tenant_id)


# ── P&L ───────────────────────────────────────────────────────────────────────

@router.get(
    "/pl",
    response_model=ProfitAndLoss,
    summary="Compte de résultats (P&L)",
    description=(
        "Génère le compte de résultats pour la période spécifiée. "
        "Revenus = factures AR réalisées (hors taxes). "
        "Charges = factures AP réalisées (hors taxes)."
    ),
)
async def get_profit_and_loss(
    start_date: Annotated[date, Query(description="Début de période (YYYY-MM-DD)")],
    end_date: Annotated[date, Query(description="Fin de période (YYYY-MM-DD)")],
    svc: ReportingService = Depends(_get_service),
    _: None = Depends(require_role(Role.VIEWER)),
) -> ProfitAndLoss:
    return await svc.get_profit_and_loss(start_date=start_date, end_date=end_date)


@router.get(
    "/pl/export",
    summary="Export P&L (CSV ou XLSX)",
    responses={
        200: {
            "content": {
                "text/csv": {},
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {},
            }
        }
    },
)
async def export_profit_and_loss(
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
    fmt: Annotated[str, Query(pattern="^(csv|xlsx)$")] = "csv",
    svc: ReportingService = Depends(_get_service),
    _: None = Depends(require_role(Role.VIEWER)),
) -> StreamingResponse:
    pl = await svc.get_profit_and_loss(start_date=start_date, end_date=end_date)

    if fmt == "csv":
        return _pl_to_csv(pl)
    return _pl_to_xlsx(pl)


# ── Balance sheet ─────────────────────────────────────────────────────────────

@router.get(
    "/balance-sheet",
    response_model=BalanceSheet,
    summary="Bilan simplifié",
)
async def get_balance_sheet(
    as_of_date: Annotated[date, Query(description="Date de référence du bilan")],
    svc: ReportingService = Depends(_get_service),
    _: None = Depends(require_role(Role.VIEWER)),
) -> BalanceSheet:
    return await svc.get_balance_sheet(as_of_date=as_of_date)


# ── Tax remittance ────────────────────────────────────────────────────────────

@router.get(
    "/tax-remittance",
    response_model=TaxRemittanceSummary,
    summary="Récapitulatif de remise de taxes (GST/QST/HST)",
    description=(
        "Calcule les taxes collectées sur les ventes (AR) et les crédits de taxes "
        "sur intrants (AP) pour produire le montant net à remettre à l'ARC / Revenu Québec."
    ),
)
async def get_tax_remittance(
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
    svc: ReportingService = Depends(_get_service),
    _: None = Depends(require_role(Role.VIEWER)),
) -> TaxRemittanceSummary:
    return await svc.get_tax_remittance(start_date=start_date, end_date=end_date)


@router.get(
    "/tax-remittance/export",
    summary="Export remise de taxes (CSV)",
)
async def export_tax_remittance(
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
    svc: ReportingService = Depends(_get_service),
    _: None = Depends(require_role(Role.VIEWER)),
) -> StreamingResponse:
    report = await svc.get_tax_remittance(start_date=start_date, end_date=end_date)
    return _tax_to_csv(report)


# ── Export helpers ────────────────────────────────────────────────────────────

def _pl_to_csv(pl: ProfitAndLoss) -> StreamingResponse:
    """Serialize a P&L to CSV bytes."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow(["NorthLedger — Compte de résultats"])
    writer.writerow([f"Période: {pl.period.start_date} → {pl.period.end_date}"])
    writer.writerow([f"Devises: {pl.currency}"])
    writer.writerow([])
    writer.writerow(["Section", "Poste", "Montant"])

    for line in pl.revenue_lines:
        writer.writerow(["Produits", line.label, str(line.amount)])
    writer.writerow(["", "Total produits", str(pl.total_revenue)])
    writer.writerow([])

    for line in pl.expense_lines:
        writer.writerow(["Charges", line.label, str(line.amount)])
    writer.writerow(["", "Total charges", str(pl.total_expenses)])
    writer.writerow([])

    writer.writerow(["", "EBITDA", str(pl.ebitda)])
    writer.writerow(["", "Résultat net", str(pl.net_income)])
    writer.writerow(["", "Marge nette (%)", str(pl.net_margin_pct or "N/A")])
    writer.writerow([])

    writer.writerow(["Taxes", "TPS collectée", str(pl.gst_collected)])
    writer.writerow(["Taxes", "TVQ collectée", str(pl.qst_collected)])
    writer.writerow(["Taxes", "TVH collectée", str(pl.hst_collected)])
    writer.writerow(["Taxes", "TPS payée (ITR)", str(pl.gst_paid)])
    writer.writerow(["Taxes", "TVQ payée (RTI)", str(pl.qst_paid)])
    writer.writerow(["Taxes", "TVH payée (ITR)", str(pl.hst_paid)])
    writer.writerow(["Taxes", "TPS nette à remettre", str(pl.net_gst)])
    writer.writerow(["Taxes", "TVQ nette à remettre", str(pl.net_qst)])
    writer.writerow(["Taxes", "TVH nette à remettre", str(pl.net_hst)])

    buf.seek(0)
    filename = f"pl_{pl.period.start_date}_{pl.period.end_date}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _pl_to_xlsx(pl: ProfitAndLoss) -> StreamingResponse:
    """Serialize a P&L to XLSX bytes using openpyxl if available."""
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        # Fall back to CSV if openpyxl not installed
        return _pl_to_csv(pl)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "P&L"  # type: ignore[union-attr]

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1E3A5F")
    total_font = Font(bold=True)

    # Title
    ws["A1"] = "NorthLedger — Compte de résultats"  # type: ignore[index]
    ws["A1"].font = Font(bold=True, size=14)  # type: ignore[index]
    ws["A2"] = f"Période : {pl.period.start_date} → {pl.period.end_date}"  # type: ignore[index]
    ws["A3"] = f"Devise : {pl.currency}"  # type: ignore[index]

    row = 5
    # Headers
    for col, header in enumerate(["Section", "Poste", "Montant"], start=1):
        cell = ws.cell(row=row, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
    row += 1

    for line in pl.revenue_lines:
        ws.cell(row=row, column=1, value="Produits")
        ws.cell(row=row, column=2, value=line.label)
        ws.cell(row=row, column=3, value=float(line.amount))
        row += 1
    ws.cell(row=row, column=2, value="Total produits").font = total_font
    ws.cell(row=row, column=3, value=float(pl.total_revenue)).font = total_font
    row += 2

    for line in pl.expense_lines:
        ws.cell(row=row, column=1, value="Charges")
        ws.cell(row=row, column=2, value=line.label)
        ws.cell(row=row, column=3, value=float(line.amount))
        row += 1
    ws.cell(row=row, column=2, value="Total charges").font = total_font
    ws.cell(row=row, column=3, value=float(pl.total_expenses)).font = total_font
    row += 2

    for label, value in [
        ("EBITDA", float(pl.ebitda)),
        ("Résultat net", float(pl.net_income)),
    ]:
        ws.cell(row=row, column=2, value=label).font = total_font
        ws.cell(row=row, column=3, value=value).font = total_font
        row += 1

    # Column widths
    ws.column_dimensions[get_column_letter(1)].width = 18
    ws.column_dimensions[get_column_letter(2)].width = 36
    ws.column_dimensions[get_column_letter(3)].width = 16

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"pl_{pl.period.start_date}_{pl.period.end_date}.xlsx"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _tax_to_csv(report: TaxRemittanceSummary) -> StreamingResponse:
    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow(["NorthLedger — Remise de taxes (ARC / Revenu Québec)"])
    writer.writerow([f"Période: {report.period.start_date} → {report.period.end_date}"])
    writer.writerow([])
    writer.writerow(["Taxe", "Type", "Montant"])
    writer.writerow(["TPS", "Collectée sur ventes", str(report.gst_on_sales)])
    writer.writerow(["TPS", "ITR (intrants)", str(report.gst_itc)])
    writer.writerow(["TPS", "Net à remettre", str(report.gst_net_owing)])
    writer.writerow([])
    writer.writerow(["TVQ", "Collectée sur ventes", str(report.qst_on_sales)])
    writer.writerow(["TVQ", "RTI (intrants)", str(report.qst_itc)])
    writer.writerow(["TVQ", "Net à remettre", str(report.qst_net_owing)])
    writer.writerow([])
    writer.writerow(["TVH", "Collectée sur ventes", str(report.hst_on_sales)])
    writer.writerow(["TVH", "ITR (intrants)", str(report.hst_itc)])
    writer.writerow(["TVH", "Net à remettre", str(report.hst_net_owing)])
    writer.writerow([])
    writer.writerow(["", "TOTAL NET DÛ", str(report.total_owing)])

    buf.seek(0)
    filename = f"taxes_{report.period.start_date}_{report.period.end_date}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
