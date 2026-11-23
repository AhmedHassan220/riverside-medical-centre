-- Read-only example SQL for the fictional Phase 2 administrative data.
-- Run against a database created with scripts/init_db.py.
-- Quotes in sample names are literal examples, not user input interpolation.

-- Active patients, sorted for an administrative lookup:
SELECT id, patient_code, first_name, last_name, email, phone
FROM patients
WHERE active = 1
ORDER BY last_name, first_name;

-- Case-insensitive contact search (SQLite LIKE):
SELECT patient_code, first_name, last_name, email
FROM patients
WHERE email LIKE '%example.test%'
ORDER BY id DESC;

-- Staff grouped by role and specialism:
SELECT role, specialism, COUNT(*) AS professionals
FROM professionals
WHERE active = 1
GROUP BY role, specialism
ORDER BY professionals DESC, role, specialism;

-- Service durations and stocktake counts:
SELECT duration_minutes, COUNT(*) AS service_count
FROM services
WHERE active = 1
GROUP BY duration_minutes
ORDER BY duration_minutes;

-- Search the data-management audit without disclosing credentials:
SELECT id, action, entity, entity_id, logged_at
FROM audit_log
WHERE entity IN ('patients', 'professionals', 'services')
ORDER BY id DESC
LIMIT 50;

-- Use the patient-name index for exact surname lookup:
EXPLAIN QUERY PLAN
SELECT id, patient_code, first_name, last_name
FROM patients
WHERE last_name = 'Brook';