"""A model's stored answers for a picture, labels and objects, and one label across the pictures of a project.

A project made from a hand-over folder may hold, beside its human annotation sets, sets of stored answers: what a
model's own run saved for each picture (inferra.project_file.SetEntry.answers_of). This module reads them for the
page: the answers of one picture, and the table of right and wrong answers across the project's pictures
(inferra.label_scores.table). It reads only files of sets the project lists, found by the pictures' names.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from inferra.annotation_sets import SetIndex, read_document
from inferra.area_results import area_scores, set_references
from inferra.areas import described_areas
from inferra.label_scores import table
from inferra.outputs import LABEL, classes_of
from inferra.scoring import scored

SET_ID_MAX = 40  # characters of a set id in a request; an id is 12 hex digits
SetId = Annotated[str, Query(min_length=1, max_length=SET_ID_MAX)]  # a set id as a request names it
OutputName = Annotated[str, Query(min_length=1, max_length=80)]  # an output's name as a request names it


def is_answers(index: SetIndex) -> bool:
    """Whether a set holds a model's stored answers rather than a person's annotations."""
    return bool(index.entry.answers_of)


def answers_json(index: SetIndex) -> dict:
    """A set of stored answers as the project list names it."""
    entry = index.entry
    return {"id": index.id, "model": entry.answers_of, "label": entry.label,
            "outputs": [output.to_json() for output in entry.outputs], "classes": list(entry.classes)}


def _object_scores(index: SetIndex, document: Mapping, sets: Sequence[Mapping]) -> dict:
    """A model's stored objects of one picture compared with each human set of the picture, as a run's objects are
    (inferra.scoring.scored), for the whole picture; with the verdicts on the stored labels."""
    result = {"objects": document["marks"], "region": None, "labels": document["labels"], "whole": True}
    return scored(result, sets, index.entry.classes)["scores"]


def _area_scores(library, media_id: str, index: SetIndex, names, sets: Sequence[Mapping], size: tuple[int, int]) -> dict:
    """A model's stored areas of one picture compared with each human set's areas of the same names, over the
    whole picture: {set id: {output name: comparison}}."""
    maps = {name: library.areas_of(media_id, index.id, name) for name in names}
    answers = {name: found for name, found in maps.items() if found is not None}
    return area_scores(answers, set_references(library, media_id, sets), (0.0, 0.0, float(size[0]), float(size[1])))


def picture_answers(library, media_id: str, sets: Sequence[Mapping] = (), size: tuple[int, int] = (0, 0)) -> list[dict]:
    """The stored answers of one picture: for each answers set of its project that holds the picture, the set's
    id, its model, its label, its outputs, its object classes, and the picture's labels and stored objects
    ("marks") and areas ("areas", as inferra.areas.described_areas gives them). A set that holds objects or
    areas also gives "scores": the objects compared with each of the picture's human sets, which sets holds as
    inferra.library.Library.annotations gives them, and under "areas" in each set's scores the stored areas
    compared with that set's areas over the whole picture, whose (width, height) is size. A file that cannot be
    read is left out."""
    item = library.info(media_id)
    if item.kind == "video":
        return []
    found = []
    for index in library.listing(item.project).sets:
        path = index.file_for(item.name) if is_answers(index) else None
        document = read_document(path) if path is not None else None
        if document is None:
            continue
        areas = described_areas(path, document)
        answer = {**answers_json(index), "labels": document["labels"], "marks": document["marks"], "areas": areas}
        if index.entry.classes or document["marks"] or areas:
            scores = _object_scores(index, document, sets)
            compared = _area_scores(library, media_id, index, areas, sets, size) if areas else {}
            answer["scores"] = {set_id: {**found_, "areas": compared.get(set_id, {})} for set_id, found_ in scores.items()}
        found.append(answer)
    return found


def _label_of(index: SetIndex, picture: str, output: str) -> dict | None:
    """A picture's label for the output in a set, or None when the set holds none for it."""
    path = index.file_for(picture)
    document = read_document(path) if path is not None else None
    return document["labels"].get(output) if document is not None else None


def _label_names(index: SetIndex) -> list[str]:
    """The names of the labels a set declares, in its order."""
    return [output.name for output in index.entry.outputs if output.kind == LABEL]


def project_table(library, project_id: str, answers_id: str, reference_id: str | None, output: str | None) -> dict:
    """One label across the pictures of a project: a model's stored answers against a human set.

    Without reference_id the project's first human set is taken, and without output the first label the answers
    declare. Returns inferra.label_scores.table's numbers with "output", "model", "answers" and "reference" (each
    {"id", "label"}). Raises HTTPException 404 for an unknown project, answers set, human set or label.
    """
    listed = library.listing(project_id)
    answers = next((s for s in listed.sets if s.id == answers_id and is_answers(s)), None)
    if answers is None:
        raise HTTPException(404, "There are no such stored answers in this project.")
    people = [s for s in listed.sets if not is_answers(s)]
    reference = next((s for s in people if reference_id is None or s.id == reference_id), None)
    if reference is None:
        raise HTTPException(404, "There is no such annotation set in this project.")
    names = _label_names(answers)
    name = output if output is not None else next(iter(names), None)
    if name is None or name not in names:
        raise HTTPException(404, f"These stored answers hold no label called {str(output)[:80]!r}.")
    pictures = []
    for item in listed.media:
        if item.kind == "video":
            continue
        truth, answer = _label_of(reference, item.name, name), _label_of(answers, item.name, name)
        pictures.append({"media": item.id, "name": item.name, "reference": truth["cls"] if truth else None,
                         "answer": answer["cls"] if answer else None, "score": answer.get("score") if answer else None})
    classes = classes_of(reference.entry.outputs, name) or classes_of(answers.entry.outputs, name)
    return {**table(pictures, classes), "output": name, "model": answers.entry.answers_of,
            "answers": {"id": answers.id, "label": answers.entry.label},
            "reference": {"id": reference.id, "label": reference.entry.label}}


def label_routes(library) -> APIRouter:
    """The request that gives the page one label across a project's pictures."""
    router = APIRouter()

    @router.get("/api/projects/{project_id}/label-table")
    def label_table(project_id: str, answers: SetId, reference: SetId | None = None,
                    output: OutputName | None = None) -> dict:
        """One label of a model's stored answers against a human set, across the project's pictures."""
        return project_table(library, project_id, answers, reference, output)

    return router
