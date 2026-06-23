"""
8D coaching logic — step-aware reasoning and completeness assessment.

Evaluates the quality and completeness of each 8D step based on
slide content and provides structured coaching feedback.
"""

import logging
from dataclasses import dataclass

from backend.agent.step_detection import EightDStep

logger = logging.getLogger(__name__)


# Required elements per 8D step for completeness scoring
STEP_REQUIREMENTS: dict[EightDStep, list[str]] = {
    EightDStep.D0: [
        "symptom_identified",
        "containment_action",
        "scope_of_impact",
        "affected_customers",
    ],
    EightDStep.D1: [
        "team_leader",
        "champion",
        "cross_functional_members",
        "roles_defined",
    ],
    EightDStep.D2: [
        "problem_statement",
        "is_is_not_analysis",
        "quantified_impact",
        "timeline_established",
    ],
    EightDStep.D3: [
        "root_cause_identified",
        "five_why_analysis",
        "evidence_provided",
        "causal_chain_documented",
    ],
    EightDStep.D4: [
        "escape_point_identified",
        "detection_gap_explained",
        "process_step_traced",
    ],
    EightDStep.D5: [
        "corrective_action_defined",
        "addresses_root_cause",
        "implementation_plan",
        "effectiveness_criteria",
    ],
    EightDStep.D6: [
        "action_implemented",
        "effectiveness_verified",
        "containment_withdrawn",
        "monitoring_in_place",
    ],
    EightDStep.D7: [
        "similar_products_assessed",
        "systemic_changes_identified",
        "lessons_learned_documented",
    ],
    EightDStep.D8: [
        "all_actions_complete",
        "review_approved",
        "team_recognized",
    ],
}


@dataclass
class CompletenessResult:
    """Result of step completeness assessment."""

    step: EightDStep
    score: float  # 0.0 to 1.0
    present: list[str]
    missing: list[str]
    suggestions: list[str]


def assess_completeness(
    step: EightDStep, slide_text: str
) -> CompletenessResult:
    """
    Assess the completeness of a given 8D step based on slide content.

    Uses keyword heuristics to estimate which required elements are
    present and which are missing. This is a rough heuristic — the
    agent provides the deeper reasoning.

    Args:
        step: The 8D step to assess.
        slide_text: Raw text content from the slide.

    Returns:
        CompletenessResult with score, present/missing elements, and suggestions.
    """
    if step == EightDStep.UNKNOWN or step not in STEP_REQUIREMENTS:
        return CompletenessResult(
            step=step,
            score=0.0,
            present=[],
            missing=[],
            suggestions=["Unable to assess — 8D step not identified."],
        )

    requirements = STEP_REQUIREMENTS[step]
    text_lower = slide_text.lower() if slide_text else ""

    # Simple keyword presence checks per requirement
    element_keywords: dict[str, list[str]] = {
        # D0
        "symptom_identified": ["symptom", "defect", "failure", "issue"],
        "containment_action": ["containment", "interim", "immediate action"],
        "scope_of_impact": ["scope", "impact", "affected", "quantity"],
        "affected_customers": ["customer", "shipment", "lot", "site"],
        # D1
        "team_leader": ["team leader", "leader"],
        "champion": ["champion", "sponsor"],
        "cross_functional_members": ["engineering", "quality", "manufacturing"],
        "roles_defined": ["role", "responsibility"],
        # D2
        "problem_statement": ["problem statement", "problem description"],
        "is_is_not_analysis": ["is/is not", "is / is not", "is not"],
        "quantified_impact": ["rate", "frequency", "percent", "%", "ppm"],
        "timeline_established": ["when", "date", "timeline", "first occurrence"],
        # D3
        "root_cause_identified": ["root cause", "rca"],
        "five_why_analysis": ["5-why", "5 why", "five why", "why"],
        "evidence_provided": ["evidence", "data", "confirmed", "verified"],
        "causal_chain_documented": ["chain", "sequence", "led to", "caused by"],
        # D4
        "escape_point_identified": ["escape point", "escape"],
        "detection_gap_explained": ["detection", "not detected", "missed"],
        "process_step_traced": ["process step", "inspection", "test"],
        # D5
        "corrective_action_defined": ["corrective action", "action", "fix"],
        "addresses_root_cause": ["root cause", "addresses"],
        "implementation_plan": ["plan", "owner", "due date", "timeline"],
        "effectiveness_criteria": ["effectiveness", "success criteria", "measure"],
        # D6
        "action_implemented": ["implemented", "completed", "deployed"],
        "effectiveness_verified": ["verified", "validated", "confirmed"],
        "containment_withdrawn": ["withdrawn", "removed", "lifted"],
        "monitoring_in_place": ["monitoring", "control", "ongoing"],
        # D7
        "similar_products_assessed": ["similar", "other products", "horizontal"],
        "systemic_changes_identified": ["systemic", "procedure", "training"],
        "lessons_learned_documented": ["lessons learned", "lessons", "knowledge"],
        # D8
        "all_actions_complete": ["complete", "closed", "finished"],
        "review_approved": ["approved", "sign-off", "reviewed"],
        "team_recognized": ["recognition", "congratulations", "thank"],
    }

    present = []
    missing = []

    for req in requirements:
        keywords = element_keywords.get(req, [])
        if any(kw in text_lower for kw in keywords):
            present.append(req)
        else:
            missing.append(req)

    total = len(requirements)
    score = len(present) / total if total > 0 else 0.0

    # Generate suggestions for missing elements
    suggestions = []
    for m in missing:
        readable = m.replace("_", " ").title()
        suggestions.append(f"Consider adding: {readable}")

    logger.info(
        "Completeness for %s: %.0f%% (%d/%d elements present)",
        step.value, score * 100, len(present), total,
    )

    return CompletenessResult(
        step=step,
        score=score,
        present=present,
        missing=missing,
        suggestions=suggestions,
    )
