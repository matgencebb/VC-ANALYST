# VC-ANALYST

Veille quotidienne **Venture Capital & Mobilité** : un générateur de rapport
qui transforme des données vérifiées et sourcées en une **belle newsletter HTML**
(+ version Markdown), prête à être **envoyée par email**.

Chaque rapport couvre deux grandes sections :

1. **Actualité VC générale** (France + International) — levées notables, nouveaux
   fonds/closings, exits & signaux de marché, mouvements de personnes.
2. **Focus Transport & Mobilité** — aérien (eVTOL, SAF, drones), ferroviaire,
   maritime (carburants marins), routier (VE, autonome, freight, recharge) et
   transversal (batteries, hydrogène, e-fuels, MaaS), avec les fonds spécialisés
   actifs sur la verticale (Shift4Good & équivalents).

Le rapport se termine par une rubrique **« Signaux de la semaine »**.

## Structure

```
reports/AAAA-MM-JJ.json   # données du jour (source de vérité, factuelle + liens)
reports/AAAA-MM-JJ.html   # rendu newsletter (généré)
reports/AAAA-MM-JJ.md     # rendu Markdown (généré)
src/vc_analyst.py         # générateur HTML/MD + envoi SMTP
```

## Générer un rapport

```bash
# Rend le rapport le plus récent (HTML + MD) à côté du JSON
python3 src/vc_analyst.py

# Rendre un rapport précis
python3 src/vc_analyst.py --report reports/2026-06-20.json
```

Aucune dépendance externe : uniquement la bibliothèque standard de Python 3.

## Envoyer le rapport par email

```bash
python3 src/vc_analyst.py --send                 # destinataire = REPORT_TO
python3 src/vc_analyst.py --send --to vous@domaine.com
```

L'envoi utilise SMTP et lit ses paramètres depuis l'environnement. **Définissez
ces valeurs en secrets** (Cursor Dashboard → *Cloud Agents → Secrets*) pour que
l'agent puisse envoyer le mail automatiquement :

| Variable        | Description                                   | Défaut       |
|-----------------|-----------------------------------------------|--------------|
| `SMTP_HOST`     | Serveur SMTP (ex. `smtp.gmail.com`)           | —            |
| `SMTP_PORT`     | Port SMTP                                      | `587`        |
| `SMTP_USER`     | Identifiant SMTP                              | —            |
| `SMTP_PASSWORD` | Mot de passe / app password / clé API         | —            |
| `SMTP_FROM`     | Adresse d'expédition                          | `SMTP_USER`  |
| `REPORT_TO`     | Destinataire du rapport                        | —            |
| `SMTP_SECURITY` | `starttls` (def.) · `ssl` · `none`            | `starttls`   |

> Exemples de fournisseurs : **Gmail** (`smtp.gmail.com:587`, *app password*
> requis), **SendGrid** (`smtp.sendgrid.net:587`, user `apikey`),
> **Resend/Postmark/Mailgun** via leur relais SMTP.

Sans ces secrets, la génération HTML/MD fonctionne quand même ; seul l'envoi est
ignoré avec un message explicite.

## Ajouter le rapport du lendemain

Dupliquez un fichier `reports/AAAA-MM-JJ.json`, mettez à jour les deals (chaque
item : `name`, `amount_stage`, `investors`, `oneliner`, `source_name`,
`source_url`, `confidence`), puis relancez le générateur. Le `confidence` accepte
des valeurs comme `confirmé`, `selon X`, `rumeur`, `analyse de marché`.

## Automatisation (optionnel)

Pour un envoi quotidien, planifiez la commande (cron / GitHub Actions) :

```cron
30 7 * * 1-5  cd /chemin/VC-ANALYST && python3 src/vc_analyst.py --send
```
