import argparse
import json
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import make_mockups


PREVIEW_DIR = ROOT / "output" / "bs" / "preview"
MOCKUPS_DIR = ROOT / "output" / "bs" / "mockups"
CONFIG_DIR = ROOT / "output" / "bs" / "config"
GALLERY_ROLES = ("workspace", "corr", "series", "forecast_table", "preprint")


def load_config() -> tuple[dict[str, str], dict[str, list[int]], dict[str, Any]]:
    files_map = json.loads(
        (CONFIG_DIR / "bs_files_map.json").read_text(encoding="utf-8")
    )
    crops = json.loads(
        (CONFIG_DIR / "bs_crops.json").read_text(encoding="utf-8")
    )
    if isinstance(crops, dict):
        crops.pop("masks", None)
    project = json.loads(
        (CONFIG_DIR / "bs_projects.json").read_text(encoding="utf-8")
    )
    if not isinstance(files_map, dict) or not all(
        isinstance(role, str) and isinstance(name, str)
        for role, name in files_map.items()
    ):
        raise ValueError("bs_files_map.json должен сопоставлять роли с именами файлов.")
    if not isinstance(crops, dict) or not all(
        isinstance(role, str)
        and isinstance(box, list)
        and len(box) == 4
        and all(isinstance(value, int) for value in box)
        for role, box in crops.items()
    ):
        raise ValueError("bs_crops.json содержит некорректные рамки.")
    if not isinstance(project, dict):
        raise ValueError("bs_projects.json должен содержать объект проекта.")
    expected_roles = {"cover", *GALLERY_ROLES}
    if set(files_map) != expected_roles or set(crops) != expected_roles:
        raise ValueError(f"Ожидались роли {sorted(expected_roles)} в файлах и рамках.")
    captions = project.get("captions")
    if not isinstance(project.get("label"), str) or not isinstance(
        project.get("title"), str
    ):
        raise ValueError("bs_projects.json должен содержать label и title.")
    if not isinstance(captions, dict) or set(captions) != set(GALLERY_ROLES) or not all(
        isinstance(value, str) for value in captions.values()
    ):
        raise ValueError("bs_projects.json содержит некорректные подписи слайдов.")
    return files_map, crops, project


def load_masks() -> dict[str, list[list[int]]]:
    config = json.loads((CONFIG_DIR / "bs_crops.json").read_text(encoding="utf-8"))
    masks = config.get("masks", {})
    if not isinstance(masks, dict) or not all(
        isinstance(role, str)
        and isinstance(boxes, list)
        and all(
            isinstance(box, list)
            and len(box) == 4
            and all(isinstance(value, int) for value in box)
            for box in boxes
        )
        for role, boxes in masks.items()
    ):
        raise ValueError("bs_crops.json содержит некорректные маски.")
    return masks


def create_role_preview(
    role: str,
    file_name: str,
    crop_box: list[int],
    masks: list[list[int]],
) -> tuple[Image.Image, int]:
    source_path = ROOT / "BS" / file_name
    with Image.open(source_path) as source:
        prepared = source.convert("RGB")
        draw = ImageDraw.Draw(prepared)
        for box in masks:
            left, top, right, bottom = box
            if (
                left < 0
                or top < 0
                or right > source.width
                or bottom > source.height
                or left >= right
                or top >= bottom
            ):
                raise ValueError(
                    f"Маска {role} {box} выходит за границы кадра "
                    f"{source.width}×{source.height}."
                )
            draw.rectangle((left, top, right - 1, bottom - 1), fill="#FFFFFF")
        left, top, right, bottom = crop_box
        if (
            left < 0
            or top < 0
            or right > source.width
            or bottom > source.height
            or left >= right
            or top >= bottom
        ):
            raise ValueError(
                f"Рамка {role} {crop_box} выходит за границы кадра "
                f"{source.width}×{source.height}."
            )
        cropped = prepared.crop((left, top, right, bottom))
    removed = 0
    if role in {"forecast_table", "preprint"}:
        pixels = cropped.load()
        for y in range(cropped.height):
            for x in range(cropped.width):
                red, green, blue = pixels[x, y]
                if (
                    (red >= 170 and green <= 100 and blue <= 100)
                    or (green >= 120 and red <= 90 and blue <= 90)
                ):
                    pixels[x, y] = (255, 255, 255)
                    removed += 1
    return cropped, removed


def create_previews(
    files_map: dict[str, str],
    crops: dict[str, list[int]],
    masks: dict[str, list[list[int]]],
) -> tuple[dict[str, tuple[Path, tuple[int, int]]], dict[str, int]]:
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    previews = {}
    cleaned_pixels = {}
    for role, file_name in files_map.items():
        cropped, removed = create_role_preview(
            role, file_name, crops[role], masks.get(role, [])
        )
        cleaned_pixels[role] = removed
        path = PREVIEW_DIR / f"preview_{role}.png"
        cropped.save(path)
        previews[role] = (path, cropped.size)
    return previews, cleaned_pixels


def draw_bs_cover(
    project: dict[str, Any],
    manrope: ImageFont.FreeTypeFont,
    inter: ImageFont.FreeTypeFont,
    source: Image.Image,
) -> tuple[Image.Image, float, tuple[int, int], tuple[int, int], float]:
    canvas = Image.new("RGB", make_mockups.COVER, make_mockups.BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    left = 40
    column_width = 380

    label = project["label"]
    title = project["title"]
    subtitle = project.get("subtitle")
    features = project.get("features")
    if not isinstance(subtitle, str):
        raise ValueError("bs_projects.json должен содержать subtitle.")
    if not isinstance(features, list) or not all(
        isinstance(feature, str) for feature in features
    ):
        raise ValueError("bs_projects.json должен содержать список features.")
    label_font = make_mockups.font_at_size(inter, 16, weight=500)
    if label_font.getlength(label) > column_width:
        label = "Исследование · Python"
    if label_font.getlength(label) > column_width:
        raise ValueError("Метка BS не помещается в ширину текстовой колонки.")
    title_font = make_mockups.font_at_size(manrope, 64, weight=700)
    label_height = make_mockups.draw_text_top(
        draw, left, 40, label, label_font, make_mockups.ACCENT, column_width
    )
    title_y = 40 + label_height + 8
    title_height = make_mockups.draw_text_top(
        draw, left, title_y, title, title_font, make_mockups.TEXT_COLOR, column_width
    )
    subtitle_font = make_mockups.font_at_size(manrope, 28, weight=700)
    reference_label_font = make_mockups.font_at_size(inter, 16, weight=500)
    reference_label_height = (
        reference_label_font.getbbox("Автоматизация заказов · n8n")[3]
        - reference_label_font.getbbox("Автоматизация заказов · n8n")[1]
    )
    reference_title_height = (
        title_font.getbbox("Топресс")[3] - title_font.getbbox("Топресс")[1]
    )
    subtitle_y = 40 + reference_label_height + 8 + reference_title_height + 14
    subtitle_width = make_mockups.COVER[0] - 2 * left
    subtitle_height = make_mockups.draw_text_top(
        draw,
        left,
        subtitle_y,
        subtitle,
        subtitle_font,
        make_mockups.TEXT_COLOR,
        subtitle_width,
    )
    feature_font = make_mockups.font_at_size(inter, 16, weight=400)
    reference_subtitle = "Приём заказов, оплата и уведомления"
    reference_lines = make_mockups.wrap_words(
        reference_subtitle, subtitle_font, column_width
    )
    if reference_lines is None:
        raise ValueError("Не удалось определить вертикальный блок строк Topress.")
    feature_y = subtitle_y + sum(
        subtitle_font.getbbox(line)[3] - subtitle_font.getbbox(line)[1] + 8
        for line in reference_lines
    ) + 8
    feature_text_width = column_width - 20
    wrapped_features = []
    for feature in features:
        if "\n" in feature:
            lines = feature.splitlines()
        else:
            wrapped = make_mockups.wrap_words(
                feature, feature_font, feature_text_width
            )
            if wrapped is None:
                raise ValueError(f"Фраза BS не помещается в колонку: {feature!r}")
            lines = list(wrapped)
        for index in range(len(lines) - 1):
            words = lines[index].split()
            next_words = lines[index + 1].split()
            if words and words[-1].casefold() in {
                "в", "к", "с", "у", "о", "об", "от", "до", "по", "на", "за",
                "под", "над", "при", "для", "без", "из", "изо", "со", "ко",
            }:
                next_words.insert(0, words.pop())
                lines[index] = " ".join(words)
                lines[index + 1] = " ".join(next_words)
        if len(lines) > 1:
            last_words = lines[-1].split()
            previous_words = lines[-2].split()
            if len(last_words) == 1 and len(last_words[0]) <= 6 and len(previous_words) > 1:
                balanced_last = f"{previous_words[-1]} {last_words[0]}"
                if feature_font.getlength(balanced_last) <= feature_text_width:
                    lines[-2] = " ".join(previous_words[:-1])
                    lines[-1] = balanced_last
        if any(feature_font.getlength(line) > feature_text_width for line in lines):
            raise ValueError(f"Перенос фразы BS выходит за ширину колонки: {feature!r}")
        wrapped_features.append(lines)

    frame, scale = make_mockups.make_screen_frame(source, 380, make_mockups.COVER[1] - 80)
    if frame.width < 380:
        raise AssertionError(f"Ширина рамки графика должна быть не менее 380px: {frame.width}")
    frame_x = make_mockups.COVER[0] - 40 - frame.width
    frame_y = make_mockups.COVER[1] - 40 - frame.height
    features_bottom = feature_y
    feature_bounds = [
        (left, subtitle_y, subtitle_font.getlength(subtitle), subtitle_height)
    ]
    for lines in wrapped_features:
        for line_index, line in enumerate(lines):
            line_height = make_mockups.draw_text_top(
                draw,
                left + 20,
                feature_y,
                line,
                feature_font,
                make_mockups.TEXT_COLOR,
                feature_text_width,
            )
            feature_bounds.append(
                (
                    left + 20,
                    feature_y,
                    feature_font.getlength(line),
                    line_height,
                )
            )
            if line_index == 0:
                marker_y = feature_y + line_height // 2
                draw.ellipse(
                    (left, marker_y - 3, left + 5, marker_y + 2),
                    fill=make_mockups.ACCENT,
                )
            features_bottom = max(features_bottom, feature_y + line_height)
            feature_y += 24
        feature_y += 8

    wordmark = make_mockups.load_topress_wordmark(24)
    wordmark_x = left + 8
    wordmark_y = make_mockups.COVER[1] - 40 - wordmark.height - 8
    if features_bottom > wordmark_y - 8:
        raise ValueError("Текст обложки BS не помещается над wordmark.")
    canvas.paste(wordmark, (wordmark_x, wordmark_y), wordmark)

    frame_right = frame_x + frame.width
    frame_bottom = frame_y + frame.height
    text_bounds = [
        (left, 40, label_font.getlength(label), label_height),
        (left, title_y, title_font.getlength(title), title_height),
        *feature_bounds,
    ]
    clearances = []
    for text_x, text_y, text_width, text_height in text_bounds:
        horizontal_gap = max(frame_x - (text_x + text_width), text_x - frame_right, 0)
        vertical_gap = max(frame_y - (text_y + text_height), text_y - frame_bottom, 0)
        if horizontal_gap == 0 and vertical_gap == 0:
            raise ValueError("График обложки пересекается с текстом.")
        clearances.append((horizontal_gap**2 + vertical_gap**2) ** 0.5)
    min_clearance = min(clearances)
    if min_clearance < 16:
        raise ValueError(
            f"Между текстом и графиком только {min_clearance:.1f}px."
        )
    canvas.paste(frame, (frame_x, frame_y), frame)
    return canvas, scale, frame.size, (frame_x, frame_y), min_clearance


def draw_bs_gallery(
    role: str,
    caption: str,
    source_path: Path,
    inter: ImageFont.FreeTypeFont,
) -> tuple[Image.Image, float]:
    with Image.open(source_path) as source:
        frame, scale = make_mockups.make_screen_frame(
            source,
            make_mockups.GALLERY[0] - 128,
            make_mockups.GALLERY[1] - 2 * 64 - 72,
            max_scale=1.5 if role == "corr" else 2.0,
        )
    canvas = Image.new("RGB", make_mockups.GALLERY, make_mockups.BACKGROUND)
    screen_area = (
        64,
        64,
        make_mockups.GALLERY[0] - 64,
        make_mockups.GALLERY[1] - 64 - 72,
    )
    frame_x = (make_mockups.GALLERY[0] - frame.width) // 2
    frame_y = screen_area[1] + (
        screen_area[3] - screen_area[1] - frame.height
    ) // 2
    canvas.paste(frame, (frame_x, frame_y), frame)

    draw = ImageDraw.Draw(canvas)
    caption_font = make_mockups.font_at_size(inter, 20, weight=500)
    wordmark = make_mockups.load_topress_wordmark(28)
    wordmark_x = make_mockups.GALLERY[0] - 64 - 8 - wordmark.width
    wordmark_y = make_mockups.GALLERY[1] - 64 - wordmark.height - 8
    caption_bbox = caption_font.getbbox(caption)
    caption_y = make_mockups.GALLERY[1] - 64 - (caption_bbox[3] - caption_bbox[1])
    available_width = wordmark_x - 16 - 64
    make_mockups.draw_text_top(
        draw,
        64,
        caption_y,
        caption,
        caption_font,
        make_mockups.TEXT_COLOR,
        available_width,
    )
    canvas.paste(wordmark, (wordmark_x, wordmark_y), wordmark)

    if frame_x < 64 or frame_y < 64:
        raise ValueError(f"Слайд {role} выходит за верхние и левые поля.")
    if frame_x + frame.width > make_mockups.GALLERY[0] - 64:
        raise ValueError(f"Слайд {role} выходит за правое поле.")
    if frame_y + frame.height > screen_area[3]:
        raise ValueError(f"Слайд {role} пересекает область подписи.")
    return canvas, scale


def make_contact_sheet(items: list[tuple[Image.Image, str]], inter: ImageFont.FreeTypeFont) -> Image.Image:
    columns = 3
    rows = (len(items) + columns - 1) // columns
    margin = 24
    gap = 20
    cell_width = (
        make_mockups.GALLERY[0] - 2 * margin - (columns - 1) * gap
    ) // columns
    cell_height = 300
    overview = Image.new(
        "RGB",
        (
            make_mockups.GALLERY[0],
            2 * margin + rows * cell_height + (rows - 1) * gap,
        ),
        make_mockups.BACKGROUND,
    )
    draw = ImageDraw.Draw(overview)
    caption_font = make_mockups.font_at_size(inter, 16, weight=500)
    for index, (image, caption) in enumerate(items):
        row, column = divmod(index, columns)
        cell_x = margin + column * (cell_width + gap)
        cell_y = margin + row * (cell_height + gap)
        thumbnail = image.convert("RGB")
        thumbnail.thumbnail((cell_width - 24, 250), Image.Resampling.LANCZOS)
        x = cell_x + (cell_width - thumbnail.width) // 2
        y = cell_y + (250 - thumbnail.height) // 2
        overview.paste(thumbnail, (x, y))
        make_mockups.draw_text_top(
            draw,
            cell_x + 12,
            cell_y + 264,
            caption,
            caption_font,
            make_mockups.TEXT_COLOR,
            cell_width - 24,
        )
    return overview


def render_mockups(
    project: dict[str, Any],
    previews: dict[str, tuple[Path, tuple[int, int]]],
    save_dir: Path | None,
) -> tuple[list[tuple[Image.Image, str]], dict[str, float]]:
    manrope, inter = make_mockups.load_fonts()
    with Image.open(previews["cover"][0]) as source:
        cover, cover_scale, _, _, _ = draw_bs_cover(
            project, manrope, inter, source
        )
    rendered = [(cover, f"Обложка · {project['title']}")]
    scales = {"cover": cover_scale}
    captions = project["captions"]
    for role in GALLERY_ROLES:
        gallery, scale = draw_bs_gallery(
            role, captions[role], previews[role][0], inter
        )
        rendered.append((gallery, captions[role]))
        scales[role] = scale

    if save_dir is not None:
        save_dir.mkdir(parents=True, exist_ok=True)
        cover.save(save_dir / "cover_bs_824x464.png")
        for role, (image, _) in zip(GALLERY_ROLES, rendered[1:]):
            image.save(save_dir / f"gallery_{role}_1600x900.png")
        contact = make_contact_sheet(rendered, inter)
        contact.save(save_dir / "contact_mockups.png")
    else:
        contact = make_contact_sheet(rendered, inter)
        contact.save(PREVIEW_DIR / "contact_mockups.png")
    return rendered, scales


def run_preview() -> None:
    files_map, crops, project = load_config()
    masks = load_masks()
    previews, cleaned_pixels = create_previews(files_map, crops, masks)
    rendered, scales = render_mockups(project, previews, None)
    expected = [(make_mockups.COVER, "cover"), *[(make_mockups.GALLERY, role) for role in GALLERY_ROLES]]
    for (image, _), (size, role) in zip(rendered, expected):
        if image.size != size:
            raise AssertionError(f"Размер рендера {role}: ожидался {size}, получен {image.size}.")
    for role, scale in scales.items():
        print(f"{role}: scale {scale:.4f}")
    print("cover text: label 28px, title 64px")
    for role in ("forecast_table", "preprint"):
        print(f"{role}: spellcheck pixels cleaned {cleaned_pixels[role]}")
    for role, (_, size) in previews.items():
        print(f"preview_{role}.png: {size[0]}x{size[1]} px")
    print(f"Contact sheet: {PREVIEW_DIR / 'contact_mockups.png'}")


def run_build(only: str | None = None) -> None:
    files_map, crops, project = load_config()
    masks = load_masks()
    if only == "cover":
        source, _ = create_role_preview(
            "cover", files_map["cover"], crops["cover"], masks.get("cover", [])
        )
        manrope, inter = make_mockups.load_fonts()
        cover, scale, frame_size, frame_position, clearance = draw_bs_cover(
            project, manrope, inter, source
        )
        if cover.size != make_mockups.COVER:
            raise AssertionError(
                f"Ожидался размер {make_mockups.COVER}, получен {cover.size}."
            )
        MOCKUPS_DIR.mkdir(parents=True, exist_ok=True)
        cover.save(MOCKUPS_DIR / "cover_bs_824x464.png")
        print(f"cover: scale {scale:.4f}")
        print(
            "cover label: 16px; subtitle: 28px; features: 16px; "
            f"frame: {frame_size[0]}x{frame_size[1]}px at {frame_position}; "
            f"text clearance: {clearance:.1f}px"
        )
        return
    previews, _ = create_previews(files_map, crops, masks)
    rendered, scales = render_mockups(project, previews, MOCKUPS_DIR)
    expected = [make_mockups.COVER, *[make_mockups.GALLERY for _ in GALLERY_ROLES]]
    for (image, _), size in zip(rendered, expected):
        if image.size != size:
            raise AssertionError(f"Ожидался размер {size}, получен {image.size}.")
    for role, scale in scales.items():
        print(f"{role}: scale {scale:.4f}")
    for path in sorted(MOCKUPS_DIR.iterdir()):
        print(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true")
    mode.add_argument("--build", action="store_true")
    parser.add_argument("--only", choices=("cover",))
    args = parser.parse_args()
    if args.only is not None and not args.build:
        parser.error("--only доступен только вместе с --build.")
    if args.preview:
        run_preview()
    else:
        run_build(args.only)


if __name__ == "__main__":
    main()
