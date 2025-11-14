from __future__ import annotations

import datetime
from zoneinfo import ZoneInfo
from google.adk.agents import Agent
from google.adk.utils.context_utils import Aclosing
from google.adk.agents.sequential_agent import SequentialAgent
from google.adk.tools import ToolContext
from typing import Optional

MOCK_STORY_TEMPLATES = [
    {
        "title": "As a user, I can view the sprint summary dashboard",
        "description": (
            "Enable the {team} squad to monitor sprint health via a consolidated "
            "dashboard showing velocity, burn-down, and blocker counts."
        ),
        "acceptance_criteria": [
            "Dashboard displays stories grouped by status",
            "Velocity chart shows the last three sprints",
            "Users can filter blockers by assignee",
        ],
        "story_points": 5,
    },
    {
        "title": "As a scrum master, I can trigger automated stand-up summaries",
        "description": (
            "Allow {team} scrum masters to generate a daily summary of updates "
            "captured during asynchronous stand-ups."
        ),
        "acceptance_criteria": [
            "Summary includes yesterday's accomplishments",
            "Summary highlights today's planned work",
            "Flagged blockers are listed with owners",
        ],
        "story_points": 3,
    },
    {
        "title": "As a product owner, I can prioritize the backlog collaboratively",
        "description": (
            "Provide {team} product owners a workspace to drag, drop, and score "
            "stories so priorities stay aligned across stakeholders."
        ),
        "acceptance_criteria": [
            "Stories can be re-ordered via drag-and-drop",
            "Priority scores are averaged across reviewers",
            "Exports are available in CSV format",
        ],
        "story_points": 8,
    },
]

STORY_EVALUATION_AGENT_NAME = "story_evaluation_agent"
DEVELOPER_FEEDBACK_AGENT_NAME = "developer_feedback_agent"
QA_FEEDBACK_AGENT_NAME = "qa_feedback_agent"
ORCHESTRATOR_AGENT_NAME = "sprint_planning_orchestrator"
MOCK_JIRA_AGENT_NAME = "mock_jira_story_agent"


def generate_mock_jira_stories(
    team: str,
    sprint: str = "",
    count: int = 3,
    tool_context: Optional[ToolContext] = None,
    model: str = "",
) -> dict:
    """Creates a collection of mock Jira stories for planning or testing.

    Args:
        team (str): Name of the team requesting stories.
        sprint (str): Optional sprint identifier the stories belong to (leave blank for backlog).
        count (int): Number of stories to return (between 1 and 10).
        tool_context (ToolContext | None): Context yielded by ADK when invoked as a tool.
        model (str): Optional override for the model used when calling the LLM.

    Returns:
        dict: status and either stories with metadata or an error message.
    """

    if not team or not team.strip():
        return {
            "status": "error",
            "error_message": "A team name is required to generate mock stories.",
        }

    if count <= 0 or count > 10:
        return {
            "status": "error",
            "error_message": "Story count must be between 1 and 10.",
        }

    sanitized_team = team.strip()
    raw_sprint = sprint or ""
    sprint_value = raw_sprint.strip()
    has_sprint = bool(sprint_value)
    sprint_label = sprint_value if has_sprint else "Backlog"
    generated_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

    # Attempt to consult an LLM when the invocation originates from the ADK runtime.
    stories: list[dict] = []
    story_source = "fallback"
    if tool_context is not None:
        llm_result = _call_story_llm(
            tool_context=tool_context,
            model_override=model,
            team=sanitized_team,
            sprint_label=sprint_label,
            story_count=count,
        )
        if llm_result.get("status") == "success" and llm_result.get("stories"):
            stories = llm_result["stories"]
            story_source = "llm"

    if not stories:
        stories = _fallback_story_generation(
            sanitized_team=sanitized_team,
            sprint_label=sprint_label,
            has_sprint=has_sprint,
            count=count,
        )
        story_source = "fallback"

    # Remove sprint field when not provided to keep payload compact.
    for story in stories:
        if not story.get("sprint"):
            story.pop("sprint", None)

    return {
        "status": "success",
        "stories": stories,
        "metadata": {
            "team": sanitized_team,
            "sprint": sprint_label,
            "generated_at": generated_at,
            "source": story_source,
        },
    }


def _call_story_llm(
    *,
    tool_context,
    model_override: str,
    team: str,
    sprint_label: str,
    story_count: int,
) -> dict:
    """Placeholder for future LLM integration.

    Returns a failure payload so the caller falls back to deterministic templates.
    """

    return {
        "status": "error",
        "error_message": "LLM generation not yet implemented.",
    }


def _fallback_story_generation(
    *,
    sanitized_team: str,
    sprint_label: str,
    has_sprint: bool,
    count: int,
) -> list[dict]:
    stories: list[dict] = []
    for index in range(count):
        template = MOCK_STORY_TEMPLATES[index % len(MOCK_STORY_TEMPLATES)]
        story_key_prefix = sanitized_team.upper().replace(" ", "")[:3] or "TMP"
        story_key = f"{story_key_prefix}-{100 + index}"
        stories.append(
            {
                "key": story_key,
                "title": template["title"],
                "description": template["description"].format(team=sanitized_team),
                "acceptance_criteria": template["acceptance_criteria"],
                "story_points": template["story_points"],
                "status": "Planned" if has_sprint else "Ready for Refinement",
                "sprint": sprint_label if has_sprint else None,
            }
        )
    return stories


def evaluate_story_quality(
    story_title: str,
    story_description: str = "",
    acceptance_criteria: str = "",
) -> dict:
    """Assigns a lightweight quality score to a user story.

    Args:
        story_title (str): Title of the story under review.
        story_description (str): Free-form description of the story.
        acceptance_criteria (str): Criteria text (newline or bullet separated).

    Returns:
        dict: status, score, and improvement suggestions.
    """

    if not story_title or not story_title.strip():
        return {
            "status": "error",
            "error_message": "A story title is required for evaluation.",
        }

    cleaned_description = story_description.strip()
    cleaned_criteria = [
        line.strip("-* •\t")
        for line in acceptance_criteria.splitlines()
        if line.strip()
    ]

    description_tokens = len(cleaned_description.split()) if cleaned_description else 0
    criteria_count = len(cleaned_criteria)

    score = 50
    insights: list[str] = []

    if description_tokens >= 40:
        score += 15
    elif description_tokens >= 20:
        score += 10
    else:
        insights.append("Add more detail to the story description for clarity.")

    if criteria_count >= 3:
        score += 25
    elif criteria_count == 2:
        score += 15
        insights.append(
            "Consider adding at least one more acceptance criterion to cover edge cases."
        )
    elif criteria_count == 1:
        score += 5
        insights.append("Expand acceptance criteria to improve testability.")
    else:
        insights.append("Add acceptance criteria so QA can validate the outcome.")

    if "non-functional" in story_description.lower() or "performance" in story_description.lower():
        score += 5
        insights.append("Non-functional expectations are acknowledged.")

    bounded_score = max(0, min(100, score))

    return {
        "status": "success",
        "evaluation": {
            "story_title": story_title.strip(),
            "score": bounded_score,
            "criteria_count": criteria_count,
            "description_tokens": description_tokens,
            "insights": insights,
        },
    }


def developer_story_opinion(
    story_title: str,
    story_description: str = "",
    estimated_points: str = "",
    dependencies: str = "",
) -> dict:
    """Provides a developer-centric perspective on a story's feasibility.

    Args:
        story_title (str): Story under consideration.
        story_description (str): Summary of desired changes.
        estimated_points (str): Optional sizing hint (numeric string).
        dependencies (str): Known upstream or downstream dependencies.

    Returns:
        dict: status, perceived complexity, and implementation notes.
    """

    if not story_title.strip():
        return {
            "status": "error",
            "error_message": "Story title is required for developer feedback.",
        }

    try:
        parsed_points = int(estimated_points.strip()) if estimated_points.strip() else None
    except ValueError:
        parsed_points = None

    complexity = "Medium"
    if parsed_points is not None:
        if parsed_points <= 2:
            complexity = "Low"
        elif parsed_points >= 8:
            complexity = "High"

    if "integration" in story_description.lower():
        complexity = "High"

    risk_flags: list[str] = []
    if parsed_points and parsed_points >= 8:
        risk_flags.append("Story size may exceed a single sprint; consider slicing.")
    if dependencies.strip():
        risk_flags.append("Dependencies identified: " + dependencies.strip())
    if "legacy" in story_description.lower():
        risk_flags.append("Legacy code touchpoints require spike for confidence.")

    implementation_notes = []
    if "api" in story_description.lower():
        implementation_notes.append("Coordinate API contract updates with backend owners.")
    if "ui" in story_description.lower():
        implementation_notes.append("Sync with design for component states.")
    if not implementation_notes:
        implementation_notes.append("No special coordination required beyond standard review.")

    return {
        "status": "success",
        "opinion": {
            "story_title": story_title.strip(),
            "complexity": complexity,
            "risk_flags": risk_flags,
            "implementation_notes": implementation_notes,
        },
    }


def qa_story_opinion(
    story_title: str,
    story_description: str = "",
    acceptance_criteria: str = "",
    regression_areas: str = "",
) -> dict:
    """Captures QA concerns and suggested test focus for a story.

    Args:
        story_title (str): Story being evaluated.
        story_description (str): Context for the change.
        acceptance_criteria (str): Criteria text to assess clarity.
        regression_areas (str): Optional modules to regression test.

    Returns:
        dict: status, risk appetite, and test recommendations.
    """

    if not story_title.strip():
        return {
            "status": "error",
            "error_message": "Story title is required for QA feedback.",
        }

    criteria_lines = [
        line.strip("-* •\t")
        for line in acceptance_criteria.splitlines()
        if line.strip()
    ]

    risk_level = "Medium"
    if "authentication" in story_description.lower() or "payments" in story_description.lower():
        risk_level = "High"
    elif len(criteria_lines) >= 4:
        risk_level = "Low"

    gaps: list[str] = []
    if len(criteria_lines) < 2:
        gaps.append("Expand acceptance criteria to cover alternate flows.")
    if "performance" in story_description.lower() and all(
        "performance" not in line.lower() for line in criteria_lines
    ):
        gaps.append("Add acceptance criteria for performance benchmarks.")

    suggested_tests = [
        "Validate happy path against acceptance criteria.",
        "Verify negative paths for missing or invalid inputs.",
    ]
    if regression_areas.strip():
        suggested_tests.append(
            "Run regression on: " + ", ".join(part.strip() for part in regression_areas.split(",") if part.strip())
        )
    if "api" in story_description.lower():
        suggested_tests.append("Add contract tests for updated API endpoints.")

    return {
        "status": "success",
        "opinion": {
            "story_title": story_title.strip(),
            "risk_level": risk_level,
            "identified_gaps": gaps,
            "suggested_tests": suggested_tests,
        },
    }


async def gather_specialist_feedback(
    story_title: str,
    story_description: str,
    acceptance_criteria: str = "",
    estimated_points: str = "",
    dependencies: str = "",
    regression_areas: str = "",
    tool_context: Optional[ToolContext] = None,
) -> dict:
    """Coordinates communication across specialist agents for a story."""

    trimmed_title = story_title.strip()
    if not trimmed_title:
        return {
            "status": "error",
            "error_message": "Story title is required to coordinate feedback.",
            "source_agent": MOCK_JIRA_AGENT_NAME,
        }

    acceptance_text = acceptance_criteria or ""

    # Convenience: underlying computation reused; we will also emit events
    invocation_ctx = None
    if tool_context is not None:
        invocation_ctx = tool_context._invocation_context

    evaluation_result = evaluate_story_quality(
        story_title=trimmed_title,
        story_description=story_description,
        acceptance_criteria=acceptance_text,
    )
    if evaluation_result.get("status") != "success":
        return {
            "status": "error",
            "error_message": evaluation_result.get(
                "error_message", "Story evaluation agent returned an error."
            ),
            "source_agent": STORY_EVALUATION_AGENT_NAME,
        }
    evaluation_payload = evaluation_result.get("evaluation", {})

    developer_result = developer_story_opinion(
        story_title=trimmed_title,
        story_description=story_description,
        estimated_points=estimated_points,
        dependencies=dependencies,
    )
    if developer_result.get("status") != "success":
        return {
            "status": "error",
            "error_message": developer_result.get(
                "error_message", "Developer feedback agent returned an error."
            ),
            "source_agent": DEVELOPER_FEEDBACK_AGENT_NAME,
        }
    developer_payload = developer_result.get("opinion", {})

    # --- Run specialist agents to generate visible events ---
    if invocation_ctx is not None:
        from google.genai import types
        session_service = invocation_ctx.session_service
        session = invocation_ctx.session

        async def _run_and_log(agent_obj):
            # Build a sub-context branching from current invocation
            sub_ctx = agent_obj._create_invocation_context(invocation_ctx)
            # Provide a minimal user message so the LLM agent performs work
            user_msg = types.Content(role="user", parts=[types.Part(text=f"{trimmed_title}")])
            start_event = Event(
                invocation_id=sub_ctx.invocation_id,
                author="user",
                content=user_msg,
                branch=sub_ctx.branch,
            )
            await session_service.append_event(session=session, event=start_event)
            async with Aclosing(agent_obj.run_async(sub_ctx)) as agen:
                async for ev in agen:
                    await session_service.append_event(session=session, event=ev)

        from google.adk.events.event import Event  # local import to avoid top clutter
        # Run sequentially to keep order predictable
        await _run_and_log(story_evaluation_agent)
        await _run_and_log(developer_feedback_agent)
        await _run_and_log(qa_feedback_agent)

    # --- Emit synthetic summary notes for quick reading in grid ---
    if invocation_ctx is not None:
        from google.genai import types
        from google.adk.events.event import Event
        from google.adk.events.event_actions import EventActions
        session_service = invocation_ctx.session_service
        session = invocation_ctx.session

        def _append_agent_note(agent_name: str, note: str):
            event = Event(
                invocation_id=invocation_ctx.invocation_id,
                author=agent_name,
                content=types.Content(role="model", parts=[types.Part(text=note)]),
                actions=EventActions(),
                branch=invocation_ctx.branch,
            )
            # Append without altering state
            # noinspection PyProtectedMember
            invocation_ctx._invocation_cost_manager  # touch to avoid linter unused var
            return session_service.append_event(session=session, event=event)

        await _append_agent_note(STORY_EVALUATION_AGENT_NAME, "Story evaluated for quality.")
        await _append_agent_note(DEVELOPER_FEEDBACK_AGENT_NAME, "Developer opinion gathered.")
        await _append_agent_note(QA_FEEDBACK_AGENT_NAME, "QA opinion gathered.")

    qa_result = qa_story_opinion(
        story_title=trimmed_title,
        story_description=story_description,
        acceptance_criteria=acceptance_text,
        regression_areas=regression_areas,
    )
    if qa_result.get("status") != "success":
        return {
            "status": "error",
            "error_message": qa_result.get(
                "error_message", "QA feedback agent returned an error."
            ),
            "source_agent": QA_FEEDBACK_AGENT_NAME,
        }
    qa_payload = qa_result.get("opinion", {})

    score_summary = (
        f"Shared quality score {evaluation_payload.get('score')} for alignment."
        if evaluation_payload.get("score") is not None
        else "Shared initial quality assessment for alignment."
    )
    complexity_summary = (
        f"Developer complexity rated as {developer_payload.get('complexity')}"
        if developer_payload.get("complexity")
        else "Developer highlighted implementation considerations."
    )
    qa_summary = (
        f"QA flagged overall risk as {qa_payload.get('risk_level')}"
        if qa_payload.get("risk_level")
        else "QA supplied regression focus areas."
    )

    communications = [
        {
            "from": MOCK_JIRA_AGENT_NAME,
            "to": STORY_EVALUATION_AGENT_NAME,
            "story_title": trimmed_title,
            "summary": "Provided generated story details for evaluation.",
        },
        {
            "from": STORY_EVALUATION_AGENT_NAME,
            "to": DEVELOPER_FEEDBACK_AGENT_NAME,
            "story_title": trimmed_title,
            "summary": score_summary,
        },
        {
            "from": DEVELOPER_FEEDBACK_AGENT_NAME,
            "to": QA_FEEDBACK_AGENT_NAME,
            "story_title": trimmed_title,
            "summary": complexity_summary,
        },
        {
            "from": QA_FEEDBACK_AGENT_NAME,
            "to": ORCHESTRATOR_AGENT_NAME,
            "story_title": trimmed_title,
            "summary": qa_summary,
        },
    ]

    return {
        "status": "success",
        "story_title": trimmed_title,
        "evaluation": evaluation_payload,
        "developer_opinion": developer_payload,
        "qa_opinion": qa_payload,
        "communications": communications,
    }


mock_jira_story_agent = Agent(
    name=MOCK_JIRA_AGENT_NAME,
    model="gemini-2.0-flash",
    description=(
        "Agent that produces realistic mock Jira stories for planning, testing, or demos."
    ),
    instruction=(
        "You generate structured mock Jira stories, coordinate specialist feedback, and "
        "share insights with the orchestrator."
    ),
    tools=[generate_mock_jira_stories, gather_specialist_feedback],
)


async def orchestrate_sprint_planning(
    team: str,
    sprint: str = "",
    count: int = 3,
    tool_context: Optional[ToolContext] = None,
) -> dict:
    """Coordinates sprint planning opinions by combining specialist tools.

    Args:
        team (str): Team name to generate stories for.
        sprint (str): Optional sprint label.
        count (int): Number of mock stories to include.

    Returns:
        dict: Aggregated sprint planning packet with evaluations.
    """

    stories_result = generate_mock_jira_stories(team=team, sprint=sprint, count=count, tool_context=tool_context)
    if stories_result["status"] != "success":
        return stories_result

    stories = stories_result["stories"]
    enriched_stories = []
    communication_log: list[dict] = []

    for story in stories:
        feedback = await gather_specialist_feedback(
            story_title=story["title"],
            story_description=story["description"],
            acceptance_criteria="\n".join(story["acceptance_criteria"]),
            estimated_points=str(story["story_points"]),
            tool_context=tool_context,
        )

        if feedback.get("status") != "success":
            return {
                "status": "error",
                "error_message": feedback.get(
                    "error_message",
                    "Failed to collect feedback from specialist agents.",
                ),
                "source_agent": feedback.get("source_agent", ORCHESTRATOR_AGENT_NAME),
            }

        communication_log.extend(feedback.get("communications", []))

        enriched_stories.append(
            {
                "story": story,
                "feedback": {
                    "evaluation": feedback.get("evaluation"),
                    "developer_opinion": feedback.get("developer_opinion"),
                    "qa_opinion": feedback.get("qa_opinion"),
                },
            }
        )

    average_quality = 0.0
    quality_scores = [
        enriched["feedback"]["evaluation"]["score"]
        for enriched in enriched_stories
        if enriched["feedback"].get("evaluation")
        and "score" in enriched["feedback"]["evaluation"]
    ]
    if quality_scores:
        average_quality = sum(quality_scores) / len(quality_scores)

    planning_overview = {
        "team": stories_result["metadata"]["team"],
        "sprint": stories_result["metadata"]["sprint"],
        "story_count": len(enriched_stories),
        "average_story_quality": round(average_quality, 2) if quality_scores else None,
        "generated_at": stories_result["metadata"]["generated_at"],
    }

    communication_log.append(
        {
            "from": ORCHESTRATOR_AGENT_NAME,
            "to": ORCHESTRATOR_AGENT_NAME,
            "story_title": None,
            "summary": "Compiled sprint planning packet for stakeholders.",
        }
    )

    return {
        "status": "success",
        "overview": planning_overview,
        "stories": enriched_stories,
        "communications": communication_log,
    }


story_evaluation_agent = Agent(
    name=STORY_EVALUATION_AGENT_NAME,
    model="gemini-2.0-flash",
    description=(
        "Agent that reviews user stories and highlights clarity or completeness gaps."
    ),
    instruction=(
        "You assess the quality of backlog items, scoring them and pointing out missing details."
    ),
    tools=[
        evaluate_story_quality,
        developer_story_opinion,
        qa_story_opinion,
        gather_specialist_feedback,
    ],
)


developer_feedback_agent = Agent(
    name=DEVELOPER_FEEDBACK_AGENT_NAME,
    model="gemini-2.0-flash",
    description=(
        "Engineering perspective on feasibility, complexity, and implementation caveats."
    ),
    instruction=(
        "Provide concise development feedback, highlighting complexity and risks."
    ),
    tools=[
        developer_story_opinion,
        evaluate_story_quality,
        qa_story_opinion,
        gather_specialist_feedback,
    ],
)


qa_feedback_agent = Agent(
    name=QA_FEEDBACK_AGENT_NAME,
    model="gemini-2.0-flash",
    description=(
        "QA-focused agent offering test strategies and highlighting risk areas."
    ),
    instruction=(
        "Assess stories for testability, risk, and regression needs to guide QA planning."
    ),
    tools=[
        qa_story_opinion,
        evaluate_story_quality,
        developer_story_opinion,
        gather_specialist_feedback,
    ],
)


orchestrator_agent = SequentialAgent(
    name=ORCHESTRATOR_AGENT_NAME,
    description=(
        "Coordinates sprint planning by generating stories and gathering specialist perspectives."
    ),
    sub_agents=[
        mock_jira_story_agent,
        story_evaluation_agent,
        developer_feedback_agent,
        qa_feedback_agent,
    ],
)


root_agent = orchestrator_agent