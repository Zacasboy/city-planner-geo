"""Geração de relatórios PDF com Jinja2 e WeasyPrint.

T1.12: relatório PDF (Jinja2 + WeasyPrint, upload para Storage, `GET /reports/{id}`).
"""

import asyncio
import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

from backend.app.config import settings
from backend.app.services.report_context import MAX_MATERIALS, metric_rows, source_line
from supabase import Client

logger = logging.getLogger(__name__)

supabase: Client = Client(settings.SUPABASE_URL, settings.SUPABASE_SECRET_KEY)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
STRUCTURAL_TEMPLATE = "structural_report.html"
# autoescape evita que valores do pedido injetem HTML no PDF.
_JINJA_ENV = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=True)  # noqa: S701


REPORTS_BUCKET = "reports"
ECOLOGY_TOP_SPECIES = 15
SIGNIFICANT_DIGITS = 6
DETAIL_LABELS = {
    "beam_length_m": ("Beam length", "m"),
    "cross_section_height_m": ("Section height", "m"),
    "shear_area_m2": ("Shear area", "m²"),
    "cross_section_area_m2": ("Section area", "m²"),
    "moment_of_inertia_m4": ("Moment of inertia", "m⁴"),
    "youngs_modulus_pa": ("Young's modulus", "Pa"),
    "density_kgm3": ("Density", "kg/m³"),
    "yield_stress_pa": ("Yield stress", "Pa"),
    "self_weight_n_per_m": ("Self weight", "N/m"),
    "total_load_n": ("Total load", "N"),
    "max_bending_moment_nm": ("Maximum bending moment", "N·m"),
    "max_shear_force_n": ("Maximum shear force", "N"),
    "reactions_n": ("Reactions", "N"),
    "analysis_method": ("Analysis method", ""),
    "note": ("Note", ""),
}
DISCLAIMER = (
    "These results are a preliminary estimate and decision support. They do not replace a "
    "structural design, a code check (Eurocodes) or the opinion of the competent authorities. "
    "Structural results are compared with a synthetic benchmark (TimoDS) and closed-form "
    "cases, not with experiments."
)


PDF_SUFFIX = ".pdf"
# Espaço de nomes fixo: a mesma chave do mesmo utilizador dá sempre o mesmo report_id.
IDEMPOTENCY_NAMESPACE = uuid.UUID("6f1c2d3e-4b5a-4c6d-8e7f-9a0b1c2d3e4f")
DUPLICATE_MARKERS = ("duplicate", "already exists", "409")


def report_id_for(user_id: str, idempotency_key: str | None) -> str:
    """Identificador do relatório: derivado da chave de idempotência, ou aleatório sem chave."""
    if idempotency_key is None:
        return str(uuid.uuid4())
    return str(uuid.uuid5(IDEMPOTENCY_NAMESPACE, f"{user_id}:{idempotency_key}"))


def _is_duplicate(error: Exception) -> bool:
    text = str(error).lower()
    return any(marker in text for marker in DUPLICATE_MARKERS)


class ReportNotFoundError(Exception):
    """O relatório não existe ou pertence a outro utilizador."""


def _report_path(user_id: str, report_id: str) -> str:
    """Caminho no Storage; o prefixo do dono impede aceder a relatórios de outros."""
    return f"{user_id}/{report_id}.pdf"


def _is_uuid(text: str) -> bool:
    try:
        uuid.UUID(text)
    except ValueError:
        return False
    return True


def _format_value(value: Any, unit: str) -> str:
    if isinstance(value, dict):
        parts = [
            f"x = {position} m: {_format_value(item, unit)}" for position, item in value.items()
        ]
        return "; ".join(parts)
    if isinstance(value, float):
        value = f"{value:.{SIGNIFICANT_DIGITS}g}"
    return f"{value} {unit}".strip()


def format_details(details: dict[str, Any]) -> list[tuple[str, str]]:
    """Prepara as linhas de "Analysis Details" com rótulos, unidades e valores arredondados."""
    rows = []
    for key, value in details.items():
        label, unit = DETAIL_LABELS.get(key, (key.replace("_", " ").capitalize(), ""))
        rows.append((label, _format_value(value, unit)))
    return rows


def _context_sections(
    morphology: dict[str, Any] | None, materials: dict[str, Any] | None
) -> dict[str, Any]:
    """Variáveis do template para as secções de morfologia e de materiais."""
    morphology_rows = []
    if morphology:
        for group in ("density_metrics", "height_metrics", "occupation_metrics"):
            morphology_rows += metric_rows(morphology.get(group) or {})
    top = (materials or {}).get("results", [])[:MAX_MATERIALS]
    return {
        "morphology": morphology,
        "morphology_rows": morphology_rows,
        "materials": materials,
        "materials_top": top,
        "materials_have_costs": any(item.get("user_cost") is not None for item in top),
        "materials_source": source_line((materials or {}).get("source") or {}),
    }


class ReportsService:
    """Service for generating and managing PDF reports."""

    async def generate_structural_report(
        self,
        beam_data: dict[str, Any],
        analysis_results: dict[str, Any],
        user_id: str,
        ecology: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        morphology: dict[str, Any] | None = None,
        materials: dict[str, Any] | None = None,
    ) -> str:
        """Generate a PDF report for structural beam analysis.

        Args:
            beam_data: Input beam parameters
            analysis_results: Results from beam analysis
            user_id: Owner of the report; only this user can read or delete it
            ecology: Optional result of `/ecology/area-species` to include as context
            idempotency_key: Optional client key; repeating it returns the same report
                instead of storing a second copy
            morphology: Optional `MorphologyContext` (urban morphology section)
            materials: Optional `MaterialsContext` (embodied carbon section)

        Returns:
            str: Report ID (UUID) used for storage and retrieval
        """
        try:
            report_id = report_id_for(user_id, idempotency_key)

            # Prepare template data
            template_data = {
                "report_id": report_id,
                "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": user_id,
                "beam_data": beam_data,
                "analysis_results": analysis_results,
                "ecology": ecology,
                "ecology_top": (ecology or {}).get("species", [])[:ECOLOGY_TOP_SPECIES],
                **_context_sections(morphology, materials),
                "disclaimer": DISCLAIMER,
                "detail_rows": format_details(analysis_results.get("details", {})),
                "title": "Structural Beam Analysis Report",
                "company": "City Planner Geo",
            }

            html_string = _JINJA_ENV.get_template(STRUCTURAL_TEMPLATE).render(**template_data)

            pdf_bytes = await asyncio.to_thread(self._render_pdf, html_string)

            try:
                await asyncio.to_thread(
                    supabase.storage.from_(REPORTS_BUCKET).upload,
                    _report_path(user_id, report_id),
                    pdf_bytes,
                    {"content-type": "application/pdf", "upsert": "false"},
                )
            except Exception as error:
                if idempotency_key is None or not _is_duplicate(error):
                    raise
                logger.info("Report %s already stored; returning it", report_id)

            logger.info(f"Generated and uploaded report {report_id}")
            return report_id

        except Exception as e:
            logger.error(f"Failed to generate report: {str(e)}", exc_info=True)
            raise

    @staticmethod
    def _render_pdf(html_string: str) -> bytes:
        """Render HTML to PDF with WeasyPrint.

        WeasyPrint is imported here because it needs system libraries (pango); importing
        it at module level would make the whole API fail to start where they are missing.
        """
        from weasyprint import CSS, HTML
        from weasyprint.text.fonts import FontConfiguration

        font_config = FontConfiguration()
        css = CSS(string="@page { size: A4; margin: 20mm }", font_config=font_config)
        pdf: bytes = HTML(string=html_string).write_pdf(stylesheets=[css], font_config=font_config)
        return pdf

    async def get_report(self, report_id: str, user_id: str) -> bytes:
        """Retrieve a PDF report from storage.

        Args:
            report_id: The report ID (UUID)
            user_id: The requesting user; must be the owner

        Returns:
            bytes: PDF file content

        Raises:
            ReportNotFoundError: If the report does not exist or belongs to someone else
        """
        try:
            content: bytes = await asyncio.to_thread(
                supabase.storage.from_(REPORTS_BUCKET).download, _report_path(user_id, report_id)
            )
        except Exception as e:
            if "not found" in str(e).lower():
                raise ReportNotFoundError(report_id) from e
            logger.error("Failed to retrieve report %s: %s", report_id, e, exc_info=True)
            raise
        return content

    async def list_reports(self, user_id: str, limit: int, offset: int) -> list[dict[str, Any]]:
        """Lista os relatórios do utilizador, do mais recente para o mais antigo.

        Args:
            user_id: Dono dos relatórios; só a sua pasta do Storage é lida.
            limit: Número máximo de relatórios.
            offset: Quantos saltar (paginação).

        Returns:
            Lista de `{report_id, created_at, size_bytes}`.
        """
        entries = await asyncio.to_thread(
            supabase.storage.from_(REPORTS_BUCKET).list,
            user_id,
            {
                "limit": limit,
                "offset": offset,
                "sortBy": {"column": "created_at", "order": "desc"},
            },
        )
        reports = []
        for entry in entries:
            name = str(entry.get("name", ""))
            report_id = name.removesuffix(PDF_SUFFIX)
            if not name.endswith(PDF_SUFFIX) or not _is_uuid(report_id):
                continue
            reports.append(
                {
                    "report_id": report_id,
                    "created_at": entry.get("created_at"),
                    "size_bytes": (entry.get("metadata") or {}).get("size"),
                }
            )
        return reports

    async def delete_report(self, report_id: str, user_id: str) -> None:
        """Delete a report from storage.

        Args:
            report_id: The report ID (UUID)
            user_id: The requesting user; must be the owner

        Raises:
            ReportNotFoundError: If the report does not exist or belongs to someone else
        """
        removed = await asyncio.to_thread(
            supabase.storage.from_(REPORTS_BUCKET).remove, [_report_path(user_id, report_id)]
        )
        if not removed:
            raise ReportNotFoundError(report_id)
        logger.info("Deleted report %s", report_id)
