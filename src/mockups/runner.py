from pathlib import Path
from typing import Any

from PIL import Image

from . import bs_renderer, renderers
from .crops import prepare_image
from .project import ROOT, load_project


def _render_cover(
    project: dict[str, Any],
    image: Image.Image,
    manrope: Any,
    inter: Any,
) -> tuple[Image.Image, dict[str, Any]]:
    cover = project["cover"]
    if project["layout"] == "oceanai":
        result, title_size, subtitle_size, scale, positions = renderers.draw_cover(
            project["copy"],
            manrope,
            inter,
            source_image=image,
            frame_width=cover["frame_width"],
            frame_height=cover["frame_height"],
        )
        return result, {
            "title_size": title_size,
            "subtitle_size": subtitle_size,
            "scale": scale,
            "positions": positions,
        }
    if project["layout"] == "topress":
        result, title_size, subtitle_size, scale = renderers.draw_topress_cover(
            project["copy"],
            manrope,
            inter,
            source_image=image,
            frame_width=cover["frame_width"],
            frame_height=cover["frame_height"],
        )
        return result, {
            "title_size": title_size,
            "subtitle_size": subtitle_size,
            "scale": scale,
        }
    copy = project["copy"]
    bs_copy = {
        "label": copy["label"],
        "title": copy["title"],
        "subtitle": copy["subtitle"],
        "features": copy["features"],
    }
    result, scale, frame_size, frame_position, clearance = bs_renderer.draw_bs_cover(
        bs_copy,
        manrope,
        inter,
        image,
        frame_width=cover["frame_width"],
        frame_height=cover["frame_height"],
    )
    return result, {
        "scale": scale,
        "frame_size": frame_size,
        "frame_position": frame_position,
        "clearance": clearance,
    }


def _render_marketplace_cover(
    project: dict[str, Any],
    image: Image.Image,
    manrope: Any,
    inter: Any,
) -> tuple[Image.Image, dict[str, Any]]:
    config = project["cover_5x4"]
    result, metadata = renderers.draw_marketplace_cover(
        project["copy"],
        manrope,
        inter,
        image,
        config,
    )
    return result, metadata


def _render_safe_marketplace_cover(
    project: dict[str, Any],
    image: Image.Image,
    manrope: Any,
    inter: Any,
) -> tuple[Image.Image, dict[str, Any]]:
    cover_5x4, content = _render_marketplace_cover(
        project,
        image,
        manrope,
        inter,
    )
    config = project["cover_16x9_safe"]
    result, metadata = renderers.draw_safe_widescreen_cover(cover_5x4, config)
    central_left, central_top, central_right, central_bottom = metadata[
        "central_bounds"
    ]
    safe_margin = (
        project["cover_5x4"]["safe_margin"] * config["scale"]
    )
    for x, y, text_width, text_height in content["text_bounds"]:
        if (
            central_left + x * config["scale"] < central_left + safe_margin
            or central_top + y * config["scale"] < central_top + safe_margin
            or central_left + (x + text_width) * config["scale"]
            > central_right - safe_margin
            or central_top + (y + text_height) * config["scale"]
            > central_bottom - safe_margin
        ):
            raise ValueError("Текст cover_16x9_safe вышел за безопасную зону 5:4.")
    frame_x, frame_y, frame_right, frame_bottom = content["frame_bounds"]
    if (
        central_left + frame_x * config["scale"] < central_left + safe_margin
        or central_top + frame_y * config["scale"] < central_top + safe_margin
        or central_left + frame_right * config["scale"] > central_right - safe_margin
        or central_top + frame_bottom * config["scale"] > central_bottom - safe_margin
    ):
        raise ValueError("Ключевой визуальный элемент вышел за безопасную зону 5:4.")
    metadata["content"] = content
    return result, metadata


def _render_slide(
    project: dict[str, Any],
    slide: dict[str, Any],
    image: Image.Image,
    preview_path: Path,
    inter: Any,
) -> tuple[Image.Image, float]:
    layout = project["layout"]
    if layout == "oceanai":
        with Image.open(preview_path) as preview:
            return renderers.draw_gallery(
                slide["role"],
                slide["caption"],
                inter,
                source_image=preview,
                max_scale=slide.get("max_scale"),
            )
    if layout == "topress":
        with Image.open(preview_path) as preview:
            return renderers.draw_topress_gallery(
                slide["role"],
                slide["caption"],
                inter,
                source_image=preview,
                max_scale=slide.get("max_scale", 2.0),
            )
    image.save(preview_path)
    return bs_renderer.draw_bs_gallery(
        slide["role"],
        slide["caption"],
        preview_path,
        inter,
        max_scale=slide.get("max_scale"),
    )


def run_project(
    name: str,
    mode: str,
    only: str | None = None,
    out: str | None = None,
) -> None:
    project = load_project(name)
    output_dir = Path(out).resolve() if out else ROOT / project["output_dir"]
    preview_dir = output_dir / "preview" if out else ROOT / project["preview_dir"]
    preview_dir.mkdir(parents=True, exist_ok=True)

    if mode == "preview" and only is not None:
        requested = {only}
        if only == "cover":
            requested = {project["cover"]["source_role"]}
        elif only == "cover_5x4":
            requested = {project["cover_5x4"]["source_role"]}
        elif only == "cover_16x9_safe":
            requested = {project["cover_16x9_safe"]["source_role"]}
        else:
            known_roles = {slide["role"] for slide in project["slides"]}
            if only not in known_roles:
                raise ValueError(f"Неизвестная роль {only!r} для проекта {name}.")
            requested = {
                slide["source_role"] for slide in project["slides"]
                if slide["role"] == only
            }
    elif only == "cover":
        requested = {project["cover"]["source_role"]}
    elif only == "cover_5x4":
        requested = {project["cover_5x4"]["source_role"]}
    elif only == "cover_16x9_safe":
        requested = {project["cover_16x9_safe"]["source_role"]}
    elif only:
        slide = next(
            (item for item in project["slides"] if item["role"] == only),
            None,
        )
        if slide is None:
            raise ValueError(f"Неизвестная роль {only!r} для проекта {name}.")
        requested = {slide["source_role"]}
    else:
        requested = {project["cover"]["source_role"]}
        requested.update(slide["source_role"] for slide in project["slides"])

    images: dict[str, Image.Image] = {}
    cleaned: dict[str, int] = {}
    for role in project["images"]:
        if role not in requested:
            continue
        image, removed = prepare_image(ROOT, role, project["images"][role])
        images[role] = image
        cleaned[role] = removed
        preview_path = preview_dir / f"{project['preview_prefix']}{role}.png"
        image.save(preview_path)
        print(f"{role}: {image.width}x{image.height} px")
        if removed:
            print(f"{role}: spellcheck pixels cleaned {removed}")

    if mode == "preview":
        if only == "cover_5x4":
            manrope, inter = renderers.load_fonts()
            cover_image, metadata = _render_marketplace_cover(
                project,
                images[project["cover_5x4"]["source_role"]],
                manrope,
                inter,
            )
            preview_path = preview_dir / "cover_5x4_preview.png"
            cover_image.save(preview_path)
            print(
                f"{preview_path}: {cover_image.width}x{cover_image.height} px; "
                f"frame={metadata['frame_bounds']}, title={metadata['title_bounds']}"
            )
        elif only == "cover_16x9_safe":
            manrope, inter = renderers.load_fonts()
            cover_image, metadata = _render_safe_marketplace_cover(
                project,
                images[project["cover_16x9_safe"]["source_role"]],
                manrope,
                inter,
            )
            preview_path = preview_dir / "cover_16x9_safe_preview.png"
            cover_image.save(preview_path)
            print(
                f"{preview_path}: {cover_image.width}x{cover_image.height} px; "
                f"central={metadata['central_bounds']}, "
                f"seam delta={metadata['seam_max_delta']}"
            )
        return

    manrope, inter = renderers.load_fonts()
    if only == "cover_5x4":
        cover_config = project["cover_5x4"]
        cover_image, metadata = _render_marketplace_cover(
            project,
            images[cover_config["source_role"]],
            manrope,
            inter,
        )
        cover_output_dir = (
            Path(out).resolve() if out else ROOT / cover_config["output_dir"]
        )
        cover_paths = [
            cover_output_dir / cover_config["filename_png"],
            cover_output_dir / cover_config["filename_jpg"],
        ]
        existing_paths = [path for path in cover_paths if path.exists()]
        if existing_paths:
            raise FileExistsError(
                "Отказ от перезаписи существующих файлов: "
                + ", ".join(str(path) for path in existing_paths)
            )
        cover_output_dir.mkdir(parents=True, exist_ok=True)
        cover_image.save(cover_paths[0], format="PNG")
        cover_image.save(cover_paths[1], format="JPEG", quality=95, subsampling=0)
        for path in cover_paths:
            print(f"{path}: {cover_image.width}x{cover_image.height} px")
        print(
            f"cover_5x4 scale: {metadata['scale']:.4f}; "
            f"frame={metadata['frame_bounds']}; title={metadata['title_bounds']}"
        )
        return
    if only == "cover_16x9_safe":
        cover_config = project["cover_16x9_safe"]
        cover_image, metadata = _render_safe_marketplace_cover(
            project,
            images[cover_config["source_role"]],
            manrope,
            inter,
        )
        cover_output_dir = (
            Path(out).resolve() if out else ROOT / cover_config["output_dir"]
        )
        cover_paths = [
            cover_output_dir / cover_config["filename_png"],
            cover_output_dir / cover_config["filename_jpg"],
        ]
        existing_paths = [path for path in cover_paths if path.exists()]
        if existing_paths:
            raise FileExistsError(
                "Отказ от перезаписи существующих файлов: "
                + ", ".join(str(path) for path in existing_paths)
            )
        cover_output_dir.mkdir(parents=True, exist_ok=True)
        cover_image.save(cover_paths[0], format="PNG")
        cover_image.save(cover_paths[1], format="JPEG", quality=95, subsampling=0)
        for path in cover_paths:
            print(f"{path}: {cover_image.width}x{cover_image.height} px")
        print(
            f"cover_16x9_safe scale: {metadata['scale']:.4f}; "
            f"central={metadata['central_bounds']}; "
            f"seam delta={metadata['seam_max_delta']}"
        )
        return

    output_dir.mkdir(parents=True, exist_ok=True)
    build_cover = only is None or only == "cover"
    selected_slides = [
        slide for slide in project["slides"]
        if only is None or slide["role"] == only
    ]

    cover_image: Image.Image | None = None
    cover_meta: dict[str, Any] = {}
    if build_cover:
        cover_image, cover_meta = _render_cover(
            project,
            images[project["cover"]["source_role"]],
            manrope,
            inter,
        )
        cover_path = output_dir / project["cover_filename"]
        cover_image.save(cover_path)
        with Image.open(cover_path) as saved:
            if saved.size != renderers.COVER:
                raise AssertionError(f"Некорректный размер обложки: {saved.size}")
        print(f"{cover_path}: {cover_image.width}x{cover_image.height} px")
        if "scale" in cover_meta:
            print(f"cover scale: {cover_meta['scale']:.4f}")
        if "frame_size" in cover_meta:
            print(
                f"cover graph: {cover_meta['frame_size'][0]}x"
                f"{cover_meta['frame_size'][1]} px"
            )

    rendered_slides: list[tuple[Image.Image, str]] = []
    contact_items: list[tuple[Path, str]] = []
    if cover_image is not None:
        if project["layout"] == "bs":
            cover_caption = f"Обложка · {project['copy']['title']}"
        else:
            cover_caption = f"Обложка · {project['display_name']}"
        contact_items.append((output_dir / project["cover_filename"], cover_caption))
        rendered_slides.append((cover_image, cover_caption))

    scales: dict[str, float] = {}
    for slide in selected_slides:
        source_role = slide["source_role"]
        preview_path = preview_dir / f"{project['preview_prefix']}{source_role}.png"
        gallery, scale = _render_slide(
            project,
            slide,
            images[source_role],
            preview_path,
            inter,
        )
        filename = project["gallery_filename"].format(role=slide["role"])
        gallery_path = output_dir / filename
        gallery.save(gallery_path)
        with Image.open(gallery_path) as saved:
            if saved.size != renderers.GALLERY:
                raise AssertionError(f"Некорректный размер слайда {filename}: {saved.size}")
        print(f"{gallery_path}: {gallery.width}x{gallery.height} px")
        print(f"gallery {slide['role']} scale: {scale:.4f}")
        scales[slide["role"]] = scale
        rendered_slides.append((gallery, slide["caption"]))
        contact_items.append((gallery_path, slide["caption"]))

    if only is not None:
        return
    contact_path = output_dir / project["contact_filename"]
    if project["layout"] == "bs":
        contact = bs_renderer.make_contact_sheet(rendered_slides, inter)
    else:
        contact = renderers.make_contact_mockups(contact_items, inter)
    contact.save(contact_path)
    print(f"{contact_path}: {contact.width}x{contact.height} px")
