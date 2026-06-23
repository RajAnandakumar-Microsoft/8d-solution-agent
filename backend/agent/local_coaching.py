"""
Local coaching fallback for the 8D Solution Agent.

Provides step-aware coaching responses without requiring Azure AI Foundry.
Used when the Foundry agent is not configured (e.g., local development).
"""

import hashlib
import logging
import re
import uuid

from backend.agent.coaching import assess_completeness
from backend.agent.prompt_loader import get_prompt_store
from backend.agent.step_detection import EightDStep, detect_step

logger = logging.getLogger(__name__)

# Coaching questions per step — used when Foundry agent is unavailable
COACHING_QUESTIONS: dict[str, list[str]] = {
    "D0": [
        "What is the immediate symptom or defect being observed?",
        "Is there a containment action in place to protect the customer?",
        "What is the scope of impact — how many units, lots, or shipments are affected?",
        "Have affected customers or sites been notified?",
    ],
    "D1": [
        "Is the team cross-functional — does it include quality, engineering, manufacturing, and supplier representatives?",
        "Who is the team leader and who is the champion?",
        "Does the team have the authority and resources needed to resolve this?",
        "Are all relevant disciplines represented?",
    ],
    "D2": [
        "Is the problem statement specific, measurable, and time-bound?",
        "Have you completed an Is/Is Not analysis?",
        "Can you clearly answer: What is the defect? Where does it occur? When was it first detected? How big is the impact?",
        "Is the defect rate or frequency quantified?",
    ],
    "D3": [
        "Have you performed a 5-Why analysis? How deep did you go?",
        "Is the proposed root cause verified with evidence, or is it still a hypothesis?",
        "Have you explored all cause categories using a Fishbone (Ishikawa) diagram?",
        "Is there a clear, documented chain of causation from root cause to observed symptom?",
        "Are there any assumptions being treated as facts that need verification?",
    ],
    "D4": [
        "Why wasn't the defect detected by existing controls or inspections?",
        "What detection mechanism should have caught this issue?",
        "At which specific process step did the escape occur?",
        "Is there a gap in the inspection, test, or audit process?",
    ],
    "D5": [
        "Does the proposed corrective action directly address the verified root cause?",
        "Have you evaluated if this action could have unintended side effects?",
        "Is there a clear implementation plan with owners and target dates?",
        "How will you measure the effectiveness of this corrective action?",
    ],
    "D6": [
        "Has the corrective action been fully implemented?",
        "Is there before-and-after data demonstrating effectiveness?",
        "Has the interim containment action been withdrawn?",
        "Are monitoring controls in place to detect recurrence?",
    ],
    "D7": [
        "Has this failure mode been assessed for similar products or processes?",
        "Are there systemic changes needed (procedures, training, design updates)?",
        "Has horizontal deployment been considered across other sites or product lines?",
        "Have lessons learned been documented and shared with relevant teams?",
    ],
    "D8": [
        "Are all corrective and preventive actions complete and verified?",
        "Has the 8D report been reviewed and approved by the quality manager?",
        "Has the team been recognized for their contribution?",
        "Is the report ready for final archival?",
    ],
}

# Short human-readable labels per step
STEP_LABELS: dict[str, str] = {
    "D0": "Preparation / Emergency Response",
    "D1": "Team Formation",
    "D2": "Problem Description / Statement",
    "D3": "Root Cause Analysis",
    "D4": "Escape Point Analysis",
    "D5": "Permanent Corrective Action",
    "D6": "Implementation & Validation",
    "D7": "Preventive Action / Systemic Improvements",
    "D8": "Closure & Team Recognition",
}

# Draft templates for content generation requests
FISHBONE_TEMPLATE = """Fishbone (Ishikawa) Diagram — Cause Categories

Problem Statement: [Insert problem statement]

Man (People):
  - [Potential cause 1]
  - [Potential cause 2]

Machine (Equipment):
  - [Potential cause 1]
  - [Potential cause 2]

Material:
  - [Potential cause 1]
  - [Potential cause 2]

Method (Process):
  - [Potential cause 1]
  - [Potential cause 2]

Measurement:
  - [Potential cause 1]
  - [Potential cause 2]

Environment:
  - [Potential cause 1]
  - [Potential cause 2]"""

FIVE_WHY_TEMPLATE = """5-Why Root Cause Analysis

Problem: [Insert problem statement]

Why 1: [Why did the problem occur?]
  Because: [Answer]

Why 2: [Why did that happen?]
  Because: [Answer]

Why 3: [Why did that happen?]
  Because: [Answer]

Why 4: [Why did that happen?]
  Because: [Answer]

Why 5: [Why did that happen?]
  Because: [Root Cause]

Verified Root Cause: [State the verified root cause]
Evidence: [What data supports this conclusion?]"""


def _pick_question_index(message: str, num_questions: int) -> int:
    """Pick a varied question index based on message content hash."""
    if num_questions == 0:
        return 0
    digest = hashlib.md5(message.encode()).hexdigest()  # noqa: S324
    return int(digest, 16) % num_questions


def generate_local_response(
    message: str,
    slide_text: str = "",
    step_override: str | None = None,
    session_id: str | None = None,
    persona_override: str | None = None,
) -> dict:
    """
    Generate a coaching response using local heuristics (no Foundry needed).

    Args:
        message: User message from chat input.
        slide_text: Text from the current slide.
        step_override: User-selected step override.
        session_id: Session ID for continuity.
        persona_override: Optional persona key for this response. Local
            coaching is heuristic-only, so this value flows through to the
            response metadata for UI badge consistency rather than altering
            the heuristic behavior itself.

    Returns:
        Response dict matching the ChatResponse schema.
    """
    # Detect step
    if step_override:
        step = step_override.upper()
        label = STEP_LABELS.get(step, "Unknown step")
        confidence = 1.0
    elif slide_text:
        detection = detect_step(slide_text)
        step = detection.step.value
        label = detection.label
        confidence = detection.confidence
    else:
        step = "UNKNOWN"
        label = "Unknown"
        confidence = 0.0

    # Assess completeness
    try:
        step_enum = EightDStep(step)
    except ValueError:
        step_enum = EightDStep.UNKNOWN

    completeness = assess_completeness(step_enum, slide_text)

    # Build coaching response
    response_parts: list[str] = []
    has_draft = False
    draft_content: str | None = None

    if step == "UNKNOWN":
        response_parts.append(
            "I can see your slide but I'm not sure which 8D step you're working on. "
            "Could you let me know which discipline (D0-D8) you're currently focused on?"
        )
        if not slide_text:
            response_parts.append(
                "\n\nI notice the current slide doesn't have much content yet. "
                "Add some text to your slide and I'll try to detect the 8D step automatically."
            )
    else:
        response_parts.append(f"**{step} — {label}**\n")

        # Respond to user message contextually
        msg_lower = message.lower()
        questions = COACHING_QUESTIONS.get(step, [])
        has_draft = False
        draft_content = None

        if any(w in msg_lower for w in ["fishbone", "ishikawa", "cause and effect", "cause-and-effect"]):
            response_parts.append(
                "Here's a Fishbone (Ishikawa) diagram template for your root cause analysis. "
                "Fill in potential causes under each category based on your investigation. "
                "Review and edit before inserting into your slide.\n"
            )
            has_draft = True
            draft_content = FISHBONE_TEMPLATE
            response_parts.append(f"\n[AI-SUGGESTED DRAFT]\n{FISHBONE_TEMPLATE}\n[END DRAFT]")
        elif any(w in msg_lower for w in ["5-why", "5 why", "five why", "five-why"]):
            response_parts.append(
                "Here's a 5-Why analysis template to help you drill into the causal chain. "
                "Work through each 'Why' systematically with your team. "
                "Review and edit before inserting.\n"
            )
            has_draft = True
            draft_content = FIVE_WHY_TEMPLATE
            response_parts.append(f"\n[AI-SUGGESTED DRAFT]\n{FIVE_WHY_TEMPLATE}\n[END DRAFT]")
        elif any(w in msg_lower for w in ["create", "generate", "draft", "write", "insert", "build", "make"]):
            # Generic content generation request
            if "diagram" in msg_lower or "chart" in msg_lower:
                response_parts.append(
                    "I can help generate structured templates for your slide. "
                    "Could you specify which type you'd like?\n\n"
                    "- **Fishbone / Ishikawa diagram** — for exploring cause categories\n"
                    "- **5-Why analysis** — for drilling into the causal chain\n"
                    "- **Fault tree** — for systematic elimination of potential causes\n\n"
                    "Just let me know and I'll generate a draft for you to review."
                )
            else:
                response_parts.append(
                    "I can generate draft content for this step. What would you like me to draft?\n\n"
                    "- A structured summary of findings so far\n"
                    "- Root cause statement or hypothesis\n"
                    "- Action items or corrective action plan\n"
                    "- An RCA template (5-Why, Fishbone, or Fault Tree)\n\n"
                    "Let me know and I'll create an AI-suggested draft for your review."
                )
        elif any(w in msg_lower for w in ["kepner", "tregoe", "kt ", "distinction", "is/is not", "is not"]):
            # Kepner Tregoe / Is-Is Not analysis
            response_parts.append(
                "Looking at the Kepner Tregoe analysis, here are some coaching questions "
                "to help sharpen your distinctions:\n\n"
            )
            kt_questions = [
                "In the **Distinction** column — what is unique or peculiar about the 'Is' vs 'Is Not' differences? These distinctions often point toward the root cause.",
                "In the **Changes** column — have there been any recent changes related to these distinctions? Changes near the time of first occurrence are especially significant.",
                "For each row (What, Where, When, How much/many) — are there unfilled cells? Gaps in the Is/Is Not analysis may indicate areas that need further investigation.",
                "Have you tested whether your proposed causes explain ALL the 'Is' observations and NONE of the 'Is Not' observations?",
            ]
            for q in kt_questions:
                response_parts.append(f"- {q}\n")
        elif any(w in msg_lower for w in ["help", "guide", "what should", "how do", "start"]):
            response_parts.append(
                f"Here's what I'd focus on for {step}:\n"
            )
            for q in questions[:3]:
                response_parts.append(f"- {q}")
        elif any(w in msg_lower for w in ["review", "check", "assess", "complete", "score", "progress"]):
            if completeness.missing:
                response_parts.append(
                    "Based on what I can see on this slide, here are areas that may need attention:\n"
                )
                for item in completeness.missing[:4]:
                    readable = item.replace("_", " ").title()
                    response_parts.append(f"- ⚠ **{readable}** — not yet detected")
            if completeness.present:
                response_parts.append("\n\nElements I've identified so far:")
                for item in completeness.present[:4]:
                    readable = item.replace("_", " ").title()
                    response_parts.append(f"- ✅ {readable}")
            response_parts.append(
                f"\n\nOverall completeness: **{int(completeness.score * 100)}%**"
            )
        elif any(w in msg_lower for w in ["root cause", "rca", "cause", "why"]):
            response_parts.append(
                "For root cause analysis, I'd recommend working through these tools:\n\n"
                "1. **5-Why Analysis** — Ask 'Why?' at least 5 times to drill past symptoms to the true root cause.\n"
                "2. **Fishbone (Ishikawa) Diagram** — Explore causes across Man, Machine, Material, Method, Measurement, and Environment.\n"
                "3. **Fault Tree Analysis** — Systematically map how the top-level failure can occur.\n\n"
                "Would you like me to generate a template for any of these? "
                "Just ask for a 'fishbone diagram' or '5-why template'."
            )
        else:
            # Default: ask a varied probing coaching question
            if questions:
                idx = _pick_question_index(message, len(questions))
                if completeness.missing:
                    # Pick a missing element to highlight (vary based on message)
                    missing_idx = _pick_question_index(message, len(completeness.missing))
                    missing_item = completeness.missing[missing_idx].replace("_", " ")
                    response_parts.append(
                        "I've reviewed your slide content. Let me ask a probing question:\n\n"
                    )
                    response_parts.append(f"💡 {questions[idx]}")
                    if len(completeness.missing) > 1:
                        response_parts.append(
                            f"\n\nI also notice that **{missing_item}** "
                            "may need more detail. Would you like me to help with that?"
                        )
                else:
                    response_parts.append(
                        "The slide looks like it covers the key elements for this step. "
                        "Let me dig a bit deeper:\n\n"
                    )
                    response_parts.append(f"💡 {questions[idx]}")

    response_text = "\n".join(response_parts)

    # Detect draft blocks in response if not already set
    if not has_draft and "[AI-SUGGESTED DRAFT]" in response_text:
        has_draft = True
        draft_match = re.search(
            r"\[AI-SUGGESTED DRAFT\]\s*\n(.*?)(?:\n\[END DRAFT\]|\Z)",
            response_text,
            re.DOTALL,
        )
        if draft_match:
            draft_content = draft_match.group(1).strip()

    # Resolve persona for badge metadata (heuristic engine — does not change
    # the response text but keeps the UI badge consistent with Foundry mode).
    try:
        persona = get_prompt_store().resolve_persona(step, persona_override)
        prompt_version = get_prompt_store().get().version
    except Exception:
        logger.warning("Prompt store unavailable for persona resolution", exc_info=True)
        persona = None
        prompt_version = "unknown"

    return {
        "message": response_text,
        "step": {
            "step": step,
            "label": label,
            "confidence": confidence,
        },
        "session_id": session_id or str(uuid.uuid4()),
        "has_draft": has_draft,
        "draft_content": draft_content,
        "persona": (
            {
                "key": persona.key,
                "label": persona.label,
                "source": persona.source,
            }
            if persona is not None
            else None
        ),
        "prompt_version": prompt_version,
    }
