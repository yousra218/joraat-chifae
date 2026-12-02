# Horaires d'ouverture (script 22, décision D10)

Objectif : l'application ne doit pas orienter un patient vers un établissement fermé
sans le signaler. Exemple : une patiente qui cherche « vaccination » un samedi soir doit
voir que le centre est fermé, alors que l'accouchement reste assuré 24h/24 au CSR-2.

## Le modèle

| Table | Contenu | Fichier source |
|---|---|---|
| `category_hours` | horaires habituels de chaque catégorie, pour les services de jour | `data/raw/hours/category_hours.csv` |
| `category_services_24h` | services assurés 24h/24 (urgences, accouchement, hospitalisation, réanimation) | `data/raw/hours/services_24h.csv` |
| `establishment_hours` | horaires propres à un établissement, **jour par jour** | `data/raw/hours/hours_overrides.csv` |
| `special_hours_periods` | périodes à horaires spéciaux, ex. Ramadan | `data/raw/hours/special_periods.csv` |

Deux vues calculent le résultat :
- `v_establishment_hours` : les horaires de jour réels de chaque établissement ;
- `v_establishment_services_24h` : les services offerts **et** assurés 24h/24.

### Règles de calcul

1. Un service listé en 24h/24 pour la catégorie **et** offert par l'établissement → toujours ouvert.
2. Sinon, on prend les horaires du jour :
   - ceux de l'établissement s'il en définit pour **ce jour** (les autres jours gardent ceux de la catégorie) ;
   - sinon ceux de sa catégorie.
3. Pendant une période spéciale (Ramadan), les horaires de jour sont remplacés par ceux de la
   période, les mêmes jours.
4. Un jour sans horaire = fermé.

Les jours vont de 1 (lundi) à 7 (dimanche). Les heures s'écrivent `HH:MM`.

## Valeurs actuelles et sources

| Élément | Valeur | Preuve | Source |
|---|---|---|---|
| Services de jour, toutes catégories | lundi à vendredi, 08:30-16:30 | hypothèse | Décret n° 2-05-916 : jours et horaires de travail de la fonction publique (lundi-vendredi, 8h30-16h30), appliqués par défaut aux établissements de santé |
| Urgences, hospitalisation, réanimation, accouchement (hôpitaux) | 24h/24 | observé | Communiqué du ministère de la Santé (2025) sur l'hôpital universitaire de proximité Sbata : urgences 7j/7 et 24h/24 |
| Accouchement (CSR-2, CSU-2) | 24h/24 | observé | UNICEF Maroc, Dar Al Oumouma : centre de santé disposant du personnel et du matériel nécessaires 24h/24 |
| Urgences de proximité (CSR-2) | 24h/24 | hypothèse | Unité d'urgences de proximité décrite dans les communiqués ; ouverture continue supposée |
| Ramadan | 09:00-15:00, lundi à vendredi | — | Horaire continu annoncé chaque année pour les administrations ; **dates à saisir chaque année** dans `special_periods.csv` |

Les horaires de jour sont marqués « hypothèse » : le décret fixe les horaires des
administrations, pas précisément ceux des consultations. À faire confirmer par la Direction
régionale de la santé.

## Modifier les horaires

Comme pour les services : modifier le CSV dans VS Code, relancer le script 22, puis faire un commit.

| Je veux… | Fichier | Exemple de ligne |
|---|---|---|
| un centre ouvert le samedi matin | `hours_overrides.csv` | `Laouamra,CSR-2,6,09:00,13:00,0,Permanence du samedi` |
| un centre fermé un jour précis de la semaine | `hours_overrides.csv` | `Laouamra,CSR-2,3,,,1,Fermé le mercredi` |
| des horaires de Ramadan | `special_periods.csv` | `Ramadan 2027,2027-02-08,2027-03-09,09:00,15:00,Dates officielles` |
| rendre un service 24h/24 pour une catégorie | `services_24h.csv` | `CSU-2,URGENCES_PROXIMITE,observe,source…` |

- Un horaire de nuit (20:00-02:00) se découpe sur deux jours : `20:00-23:59` puis `00:00-02:00`.
- Un établissement fermé **temporairement** (travaux, absence) ne se gère pas ici : c'est le
  rôle du staff, avec la table `service_status`.
- Le script refuse un fichier mal formé : colonnes, jour hors 1-7, heure mal écrite, ouverture
  après fermeture, catégorie ou service inconnus.

## Pour le backend

Le script fournit la fonction `is_open(connexion, establishment_id, service_code, moment)`,
qui répond par exemple :

```
{"open": True,  "reason": "service assuré 24h/24", "hours": ["24h/24"]}
{"open": False, "reason": "fermé le samedi",        "hours": []}
{"open": True,  "reason": "ouvert",                 "hours": ["08:30-16:30"]}
```

Elle ne tient pas compte des déclarations du staff (`service_status`) : le backend combine les
deux informations (horaires et état déclaré).

## Limites

- Les jours fériés ne sont pas encore gérés.
- Les dates du Ramadan changent chaque année et doivent être saisies.
