"""One number across the pictures of a project: a model's stored answers against a human set.

It reads only files of sets the project lists, found by the pictures' names, as inferra.label_results does for labels.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from inferra.label_results import OutputName, SetId, across
from inferra.number_scores import table
from inferra.outputs import NUMBER


def project_table(library, project_id: str, answers_id: str, reference_id: str | None, output: str | None) -> dict:
    """One number across the pictures of a project: inferra.number_scores.table's numbers with the output's "unit"
    and what inferra.label_results.Across names. Raises HTTPException 404 as across does, and 409 when the
    reference and the answers give the number in different units."""
    found = across(library, project_id, answers_id, reference_id, output, NUMBER, "number")
    if len(found.units()) > 1:
        raise HTTPException(409, f"The reference gives {found.output} in {found.units()[0]} and the model in {found.units()[1]}, "
                                 f"so their values cannot be compared. Give both in one unit.")
    pictures = [{"media": item.id, "name": item.name, "reference": truth["value"] if truth else None,
                 "answer": answer["value"] if answer else None}
                for item, truth, answer in found.pairs("numbers")]
    return {**table(pictures), **found.named(), "unit": found.declared().unit}


def number_routes(library) -> APIRouter:
    """The request that gives the page one number across a project's pictures."""
    router = APIRouter()

    @router.get("/api/projects/{project_id}/number-table")
    def number_table(project_id: str, answers: SetId, reference: SetId | None = None,
                     output: OutputName | None = None) -> dict:
        """One number of a model's stored answers against a human set, across the project's pictures."""
        return project_table(library, project_id, answers, reference, output)

    return router
