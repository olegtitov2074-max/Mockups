from pathlib import Path
from typing import Any

from PIL import Image

from . import renderers


def _apply_mask(image: Image.Image, role: str, mask: dict[str, Any]) -> None:
    box = mask.get("box")
    fill = mask.get("fill")
    if not isinstance(box, list):
        raise ValueError(f"Некорректная маска для {role}: {mask!r}")
    if fill == "neighbor":
        renderers.apply_mask(image, role, box)
    elif isinstance(fill, str):
        renderers.apply_solid_mask(image, role, box, fill)
    else:
        raise ValueError(f"Неизвестная заливка маски для {role}: {fill!r}")


def prepare_image(root: Path, role: str, specification: dict[str, Any]) -> tuple[Image.Image, int]:
    source_path = (root / specification["file"]).resolve()
    try:
        source_path.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"Путь к исходному изображению выходит за проект: {source_path}") from exc

    with Image.open(source_path) as source:
        image = (
            source.convert("RGB")
            if specification.get("clean_spellcheck")
            or specification.get("convert_rgb")
            else source.copy()
        )

    masks = specification.get("masks", [])
    for mask in masks:
        if mask.get("stage") == "source":
            _apply_mask(image, role, mask)
        elif mask.get("stage") != "crop":
            raise ValueError(f"Неизвестный этап маски для {role}: {mask.get('stage')!r}")

    left, top, right, bottom = specification["crop"]
    if (
        left < 0
        or top < 0
        or right > image.width
        or bottom > image.height
        or left >= right
        or top >= bottom
    ):
        raise ValueError(
            f"Кроп для {role} выходит за границы кадра "
            f"{image.width}×{image.height}: {specification['crop']}"
        )
    image = image.crop((left, top, right, bottom))

    for mask in masks:
        if mask.get("stage") == "crop":
            _apply_mask(image, role, mask)

    removed = 0
    if specification.get("clean_spellcheck"):
        pixels = image.load()
        for y in range(image.height):
            for x in range(image.width):
                red, green, blue = pixels[x, y]
                if (
                    (red >= 170 and green <= 100 and blue <= 100)
                    or (green >= 120 and red <= 90 and blue <= 90)
                ):
                    pixels[x, y] = (255, 255, 255)
                    removed += 1
    return image, removed
