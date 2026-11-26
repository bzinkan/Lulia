<?php
// Seed only the disposable local Moodle site used by smoke-browser.mjs.
// The caller supplies MOODLE_TEST_ROOT and a temporary MOODLE_TEST_PASSWORD.
define('CLI_SCRIPT', true);
$root = getenv('MOODLE_TEST_ROOT');
$password = getenv('MOODLE_TEST_PASSWORD');
if (!$root || !$password) {
    throw new RuntimeException('Set the isolated Moodle root and its fictional teacher password.');
}
require $root . '/config.php';
if (parse_url($CFG->wwwroot, PHP_URL_HOST) !== '127.0.0.1' || $CFG->dbname !== 'moodle') {
    throw new RuntimeException('This seed is for a disposable loopback Moodle installation.');
}
require_once $CFG->dirroot . '/course/lib.php';
require_once $CFG->dirroot . '/course/modlib.php';
require_once $CFG->dirroot . '/user/lib.php';
require_once $CFG->libdir . '/enrollib.php';
require_once $CFG->libdir . '/resourcelib.php';

\core\session\manager::set_user(get_admin());
$teacher = $DB->get_record('user', ['username' => 'pilotteacher', 'mnethostid' => $CFG->mnet_localhost_id]);
if (!$teacher) {
    $user = (object)[
        'username' => 'pilotteacher', 'password' => $password, 'auth' => 'manual',
        'firstname' => 'Pilot', 'lastname' => 'Teacher', 'email' => 'pilot@example.invalid',
        'mnethostid' => $CFG->mnet_localhost_id, 'confirmed' => 1, 'lang' => 'en',
    ];
    $teacher = $DB->get_record('user', ['id' => user_create_user($user)], '*', MUST_EXIST);
} else {
    update_internal_user_password($teacher, $password);
}
$course = $DB->get_record('course', ['shortname' => 'LULIA-FRACTIONS-PILOT']);
if (!$course) {
    $course = create_course((object)[
        'fullname' => 'Fraction reasoning · Pilot class', 'shortname' => 'LULIA-FRACTIONS-PILOT',
        'category' => $DB->get_field('course_categories', 'id', ['parent' => 0], IGNORE_MULTIPLE),
        'format' => 'topics', 'summary' => 'Fictional teaching materials for the browser assistant pilot.',
    ]);
}
$instances = enrol_get_instances($course->id, true);
$manual = array_values(array_filter($instances, fn($instance) => $instance->enrol === 'manual'));
if (!$manual) {
    throw new RuntimeException('The local Moodle manual enrolment plugin must be enabled.');
}
$role = $DB->get_field('role', 'id', ['shortname' => 'editingteacher'], MUST_EXIST);
enrol_get_plugin('manual')->enrol_user($manual[0], $teacher->id, $role);
if (!$DB->record_exists('page', ['course' => $course->id, 'name' => 'Comparing fractions'])) {
    $page = (object)[
        'course' => $course->id, 'modulename' => 'page', 'module' => $DB->get_field('modules', 'id', ['name' => 'page'], MUST_EXIST),
        'section' => 0, 'visible' => 1, 'name' => 'Comparing fractions', 'intro' => '', 'introformat' => FORMAT_HTML,
        'content' => '<p>Fractions with unlike denominators can be compared on a common number line.</p>',
        'contentformat' => FORMAT_HTML, 'display' => RESOURCELIB_DISPLAY_AUTO,
        'printintro' => 0, 'printlastmodified' => 0, 'revision' => 1,
    ];
    add_moduleinfo($page, $course);
}
echo $CFG->wwwroot . '/course/view.php?id=' . $course->id . PHP_EOL;
