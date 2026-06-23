"""
Tests for 8D step detection logic.

Uses sample content patterns derived from sample 8D reference decks
in references/*.pptx.
"""

from backend.agent.step_detection import EightDStep, detect_step


class TestStepDetection:
    """Test suite for 8D step detection from slide content."""

    def test_detect_d1_team_formation(self) -> None:
        """D1 slides with team members and roles should be detected."""
        text = (
            "D1 - Team Formation\n"
            "Team Leader: John Smith\n"
            "Champion: Jane Doe\n"
            "Members: Engineering, Quality, Manufacturing"
        )
        result = detect_step(text)
        assert result.step == EightDStep.D1
        assert result.confidence > 0.3

    def test_detect_d3_root_cause(self) -> None:
        """D3 slides with root cause analysis should be detected."""
        text = (
            "Root Cause Analysis\n"
            "5-Why Analysis:\n"
            "Why 1: Bearing seal failed\n"
            "Why 2: Insufficient lubrication\n"
            "Evidence: Maintenance inspection confirmed worn seal"
        )
        result = detect_step(text)
        assert result.step == EightDStep.D3
        assert result.confidence > 0.3

    def test_detect_d5_corrective_action(self) -> None:
        """D5 slides with corrective actions should be detected."""
        text = (
            "D5 Permanent Corrective Action\n"
            "Action Plan:\n"
            "- Replace bearing seal material\n"
            "- Reduce lubrication interval to 30 days\n"
            "Owner: Maintenance Team\n"
            "Due Date: 2026-04-15"
        )
        result = detect_step(text)
        assert result.step == EightDStep.D5
        assert result.confidence > 0.3

    def test_detect_d8_closure(self) -> None:
        """D8 slides with closure language should be detected."""
        text = (
            "D8 - Closure & Recognition\n"
            "All actions verified complete.\n"
            "Congratulations to the team for thorough investigation.\n"
            "Sign-off: Quality Manager"
        )
        result = detect_step(text)
        assert result.step == EightDStep.D8
        assert result.confidence > 0.3

    def test_detect_unknown_empty_text(self) -> None:
        """Empty text should return UNKNOWN with zero confidence."""
        result = detect_step("")
        assert result.step == EightDStep.UNKNOWN
        assert result.confidence == 0.0

    def test_detect_unknown_unrelated_text(self) -> None:
        """Unrelated text should return UNKNOWN."""
        result = detect_step("Company quarterly earnings report Q3 2026")
        assert result.step == EightDStep.UNKNOWN

    def test_explicit_step_label_boost(self) -> None:
        """Explicit 'D2' label in text should boost detection confidence."""
        text = "D2 Problem Description"
        result = detect_step(text)
        assert result.step == EightDStep.D2
        assert result.confidence > 0.2

    def test_detect_d4_escape_point(self) -> None:
        """D4 slides about detection gaps should be identified."""
        text = (
            "Escape Point Analysis\n"
            "The defect was not detected during final inspection.\n"
            "Detection gap: Visual inspection missed subsurface crack."
        )
        result = detect_step(text)
        assert result.step == EightDStep.D4
        assert result.confidence > 0.3
