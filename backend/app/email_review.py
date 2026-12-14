"""AutoGen AgentChat: a drafter and a reviewer go back and forth on a customer
email until the reviewer says APPROVE (or 6 turns pass).

    python -m app.email_review "PaySetu's refund for INV-1002 is approved"
"""

import asyncio
import sys

from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.conditions import MaxMessageTermination, TextMentionTermination
from autogen_agentchat.teams import RoundRobinGroupChat

from app.config import get_settings


def build_team():
    from autogen_ext.models.openai import OpenAIChatCompletionClient

    client = OpenAIChatCompletionClient(model=get_settings().llm_model)
    drafter = AssistantAgent(
        "drafter",
        model_client=client,
        system_message="You write short, warm, specific customer emails for a SaaS support team. No fluff.",
    )
    reviewer = AssistantAgent(
        "reviewer",
        model_client=client,
        system_message=(
            "You review support emails for accuracy, tone and promises we can't keep. "
            "Give concrete fixes. When the email is ready to send, reply with exactly APPROVE."
        ),
    )
    stop = TextMentionTermination("APPROVE") | MaxMessageTermination(6)
    return RoundRobinGroupChat([drafter, reviewer], termination_condition=stop), client


async def draft_email(brief: str) -> str:
    team, client = build_team()
    try:
        result = await team.run(task=f"Write the email: {brief}")
        drafts = [m.content for m in result.messages if getattr(m, "source", "") == "drafter"]
        return drafts[-1] if drafts else ""
    finally:
        await client.close()


if __name__ == "__main__":
    print(asyncio.run(draft_email(" ".join(sys.argv[1:]) or "Apologise for yesterday's 20 minute outage")))
