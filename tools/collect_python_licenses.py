"""Copy license and notice files for the active Python build environment."""

import re
import shutil
import sysconfig
from pathlib import Path
from importlib import metadata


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
    for dist in sorted(metadata.distributions(path=[str(site_packages)]), key=lambda d: (d.metadata.get("Name", "").lower(), d.version)):
        dist_name = re.sub(r"[^A-Za-z0-9.-]+", "-", dist.metadata.get("Name", "unknown"))
        version = re.sub(r"[^A-Za-z0-9.-]+", "-", dist.version)
        for rel in sorted(dist.files or (), key=str):
            if not re.search(r"license|licence|copying|notice", Path(str(rel)).name, re.IGNORECASE):
                continue
            source = Path(dist.locate_file(rel))
            if not source.is_file():
                continue
            suffix = re.sub(r"[^A-Za-z0-9.-]+", "--", str(rel).replace("/", "--").replace("\\", "--"))
            target = destination / (dist_name + "-" + version + "--" + suffix)
            shutil.copyfile(str(source), str(target))
            copied += 1

    if not copied:
        raise SystemExit("No third-party license files were found")
    print("Copied {0} package license/notice files to {1}".format(copied, destination))


if __name__ == "__main__":
    main()
