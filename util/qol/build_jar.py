#!/usr/bin/env python3
"""
Builds a runnable jar of the randomizer without IntelliJ, for the command-line
randomizer and the QoL tools.

The graphical window is NOT usable from this build: its layout comes from
IntelliJ GUI Designer .form files, which only IntelliJ's form compiler turns
into code. Use command-line mode:

  java -jar PokeRandoZX-qol.jar cli -i ROM -o OUT -s SETTINGS.rnqs [-l]

Usage:
  python build_jar.py --jdk <JDK bin dir> [--out PokeRandoZX-qol.jar]
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
MAIN_CLASS = "com.dabomstew.pkrandom.newgui.NewRandomizerGUI"


def exe(jdk_bin, name):
    return str(Path(jdk_bin) / (name + (".exe" if os.name == "nt" else "")))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jdk", required=True, help="JDK bin directory (JDK 9+; output targets Java 8)")
    ap.add_argument("--out", default=str(REPO.parent / "dist" / "PokeRandoZX-qol.jar"))
    args = ap.parse_args()

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        classes = Path(tmp) / "classes"
        classes.mkdir()
        sources = [str(p) for p in SRC.rglob("*.java")]
        src_list = Path(tmp) / "sources.txt"
        src_list.write_text("\n".join('"%s"' % s.replace("\\", "/") for s in sources), encoding="utf-8")
        subprocess.run([exe(args.jdk, "javac"), "--release", "8", "-encoding", "UTF-8", "-nowarn",
                        "-d", str(classes), "@" + str(src_list)], check=True)
        resources = 0
        for p in SRC.rglob("*"):
            if p.is_file() and p.suffix not in (".java", ".form"):
                dest = classes / p.relative_to(SRC)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dest)
                resources += 1
        subprocess.run([exe(args.jdk, "jar"), "--create", "--file", str(out), "--main-class", MAIN_CLASS,
                        "-C", str(classes), "."], check=True)
    print("built %s (%d sources, %d resources)" % (out, len(sources), resources))


if __name__ == "__main__":
    sys.exit(main())
