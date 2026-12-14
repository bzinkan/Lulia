import inngest
from src.lms_agents.inngest.client import inngest_client


@inngest_client.create_function(
    fn_id="smoke-test",
    trigger=inngest.TriggerEvent(event="test/smoke.requested"),
)
async def smoke_test(ctx: inngest.Context) -> dict:
    async def echo_hello():
        return "Inngest is alive — Lulia LMS"

    result = await ctx.step.run("echo", echo_hello)
    return {"ok": True, "message": result}
