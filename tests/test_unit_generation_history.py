"""Other jobs in a unit must not compete with its approved measurements."""
from uuid import uuid4

from src.lms_agents.tools import db, generation_history as history
from tests import test_durable_package as jobs
from tests.test_unit_brief import _plan


def test_later_unit_job_keeps_its_class_history_without_excluding_siblings():
    teacher, group, plan_id = jobs._insert(_plan())
    owner = teacher["teacher_id"]
    with db.teacher_scope(owner):
        batch = jobs.planner.prepare_plan_materials(plan_id)
        material = next(m for m in batch["materials"] if m["template"] == "worksheet")
        sibling = material["assignment_id"]
        older = str(uuid4())
        jobs._sql("""INSERT INTO assignments(assignment_id,teacher_id,class_id,title,output_template_id,output_format)
                     VALUES (%s,%s,%s,'Prior week','worksheet','html')""", older, owner, group)
        payload = {"questions": [{"question_text": "Read the length."}]}
        previous = history.store_generation(owner, older, [], "worksheet", payload, group)
        current = history.store_generation(owner, sibling, [], "worksheet", payload, group)
        assert previous and current

        def ids(**kwargs):
            return {str(x["history_id"]) for x in history.query_history(
                owner, [], class_id=group, output_template_id="worksheet", **kwargs)}

        assert ids() == ids(exclude_plan_id=str(uuid4())) == {previous, current}
        assert ids(exclude_plan_id=plan_id) == {previous}
        assert not history.query_history(owner, [], class_id=str(uuid4()), exclude_plan_id=plan_id)
        jobs._sql("UPDATE generation_history SET assignment_id=NULL WHERE history_id=%s", current)
        assert ids(exclude_plan_id=plan_id) == {previous, current}


def test_fixed_records_change_the_task_without_inventing_values():
    prior = [{"question_texts": ["Describe the pattern in the temperature record."]}]
    assert "different scenarios" in history.build_exclusion_prompt(prior)
    shared = history.build_exclusion_prompt(prior, shared_record=True)
    assert "temperature record" in shared and "units and values exactly" in shared
    assert "different scenarios" not in shared
    assert history.build_exclusion_prompt([], shared_record=True) == ""
