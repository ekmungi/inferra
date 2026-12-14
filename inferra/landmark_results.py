"""One output's landmarks across the pictures of a project: a model's stored answers against a human set.

It reads only files of sets the project lists, found by the pictures' names, as inferra.label_results does for labels.
"""

from __future__ import annotations

from fastapi import APIRouter

from inferra.label_results import OutputName, SetId, across
from inferra.landmark_scores import table
from inferra.outputs import LANDMARKS


def project_table(library, project_id: str, answers_id: str, reference_id: str | None, output: str | None) -> dict:
    """One output's landmarks across the pictures of a project: inferra.landmark_scores.table's numbers and
    what inferra.label_results.Across names. Distances stay in pixels, because each picture may have its own
    resolution. Raises HTTPException 404 as across does."""
    found = across(library, project_id, answers_id, reference_id, output, LANDMARKS, "landmarks")
    pictures = [{"media": item.id, "name": item.name, "reference": truth, "answer": answer}
                for item, truth, answer in found.pairs("landmarks")]
    declared = found.declared()
    return {**table(pictures, declared.points, declared.within), **found.named()}


def landmark_routes(library) -> APIRouter:
    """The request that gives the page one output's landmarks across a project's pictures."""
    router = APIRouter()

    @router.get("/api/projects/{project_id}/landmark-table")
    def landmark_table(project_id: str, answers: SetId, reference: SetId | None = None,
                       output: OutputName | None = None) -> dict:
        """The landmarks of a model's stored answers against a human set, across the project's pictures."""
        return project_table(library, project_id, answers, reference, output)

    return router
