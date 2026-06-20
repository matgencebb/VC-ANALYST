#!/usr/bin/env python3
"""VC-ANALYST — générateur de rapport de veille VC & Mobilité.

Lit un fichier de données JSON (un rapport = un jour), produit une version
HTML (mise en page « newsletter », compatible email) et une version Markdown,
puis peut envoyer le rapport par email via SMTP.

Usage :
    python src/vc_analyst.py                      # rend le dernier rapport en HTML + MD
    python src/vc_analyst.py --report reports/2026-06-20.json
    python src/vc_analyst.py --send               # rend ET envoie par email
    python src/vc_analyst.py --send --to a@b.com  # surcharge le destinataire

Variables d'environnement pour l'envoi (à définir en secrets) :
    SMTP_HOST, SMTP_PORT (def. 587), SMTP_USER, SMTP_PASSWORD
    SMTP_FROM (def. = SMTP_USER), REPORT_TO (destinataire par défaut)
    SMTP_SECURITY = starttls (def.) | ssl | none
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formataddr, formatdate
from html import escape
from pathlib import Path

# --------------------------------------------------------------------------- #
# Thème
# --------------------------------------------------------------------------- #
INK = "#0f172a"        # texte principal
MUTED = "#64748b"      # texte secondaire
LINE = "#e2e8f0"       # bordures
BG = "#f1f5f9"         # fond
CARD = "#ffffff"       # fond carte
ACCENT = "#0f4c81"     # bleu VC
ACCENT2 = "#0e7490"    # cyan mobilité
GOLD = "#b45309"       # accent "signaux"

CONFIDENCE_COLORS = {
    "confirmé": ("#065f46", "#d1fae5"),
    "selon": ("#92400e", "#fef3c7"),
    "rumeur": ("#92400e", "#fef3c7"),
    "analyse": ("#3730a3", "#e0e7ff"),
    "synthèse": ("#3730a3", "#e0e7ff"),
}


def _confidence_style(label: str) -> tuple[str, str]:
    low = (label or "").lower()
    for key, colors in CONFIDENCE_COLORS.items():
        if key in low:
            return colors
    return ("#475569", "#e2e8f0")


# --------------------------------------------------------------------------- #
# Chargement
# --------------------------------------------------------------------------- #
def load_report(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def latest_report() -> str:
    here = Path(__file__).resolve().parent.parent
    candidates = sorted(glob.glob(str(here / "reports" / "*.json")))
    if not candidates:
        raise FileNotFoundError("Aucun rapport JSON trouvé dans reports/.")
    return candidates[-1]


# --------------------------------------------------------------------------- #
# Rendu HTML
# --------------------------------------------------------------------------- #
def _deal_card(item: dict, accent: str) -> str:
    name = escape(item.get("name", ""))
    amount = escape(item.get("amount_stage", ""))
    investors = escape(item.get("investors", ""))
    oneliner = escape(item.get("oneliner", ""))
    src_name = escape(item.get("source_name", ""))
    src_url = item.get("source_url", "")
    conf = item.get("confidence", "")

    rows = []
    rows.append(
        f'<tr><td style="padding:2px 0;color:{MUTED};font-size:12px;width:96px;'
        f'vertical-align:top;font-weight:600;">Montant</td>'
        f'<td style="padding:2px 0;color:{INK};font-size:13px;">{amount}</td></tr>'
    )
    if investors and investors != "—":
        rows.append(
            f'<tr><td style="padding:2px 0;color:{MUTED};font-size:12px;'
            f'vertical-align:top;font-weight:600;">Investisseurs</td>'
            f'<td style="padding:2px 0;color:{INK};font-size:13px;">{investors}</td></tr>'
        )
    rows.append(
        f'<tr><td style="padding:2px 0;color:{MUTED};font-size:12px;'
        f'vertical-align:top;font-weight:600;">En bref</td>'
        f'<td style="padding:2px 0;color:{INK};font-size:13px;">{oneliner}</td></tr>'
    )

    if src_url:
        src_html = (
            f'<a href="{escape(src_url)}" style="color:{accent};text-decoration:none;'
            f'font-weight:600;">{src_name or "Source"} &nearr;</a>'
        )
    else:
        src_html = f'<span style="color:{MUTED};">{src_name}</span>'

    badge = ""
    if conf:
        fg, bg = _confidence_style(conf)
        badge = (
            f'<span style="background:{bg};color:{fg};font-size:11px;font-weight:700;'
            f'padding:2px 8px;border-radius:999px;white-space:nowrap;">{escape(conf)}</span>'
        )

    return f"""
    <div style="background:{CARD};border:1px solid {LINE};border-left:4px solid {accent};
                border-radius:10px;padding:14px 16px;margin:0 0 12px 0;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
        <tr>
          <td style="font-size:15px;font-weight:800;color:{INK};padding-bottom:6px;">{name}</td>
          <td align="right" style="padding-bottom:6px;">{badge}</td>
        </tr>
      </table>
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
        {''.join(rows)}
      </table>
      <div style="margin-top:8px;font-size:12px;">{src_html}</div>
    </div>
    """


def _group_block(group: dict, accent: str) -> str:
    title = escape(group.get("title", ""))
    items = group.get("items", [])
    parts = [
        f'<h3 style="font-size:14px;letter-spacing:.3px;text-transform:uppercase;'
        f'color:{accent};margin:22px 0 12px 0;font-weight:800;">{title}</h3>'
    ]
    if not items:
        note = escape(group.get("empty_note", "Rien à signaler."))
        parts.append(
            f'<div style="background:{CARD};border:1px dashed {LINE};border-radius:10px;'
            f'padding:14px 16px;color:{MUTED};font-size:13px;font-style:italic;'
            f'margin-bottom:12px;">{note}</div>'
        )
    else:
        for item in items:
            parts.append(_deal_card(item, accent))
    if group.get("note"):
        parts.append(
            f'<div style="font-size:12px;color:{MUTED};line-height:1.5;'
            f'padding:4px 2px 0 2px;">↳ {escape(group["note"])}</div>'
        )
    return "".join(parts)


def _section_block(section: dict) -> str:
    accent = ACCENT2 if section.get("id") == "mobility" else ACCENT
    title = escape(section.get("title", ""))
    subtitle = escape(section.get("subtitle", ""))
    groups = "".join(_group_block(g, accent) for g in section.get("groups", []))
    return f"""
    <tr><td style="padding:8px 24px 0 24px;">
      <div style="border-top:3px solid {accent};padding-top:14px;margin-top:10px;">
        <div style="font-size:20px;font-weight:900;color:{INK};">{title}</div>
        <div style="font-size:13px;color:{MUTED};margin-top:2px;">{subtitle}</div>
      </div>
      {groups}
    </td></tr>
    """


def render_html(data: dict) -> str:
    edition = escape(data.get("edition", "Rapport de veille VC"))
    date = escape(data.get("date", ""))
    weekday = escape(data.get("weekday", ""))
    tagline = escape(data.get("tagline", ""))
    summary = escape(data.get("summary", ""))

    sections_html = "".join(_section_block(s) for s in data.get("sections", []))

    signals = data.get("signals", [])
    signals_items = "".join(
        f'<li style="margin:0 0 10px 0;padding-left:6px;color:{INK};font-size:13px;'
        f'line-height:1.55;">{escape(s)}</li>'
        for s in signals
    )
    signals_block = f"""
    <tr><td style="padding:18px 24px 4px 24px;">
      <div style="background:#fffbeb;border:1px solid #fde68a;border-radius:12px;padding:18px 20px;">
        <div style="font-size:16px;font-weight:900;color:{GOLD};margin-bottom:10px;">
          ⚑ Signaux de la semaine
        </div>
        <ol style="margin:0;padding-left:18px;">{signals_items}</ol>
      </div>
    </td></tr>
    """ if signals else ""

    footer_note = escape(data.get("footer_note", ""))

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="color-scheme" content="light only">
<title>{edition} — {date}</title>
</head>
<body style="margin:0;padding:0;background:{BG};
             font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
             -webkit-font-smoothing:antialiased;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;">
    {tagline} — {weekday} {date}
  </div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{BG};">
    <tr><td align="center" style="padding:24px 12px;">
      <table role="presentation" width="680" cellpadding="0" cellspacing="0"
             style="max-width:680px;width:100%;background:{CARD};border-radius:16px;
                    overflow:hidden;box-shadow:0 1px 3px rgba(15,23,42,.08);">

        <!-- En-tête -->
        <tr><td style="background:linear-gradient(135deg,{ACCENT} 0%,{ACCENT2} 100%);
                       padding:26px 24px;">
          <div style="color:#bae6fd;font-size:12px;font-weight:700;letter-spacing:1.5px;
                      text-transform:uppercase;">VC-ANALYST · Veille quotidienne</div>
          <div style="color:#ffffff;font-size:24px;font-weight:900;margin-top:6px;line-height:1.2;">
            {edition}
          </div>
          <div style="color:#e0f2fe;font-size:13px;margin-top:6px;">{weekday} {date} · {tagline}</div>
        </td></tr>

        <!-- Résumé -->
        <tr><td style="padding:18px 24px 0 24px;">
          <div style="background:{BG};border-radius:12px;padding:14px 16px;color:{INK};
                      font-size:13px;line-height:1.55;">
            <span style="font-weight:800;color:{ACCENT};">L'essentiel — </span>{summary}
          </div>
        </td></tr>

        {sections_html}

        {signals_block}

        <!-- Pied de page -->
        <tr><td style="padding:20px 24px 26px 24px;">
          <hr style="border:none;border-top:1px solid {LINE};margin:0 0 12px 0;">
          <div style="font-size:11px;color:{MUTED};line-height:1.5;">{footer_note}</div>
          <div style="font-size:11px;color:{MUTED};margin-top:10px;">
            Généré automatiquement par <b>VC-ANALYST</b>. Pour ajouter un rapport, dupliquez
            un fichier <code>reports/AAAA-MM-JJ.json</code>.
          </div>
        </td></tr>

      </table>
    </td></tr>
  </table>
</body>
</html>"""


# --------------------------------------------------------------------------- #
# Rendu Markdown (version texte/lisible)
# --------------------------------------------------------------------------- #
def render_markdown(data: dict) -> str:
    out: list[str] = []
    out.append(f"# {data.get('edition','')} — {data.get('weekday','')} {data.get('date','')}")
    out.append("")
    out.append(f"*{data.get('tagline','')}*")
    out.append("")
    out.append(f"**L'essentiel —** {data.get('summary','')}")
    out.append("")

    for section in data.get("sections", []):
        out.append(f"## {section.get('title','')}")
        if section.get("subtitle"):
            out.append(f"_{section.get('subtitle')}_")
        out.append("")
        for group in section.get("groups", []):
            out.append(f"### {group.get('title','')}")
            out.append("")
            items = group.get("items", [])
            if not items:
                out.append(f"> {group.get('empty_note','Rien à signaler.')}")
                out.append("")
            for item in items:
                out.append(f"- **{item.get('name','')}**")
                out.append(f"  - Montant & stade : {item.get('amount_stage','')}")
                if item.get("investors") and item["investors"] != "—":
                    out.append(f"  - Investisseurs : {item.get('investors')}")
                out.append(f"  - En une ligne : {item.get('oneliner','')}")
                conf = f" _({item.get('confidence')})_" if item.get("confidence") else ""
                if item.get("source_url"):
                    out.append(
                        f"  - Source : [{item.get('source_name','lien')}]"
                        f"({item.get('source_url')}){conf}"
                    )
                elif item.get("source_name"):
                    out.append(f"  - Source : {item.get('source_name')}{conf}")
                out.append("")
            if group.get("note"):
                out.append(f"> ↳ {group['note']}")
                out.append("")

    signals = data.get("signals", [])
    if signals:
        out.append("## ⚑ Signaux de la semaine")
        out.append("")
        for i, s in enumerate(signals, 1):
            out.append(f"{i}. {s}")
        out.append("")

    if data.get("footer_note"):
        out.append("---")
        out.append(f"_{data['footer_note']}_")
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Envoi email
# --------------------------------------------------------------------------- #
def send_email(subject: str, html: str, text: str, to_override: str | None = None) -> None:
    host = os.environ.get("SMTP_HOST")
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASSWORD")
    sender = os.environ.get("SMTP_FROM", user or "")
    recipient = to_override or os.environ.get("REPORT_TO")
    port = int(os.environ.get("SMTP_PORT", "587"))
    security = os.environ.get("SMTP_SECURITY", "starttls").lower()

    missing = [
        n for n, v in [
            ("SMTP_HOST", host),
            ("SMTP_USER", user),
            ("SMTP_PASSWORD", password),
            ("destinataire (REPORT_TO ou --to)", recipient),
        ] if not v
    ]
    if missing:
        raise RuntimeError(
            "Envoi impossible : variables manquantes -> " + ", ".join(missing) + ".\n"
            "Définissez-les en secrets (Cursor Dashboard > Cloud Agents > Secrets) :\n"
            "  SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM, REPORT_TO."
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr(("VC-ANALYST", sender))
    msg["To"] = recipient
    msg["Date"] = formatdate(localtime=True)
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")

    if security == "ssl":
        ctx = ssl.create_default_context()
        with smtplib.SMTP_SSL(host, port, context=ctx) as server:
            server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port) as server:
            server.ehlo()
            if security == "starttls":
                server.starttls(context=ssl.create_default_context())
                server.ehlo()
            server.login(user, password)
            server.send_message(msg)
    print(f"E-mail envoyé à {recipient} via {host}:{port}.")


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Génère/envoie le rapport VC-ANALYST.")
    parser.add_argument("--report", help="Chemin du JSON (défaut : le plus récent dans reports/).")
    parser.add_argument("--send", action="store_true", help="Envoyer le rapport par email (SMTP).")
    parser.add_argument("--to", help="Destinataire (surcharge REPORT_TO).")
    parser.add_argument("--outdir", help="Dossier de sortie (défaut : à côté du JSON).")
    args = parser.parse_args(argv)

    report_path = args.report or latest_report()
    data = load_report(report_path)

    html = render_html(data)
    markdown = render_markdown(data)

    outdir = Path(args.outdir) if args.outdir else Path(report_path).resolve().parent
    outdir.mkdir(parents=True, exist_ok=True)
    stem = Path(report_path).stem
    html_path = outdir / f"{stem}.html"
    md_path = outdir / f"{stem}.md"
    html_path.write_text(html, encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")
    print(f"HTML  -> {html_path}")
    print(f"MD    -> {md_path}")

    if args.send:
        subject = f"{data.get('edition','Rapport VC')} — {data.get('weekday','')} {data.get('date','')}"
        try:
            send_email(subject, html, markdown, to_override=args.to)
        except RuntimeError as exc:
            print(f"\n[!] {exc}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
