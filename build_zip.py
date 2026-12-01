"""Build the release ZIP: dist/combined_bounding_box_v<version>.zip

Usage:
    python build_zip.py            # build the ZIP
    python build_zip.py --version  # print the add-on version only

Install in Blender: Edit > Preferences > Add-ons > Install from Disk.
"""
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(HERE, "combined_bounding_box")


def read_version():
    with open(os.path.join(PKG, "__init__.py"), encoding="utf-8") as handle:
        match = re.search(r'"version":\s*\((\d+),\s*(\d+),\s*(\d+)\)', handle.read())
    if not match:
        sys.exit("Could not find the version in bl_info.")
    return "%s.%s.%s" % match.groups()


def main():
    version = read_version()
    if "--version" in sys.argv:
        print(version)
        return
    out_dir = os.path.join(HERE, "dist")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "combined_bounding_box_v%s.zip" % version)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for folder, dirs, names in os.walk(PKG):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in sorted(names):
                if name.endswith((".pyc", ".tmp")):
                    continue
                path = os.path.join(folder, name)
                archive.write(path, os.path.join("combined_bounding_box", os.path.relpath(path, PKG)))
    print("Built:", out)


if __name__ == "__main__":
    main()
