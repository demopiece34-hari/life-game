from __future__ import annotations
import io, json
import pandas as pd
from services.analytics_service import summarize_life

def export_csv(records):
    return pd.DataFrame(records).to_csv(index=False).encode("utf-8-sig")

def export_excel(records, settings):
    output=io.BytesIO()
    with pd.ExcelWriter(output,engine="openpyxl") as writer:
        pd.DataFrame(records).to_excel(writer,index=False,sheet_name="Life Data")
        pd.DataFrame([{"key":k,"value":json.dumps(v,ensure_ascii=False)} for k,v in settings.items()]).to_excel(
            writer,index=False,sheet_name="Configuration")
    return output.getvalue()

def export_json(records, settings):
    return json.dumps({"records":records,"settings":settings},ensure_ascii=False,indent=2).encode("utf-8")

def report_summary(records,start=None,end=None):
    return summarize_life(records,start,end)


def export_pdf_report(records, settings):
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from datetime import date
    output=io.BytesIO()
    doc=SimpleDocTemplate(output,pagesize=A4,rightMargin=16*mm,leftMargin=16*mm,topMargin=16*mm,bottomMargin=16*mm)
    styles=getSampleStyleSheet()
    story=[Paragraph("LIFE GAME V4 – Life Summary",styles["Title"]),
           Paragraph("Generated: "+date.today().isoformat(),styles["Normal"]),Spacer(1,8)]
    summary=summarize_life(records)
    table_data=[["Metric","Recorded value"],
        ["Records analysed",str(summary["records_analysed"])],
        ["Tasks completed",str(summary["tasks"]["completed"])],
        ["Task records",str(summary["tasks"]["total"])],
        ["Study minutes",str(summary["study_minutes"] if summary["study_minutes"] is not None else "Not recorded")],
        ["Walking steps",str(summary["walking_steps"] if summary["walking_steps"] is not None else "Not recorded")],
        ["Focus minutes",str(summary["focus_minutes"] if summary["focus_minutes"] is not None else "Not recorded")],
        ["Active goals",str(summary["goals_active"])]]
    table=Table(table_data,colWidths=[75*mm,80*mm])
    table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#7654D6")),
        ("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),0.35,colors.grey),
        ("PADDING",(0,0),(-1,-1),7),("VALIGN",(0,0),(-1,-1),"MIDDLE")]))
    story.extend([table,Spacer(1,10),Paragraph("Recent entries",styles["Heading2"])])
    recent=sorted(records,key=lambda x:x.get("record_date",""),reverse=True)[:40]
    rows=[["Date","Type","Title","Status"]]
    for r in recent:
        rows.append([str(r.get("record_date",""))[:10],str(r.get("record_type","")).replace("_"," "),
                     str(r.get("title",""))[:42],str(r.get("status",""))])
    listing=Table(rows,colWidths=[25*mm,35*mm,75*mm,25*mm],repeatRows=1)
    listing.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#EDE8FA")),
        ("GRID",(0,0),(-1,-1),0.25,colors.grey),("FONTSIZE",(0,0),(-1,-1),8),
        ("PADDING",(0,0),(-1,-1),4)]))
    story.append(listing)
    doc.build(story)
    return output.getvalue()
