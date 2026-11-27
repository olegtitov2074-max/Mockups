import json
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PROJECTS_DIR = ROOT / "projects"
PROJECT_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def list_projects() -> list[str]:
    return sorted(
        path.name
        for path in PROJECTS_DIR.iterdir()
        if path.is_dir()
        and path.name != "_template"
        and (path / "project.json").is_file()
    )


def load_project(name: str) -> dict[str, Any]:
    if not PROJECT_NAME.fullmatch(name):
        raise ValueError(f"Некорректное имя проекта: {name!r}")
    path = PROJECTS_DIR / name / "project.json"
    if not path.is_file():
        raise FileNotFoundError(f"Конфигурация проекта не найдена: {path}")
    project = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(project, dict) or project.get("name") != name:
        raise ValueError(f"Некорректная конфигурация проекта: {path}")
    if project.get("layout") not in {"oceanai", "topress", "bs"}:
        raise ValueError(f"Неизвестный layout проекта {name!r}.")
    if not isinstance(project.get("images"), dict):
        raise ValueError(f"{path}: поле images должно быть объектом.")
    if not isinstance(project.get("slides"), list):
        raise ValueError(f"{path}: поле slides должно быть списком.")
    for role, image in project["images"].items():
        if not isinstance(image, dict) or not isinstance(image.get("file"), str):
            raise ValueError(f"{path}: некорректное описание изображения {role!r}.")
        crop = image.get("crop")
        if (
            not isinstance(crop, list)
            or len(crop) != 4
            or any(not isinstance(value, int) for value in crop)
        ):
            raise ValueError(f"{path}: некорректный кроп для {role!r}.")
    for slide in project["slides"]:
        if (
            not isinstance(slide, dict)
            or not isinstance(slide.get("role"), str)
            or slide.get("source_role") not in project["images"]
            or not isinstance(slide.get("caption"), str)
        ):
            raise ValueError(f"{path}: некорректное описание слайда.")
    cover = project.get("cover")
    if not isinstance(cover, dict) or cover.get("source_role") not in project["images"]:
        raise ValueError(f"{path}: некорректный источник обложки.")
    return project
