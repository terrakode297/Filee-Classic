"""Copy license and notice files for the active Python build environment."""

import re
import shutil
import sys
import sysconfig
from pathlib import Path


def main():
    site_packages = Path(sysconfig.get_paths()["purelib"])
    destination = Path(__file__).resolve().parents[1] / "LICENSES" / "python"
    if not site_packages.is_dir():
        raise SystemExit("Python site-packages directory was not found")

    destination.mkdir(parents=True, exist_ok=True)
    for old_file in destination.iterdir():
        if old_file.is_file():
            old_file.unlink()

    copied = 0
    for dist_info in sorted(site_packages.glob("*.dist-info")):
        dist_name = re.sub(r"[-_.]+", "-", dist_info.name[:-10])
        candidates = []
        for path in dist_info.rglob("*"):
            if not path.is_file():
                continue
            filename = path.name.lower()
            if re.search(r"license|licence|copying|notice", filename):
                candidates.append(path)

        for source in sorted(candidates):
            rel = source.relative_to(dist_info)
            suffix = "--".join(rel.parts)
            target = destination / (dist_name + "--" + suffix)
            shutil.copyfile(str(source), str(target))
            copied += 1

    if not copied:
        raise SystemExit("No third-party license files were found")
    print("Copied {0} package license/notice files to {1}".format(copied, destination))


if __name__ == "__main__":
    main()
