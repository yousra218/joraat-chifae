PRAGMA foreign_keys = ON;

-- 1. Table des emplacements physiques
CREATE TABLE IF NOT EXISTS physical_locations (
    location_id INTEGER PRIMARY KEY AUTOINCREMENT,
    province TEXT NOT NULL,
    commune TEXT NOT NULL,
    address TEXT,
    latitude REAL,
    longitude REAL,

    -- Fiabilité de la position (remplies par le script 19, puis par le portail Staff)
    geo_confidence TEXT,     -- haute, moyenne, faible, tres_faible
    geo_precision TEXT,      -- etablissement, localite, commune, province
    geo_source TEXT,         -- osm, google_maps, nominatim, centroide_commune, manuel, staff...
    geo_verified_by TEXT,    -- compte staff qui a confirmé la position
    geo_verified_at TEXT,    -- date de la confirmation (format ISO 8601)

    CHECK (geo_confidence IS NULL
           OR geo_confidence IN ('haute', 'moyenne', 'faible', 'tres_faible'))
);

-- 2. Table des établissements de santé
CREATE TABLE IF NOT EXISTS health_establishments (
    establishment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    location_id INTEGER,
    establishment_name TEXT NOT NULL,
    category_code TEXT,
    category_name TEXT,
    source_type TEXT NOT NULL,
    data_year INTEGER,

    FOREIGN KEY (location_id)
        REFERENCES physical_locations(location_id),

    CHECK (source_type IN ('ESSP', 'HOSPITAL'))
);

-- 3. Table de traçabilité des sources
CREATE TABLE IF NOT EXISTS source_records (
    source_record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    establishment_id INTEGER NOT NULL,
    original_record_id TEXT,
    source_file TEXT NOT NULL,

    FOREIGN KEY (establishment_id)
        REFERENCES health_establishments(establishment_id)
);

-- ==================================================================
-- SERVICES, STATUTS, STAFF, RECLAMATIONS ET AVIS (script 20)
-- ==================================================================

-- 4. Catalogue des services que le patient peut rechercher
CREATE TABLE IF NOT EXISTS services (
    service_code TEXT PRIMARY KEY,          -- ex. ACCOUCHEMENT
    service_name TEXT NOT NULL,             -- ex. Accouchement
    domain TEXT NOT NULL,                   -- ex. Mère et enfant
    description TEXT
);

-- 5. Offre type par catégorie d'établissement (CSU-1, CSR-2, HP...)
CREATE TABLE IF NOT EXISTS category_services (
    category_code TEXT NOT NULL,
    service_code TEXT NOT NULL,
    evidence TEXT NOT NULL,                 -- officiel, observe, hypothese
    source TEXT,                            -- référence courte de la source

    PRIMARY KEY (category_code, service_code),
    FOREIGN KEY (service_code) REFERENCES services(service_code),
    CHECK (evidence IN ('officiel', 'observe', 'hypothese'))
);

-- 6. Exceptions pour un établissement précis (ajout ou retrait d'un service)
CREATE TABLE IF NOT EXISTS establishment_service_overrides (
    establishment_id INTEGER NOT NULL,
    service_code TEXT NOT NULL,
    action TEXT NOT NULL,                   -- add, remove
    note TEXT,

    PRIMARY KEY (establishment_id, service_code),
    FOREIGN KEY (establishment_id) REFERENCES health_establishments(establishment_id),
    FOREIGN KEY (service_code) REFERENCES services(service_code),
    CHECK (action IN ('add', 'remove'))
);

-- 7. Comptes du personnel, rattachés à un seul établissement
CREATE TABLE IF NOT EXISTS staff_accounts (
    staff_id INTEGER PRIMARY KEY AUTOINCREMENT,
    establishment_id INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL DEFAULT 'agent',     -- agent, responsable
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (establishment_id) REFERENCES health_establishments(establishment_id),
    CHECK (role IN ('agent', 'responsable')),
    CHECK (is_active IN (0, 1))
);

-- 8. Etat d'un service déclaré par le staff (y compris à l'avance)
CREATE TABLE IF NOT EXISTS service_status (
    status_id INTEGER PRIMARY KEY AUTOINCREMENT,
    establishment_id INTEGER NOT NULL,
    service_code TEXT NOT NULL,
    status TEXT NOT NULL,                   -- disponible, perturbe, indisponible
    reason TEXT,                            -- ex. médecin absent, appareil en panne
    start_at TEXT NOT NULL,                 -- début (peut être dans le futur)
    end_at TEXT,                            -- fin prévue, vide si inconnue
    declared_by INTEGER NOT NULL,
    declared_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (establishment_id) REFERENCES health_establishments(establishment_id),
    FOREIGN KEY (service_code) REFERENCES services(service_code),
    FOREIGN KEY (declared_by) REFERENCES staff_accounts(staff_id),
    CHECK (status IN ('disponible', 'perturbe', 'indisponible')),
    CHECK (end_at IS NULL OR end_at >= start_at)
);

-- 9. Réclamations et signalements des patients
CREATE TABLE IF NOT EXISTS patient_reports (
    report_id INTEGER PRIMARY KEY AUTOINCREMENT,
    establishment_id INTEGER NOT NULL,
    service_code TEXT,                      -- vide si la réclamation ne vise pas un service
    report_type TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'recue',   -- recue, en_cours, resolue, cloturee
    resolution_note TEXT,                   -- justification à la clôture
    patient_ref TEXT,                       -- identifiant du patient dans l'application
    handled_by INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT,

    FOREIGN KEY (establishment_id) REFERENCES health_establishments(establishment_id),
    FOREIGN KEY (service_code) REFERENCES services(service_code),
    FOREIGN KEY (handled_by) REFERENCES staff_accounts(staff_id),
    CHECK (report_type IN ('service_absent', 'service_indisponible', 'equipement_en_panne',
                           'accueil', 'attente', 'accessibilite', 'emplacement_incorrect',
                           'autre')),
    CHECK (status IN ('recue', 'en_cours', 'resolue', 'cloturee'))
);

-- 10. Avis et commentaires des patients (notes de 1 à 5)
CREATE TABLE IF NOT EXISTS patient_reviews (
    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
    establishment_id INTEGER NOT NULL,
    service_code TEXT,
    rating_overall INTEGER NOT NULL,
    rating_reception INTEGER,               -- accueil
    rating_waiting INTEGER,                 -- attente
    rating_cleanliness INTEGER,             -- propreté
    rating_availability INTEGER,            -- disponibilité du service
    comment TEXT,
    patient_ref TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (establishment_id) REFERENCES health_establishments(establishment_id),
    FOREIGN KEY (service_code) REFERENCES services(service_code),
    CHECK (rating_overall BETWEEN 1 AND 5),
    CHECK (rating_reception IS NULL OR rating_reception BETWEEN 1 AND 5),
    CHECK (rating_waiting IS NULL OR rating_waiting BETWEEN 1 AND 5),
    CHECK (rating_cleanliness IS NULL OR rating_cleanliness BETWEEN 1 AND 5),
    CHECK (rating_availability IS NULL OR rating_availability BETWEEN 1 AND 5)
);

-- 11. Vue : services réellement offerts par chaque établissement
--     = offre type de sa catégorie + ajouts - retraits
CREATE VIEW IF NOT EXISTS v_establishment_services AS
SELECT he.establishment_id, cs.service_code, 'categorie' AS origin
FROM health_establishments he
JOIN category_services cs ON cs.category_code = he.category_code
WHERE NOT EXISTS (
    SELECT 1 FROM establishment_service_overrides o
    WHERE o.establishment_id = he.establishment_id
      AND o.service_code = cs.service_code AND o.action = 'remove')
UNION
SELECT o.establishment_id, o.service_code, 'exception' AS origin
FROM establishment_service_overrides o
WHERE o.action = 'add';

CREATE INDEX IF NOT EXISTS idx_status_lookup
    ON service_status (establishment_id, service_code, start_at);
CREATE INDEX IF NOT EXISTS idx_reports_establishment
    ON patient_reports (establishment_id, status);
CREATE INDEX IF NOT EXISTS idx_reviews_establishment
    ON patient_reviews (establishment_id);
