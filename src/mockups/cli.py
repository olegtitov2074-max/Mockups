import argparse

from .project import list_projects
from .runner import run_project


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Сборка портфолио-мокапов по конфигурации проекта."
    )
    parser.add_argument("--list", action="store_true", help="показать доступные проекты")
    parser.add_argument("--project", help="имя проекта из projects/")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--preview", action="store_true", help="создать кропы для проверки")
    modes.add_argument("--build", action="store_true", help="создать обложку и слайды")
    parser.add_argument("--only", metavar="ROLE", help="собрать только cover или одну роль")
    parser.add_argument("--out", metavar="DIR", help="каталог результата")
    args = parser.parse_args()

    if args.list:
        if args.project or args.preview or args.build or args.only or args.out:
            parser.error("--list используется отдельно.")
        for name in list_projects():
            print(name)
        return
    if not args.project:
        parser.error("укажите --project <имя> или --list.")
    if not args.preview and not args.build:
        parser.error("укажите --preview или --build.")
    if args.only and not args.build:
        parser.error("--only доступен только вместе с --build.")
    run_project(args.project, "build" if args.build else "preview", args.only, args.out)
