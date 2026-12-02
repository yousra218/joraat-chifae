# Données de test (script 21)

Le script `21_seed_test_data.py` remplit les tables d'activité avec des données
**fictives**, pour développer et montrer le backend et les applications sans attendre
de vrais utilisateurs.

## Ce qui est créé

| Table | Contenu de test |
|---|---|
| `staff_accounts` | 48 comptes : 1 responsable + 1 agent dans 24 établissements (3 par province, dont un hôpital) |
| `service_status` | 96 états : pour chaque établissement avec staff, une indisponibilité passée, une en cours, une à venir et une perturbation en cours |
| `patient_reports` | 120 réclamations de tous types, à tous les stades (reçue, en cours, résolue, clôturée) |
| `patient_reviews` | 400 avis, notes de 1 à 5 et commentaires |

## Les règles

1. **Les vraies données ne sont jamais modifiées** : établissements, positions et services
   restent identiques (vérifié par test).
2. **Les données de test sont reconnaissables** : emails `...@test.joraat-chifae.ma`,
   patients `TEST-P0001`, noms de staff commençant par `TEST`.
3. **Elles suivent le catalogue** : les statuts, réclamations et avis ne portent que sur des
   services que l'établissement offre vraiment (vue `v_establishment_services`). Un membre
   du staff n'agit que sur son propre établissement. Le script le vérifie avant d'enregistrer.
4. **Elles sont reproductibles** : chaque lancement supprime les anciennes données de test et
   recrée exactement les mêmes. Seules les dates dépendent du jour du lancement, pour qu'il y
   ait toujours des indisponibilités en cours et à venir.

## Utilisation

```powershell
cd database
python scripts/21_seed_test_data.py              # crée ou recrée les données de test
python scripts/21_seed_test_data.py --supprimer  # supprime toutes les données de test
```

**Après chaque modification des CSV de services**, relancer dans l'ordre :

```powershell
python scripts/20_seed_services.py
python scripts/21_seed_test_data.py
```

**Avant une mise en service réelle**, lancer `--supprimer`.

## Comptes de test

Les comptes s'appellent `staff001@test.joraat-chifae.ma`, `staff002@...`, etc. Le bilan du
script affiche les premiers. Pour la liste complète :

```sql
SELECT sa.email, sa.role, he.establishment_name, he.category_code
FROM staff_accounts sa
JOIN health_establishments he USING (establishment_id)
WHERE sa.email LIKE '%@test.joraat-chifae.ma'
ORDER BY sa.email;
```

Ces comptes n'ont pas de mot de passe : l'authentification sera gérée par le backend.
