# Radar vols

Suivi de prix de billets : un relevé toutes les 6 h, une page web à partager, des alertes sur téléphone.

## Mise en route
1. Settings > Pages > Source : **GitHub Actions**.
2. Alertes (facultatif) : installer l'appli ntfy, s'abonner à un nom long et difficile à deviner,
   puis l'ajouter dans Settings > Secrets and variables > Actions sous le nom `NTFY_TOPIC`.
   Toute personne qui connaît ce nom peut lire les alertes.
3. Actions > Relevé des prix > Run workflow.

## Trajets
Modifier `routes.json` : codes IATA, dates `AAAA-MM-JJ`, `retour` facultatif, `objectif` en euros.
Le dépôt et la page sont publics : les trajets et les dates sont visibles par tous.

## En local
Ouvrir `site/index.html` (données du dernier `git pull`). Relevé manuel :

    pip install -r requirements.txt
    python tracker.py

Les prix viennent de Google Flights via `fast-flights`, sans API officielle : le relevé peut casser.
