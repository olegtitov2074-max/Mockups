import argparse
import json
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
BRAND_DIR = ROOT / "src" / "brand"
COVER = (824, 464)
COVER_5X4 = (1000, 800)
GALLERY = (1600, 900)
BACKGROUND = "#F5F5EF"
TEXT_COLOR = "#242C28"
ACCENT = "#164D3C"
FRAME_COLOR = "#CBD3C7"
GALLERY_CAPTIONS = {
    "schedule": "График загрузки судов",
    "trip": "Карточка рейса",
    "ais": "Положение судна · внешний источник AIS",
    "windy": "Погодные условия · внешний источник Windy",
    "quality": "Регистрация обращений",
    "menu_widget": "Меню помощника во VK",
    "workspace": "Рабочая область проекта в VS Code",
}
TOPRESS_GALLERY_CAPTIONS = {
    "form_top": "Форма заказа на сайте",
    "form_order": "Выбор товара и количества",
    "n8n": "Сценарий автоматизации в n8n",
    "email_client": "Письмо клиенту со ссылкой на оплату",
    "email_manager": "Уведомление менеджеру о новом заказе",
    "sheet": "Учёт заказов в Google Таблице",
}
SMALL_ROLES = {"trip", "quality", "menu_widget", "workspace"}


def _set_font_axes(font: ImageFont.FreeTypeFont, label: str, expected: dict[str, int]) -> None:
    if not hasattr(font, "get_variation_axes") or not hasattr(font, "set_variation_by_axes"):
        raise RuntimeError(
            f"{label}: установленная Pillow/FreeType не поддерживает настройку осей вариативного шрифта."
        )

    try:
        axes = font.get_variation_axes()
    except Exception as exc:
        raise RuntimeError(f"{label}: не удалось получить оси вариативного шрифта: {exc}") from exc

    def axis_key(axis: dict[str, object]) -> str:
        name = axis.get("name", "")
        if isinstance(name, bytes):
            name = name.decode("utf-8", errors="replace")
        normalized = str(name).strip().lower()
        if normalized == "weight":
            return "wght"
        if normalized == "optical size":
            return "opsz"
        raise RuntimeError(f"{label}: обнаружена неизвестная ось {name!r}.")

    try:
        axis_keys = [axis_key(axis) for axis in axes]
        if set(axis_keys) != set(expected) or len(axis_keys) != len(expected):
            raise RuntimeError(
                f"{label}: ожидались оси {list(expected)}, получены {axis_keys}."
            )
        values = [expected[key] for key in axis_keys]
        descriptions = []
        for axis, key, value in zip(axes, axis_keys, values):
            name = axis.get("name", key)
            if isinstance(name, bytes):
                name = name.decode("utf-8", errors="replace")
            descriptions.append(
                f"{name} (min={axis['minimum']}, default={axis['default']}, "
                f"max={axis['maximum']})"
            )
        selected = ", ".join(f"{key}={value}" for key, value in zip(axis_keys, values))
        print(f"{label} axes: {', '.join(descriptions)}; selected: {selected}")
        font.set_variation_by_axes(values)
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(f"{label}: не удалось установить оси {expected}: {exc}") from exc


def load_fonts() -> tuple[ImageFont.FreeTypeFont, ImageFont.FreeTypeFont]:
    try:
        manrope = ImageFont.truetype(str(BRAND_DIR / "Manrope-Variable.ttf"), 64)
        inter = ImageFont.truetype(str(BRAND_DIR / "Inter-Variable.ttf"), 32)
    except OSError as exc:
        raise RuntimeError(f"Не удалось загрузить файл шрифта: {exc}") from exc

    _set_font_axes(manrope, "Manrope", {"wght": 700})
    _set_font_axes(inter, "Inter", {"opsz": 14, "wght": 400})
    return manrope, inter


def create_font_test() -> Path:
    manrope, inter = load_fonts()
    image = Image.new("RGB", (1600, 400), "#F5F5EF")
    draw = ImageDraw.Draw(image)
    color = "#242C28"
    draw.text((64, 48), "Иное дело!", font=manrope, fill=color)
    draw.text(
        (64, 190),
        "Понятнее работать каждый день. 0123456789 № 27 · 10:45 · 15%",
        font=inter,
        fill=color,
    )

    output = ROOT / "output" / "preview" / "font_test.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)
    assert image.size == (1600, 400)
    return output


def load_config() -> tuple[
    dict[str, str],
    dict[str, list[int]],
    dict[str, dict[str, object]],
    dict[str, list[list[int]]],
]:
    config_dir = ROOT / "config"
    files_map = json.loads((config_dir / "files_map.json").read_text(encoding="utf-8"))
    crops = json.loads((config_dir / "crops.json").read_text(encoding="utf-8"))
    projects = json.loads((config_dir / "projects.json").read_text(encoding="utf-8"))
    masks = json.loads((config_dir / "masks.json").read_text(encoding="utf-8"))
    return files_map, crops, projects, masks


def crop_role(role: str, file_name: str, crop_box: list[int] | None) -> Image.Image:
    if crop_box is None:
        raise ValueError(f"нет рамки обрезки для {role}")
    if len(crop_box) != 4 or any(not isinstance(value, int) for value in crop_box):
        raise ValueError(f"Некорректная рамка обрезки для {role}: {crop_box}")

    source_path = ROOT / file_name
    with Image.open(source_path) as source:
        left, top, right, bottom = crop_box
        if left < 0 or top < 0 or right > source.width or bottom > source.height:
            raise ValueError(
                f"Рамка обрезки для {role} выходит за границы кадра "
                f"{source.width}×{source.height}: {crop_box}"
            )
        if left >= right or top >= bottom:
            raise ValueError(f"Некорректная рамка обрезки для {role}: {crop_box}")
        return source.crop(crop_box)


def make_preview() -> list[tuple[str, tuple[int, int]]]:
    files_map, crops, _, masks = load_config()
    preview_dir = ROOT / "output" / "preview"
    preview_dir.mkdir(parents=True, exist_ok=True)
    cropped: list[tuple[str, tuple[int, int]]] = []

    for role, file_name in files_map.items():
        image = crop_role(role, file_name, crops.get(role))
        for mask_box in masks.get(role, []):
            apply_mask(image, role, mask_box)
        image.save(preview_dir / f"{role}.png")
        cropped.append((role, image.size))

    zoom_dir = preview_dir / "zoom"
    zoom_dir.mkdir(parents=True, exist_ok=True)
    for role in ("schedule", "quality"):
        with Image.open(preview_dir / f"{role}.png") as image:
            zoom = image.resize(
                (image.width * 2, image.height * 2),
                Image.Resampling.NEAREST,
            )
            zoom.save(zoom_dir / f"{role}_x2.png")

    with Image.open(preview_dir / "schedule.png") as image:
        edge = image.crop((600, 0, 795, 80))
        edge.resize(
            (edge.width * 4, edge.height * 4),
            Image.Resampling.NEAREST,
        ).save(zoom_dir / "schedule_edge_x4.png")

    _, inter = load_fonts()
    label_font = inter.font_variant(size=16)
    columns, rows = 3, 2
    cell_width, cell_height = 500, 360
    contact = Image.new(
        "RGB",
        (columns * cell_width, rows * cell_height),
        "#F5F5EF",
    )
    draw = ImageDraw.Draw(contact)
    for index, (role, size) in enumerate(cropped):
        row, column = divmod(index, columns)
        cell_x, cell_y = column * cell_width, row * cell_height
        image = Image.open(preview_dir / f"{role}.png")
        image.thumbnail((460, 300), Image.Resampling.LANCZOS)
        x = cell_x + (cell_width - image.width) // 2
        y = cell_y + 12 + (300 - image.height) // 2
        contact.paste(image, (x, y))
        draw.text(
            (cell_x + 16, cell_y + 322),
            f"{role} · {size[0]}×{size[1]} px",
            font=label_font,
            fill="#242C28",
        )
    contact.save(preview_dir / "contact_preview.png")
    return cropped


def make_topress_preview() -> list[tuple[str, tuple[int, int]]]:
    config_dir = ROOT / "config"
    files_map = json.loads(
        (config_dir / "topress_files_map.json").read_text(encoding="utf-8")
    )
    crops = json.loads(
        (config_dir / "topress_crops.json").read_text(encoding="utf-8")
    )
    masks = json.loads(
        (config_dir / "topress_masks.json").read_text(encoding="utf-8")
    )
    preview_dir = ROOT / "output" / "topress" / "preview"
    preview_dir.mkdir(parents=True, exist_ok=True)
    cropped: list[tuple[str, tuple[int, int]]] = []

    for role, file_name in files_map.items():
        source_path = ROOT / "Topress" / file_name
        with Image.open(source_path) as source:
            image = source.copy()
        for mask_box in masks.get(role, []):
            apply_solid_mask(image, role, mask_box, "#CBD3C7")

        crop_box = crops.get(role)
        if (
            crop_box is None
            or len(crop_box) != 4
            or any(not isinstance(value, int) for value in crop_box)
        ):
            raise ValueError(f"Некорректная рамка обрезки для {role}: {crop_box}")
        left, top, right, bottom = crop_box
        if (
            left < 0
            or top < 0
            or right > image.width
            or bottom > image.height
            or left >= right
            or top >= bottom
        ):
            raise ValueError(
                f"Рамка обрезки для {role} выходит за границы кадра "
                f"{image.width}×{image.height}: {crop_box}"
            )

        result = image.crop(crop_box)
        result.save(preview_dir / f"{role}.png")
        cropped.append((role, result.size))

    zoom_dir = preview_dir / "zoom"
    zoom_dir.mkdir(parents=True, exist_ok=True)
    for role in ("email_client", "email_manager", "sheet", "form_top"):
        with Image.open(preview_dir / f"{role}.png") as image:
            zoom = image.resize(
                (image.width * 2, image.height * 2),
                Image.Resampling.NEAREST,
            )
            zoom.save(zoom_dir / f"{role}_x2.png")

    _, inter = load_fonts()
    label_font = inter.font_variant(size=16)
    columns, rows = 3, 2
    cell_width, cell_height = 500, 360
    contact = Image.new(
        "RGB",
        (columns * cell_width, rows * cell_height),
        "#F5F5EF",
    )
    draw = ImageDraw.Draw(contact)
    for index, (role, size) in enumerate(cropped):
        row, column = divmod(index, columns)
        cell_x, cell_y = column * cell_width, row * cell_height
        with Image.open(preview_dir / f"{role}.png") as image:
            thumbnail = image.convert("RGB")
            thumbnail.thumbnail((460, 300), Image.Resampling.LANCZOS)
        x = cell_x + (cell_width - thumbnail.width) // 2
        y = cell_y + 12 + (300 - thumbnail.height) // 2
        contact.paste(thumbnail, (x, y))
        draw.text(
            (cell_x + 16, cell_y + 322),
            f"{role} · {size[0]}×{size[1]} px",
            font=label_font,
            fill="#242C28",
        )
    contact.save(preview_dir / "contact_preview.png")
    return cropped


def apply_solid_mask(
    image: Image.Image,
    role: str,
    mask_box: list[int],
    color: str,
) -> None:
    if len(mask_box) != 4 or any(not isinstance(value, int) for value in mask_box):
        raise ValueError(f"Некорректная маска для {role}: {mask_box}")
    left, top, right, bottom = mask_box
    if (
        left < 0
        or top < 0
        or right > image.width
        or bottom > image.height
        or left >= right
        or top >= bottom
    ):
        raise ValueError(
            f"Маска для {role} выходит за границы кадра "
            f"{image.width}×{image.height}: {mask_box}"
        )
    ImageDraw.Draw(image).rectangle(
        (left, top, right - 1, bottom - 1),
        fill=color,
    )


def apply_mask(image: Image.Image, role: str, mask_box: list[int]) -> None:
    if len(mask_box) != 4 or any(not isinstance(value, int) for value in mask_box):
        raise ValueError(f"Некорректная маска для {role}: {mask_box}")
    left, top, right, bottom = mask_box
    if (
        left < 0
        or top < 0
        or right > image.width
        or bottom > image.height
        or left >= right
        or top >= bottom
    ):
        raise ValueError(f"Маска для {role} выходит за границы обрезки: {mask_box}")

    pixels = image.convert("RGB")
    neighbors = []
    for x in range(left, right):
        if top > 0:
            neighbors.append(pixels.getpixel((x, top - 1)))
        if bottom < image.height:
            neighbors.append(pixels.getpixel((x, bottom)))
    for y in range(top, bottom):
        if left > 0:
            neighbors.append(pixels.getpixel((left - 1, y)))
        if right < image.width:
            neighbors.append(pixels.getpixel((right, y)))
    if not neighbors:
        raise ValueError(f"Не удалось определить цвет рядом с маской для {role}: {mask_box}")

    color, count = Counter(neighbors).most_common(1)[0]
    color_hex = "#{:02X}{:02X}{:02X}".format(*color)
    print(
        f"{role} mask {mask_box}: fill {color_hex} "
        f"(most common adjacent pixel color: {count}/{len(neighbors)})"
    )
    ImageDraw.Draw(image).rectangle(
        (left, top, right - 1, bottom - 1),
        fill=color,
    )


def prepare_logo() -> list[tuple[Path, tuple[int, int]]]:
    candidates_dir = ROOT / "output" / "preview" / "logo_candidates"
    output_dir = ROOT / "output" / "preview" / "logo_ready"
    output_dir.mkdir(parents=True, exist_ok=True)

    source_path = candidates_dir / "logo_a.png"
    with Image.open(source_path) as source:
        source_rgb = source.convert("RGB")
        background = (244, 244, 239)
        ink = (36, 44, 40)
        background_luma = sum(c * w for c, w in zip(background, (0.2126, 0.7152, 0.0722)))
        ink_luma = sum(c * w for c, w in zip(ink, (0.2126, 0.7152, 0.0722)))
        denominator = background_luma - ink_luma
        rgba = Image.new("RGBA", source_rgb.size, (*ink, 0))
        src_pixels = source_rgb.load()
        dst_pixels = rgba.load()
        for y in range(source_rgb.height):
            for x in range(source_rgb.width):
                red, green, blue = src_pixels[x, y]
                brightness = (
                    red * 0.2126 + green * 0.7152 + blue * 0.0722
                )
                alpha = round(
                    255
                    * min(
                        1.0,
                        max(0.0, (background_luma - brightness) / denominator),
                    )
                )
                dst_pixels[x, y] = (*ink, alpha)
        wordmark_path = output_dir / "logo_wordmark.png"
        rgba.save(wordmark_path)

    symbol_path = candidates_dir / "symbol.png"
    with Image.open(symbol_path) as source:
        if source.width <= 16 or source.height <= 16:
            raise ValueError("symbol.png слишком мал для удаления рамки 8 px.")
        symbol = source.crop((8, 8, source.width - 8, source.height - 8))
        ready_symbol_path = output_dir / "logo_symbol.png"
        symbol.save(ready_symbol_path)

    return [
        (wordmark_path, rgba.size),
        (ready_symbol_path, symbol.size),
    ]


def font_at_size(
    font: ImageFont.FreeTypeFont,
    size: int,
    weight: int | None = None,
) -> ImageFont.FreeTypeFont:
    variant = font.font_variant(size=size)
    if weight is None:
        return variant

    axes = variant.get_variation_axes()
    values = []
    for axis in axes:
        name = axis.get("name", "")
        if isinstance(name, bytes):
            name = name.decode("utf-8", errors="replace")
        normalized = str(name).strip().lower()
        if normalized == "weight":
            value = weight
        elif normalized == "optical size":
            value = 14
        else:
            raise RuntimeError(f"Неизвестная ось шрифта Inter: {name!r}")
        if not axis["minimum"] <= value <= axis["maximum"]:
            raise RuntimeError(f"Значение оси {name!r}={value} вне диапазона.")
        values.append(value)
    try:
        variant.set_variation_by_axes(values)
    except Exception as exc:
        raise RuntimeError(f"Не удалось выбрать Inter weight={weight}: {exc}") from exc
    return variant


def wrap_words(text: str, font: ImageFont.FreeTypeFont, max_width: float) -> list[str] | None:
    lines = []
    current = ""
    for word in text.split():
        if font.getlength(word) > max_width:
            return None
        candidate = f"{current} {word}".strip()
        if current and font.getlength(candidate) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def fit_single_line(
    font: ImageFont.FreeTypeFont,
    text: str,
    max_width: float,
    preferred_size: int,
    minimum_size: int,
    weight: int | None = None,
) -> tuple[ImageFont.FreeTypeFont, int]:
    for size in range(preferred_size, minimum_size - 1, -1):
        variant = font_at_size(font, size, weight=weight)
        if variant.getlength(text) <= max_width:
            return variant, size
    raise ValueError(
        f"Текст {text!r} не помещается в {max_width:.1f}px даже при размере "
        f"{minimum_size}px."
    )


def fit_wrapped_text(
    font: ImageFont.FreeTypeFont,
    text: str,
    max_width: float,
    preferred_size: int,
    minimum_size: int,
    weight: int | None = None,
) -> tuple[ImageFont.FreeTypeFont, int, list[str]]:
    for size in range(preferred_size, minimum_size - 1, -1):
        variant = font_at_size(font, size, weight=weight)
        lines = wrap_words(text, variant, max_width)
        if lines is not None:
            return variant, size, lines
    raise ValueError(
        f"Текст {text!r} не помещается в {max_width:.1f}px даже при размере "
        f"{minimum_size}px."
    )


def draw_text_top(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: str,
    max_width: float | None = None,
) -> int:
    width = font.getlength(text)
    if max_width is not None and width > max_width:
        raise ValueError(f"Текст {text!r} выходит за ширину {max_width:.1f}px.")
    bbox = font.getbbox(text)
    draw.text((x, y - bbox[1]), text, font=font, fill=fill)
    return bbox[3] - bbox[1]


def load_wordmark(height: int) -> Image.Image:
    wordmark_path = ROOT / "output" / "preview" / "logo_ready" / "logo_wordmark.png"
    if not wordmark_path.is_file():
        raise FileNotFoundError(f"Не найден подготовленный wordmark: {wordmark_path}")
    with Image.open(wordmark_path) as source:
        width = round(source.width * height / source.height)
        return source.convert("RGBA").resize(
            (width, height),
            Image.Resampling.LANCZOS,
        )


def load_topress_wordmark(height: int) -> Image.Image:
    wordmark_path = BRAND_DIR / "logo-inoy-wordmark.png"
    if not wordmark_path.is_file():
        raise FileNotFoundError(f"Не найден wordmark Topress: {wordmark_path}")
    with Image.open(wordmark_path) as source:
        width = round(source.width * height / source.height)
        return source.convert("RGBA").resize(
            (width, height),
            Image.Resampling.LANCZOS,
        )


def make_screen_frame(
    source: Image.Image,
    max_width: int,
    max_height: int,
    max_scale: float | None = None,
) -> tuple[Image.Image, float]:
    inner_max_width = max_width - 4
    inner_max_height = max_height - 4
    scale = min(
        inner_max_width / source.width,
        inner_max_height / source.height,
    )
    if max_scale is not None:
        scale = min(scale, max_scale)
    if scale <= 0:
        raise ValueError("Недостаточно места для экрана.")

    inner_size = (
        max(1, round(source.width * scale)),
        max(1, round(source.height * scale)),
    )
    resized = source.convert("RGB").resize(inner_size, Image.Resampling.LANCZOS)
    frame_size = (inner_size[0] + 4, inner_size[1] + 4)
    frame = Image.new("RGBA", frame_size, (0, 0, 0, 0))
    frame_draw = ImageDraw.Draw(frame)
    frame_draw.rounded_rectangle(
        (0, 0, frame_size[0] - 1, frame_size[1] - 1),
        radius=8,
        fill=FRAME_COLOR,
    )
    inner_mask = Image.new("L", inner_size, 0)
    ImageDraw.Draw(inner_mask).rounded_rectangle(
        (0, 0, inner_size[0] - 1, inner_size[1] - 1),
        radius=6,
        fill=255,
    )
    frame.paste(resized, (2, 2), inner_mask)
    return frame, scale


def draw_cover(
    project: dict[str, object],
    manrope: ImageFont.FreeTypeFont,
    inter: ImageFont.FreeTypeFont,
    source_image: Image.Image | None = None,
    frame_width: int = 332,
    frame_height: int = 384,
) -> tuple[Image.Image, int, int, float, dict[str, int]]:
    canvas = Image.new("RGB", COVER, BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    left = 40
    column_width = 380

    label = str(project["label"])
    title = str(project["title"])
    subtitle = str(project["subtitle"])
    bullets = project["bullets"]
    if not isinstance(bullets, list) or not all(isinstance(item, str) for item in bullets):
        raise ValueError("projects.json: bullets должен быть списком строк.")

    label_font = font_at_size(inter, 16, weight=500)
    title_font, title_size = fit_single_line(
        manrope,
        title,
        column_width,
        64,
        56,
        weight=700,
    )
    subtitle_font, subtitle_size, subtitle_lines = fit_wrapped_text(
        manrope,
        subtitle,
        column_width,
        28,
        20,
        weight=700,
    )
    bullet_font = font_at_size(inter, 16)

    cursor_y = 40
    label_height = draw_text_top(
        draw, left, cursor_y, label, label_font, ACCENT, column_width
    )
    cursor_y += label_height + 8
    title_y = cursor_y
    title_height = draw_text_top(
        draw, left, cursor_y, title, title_font, TEXT_COLOR, column_width
    )
    cursor_y += title_height + 14

    subtitle_y = cursor_y
    subtitle_line_height = subtitle_size + 8
    for line in subtitle_lines:
        draw_text_top(
            draw, left, cursor_y, line, subtitle_font, TEXT_COLOR, column_width
        )
        cursor_y += subtitle_line_height
    cursor_y += 8

    bullets_y = cursor_y
    bullets_bottom = bullets_y
    bullet_text_width = column_width - 20
    for bullet in bullets:
        lines = wrap_words(bullet, bullet_font, bullet_text_width)
        if lines is None:
            raise ValueError(f"Bullet {bullet!r} не помещается в колонку.")
        for line_index, line in enumerate(lines):
            line_height = draw_text_top(
                draw,
                left + 20,
                cursor_y,
                line,
                bullet_font,
                TEXT_COLOR,
                bullet_text_width,
            )
            bullets_bottom = max(bullets_bottom, cursor_y + line_height)
            if line_index == 0:
                marker_y = cursor_y + line_height // 2
                draw.ellipse(
                    (left, marker_y - 3, left + 5, marker_y + 2),
                    fill=ACCENT,
                )
            cursor_y += 24
        cursor_y += 4

    wordmark = load_wordmark(24)
    guard = 8
    logo_x = left + guard
    logo_y = COVER[1] - 40 - wordmark.height - guard
    if cursor_y > logo_y - guard:
        raise ValueError("Текст обложки не помещается над wordmark.")
    if logo_y - bullets_bottom < 24:
        raise ValueError("Между последним пунктом и wordmark должно быть не менее 24px.")
    canvas.paste(wordmark, (logo_x, logo_y), wordmark)

    if source_image is None:
        preview_path = ROOT / "output" / "preview" / "menu_widget.png"
        if not preview_path.is_file():
            raise FileNotFoundError(f"Не найден кроп menu_widget: {preview_path}")
        with Image.open(preview_path) as source:
            frame, scale = make_screen_frame(source, frame_width, frame_height)
    else:
        frame, scale = make_screen_frame(source_image, frame_width, frame_height)
    frame_x = COVER[0] - 40 - frame.width
    frame_y = (COVER[1] - frame.height) // 2
    if frame_x < left + column_width + 32:
        raise ValueError("Экран обложки пересекается с текстовой колонкой.")
    canvas.paste(frame, (frame_x, frame_y), frame)

    if logo_x < left + guard or logo_y < 40 or logo_x + wordmark.width > left + column_width:
        raise ValueError("Wordmark выходит за охранное поле обложки.")
    positions = {
        "title": title_y,
        "subtitle": subtitle_y,
        "bullets": bullets_y,
        "wordmark": logo_y,
    }
    return canvas, title_size, subtitle_size, scale, positions


def draw_gallery(
    role: str,
    caption: str,
    inter: ImageFont.FreeTypeFont,
    source_image: Image.Image | None = None,
    max_scale: float | None = None,
) -> tuple[Image.Image, float]:
    if max_scale is None and role in SMALL_ROLES:
        max_scale = 2.0
    if source_image is None:
        preview_path = ROOT / "output" / "preview" / f"{role}.png"
        if not preview_path.is_file():
            raise FileNotFoundError(f"Не найден кроп {role}: {preview_path}")
        with Image.open(preview_path) as source:
            frame, scale = make_screen_frame(
                source,
                GALLERY[0] - 128,
                GALLERY[1] - 2 * 64 - 72,
                max_scale=max_scale,
            )
    else:
        frame, scale = make_screen_frame(
            source_image,
            GALLERY[0] - 128,
            GALLERY[1] - 2 * 64 - 72,
            max_scale=max_scale,
        )

    canvas = Image.new("RGB", GALLERY, BACKGROUND)
    screen_area = (64, 64, GALLERY[0] - 64, GALLERY[1] - 64 - 72)
    frame_x = (GALLERY[0] - frame.width) // 2
    frame_y = screen_area[1] + (screen_area[3] - screen_area[1] - frame.height) // 2
    canvas.paste(frame, (frame_x, frame_y), frame)

    draw = ImageDraw.Draw(canvas)
    caption_font = font_at_size(inter, 20, weight=500)
    wordmark = load_wordmark(28)
    guard = 8
    wordmark_x = GALLERY[0] - 64 - guard - wordmark.width
    wordmark_y = GALLERY[1] - 64 - wordmark.height - guard
    caption_height = caption_font.getbbox(caption)[3] - caption_font.getbbox(caption)[1]
    caption_y = GALLERY[1] - 64 - caption_height
    available_caption_width = wordmark_x - 16 - 64
    draw_text_top(
        draw,
        64,
        caption_y,
        caption,
        caption_font,
        TEXT_COLOR,
        available_caption_width,
    )
    canvas.paste(wordmark, (wordmark_x, wordmark_y), wordmark)

    if frame_x < 64 or frame_y < 64:
        raise ValueError(f"Кроп {role} выходит за поля галереи.")
    if frame_x + frame.width > GALLERY[0] - 64:
        raise ValueError(f"Кроп {role} выходит за правое поле галереи.")
    if frame_y + frame.height > screen_area[3]:
        raise ValueError(f"Кроп {role} пересекает область подписи.")
    return canvas, scale


def build_oceanai_gallery_only(role: str) -> tuple[Path, tuple[int, int], float]:
    if role not in GALLERY_CAPTIONS:
        raise ValueError(f"Неизвестная роль OceanAI: {role}.")

    files_map, crops, _, masks = load_config()
    if role not in files_map:
        raise ValueError(f"В files_map.json отсутствует роль {role}.")
    source = crop_role(role, files_map[role], crops.get(role))
    for mask_box in masks.get(role, []):
        apply_mask(source, role, mask_box)

    _, inter = load_fonts()
    gallery, scale = draw_gallery(role, GALLERY_CAPTIONS[role], inter, source)
    output_path = ROOT / "output" / "mockups" / f"gallery_{role}_1600x900.png"
    if output_path.exists():
        raise FileExistsError(f"Отказ от перезаписи существующего файла: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    gallery.save(output_path)
    with Image.open(output_path) as result:
        if result.size != GALLERY:
            raise AssertionError(
                f"Размер {output_path.name}: ожидался {GALLERY}, получен {result.size}."
            )
    return output_path, gallery.size, scale


def draw_topress_cover(
    project: dict[str, object],
    manrope: ImageFont.FreeTypeFont,
    inter: ImageFont.FreeTypeFont,
    source_image: Image.Image | None = None,
    frame_width: int = 332,
    frame_height: int = 384,
) -> tuple[Image.Image, int, int, float]:
    canvas = Image.new("RGB", COVER, BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    left = 40
    column_width = 380

    label = str(project["label"])
    title = str(project["title"])
    subtitle = str(project["subtitle"])
    bullets = project["bullets"]
    if not isinstance(bullets, list) or not all(isinstance(item, str) for item in bullets):
        raise ValueError("topress_projects.json: bullets должен быть списком строк.")

    label_font = font_at_size(inter, 16, weight=500)
    title_font, title_size = fit_single_line(
        manrope, title, column_width, 64, 56, weight=700
    )
    subtitle_font, subtitle_size, subtitle_lines = fit_wrapped_text(
        manrope, subtitle, column_width, 28, 20, weight=700
    )
    bullet_font = font_at_size(inter, 16)

    cursor_y = 40
    label_height = draw_text_top(
        draw, left, cursor_y, label, label_font, ACCENT, column_width
    )
    cursor_y += label_height + 8
    title_height = draw_text_top(
        draw, left, cursor_y, title, title_font, TEXT_COLOR, column_width
    )
    cursor_y += title_height + 14

    for line in subtitle_lines:
        line_height = draw_text_top(
            draw, left, cursor_y, line, subtitle_font, TEXT_COLOR, column_width
        )
        cursor_y += line_height + 8
    cursor_y += 8

    bullets_y = cursor_y
    bullets_bottom = bullets_y
    bullet_text_width = column_width - 20
    for bullet in bullets:
        lines = wrap_words(bullet, bullet_font, bullet_text_width)
        if lines is None:
            raise ValueError(f"Bullet {bullet!r} не помещается в колонку.")
        for line_index, line in enumerate(lines):
            line_height = draw_text_top(
                draw,
                left + 20,
                cursor_y,
                line,
                bullet_font,
                TEXT_COLOR,
                bullet_text_width,
            )
            bullets_bottom = max(bullets_bottom, cursor_y + line_height)
            if line_index == 0:
                marker_y = cursor_y + line_height // 2
                draw.ellipse(
                    (left, marker_y - 3, left + 5, marker_y + 2),
                    fill=ACCENT,
                )
            cursor_y += 24
        cursor_y += 8

    wordmark = load_topress_wordmark(24)
    logo_x = left + 8
    logo_y = COVER[1] - 40 - wordmark.height - 8
    if cursor_y > logo_y - 8:
        raise ValueError("Текст обложки Topress не помещается над wordmark.")
    if logo_y - bullets_bottom < 24:
        raise ValueError("Между последним пунктом и wordmark должно быть не менее 24px.")
    canvas.paste(wordmark, (logo_x, logo_y), wordmark)

    if source_image is None:
        preview_path = ROOT / "output" / "topress" / "preview" / "form_order.png"
        if not preview_path.is_file():
            raise FileNotFoundError(f"Не найден кроп form_order: {preview_path}")
        with Image.open(preview_path) as source:
            frame, scale = make_screen_frame(source, frame_width, frame_height)
    else:
        frame, scale = make_screen_frame(source_image, frame_width, frame_height)
    frame_x = COVER[0] - 40 - frame.width
    frame_y = (COVER[1] - frame.height) // 2
    if frame_x < left + column_width + 32:
        raise ValueError("Экран обложки Topress пересекается с текстовой колонкой.")
    canvas.paste(frame, (frame_x, frame_y), frame)
    return canvas, title_size, subtitle_size, scale


def draw_marketplace_cover(
    copy: dict[str, object],
    manrope: ImageFont.FreeTypeFont,
    inter: ImageFont.FreeTypeFont,
    source_image: Image.Image,
    config: dict[str, object],
) -> tuple[Image.Image, dict[str, object]]:
    width = int(config["canvas_width"])
    height = int(config["canvas_height"])
    safe_margin = int(config["safe_margin"])
    text_x = int(config["text_x"])
    text_y = int(config["text_y"])
    text_width = int(config["text_width"])
    frame_x = int(config["frame_x"])
    frame_y = int(config["frame_y"])
    frame_width = int(config["frame_width"])
    frame_height = int(config["frame_height"])
    if (width, height) != COVER_5X4:
        raise ValueError(f"Обложка cover_5x4 должна быть {COVER_5X4}, получено {(width, height)}.")
    if safe_margin < round(width * 0.06):
        raise ValueError("Безопасное поле cover_5x4 должно быть не менее 6% ширины.")

    canvas = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    bounds: list[tuple[int, int, float, int]] = []
    label = str(copy["label"])
    title = str(copy["title"])
    subtitle = str(copy["subtitle"])
    label_font, _ = fit_single_line(inter, label, text_width, 16, 12, weight=500)
    title_font, title_size = fit_single_line(
        manrope, title, text_width, 64, 40, weight=700
    )
    subtitle_font, subtitle_size, subtitle_lines = fit_wrapped_text(
        manrope, subtitle, text_width, 28, 20, weight=700
    )

    cursor_y = text_y
    label_height = draw_text_top(
        draw, text_x, cursor_y, label, label_font, ACCENT, text_width
    )
    bounds.append((text_x, cursor_y, label_font.getlength(label), label_height))
    cursor_y += label_height + 8
    title_height = draw_text_top(
        draw, text_x, cursor_y, title, title_font, TEXT_COLOR, text_width
    )
    title_bounds = (text_x, cursor_y, title_font.getlength(title), title_height)
    bounds.append(title_bounds)
    cursor_y += title_height + 14

    for line in subtitle_lines:
        line_height = draw_text_top(
            draw, text_x, cursor_y, line, subtitle_font, TEXT_COLOR, text_width
        )
        bounds.append((text_x, cursor_y, subtitle_font.getlength(line), line_height))
        cursor_y += line_height + 8
    cursor_y += 4

    bullets = copy.get("bullets", copy.get("features"))
    if not isinstance(bullets, list) or not all(isinstance(item, str) for item in bullets):
        raise ValueError("Для cover_5x4 требуется список строк bullets или features.")
    bullet_font = font_at_size(inter, 16)
    bullet_text_width = text_width - 20
    for bullet in bullets:
        lines: list[str] = []
        for paragraph in bullet.splitlines() or [bullet]:
            wrapped = wrap_words(paragraph, bullet_font, bullet_text_width)
            if wrapped is None:
                raise ValueError(f"Пункт обложки {bullet!r} не помещается в текстовую колонку.")
            lines.extend(wrapped)
        for line_index, line in enumerate(lines):
            line_height = draw_text_top(
                draw,
                text_x + 20,
                cursor_y,
                line,
                bullet_font,
                TEXT_COLOR,
                bullet_text_width,
            )
            bounds.append(
                (text_x + 20, cursor_y, bullet_font.getlength(line), line_height)
            )
            if line_index == 0:
                marker_y = cursor_y + line_height // 2
                draw.ellipse(
                    (text_x, marker_y - 3, text_x + 5, marker_y + 2),
                    fill=ACCENT,
                )
            cursor_y += 24
        cursor_y += 8

    frame, scale = make_screen_frame(
        source_image,
        frame_width,
        frame_height,
        max_scale=float(config["max_scale"]) if config.get("max_scale") is not None else None,
    )
    frame_bounds = (frame_x, frame_y, frame_x + frame.width, frame_y + frame.height)
    safe_right = width - safe_margin
    safe_bottom = height - safe_margin
    if (
        frame_x < safe_margin
        or frame_y < safe_margin
        or frame_bounds[2] > safe_right
        or frame_bounds[3] > safe_bottom
    ):
        raise ValueError(f"Ключевой визуальный элемент обложки выходит за поля: {frame_bounds}.")
    for x, y, text_width_px, text_height_px in bounds:
        if (
            x < safe_margin
            or y < safe_margin
            or x + text_width_px > safe_right
            or y + text_height_px > safe_bottom
        ):
            raise ValueError(
                f"Текст обложки выходит за безопасное поле: {(x, y, text_width_px, text_height_px)}."
            )
        if (
            x < frame_bounds[2]
            and x + text_width_px > frame_bounds[0]
            and y < frame_bounds[3]
            and y + text_height_px > frame_bounds[1]
        ):
            raise ValueError("Текст cover_5x4 пересекается с ключевым визуальным элементом.")

    canvas.paste(frame, (frame_x, frame_y), frame)
    return canvas, {
        "title_bounds": title_bounds,
        "text_bounds": bounds,
        "frame_bounds": frame_bounds,
        "frame_size": frame.size,
        "scale": scale,
        "title_size": title_size,
        "subtitle_size": subtitle_size,
    }


def draw_safe_widescreen_cover(
    source_image: Image.Image,
    config: dict[str, object],
) -> tuple[Image.Image, dict[str, object]]:
    width = int(config["canvas_width"])
    height = int(config["canvas_height"])
    scale = float(config["scale"])
    if (width, height) != GALLERY:
        raise ValueError(f"Обложка cover_16x9_safe должна быть {GALLERY}, получено {(width, height)}.")
    if config.get("background") != "sample_edges":
        raise ValueError("Для cover_16x9_safe background должен быть 'sample_edges'.")
    if abs(scale - height / source_image.height) > 1e-9:
        raise ValueError("Масштаб cover_16x9_safe должен подгонять 5:4 обложку по высоте.")

    source = source_image.convert("RGB")
    source_pixels = source.load()
    edge_pixels = [
        *(source_pixels[x, 0] for x in range(source.width)),
        *(source_pixels[x, source.height - 1] for x in range(source.width)),
        *(source_pixels[0, y] for y in range(1, source.height - 1)),
        *(source_pixels[source.width - 1, y] for y in range(1, source.height - 1)),
    ]
    background = Counter(edge_pixels).most_common(1)[0][0]
    central_size = (round(source.width * scale), round(source.height * scale))
    expected_central_width = round(COVER_5X4[0] * height / COVER_5X4[1])
    if source.size != COVER_5X4 or central_size != (expected_central_width, height):
        raise ValueError(
            f"Ожидалась cover_5x4 {COVER_5X4} с центральной зоной "
            f"{(expected_central_width, height)}, получено {source.size} -> {central_size}."
        )

    central = source.resize(central_size, Image.Resampling.LANCZOS)
    if any(
        max(abs(channel - background[index]) for index, channel in enumerate(pixel)) > 1
        for pixel in (
            *(central.getpixel((x, 0)) for x in range(central.width)),
            *(central.getpixel((x, central.height - 1)) for x in range(central.width)),
            *(central.getpixel((0, y)) for y in range(1, central.height - 1)),
            *(central.getpixel((central.width - 1, y)) for y in range(1, central.height - 1)),
        )
    ):
        raise ValueError("Края cover_5x4 отличаются от цвета фона больше чем на 1 канал.")

    supersampled = Image.new("RGB", (width * 2, height * 2), background)
    central_2x = central.resize(
        (central.width * 2, central.height * 2),
        Image.Resampling.NEAREST,
    )
    central_x = (supersampled.width - central_2x.width) // 2
    supersampled.paste(central_2x, (central_x, 0))
    result = supersampled.resize((width, height), Image.Resampling.BOX)

    left_seam = (width - central.width) // 2
    right_seam = left_seam + central.width
    seam_max_delta = 0
    for y in range(height):
        for first_x, second_x in (
            (left_seam, left_seam + 1),
            (right_seam, right_seam + 1),
        ):
            first = result.getpixel((first_x, y))
            second = result.getpixel((second_x, y))
            delta = max(abs(first[channel] - second[channel]) for channel in range(3))
            seam_max_delta = max(seam_max_delta, delta)
            if delta > 1 or max(
                abs(channel - background[index])
                for index, channel in enumerate(first)
            ) > 1 or max(
                abs(channel - background[index])
                for index, channel in enumerate(second)
            ) > 1:
                raise ValueError(
                    f"Стык центральной зоны с фоном заметен: x={first_x}/{second_x}, "
                    f"y={y}, delta={delta}."
                )

    return result, {
        "central_bounds": (
            (width - central.width) / 2,
            0,
            (width + central.width) / 2,
            height,
        ),
        "central_size": central.size,
        "background": background,
        "scale": scale,
        "seam_max_delta": seam_max_delta,
    }


def draw_topress_gallery(
    role: str,
    caption: str,
    inter: ImageFont.FreeTypeFont,
    source_image: Image.Image | None = None,
    max_scale: float = 2.0,
) -> tuple[Image.Image, float]:
    if source_image is None:
        preview_path = ROOT / "output" / "topress" / "preview" / f"{role}.png"
        if not preview_path.is_file():
            raise FileNotFoundError(f"Не найден кроп Topress {role}: {preview_path}")
        with Image.open(preview_path) as source:
            frame, scale = make_screen_frame(
                source,
                GALLERY[0] - 128,
                GALLERY[1] - 2 * 64 - 72,
                max_scale=max_scale,
            )
    else:
        frame, scale = make_screen_frame(
            source_image,
            GALLERY[0] - 128,
            GALLERY[1] - 2 * 64 - 72,
            max_scale=max_scale,
        )

    canvas = Image.new("RGB", GALLERY, BACKGROUND)
    screen_area = (64, 64, GALLERY[0] - 64, GALLERY[1] - 64 - 72)
    frame_x = (GALLERY[0] - frame.width) // 2
    frame_y = screen_area[1] + (screen_area[3] - screen_area[1] - frame.height) // 2
    canvas.paste(frame, (frame_x, frame_y), frame)

    draw = ImageDraw.Draw(canvas)
    caption_font = font_at_size(inter, 20, weight=500)
    wordmark = load_topress_wordmark(28)
    wordmark_x = GALLERY[0] - 64 - 8 - wordmark.width
    wordmark_y = GALLERY[1] - 64 - wordmark.height - 8
    caption_bbox = caption_font.getbbox(caption)
    caption_height = caption_bbox[3] - caption_bbox[1]
    caption_y = GALLERY[1] - 64 - caption_height
    available_caption_width = wordmark_x - 16 - 64
    draw_text_top(
        draw,
        64,
        caption_y,
        caption,
        caption_font,
        TEXT_COLOR,
        available_caption_width,
    )
    canvas.paste(wordmark, (wordmark_x, wordmark_y), wordmark)

    if frame_x < 64 or frame_y < 64:
        raise ValueError(f"Кроп Topress {role} выходит за поля галереи.")
    if frame_x + frame.width > GALLERY[0] - 64:
        raise ValueError(f"Кроп Topress {role} выходит за правое поле галереи.")
    if frame_y + frame.height > screen_area[3]:
        raise ValueError(f"Кроп Topress {role} пересекает область подписи.")
    return canvas, scale


def make_contact_mockups(
    items: list[tuple[Path, str]],
    inter: ImageFont.FreeTypeFont,
) -> Image.Image:
    columns = 3
    rows = (len(items) + columns - 1) // columns
    margin = 24
    gap = 20
    cell_width = (GALLERY[0] - 2 * margin - (columns - 1) * gap) // columns
    cell_height = 300
    overview = Image.new(
        "RGB",
        (GALLERY[0], 2 * margin + rows * cell_height + (rows - 1) * gap),
        BACKGROUND,
    )
    draw = ImageDraw.Draw(overview)
    caption_font = font_at_size(inter, 16, weight=500)

    for index, (path, caption) in enumerate(items):
        row, column = divmod(index, columns)
        cell_x = margin + column * (cell_width + gap)
        cell_y = margin + row * (cell_height + gap)
        with Image.open(path) as source:
            thumbnail = source.convert("RGB")
            thumbnail.thumbnail((cell_width - 24, 250), Image.Resampling.LANCZOS)
        x = cell_x + (cell_width - thumbnail.width) // 2
        y = cell_y + (250 - thumbnail.height) // 2
        overview.paste(thumbnail, (x, y))
        draw_text_top(
            draw,
            cell_x + 12,
            cell_y + 264,
            caption,
            caption_font,
            TEXT_COLOR,
            cell_width - 24,
        )
    return overview


def build_mockups() -> tuple[
    list[tuple[Path, tuple[int, int]]],
    int,
    int,
    dict[str, float],
    dict[str, int],
]:
    make_preview()
    files_map, _, projects, _ = load_config()
    project = projects.get("oceanai")
    if not isinstance(project, dict):
        raise ValueError("В projects.json отсутствует проект oceanai.")
    manrope, inter = load_fonts()
    output_dir = ROOT / "output" / "mockups"
    output_dir.mkdir(parents=True, exist_ok=True)

    images: list[tuple[Path, tuple[int, int]]] = []
    scales: dict[str, float] = {}
    cover, title_size, subtitle_size, cover_scale, cover_positions = draw_cover(
        project, manrope, inter
    )
    cover_path = output_dir / "cover_oceanai_824x464.png"
    cover.save(cover_path)
    images.append((cover_path, COVER))
    scales["cover menu_widget"] = cover_scale

    for role, caption in GALLERY_CAPTIONS.items():
        if role not in files_map:
            raise ValueError(f"В files_map.json отсутствует роль {role}.")
        gallery, scale = draw_gallery(role, caption, inter)
        gallery_path = output_dir / f"gallery_{role}_1600x900.png"
        gallery.save(gallery_path)
        images.append((gallery_path, GALLERY))
        scales[f"gallery {role}"] = scale

    overview = make_contact_mockups(
        [(path, "Обложка · OceanAI" if index == 0 else GALLERY_CAPTIONS[role])
         for index, (path, role) in enumerate(
             [(cover_path, "cover")] + [
                 (output_dir / f"gallery_{role}_1600x900.png", role)
                 for role in GALLERY_CAPTIONS
             ]
         )],
        inter,
    )
    contact_path = output_dir / "contact_mockups.png"
    overview.save(contact_path)
    images.append((contact_path, overview.size))

    expected = {cover_path: COVER}
    expected.update(
        {
            output_dir / f"gallery_{role}_1600x900.png": GALLERY
            for role in GALLERY_CAPTIONS
        }
    )
    for path, size in images[:-1]:
        with Image.open(path) as result:
            if result.size != expected[path] or result.size != size:
                raise AssertionError(f"Размер {path.name}: ожидался {expected[path]}, получен {result.size}.")
    return images, title_size, subtitle_size, scales, cover_positions


def build_topress_mockups() -> tuple[
    list[tuple[Path, tuple[int, int]]],
    int,
    int,
    dict[str, float],
]:
    make_topress_preview()
    projects = json.loads(
        (ROOT / "config" / "topress_projects.json").read_text(encoding="utf-8")
    )
    project = projects.get("topress")
    if not isinstance(project, dict):
        raise ValueError("В topress_projects.json отсутствует проект topress.")
    manrope, inter = load_fonts()
    output_dir = ROOT / "output" / "topress" / "mockups"
    output_dir.mkdir(parents=True, exist_ok=True)

    images: list[tuple[Path, tuple[int, int]]] = []
    scales: dict[str, float] = {}
    cover, title_size, subtitle_size, cover_scale = draw_topress_cover(
        project, manrope, inter
    )
    cover_path = output_dir / "cover_topress_824x464.png"
    cover.save(cover_path)
    images.append((cover_path, COVER))
    scales["cover form_order"] = cover_scale

    for role, caption in TOPRESS_GALLERY_CAPTIONS.items():
        gallery, scale = draw_topress_gallery(role, caption, inter)
        gallery_path = output_dir / f"gallery_{role}_1600x900.png"
        gallery.save(gallery_path)
        images.append((gallery_path, GALLERY))
        scales[f"gallery {role}"] = scale

    contact = make_contact_mockups(
        [(cover_path, "Обложка · Топресс")]
        + [
            (output_dir / f"gallery_{role}_1600x900.png", caption)
            for role, caption in TOPRESS_GALLERY_CAPTIONS.items()
        ],
        inter,
    )
    contact_path = output_dir / "contact_mockups.png"
    contact.save(contact_path)
    images.append((contact_path, contact.size))

    expected = {cover_path: COVER}
    expected.update(
        {
            output_dir / f"gallery_{role}_1600x900.png": GALLERY
            for role in TOPRESS_GALLERY_CAPTIONS
        }
    )
    for path, size in images[:-1]:
        with Image.open(path) as result:
            if result.size != expected[path] or result.size != size:
                raise AssertionError(
                    f"Размер {path.name}: ожидался {expected[path]}, получен {size}."
                )
    return images, title_size, subtitle_size, scales


def extract_logo_candidates() -> list[Path]:
    import pymupdf

    pdf_path = next(ROOT.glob("*Brand Kit1.pdf"), None)
    if pdf_path is None:
        raise FileNotFoundError("Не найден файл бренд-кита *Brand Kit1.pdf")

    output_dir = ROOT / "output" / "preview"
    output_dir.mkdir(parents=True, exist_ok=True)
    candidate_dir = output_dir / "logo_candidates"
    candidate_dir.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(pdf_path) as document:
        if len(document) < 1:
            raise ValueError("В бренд-ките нет страниц.")
        page = document[0]
        pixmap = page.get_pixmap(dpi=300, alpha=False)
        page_image_path = output_dir / "brandkit_p1.png"
        pixmap.save(page_image_path)
        page_image = Image.open(page_image_path).convert("RGB")
        scale_x = page_image.width / page.rect.width
        scale_y = page_image.height / page.rect.height

    def crop_pdf_rect(rect: tuple[float, float, float, float]) -> Image.Image:
        left, top, right, bottom = rect
        pixel_box = (
            round(left * scale_x),
            round(top * scale_y),
            round(right * scale_x),
            round(bottom * scale_y),
        )
        return page_image.crop(pixel_box)

    logo_a = crop_pdf_rect((88, 280, 898, 600))
    logo_b = crop_pdf_rect((80, 275, 900, 676))
    symbol = crop_pdf_rect((1078, 230, 1538, 730))

    def remove_flat_brand_background(candidate: Image.Image) -> Image.Image:
        rgba = candidate.convert("RGBA")
        pixels = rgba.load()
        for y in range(rgba.height):
            for x in range(rgba.width):
                red, green, blue, _ = pixels[x, y]
                if (red, green, blue) == (245, 245, 239):
                    pixels[x, y] = (red, green, blue, 0)
        return rgba

    logo_a = remove_flat_brand_background(logo_a)
    logo_b = remove_flat_brand_background(logo_b)

    candidates = {
        "logo_a.png": logo_a,
        "logo_b.png": logo_b,
        "symbol.png": symbol,
    }
    paths = []
    for name, image in candidates.items():
        path = candidate_dir / name
        image.save(path)
        paths.append(path)
    return paths


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", choices=("oceanai", "topress"), default="oceanai")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--extract-logo", action="store_true")
    parser.add_argument("--prepare-logo", action="store_true")
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--only", metavar="ROLE")
    args = parser.parse_args()

    if args.only is not None and (not args.build or args.project != "oceanai"):
        parser.error("--only доступен только вместе с --build для проекта oceanai.")

    if args.project == "topress":
        if args.extract_logo or args.prepare_logo:
            parser.error("Для проекта topress режимы logo не поддерживаются.")
        if not args.preview and not args.build:
            parser.error("Для проекта topress укажите --preview или --build.")
        if args.preview:
            for role, size in make_topress_preview():
                print(f"{role}: {size[0]}x{size[1]} px")
        if args.build:
            images, title_size, subtitle_size, scales = build_topress_mockups()
            for path, size in images:
                print(f"{path}: {size[0]}x{size[1]} px")
            print(f"title: {title_size}px; subtitle: {subtitle_size}px")
            for name, scale in scales.items():
                print(f"{name} scale: {scale:.4f}")
        raise SystemExit(0)

    if args.preview:
        for role, size in make_preview():
            print(f"{role}: {size[0]}x{size[1]} px")
    if args.extract_logo:
        for candidate in extract_logo_candidates():
            print(f"Кандидат логотипа: {candidate}")
    if args.prepare_logo:
        for candidate, size in prepare_logo():
            print(f"{candidate}: {size[0]}x{size[1]} px")
    if args.build:
        if args.only is not None:
            path, size, scale = build_oceanai_gallery_only(args.only)
            print(f"{path}: {size[0]}x{size[1]} px")
            print(f"gallery {args.only} scale: {scale:.4f}")
        else:
            images, title_size, subtitle_size, scales, cover_positions = build_mockups()
            for path, size in images:
                print(f"{path}: {size[0]}x{size[1]} px")
            print(f"title: {title_size}px; subtitle: {subtitle_size}px")
            print(
                "cover y: "
                + ", ".join(f"{name}={position}px" for name, position in cover_positions.items())
            )
            for name, scale in scales.items():
                print(f"{name} scale: {scale:.4f}")
    if not args.preview and not args.extract_logo and not args.prepare_logo and not args.build:
        print(f"Создано: {create_font_test()}")
