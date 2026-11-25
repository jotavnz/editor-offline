"""Style from example (ADR-011, ADR-015 #12): analyse a reference video offline and write a DRAFT style pack
(bmedit.style/1) with a confidence and the evidence for every value.

    from bmedit.reference import style_from_reference
    result = style_from_reference(video_path, drafts_dir)   # drafts_dir/<id>/: style.json + analysis.json + 01-analisis-referencia.md
"""
from .analyzer import analyze_reference
from .draft import build_style_draft, style_from_reference, write_outputs

__all__ = ["analyze_reference", "build_style_draft", "write_outputs", "style_from_reference"]
