
PRAGMA foreign_keys = ON;

-- 1. Table des emplacements physiques
CREATE TABLE IF NOT EXISTS physical_locations (
    location_id INTEGER PRIMARY KEY AUTOINCREMENT,
    province TEXT NOT NULL,
    commune TEXT NOT NULL,
    address TEXT,
    latitude REAL,
    longitude REAL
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

