# SPDX-License-Identifier: Apache-2.0
"""Build the pure-Python AFS packages offline with the standard library."""
import argparse
import base64
import csv
import hashlib
import io
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parent
PACKAGES = [
    ("afsc", "afsc-reference", "0.1.0", "Versioned AFS-C sessions",
     (), "afsc-demo = afsc.__main__:run"),
    ("afs_edge", "afs-edge", "0.4.0", "Delegate dependent agent steps to an edge worker",
     ("afsc-reference==0.1.0",), None),
    ("afs_split", "afs-split", "0.1.0rc1", "Device and edge placement for agent workflows",
     ("afsc-reference==0.1.0", "afs-edge==0.4.0"), "afs-split = afs_split.__main__:main"),
]


def build(target, package, name, version, summary, dependencies, command):
    source = ROOT / "src" / package
    files = {package + "/" + path.name: path.read_bytes() for path in source.glob("*.py")}
    if package + "/__init__.py" not in files:
        raise ValueError(f"Missing source files for {package}")
    stem = name.replace("-", "_") + "-" + version
    info = stem + ".dist-info"
    meta = [
        "Metadata-Version: 2.4", "Name: " + name, "Version: " + version,
        "Summary: " + summary, "Requires-Python: >=3.10",
        "License-Expression: Apache-2.0", "License-File: LICENSE",
    ]
    meta.extend("Requires-Dist: " + dep for dep in dependencies)
    files[info + "/licenses/LICENSE"] = (ROOT / "LICENSE").read_bytes()
    files[info + "/METADATA"] = ("\n".join(meta) + "\n\n").encode()
    files[info + "/WHEEL"] = (b"Wheel-Version: 1.0\nGenerator: afs-build\n"
                              b"Root-Is-Purelib: true\nTag: py3-none-any\n")
    if command:
        files[info + "/entry_points.txt"] = ("[console_scripts]\n" + command + "\n").encode()

    record = io.StringIO()
    writer = csv.writer(record, lineterminator="\n")
    for filename, data in sorted(files.items()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        writer.writerow([filename, "sha256=" + digest, len(data)])
    writer.writerow([info + "/RECORD", "", ""])
    files[info + "/RECORD"] = record.getvalue().encode()

    path = target / (stem + "-py3-none-any.whl")
    with zipfile.ZipFile(path, "x") as archive:
        for filename, data in sorted(files.items()):
            entry = zipfile.ZipInfo(filename)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)
    print(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new directory for the wheels")
    target = parser.parse_args().destination
    if target.exists():
        parser.error("Choose a new output directory")
    target.mkdir(parents=True)
    for config in PACKAGES:
        build(target, *config)


if __name__ == "__main__":
    main()
