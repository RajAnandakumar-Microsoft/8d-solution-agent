"""
PowerPoint file parser using python-pptx.

Extracts all text content from slides including tables, text boxes,
grouped shapes, and other text-bearing elements that Office.js cannot
access directly.
"""

import io
import logging
from typing import Any

from pptx import Presentation
from pptx.table import Table

logger = logging.getLogger(__name__)


def parse_pptx_from_bytes(file_bytes: bytes) -> list[dict[str, Any]]:
    """
    Parse a PPTX file and extract all text from each slide.

    Returns a list of dicts, one per slide, with:
      - slide_index (1-based)
      - text: all text content concatenated
      - shapes: list of shape texts
      - tables: list of table data (rows of cells)

    Args:
        file_bytes: Raw bytes of the PPTX file.

    Returns:
        List of slide content dictionaries.
    """
    prs = Presentation(io.BytesIO(file_bytes))
    slides_data: list[dict[str, Any]] = []

    for idx, slide in enumerate(prs.slides, start=1):
        slide_texts: list[str] = []
        tables_data: list[list[list[str]]] = []

        for shape in slide.shapes:
            _extract_shape_text(shape, slide_texts, tables_data)

        # Also extract from notes slide if present
        notes_text = ""
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes_text = slide.notes_slide.notes_text_frame.text.strip()

        all_text = "\n".join(slide_texts)
        if notes_text:
            all_text += f"\n[Speaker Notes]\n{notes_text}"

        slides_data.append({
            "slide_index": idx,
            "text": all_text,
            "tables": tables_data,
        })
        logger.debug(
            "Slide %d: %d chars, %d tables",
            idx, len(all_text), len(tables_data),
        )

    logger.info("Parsed %d slides from PPTX", len(slides_data))
    return slides_data


def _extract_shape_text(
    shape: Any,
    texts: list[str],
    tables: list[list[list[str]]],
) -> None:
    """Recursively extract text from a shape, including groups and tables."""

    # Handle grouped shapes
    if shape.shape_type == 6:  # MSO_SHAPE_TYPE.GROUP
        for child in shape.shapes:
            _extract_shape_text(child, texts, tables)
        return

    # Handle tables
    if shape.has_table:
        table: Table = shape.table
        table_data: list[list[str]] = []
        for row in table.rows:
            row_data: list[str] = []
            for cell in row.cells:
                cell_text = cell.text.strip()
                row_data.append(cell_text)
                if cell_text:
                    texts.append(cell_text)
            table_data.append(row_data)
        tables.append(table_data)
        return

    # Handle shapes with text frames (text boxes, titles, etc.)
    if shape.has_text_frame:
        text = shape.text_frame.text.strip()
        if text:
            texts.append(text)
