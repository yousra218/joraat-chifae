# Services offerts par catégorie d'établissement (prototype)

Objectif : permettre au patient de **choisir un service** (accouchement, vaccination,
urgences…) pour que l'application le guide vers les établissements qui l'offrent.

Hypothèse de travail : chaque **catégorie** d'établissement offre une liste type de
services. Quelques établissements particuliers ont des **exceptions** (ajout ou retrait
d'un service). C'est une version prototype : chaque lien indique son niveau de preuve.

## Fichiers

| Fichier | Contenu |
|---|---|
| `data/raw/services/services_catalogue.csv` | les 28 services que le patient peut rechercher |
| `data/raw/services/category_services.csv` | l'offre type de chaque catégorie, avec son niveau de preuve et sa source |
| `data/raw/services/service_overrides.csv` | les exceptions par établissement (hôpitaux spécialisés du CHU de Tanger…) |
| `scripts/20_seed_services.py` | crée les tables et charge ces trois fichiers dans la base |

Pour modifier l'offre, il suffit de modifier les CSV (avec VS Code, pas Excel) puis
de relancer le script 20.

### Ce qui peut changer, et ce qui ne peut pas

On peut modifier le **contenu** des CSV : ajouter, corriger ou retirer des lignes.
On ne modifie pas leur **structure**. Le script 20 vérifie tout seul, avant de toucher
à la base, et refuse les fichiers qui ne respectent pas ces règles :

| Contrôle | Exemple refusé |
|---|---|
| Mêmes colonnes, dans le même ordre | colonne `evidence` renommée en `preuve` |
| Valeurs autorisées | `oficiel` au lieu de `officiel`, `ajout` au lieu de `add` |
| Cases obligatoires remplies | une ligne sans `service_code` |
| Pas de doublons | deux fois `CSR-2,ACCOUCHEMENT` |
| Codes au bon format | `Accouchement` au lieu de `ACCOUCHEMENT` |
| Services connus | un lien vers un service absent du catalogue |
| **Aucun `service_code` existant supprimé ni renommé** | `ACCOUCHEMENT` renommé en `MATERNITE` |

Pour **ne plus proposer** un service, on garde sa ligne dans `services_catalogue.csv`
et on retire ses lignes dans `category_services.csv`. Pour changer son **libellé**,
on modifie seulement `service_name`.

## Niveaux de preuve

| Niveau | Signification |
|---|---|
| `officiel` | décrit par un texte ou un document officiel |
| `observe` | constaté dans des communiqués du ministère sur des établissements de cette catégorie |
| `hypothese` | supposition raisonnable, à confirmer avec la Direction régionale de la santé |

## Offre type par catégorie

Les services s'ajoutent d'un niveau au suivant.

| Catégorie | Services | Preuve |
|---|---|---|
| **DR** dispensaire rural | soins infirmiers, vaccination, suivi de grossesse, planification familiale, santé de l'enfant | officiel |
| **CSR-1 / CSU-1** | tout le DR + médecine générale, maladies chroniques | officiel |
| | + santé mentale (écoute et orientation) | observé |
| **CSR-2 / CSU-2** | tout le niveau 1 + accouchement (soins obstétricaux d'urgence de base) | officiel |
| **CSR-2** uniquement | + urgences de proximité | observé |
| **CRSR** | planification familiale, suivi de grossesse, grossesse à risque, dépistage des cancers du sein et du col | hypothèse |
| **CDTMR** | tuberculose, maladies respiratoires chroniques | officiel |
| **HPr / HP / HR** | urgences 24h/24, hospitalisation, médecine, chirurgie générale, pédiatrie, gynécologie-obstétrique, accouchement | officiel |
| | + imagerie, laboratoire, rééducation | observé |
| **HP / HR / HIR** | + consultations spécialisées, soins dentaires, réanimation | observé |
| | + cardiologie | hypothèse |
| **HIR** | urgences, hospitalisation, médecine, imagerie, laboratoire + spécialités (voir exceptions) | officiel / observé |
| **CRO** | oncologie, consultations spécialisées | déduit du nom |
| **HPsyR / HPsyP / CPU** | psychiatrie, santé mentale | déduit du nom |
| **LSP** | aucun service pour le public : non affiché au patient | — |

### Exceptions (`service_overrides.csv`)

Les trois hôpitaux interrégionaux (HIR) de Tanger ont des rôles très différents. La
catégorie seule ne suffit pas :
- **Centre d'oncologie** : + oncologie, − urgences, médecine générale, cardiologie, soins dentaires ;
- **Hôpital mère-enfant Mohammed VI** : + accouchement, gynécologie-obstétrique, pédiatrie ;
- **Hôpital des spécialités Mohammed VI** : + chirurgie générale.

## Sources

- JICA (2025), *Rapport de l'étude sur la collecte d'informations de base sur l'offre de soins au Maroc*,
  tableau des types d'ESSP : CSU-1 et CSR-1 offrent des prestations préventives, curatives et
  promotionnelles ; CSU-2 et CSR-2 ajoutent les soins obstétricaux d'urgence de base ; le DR est un
  établissement de premier recours non médicalisé.
- Communiqué du ministère de la Santé (2025), CSR-1 de Sidi Jaber : consultations de médecine
  générale, soins infirmiers, suivi des maladies chroniques, santé maternelle et infantile.
- Communiqués du ministère (2025), centres de santé de Rabat : prévention, vaccination et
  sensibilisation, notamment en santé mentale.
- Communiqués du ministère, CSR-2 de Tendite et de Tazart : unité d'urgences de proximité, espace
  d'accouchement.
- Décret n° 2-06-656 relatif à l'organisation hospitalière, cité par la Cour des comptes
  (CH provincial de Khémisset) : l'hôpital local assure l'obstétrique, la pédiatrie, la médecine
  générale, la chirurgie générale et les urgences.
- Communiqués du ministère (2025), hôpital de proximité d'Ifrane : urgences, mère et enfant,
  chirurgie générale, imagerie, analyses biologiques, rééducation.
- Cour des comptes, rapports sur les CH provinciaux de Berkane et de Ben M'sik : consultations
  spécialisées, stomatologie, réanimation.
- Communiqués du ministère, CDTMR de Settat et de Guelmim : dépistage, diagnostic et suivi de la
  tuberculose et des maladies respiratoires chroniques.

## Statuts, réclamations et avis

| Table | Rôle |
|---|---|
| `staff_accounts` | comptes du personnel, chacun rattaché à un seul établissement |
| `service_status` | état d'un service déclaré par le staff (disponible, perturbé, indisponible), avec dates de début et de fin : le staff peut déclarer une indisponibilité **à l'avance** |
| `patient_reports` | réclamations des patients, dont `service_absent`, `service_indisponible`, `emplacement_incorrect`, avec un suivi : reçue → en cours → résolue → clôturée |
| `patient_reviews` | avis : note globale de 1 à 5, plus accueil, attente, propreté et disponibilité |

### Exemple de requête : « où accoucher à Larache aujourd'hui ? »

```sql
SELECT he.establishment_name, he.category_code, pl.latitude, pl.longitude,
       pl.geo_confidence,
       COALESCE((SELECT st.status FROM service_status st
                 WHERE st.establishment_id = he.establishment_id
                   AND st.service_code = v.service_code
                   AND st.start_at <= date('now')
                   AND (st.end_at IS NULL OR st.end_at >= date('now'))
                 ORDER BY st.declared_at DESC LIMIT 1),
                'non_declare') AS etat_du_service
FROM v_establishment_services v
JOIN health_establishments he ON he.establishment_id = v.establishment_id
JOIN physical_locations pl ON pl.location_id = he.location_id
WHERE v.service_code = 'ACCOUCHEMENT'
  AND pl.province = 'Larache';
```

Quand aucun état n'est déclaré, la requête renvoie `non_declare` et non `disponible`.
L'application affiche alors « offre habituelle de ce type d'établissement » sans la
présenter comme une disponibilité garantie, conformément au cadrage du projet.
