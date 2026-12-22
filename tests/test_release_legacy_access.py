"""The old ECS revision must remain restartable during the OpenAI cutover."""
import re
from pathlib import Path


TERRAFORM = Path(__file__).resolve().parents[1] / "infra" / "terraform"


def test_legacy_model_key_is_only_for_the_rollback_execution_role():
    variables = (TERRAFORM / "variables.tf").read_text(encoding="utf-8")
    flag = variables.split('variable "keep_legacy_api_rollback_access" {', 1)[1].split("\n}", 1)[0]
    assert re.search(r"default\s*=\s*true\b", flag)
    assert "ANTHROPIC_API_KEY" not in variables

    iam = (TERRAFORM / "iam.tf").read_text(encoding="utf-8")
    execution = iam.split('data "aws_iam_policy_document" "execution_secrets" {', 1)[1].split("\n}", 1)[0]
    read = execution.split('["ssm:GetParameters"]', 1)[1].split("\n  }", 1)[0]
    assert 'var.keep_legacy_api_rollback_access ? ["ANTHROPIC_API_KEY"] : []' in read
    assert '"${local.secret_arn_prefix}/${name}"' in read
    assert iam.count("ANTHROPIC_API_KEY") == 1

    # Keep the parameter managed after retiring access. An old external
    # secret list must never reintroduce it in new tasks.
    secrets = (TERRAFORM / "secrets.tf").read_text(encoding="utf-8")
    assert 'toset(["ANTHROPIC_API_KEY"])' in secrets
    ecs = (TERRAFORM / "ecs.tf").read_text(encoding="utf-8")
    assert 'name != "ANTHROPIC_API_KEY"' in ecs
    assert ecs.count("ANTHROPIC_API_KEY") == 1
