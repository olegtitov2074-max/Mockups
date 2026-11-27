from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


from . import renderers as make_mockups


def draw_bs_cover(
    project: dict[str, Any],
    manrope: ImageFont.FreeTypeFont,
    inter: ImageFont.FreeTypeFont,
    source: Image.Image,
    frame_width: int = 380,
    frame_height: int = 384,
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

    frame, scale = make_mockups.make_screen_frame(source, frame_width, frame_height)
    if frame.width < frame_width:
        raise AssertionError(
            f"Ширина рамки графика должна быть не менее {frame_width}px: {frame.width}"
        )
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
    max_scale: float | None = None,
) -> tuple[Image.Image, float]:
    if max_scale is None:
        max_scale = 1.5 if role == "corr" else 2.0
    with Image.open(source_path) as source:
        frame, scale = make_mockups.make_screen_frame(
            source,
            make_mockups.GALLERY[0] - 128,
            make_mockups.GALLERY[1] - 2 * 64 - 72,
            max_scale=max_scale,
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
