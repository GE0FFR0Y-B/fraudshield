"""Exports : CSV (protégé contre l'injection de formules) et PDF."""
from __future__ import annotations

import csv
import io
from datetime import datetime

_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(v):
    """Neutralise l'injection de formules (Excel/LibreOffice) dans les exports CSV."""
    if isinstance(v, str) and v.startswith(_FORMULA):
        return "'" + v
    return v


def to_csv(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        w.writerow([csv_safe(c) for c in r])
    return buf.getvalue().encode("utf-8-sig")


T = {
    "fr": {"title": "Rapport FraudShield", "generated": "Généré le", "by": "par", "period": "Période", "kpis": "Indicateurs clés",
           "transactions": "Transactions analysées", "alerts": "Alertes créées", "open": "Alertes ouvertes", "overdue": "Alertes en retard",
           "alert_rate": "Taux d'alerte", "treat": "Taux de traitement", "take": "Prise en charge moyenne (h)", "closure": "Clôture moyenne (h)",
           "levels": "Transactions par niveau de risque", "status": "Alertes par statut", "channel": "Alertes par canal", "decisions": "Décisions des analystes",
           "confirmed": "Confirmées", "not_confirmed": "Non confirmées", "fpr": "Faux positifs estimés", "model": "Modèle actif",
           "perf": "Performance sur données étiquetées", "precision": "Précision", "recall": "Rappel", "none": "n/d", "level": "Niveau", "count": "Nombre",
           "disclaimer": "Un score élevé indique un risque à examiner, pas une preuve de fraude. Toute décision requiert une validation humaine.",
           "low": "Faible", "moderate": "Modéré", "high": "Élevé", "critical": "Critique",
           "new": "Nouvelle", "assigned": "Assignée", "in_progress": "En cours", "pending": "En attente", "closed": "Clôturée"},
    "en": {"title": "FraudShield report", "generated": "Generated on", "by": "by", "period": "Period", "kpis": "Key indicators",
           "transactions": "Transactions analysed", "alerts": "Alerts created", "open": "Open alerts", "overdue": "Overdue alerts",
           "alert_rate": "Alert rate", "treat": "Treatment rate", "take": "Avg. time to take charge (h)", "closure": "Avg. time to close (h)",
           "levels": "Transactions by risk level", "status": "Alerts by status", "channel": "Alerts by channel", "decisions": "Analyst decisions",
           "confirmed": "Confirmed", "not_confirmed": "Not confirmed", "fpr": "Estimated false positives", "model": "Active model",
           "perf": "Performance on labelled data", "precision": "Precision", "recall": "Recall", "none": "n/a", "level": "Level", "count": "Count",
           "disclaimer": "A high score indicates a risk to review, not proof of fraud. Every decision requires human validation.",
           "low": "Low", "moderate": "Moderate", "high": "High", "critical": "Critical",
           "new": "New", "assigned": "Assigned", "in_progress": "In progress", "pending": "Pending", "closed": "Closed"},
}


def summary_pdf(data: dict, lang: str, user_label: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    t = T.get(lang, T["fr"])
    st = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
                            title=t["title"], author="FraudShield")
    fmt = lambda v: t["none"] if v is None else (f"{v:.1%}" if isinstance(v, float) and v <= 1 else str(v))  # noqa: E731
    p, k = data["period"], data["kpis"]
    el = [Paragraph(t["title"], st["Title"]),
          Paragraph(f"{t['period']} : {p['from']:%Y-%m-%d} → {p['to']:%Y-%m-%d}", st["Normal"]),
          Paragraph(f"{t['generated']} {datetime.utcnow():%Y-%m-%d %H:%M} UTC {t['by']} {user_label}", st["Normal"]),
          Spacer(1, 12), Paragraph(t["kpis"], st["Heading2"])]

    def table(rows, widths=None):
        tb = Table(rows, colWidths=widths, hAlign="LEFT")
        tb.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E3ECEF")),
                                ("FONTSIZE", (0, 0), (-1, -1), 9), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        return tb

    el.append(table([[t["transactions"], k["transactions"]], [t["alerts"], k["alerts"]], [t["open"], k["open_alerts"]],
                     [t["overdue"], k["overdue_alerts"]], [t["alert_rate"], fmt(k["alert_rate"])], [t["treat"], fmt(k["treatment_rate"])],
                     [t["take"], fmt(k["avg_takeover_hours"]) if k["avg_takeover_hours"] is None else k["avg_takeover_hours"]],
                     [t["closure"], fmt(k["avg_closure_hours"]) if k["avg_closure_hours"] is None else k["avg_closure_hours"]]], [9 * cm, 4 * cm]))
    el += [Spacer(1, 10), Paragraph(t["levels"], st["Heading2"]),
           table([[t["level"], t["count"]]] + [[t[l], n] for l, n in data["levels"].items()], [9 * cm, 4 * cm]),
           Spacer(1, 10), Paragraph(t["status"], st["Heading2"]),
           table([[t["level"], t["count"]]] + [[t.get(s, s), n] for s, n in data["alerts_by_status"].items() if s in t], [9 * cm, 4 * cm]),
           Spacer(1, 10), Paragraph(t["channel"], st["Heading2"]),
           table([["Canal / Channel", t["count"]]] + [[c, n] for c, n in data["alerts_by_channel"].items()] or [["-", 0]], [9 * cm, 4 * cm]),
           Spacer(1, 10), Paragraph(t["decisions"], st["Heading2"])]
    d = data["decisions"]
    el.append(table([[t["confirmed"], d["confirmed"]], [t["not_confirmed"], d["not_confirmed"]], [t["fpr"], fmt(d["false_positive_rate"])]], [9 * cm, 4 * cm]))
    live = data["model_performance"]["live"]
    am = data["model_performance"]["active_model"]
    el += [Spacer(1, 10), Paragraph(f"{t['model']} : {am['version'] if am else t['none']}", st["Heading2"])]
    if live:
        el.append(table([[t["perf"], ""], [t["precision"], fmt(live["precision"])], [t["recall"], fmt(live["recall"])], ["F1", fmt(live["f1"])],
                         ["PR-AUC", fmt(live["pr_auc"])]], [9 * cm, 4 * cm]))
    el += [Spacer(1, 16), Paragraph(f"<i>{t['disclaimer']}</i>", st["Normal"])]
    doc.build(el)
    return buf.getvalue()
