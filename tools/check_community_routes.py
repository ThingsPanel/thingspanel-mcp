"""Fail on Community manifest routes missing from the selected backend checkout."""
import argparse
import json
import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "thingspanel_mcp"


def operations(name):
    return json.loads((PACKAGE / f"{name}_manifest.json").read_text(encoding="utf-8"))["operations"]


def declarations(source):
    for line in source.splitlines():
        if not line.startswith("//encore:api "):
            continue
        attrs = dict(re.findall(r"(\w+)=(\S+)", line))
        for method in attrs.get("method", "").split(","):
            if method and "path" in attrs:
                yield method, attrs["path"]


def matches(op, declarations):
    for method, template in declarations:
        if method == op["method"] and (
            template == op["path"] or
            ("*" in template and op["path"].startswith(template.split("*", 1)[0]))
        ):
            return True
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", type=Path)
    parser.add_argument("--list-unmapped", action="store_true")
    args = parser.parse_args()
    source = args.backend / "community-api/community/routes.go"
    v1 = set(re.findall(r'"([A-Z]+ /api/v1/[^"]+)"\s*:', source.read_text()))
    mapped = {op["method"] + " " + op["path"] for op in operations("community")}
    missing = sorted(mapped - v1)
    by_file = {}
    for op in operations("encore"):
        file = args.backend / op["source_ref"].split(":", 1)[1]
        if file not in by_file:
            by_file[file] = list(declarations(file.read_text()))
        if not matches(op, by_file[file]):
            missing.append(op["tool_name"])
    if missing:
        raise SystemExit("Review missing routes\n" + "\n".join(missing))
    print(f"{len(mapped)} v1 routes and {len(operations('encore'))} Encore entries matched")
    print(f"{len(v1 - mapped)} v1 declarations outside the community extension")
    if args.list_unmapped:
        print("\n".join(sorted(v1 - mapped)))


if __name__ == "__main__":
    main()
