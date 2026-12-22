# -*- coding: utf-8 -*-
"""Write release SHA-256 checksums using Python 3.8 on Windows 7."""

import hashlib


FILES = (
    ("dist/Filee_Classic_Setup.exe", "Filee_Classic_Setup.exe"),
    ("dist/Filee_Win7/Filee_Win7.exe", "Filee_Win7.exe"),
)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


with open("dist/SHA256SUMS.txt", "w", encoding="ascii", newline="\n") as output:
    for path, name in FILES:
        output.write("{0}  {1}\n".format(sha256_file(path), name))
