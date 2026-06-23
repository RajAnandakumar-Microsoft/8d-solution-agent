"""
8D step detection from PowerPoint slide content.

Identifies which 8D phase (D0–D8) a slide belongs to using
text matching heuristics and keyword analysis.
"""

import logging
import re
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class EightDStep(str, Enum):
    """The eight disciplines plus preparation step."""

    D0 = "D0"
    D1 = "D1"
    D2 = "D2"
    D3 = "D3"
    D4 = "D4"
    D5 = "D5"
    D6 = "D6"
    D7 = "D7"
    D8 = "D8"
    UNKNOWN = "UNKNOWN"


# Keywords are split into "strong" (high-signal, unique to the step) and
# "weak" (common terms that may appear in multiple steps).  Strong keywords
# score 2 points each; weak keywords score 1 point.

STEP_DEFINITIONS: dict[EightDStep, dict] = {
    EightDStep.D0: {
        "label": "Preparation / Emergency Response",
        "strong": [
            "preparation", "emergency", "era", "emergency response",
            "initial response",
        ],
        "weak": ["containment", "symptom"],
    },
    EightDStep.D1: {
        "label": "Team Formation",
        "strong": [
            "team formation", "cross-functional", "team leader", "champion",
        ],
        "weak": ["team", "members", "roles"],
    },
    EightDStep.D2: {
        "label": "Problem Description / Statement",
        "strong": [
            "problem description", "problem statement", "is/is not",
            "is / is not", "is not", "kepner tregoe", "kepner-tregoe",
            "problem analysis matrix", "possible causes", "symptom description",
        ],
        "weak": [
            "what", "where", "when", "how big", "how much", "how many",
            "how often", "extent", "scope", "defect", "distinction", "changes",
        ],
    },
    EightDStep.D3: {
        "label": "Root Cause Analysis",
        "strong": [
            "root cause", "rca", "5-why", "5 why", "five why",
            "fishbone", "ishikawa", "cause and effect", "fault tree",
        ],
        "weak": ["occurrence"],
    },
    EightDStep.D4: {
        "label": "Escape Point / Detection",
        "strong": [
            "escape point", "detection point", "why not detected",
            "how escaped",
        ],
        "weak": ["escape", "detection", "barrier"],
    },
    EightDStep.D5: {
        "label": "Permanent Corrective Action",
        "strong": [
            "corrective action", "pca", "permanent corrective",
            "countermeasure", "action plan",
        ],
        "weak": ["solution", "fix"],
    },
    EightDStep.D6: {
        "label": "Implementation & Validation",
        "strong": [
            "implementation", "validation", "effectiveness",
        ],
        "weak": ["verify", "monitor", "pilot", "rollout"],
    },
    EightDStep.D7: {
        "label": "Preventive Action / Systemic",
        "strong": [
            "preventive", "prevent recurrence", "horizontal deployment",
            "lessons learned",
        ],
        "weak": [
            "systemic", "standardize", "similar products", "similar processes",
        ],
    },
    EightDStep.D8: {
        "label": "Closure / Team Recognition",
        "strong": [
            "closure", "team recognition", "sign-off", "congratulations",
        ],
        "weak": ["close", "recognition", "celebrate"],
    },
}


@dataclass
class StepDetectionResult:
    """Result of 8D step detection from slide content."""

    step: EightDStep
    confidence: float  # 0.0 to 1.0
    label: str
    matched_keywords: list[str]


def detect_step(slide_text: str) -> StepDetectionResult:
    """
    Detect the 8D step from slide text content.

    Uses weighted keyword matching.  Strong (unique) keywords score 2 pts,
    weak (generic) keywords score 1 pt, and an explicit "D3" label scores
    a flat +4 pts.  Confidence is derived from the weighted score.

    Args:
        slide_text: Raw text content extracted from a PowerPoint slide.

    Returns:
        StepDetectionResult with the detected step, confidence, and matches.
    """
    if not slide_text or not slide_text.strip():
        return StepDetectionResult(
            step=EightDStep.UNKNOWN,
            confidence=0.0,
            label="Unknown",
            matched_keywords=[],
        )

    text_lower = slide_text.lower()

    # Check for explicit "D1", "D2", etc. labels in the text
    explicit_match = re.search(r"\b(d[0-8])\b", text_lower)

    scores: dict[EightDStep, tuple[float, list[str]]] = {}

    for step, definition in STEP_DEFINITIONS.items():
        matched: list[str] = []
        points = 0.0
        for kw in definition.get("strong", []):
            if kw.lower() in text_lower:
                matched.append(kw)
                points += 2.0
        for kw in definition.get("weak", []):
            if kw.lower() in text_lower:
                matched.append(kw)
                points += 1.0
        if matched:
            scores[step] = (points, matched)

    # Boost score for explicit Dx label match
    if explicit_match:
        explicit_step_str = explicit_match.group(1).upper()
        try:
            explicit_step = EightDStep(explicit_step_str)
            pts, kws = scores.get(explicit_step, (0.0, []))
            kws = [*kws, f"explicit:{explicit_step_str}"]
            scores[explicit_step] = (pts + 4.0, kws)
        except ValueError:
            pass

    if not scores:
        return StepDetectionResult(
            step=EightDStep.UNKNOWN,
            confidence=0.0,
            label="Unknown",
            matched_keywords=[],
        )

    # Pick the step with the highest weighted score
    best_step = max(scores, key=lambda s: scores[s][0])
    best_points, matched_keywords = scores[best_step]

    # Derive confidence from the weighted score:
    #   >=6 pts → 1.0 (high), 4-5 pts → 0.75, 2-3 pts → 0.55, 1 pt → 0.3
    if best_points >= 6:
        confidence = 1.0
    elif best_points >= 4:
        confidence = 0.75
    elif best_points >= 2:
        confidence = 0.55
    else:
        confidence = 0.3

    # If there's a close runner-up, reduce confidence slightly
    runner_up_pts = max(
        (scores[s][0] for s in scores if s != best_step), default=0.0,
    )
    if runner_up_pts > 0 and runner_up_pts >= best_points * 0.7:
        confidence = max(confidence - 0.15, 0.25)

    label = STEP_DEFINITIONS[best_step]["label"]

    logger.info(
        "Detected step %s (%s) confidence=%.2f points=%.1f keywords=%s",
        best_step.value, label, confidence, best_points, matched_keywords,
    )

    return StepDetectionResult(
        step=best_step,
        confidence=confidence,
        label=label,
        matched_keywords=matched_keywords,
    )


def get_top_candidates(slide_text: str, top_n: int = 3) -> list[StepDetectionResult]:
    """
    Return the top-N candidate step detections for ambiguity resolution.

    Used when confidence is low to let the user choose the correct step.

    Args:
        slide_text: Raw text from the active slide.
        top_n: Number of candidates to return.

    Returns:
        Sorted list of StepDetectionResult (highest score first).
    """
    if not slide_text or not slide_text.strip():
        return []

    text_lower = slide_text.lower()
    explicit_match = re.search(r"\b(d[0-8])\b", text_lower)

    results: list[tuple[float, EightDStep, list[str]]] = []

    for step, definition in STEP_DEFINITIONS.items():
        matched: list[str] = []
        points = 0.0
        for kw in definition.get("strong", []):
            if kw.lower() in text_lower:
                matched.append(kw)
                points += 2.0
        for kw in definition.get("weak", []):
            if kw.lower() in text_lower:
                matched.append(kw)
                points += 1.0

        if explicit_match:
            try:
                if EightDStep(explicit_match.group(1).upper()) == step:
                    matched.append(f"explicit:{step.value}")
                    points += 4.0
            except ValueError:
                pass

        if points > 0:
            results.append((points, step, matched))

    results.sort(key=lambda r: r[0], reverse=True)

    candidates: list[StepDetectionResult] = []
    for pts, step, kws in results[:top_n]:
        if pts >= 6:
            conf = 1.0
        elif pts >= 4:
            conf = 0.75
        elif pts >= 2:
            conf = 0.55
        else:
            conf = 0.3
        candidates.append(StepDetectionResult(
            step=step,
            confidence=conf,
            label=STEP_DEFINITIONS[step]["label"],
            matched_keywords=kws,
        ))
    return candidates
