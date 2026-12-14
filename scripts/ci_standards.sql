-- Load after ci_seed.sql in the disposable CI stack. The descriptions and
-- framework assignments are invented solely for ranking and deduplication.
-- Only the matcher module activates these frameworks.
DO $fixture$
DECLARE
    ca uuid := uuid_generate_v4();
    tn uuid := uuid_generate_v4();
    tx uuid := uuid_generate_v4();
    national_frame uuid := uuid_generate_v4();
BEGIN
    IF current_database() <> 'lulia' OR current_user <> 'lulia'
       OR NOT EXISTS (SELECT 1 FROM teachers
                      WHERE teacher_id='00000000-0000-0000-0000-000000000001'
                        AND email='ci-seed@lulia.example')
       OR EXISTS (SELECT 1 FROM standards_frameworks)
       OR EXISTS (SELECT 1 FROM standards) THEN
        RAISE EXCEPTION 'Synthetic standards require an empty CI catalog after ci_seed.sql';
    END IF;

    INSERT INTO standards_frameworks (framework_id, name, tier, state_code, priority, authority, is_active)
    VALUES (ca, 'CI California', 'state', 'CA', 2, 'ci-standards-match', false),
           (tn, 'CI Tennessee', 'state', 'TN', 2, 'ci-standards-match', false),
           (tx, 'CI Texas', 'state', 'TX', 2, 'ci-standards-match', false),
           (national_frame, 'CI Common Core', 'national', NULL, 3, 'ci-standards-match', false);

    -- Three adoptions, including a dotted spelling. A single-state code
    -- sorts earlier alphabetically and ties on all three search words.
    INSERT INTO standards (framework_id, code, description, grade_level, subject, domain)
    SELECT framework, code, description, '3', 'Science', 'Earth systems'
    FROM (VALUES
        (ca, '3-ESS3-1', 'Compare designs that reduce damage from weather hazards.'),
        (tx, '3-ESS3-1', 'Evaluate safety designs for common weather hazards.'),
        (tn, '3.ESS3.1', 'Test designs for storms and other natural weather hazards.'),
        (ca, '3-A.1', 'Explain how shelter designs respond to weather hazards.'),
        (ca, '3-B.1', 'Describe weather hazards that can accompany strong winds.'),
        (tx, '3-B.2', 'Describe weather hazards that can accompany strong winds.'),
        (ca, '3-C.1', 'Use a weather chart to identify rainy months.'),
        (tx, '3-C.2', 'Record weather observations from two locations.'),
        (ca, '3-C.3', 'Explain what weather instruments measure.'),
        (tx, '3-C.4', 'Track a weather front on a map.'),
        (ca, '3-C.5', 'Draw symbols for changes in the weather.'),
        (tx, '3-C.6', 'Compare weather forecasts with actual conditions.'),
        (ca, '3-C.7', 'Find a seasonal pattern in daily weather reports.'),
        (tx, '[2]', 'List weather hazards and designs for coping with them.'),
        (ca, 'a.', 'Identify designs for shelters against weather hazards.'),
        (ca, '1.', 'Name weather hazards and explain protective designs.')
    ) AS science(framework, code, description);

    -- All five distinct descriptions hit both words. Texas first for a TX
    -- query, national first with no state, national only with an absent state.
    INSERT INTO standards (framework_id, code, description, grade_level, subject, domain)
    SELECT framework, code, description, '3', 'Math', 'Numbers'
    FROM (VALUES
        (tx, '3.3.G', 'Explain why two fractions are equivalent.'),
        (tx, '3.3.F', 'Use tiles to build equivalent fractions.'),
        (national_frame, 'CCSS.Math.Content.3.NF.A.3b', 'Generate equivalent fractions with a diagram.'),
        (national_frame, 'CCSS.Math.Content.3.NF.A.3a', 'Recognize equivalent fractions on a number line.'),
        (national_frame, 'CCSS.Math.Content.3.NF.A.3c', 'Find equivalent fractions for whole numbers.')
    ) AS math(framework, code, description);
END;
$fixture$;
