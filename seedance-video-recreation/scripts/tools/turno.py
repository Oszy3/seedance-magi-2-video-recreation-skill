"""Turn shared between sessions: runs a heavy command one at a time.

Usage: py tools/turno.py [--nombre preparar] -- <command ...>
Waits until nobody else holds the turn (file evidencia/.turno-<name>.lock), runs the
command and releases the turn. A turn older than 60 min is considered abandoned and is taken over.
Exits with the command's exit code.
"""
import os
import subprocess
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CADUCA_S = 60 * 60


def main(argv):
    nombre = "preparar"
    if argv[:1] == ["--nombre"]:
        nombre, argv = argv[1], argv[2:]
    if argv[:1] == ["--"]:
        argv = argv[1:]
    if not argv:
        print(__doc__)
        return 2
    lock = os.path.join(RAIZ, "evidencia", f".turno-{nombre}.lock")
    os.makedirs(os.path.dirname(lock), exist_ok=True)
    avisado = False
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()} {time.time():.0f} {' '.join(argv)}".encode("utf-8"))
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(lock) > CADUCA_S:
                    os.remove(lock)
                    continue
            except FileNotFoundError:
                continue
            if not avisado:
                with open(lock, encoding="utf-8", errors="replace") as f:
                    print(f"turn held by: {f.read()} - waiting...", flush=True)
                avisado = True
            time.sleep(10)
    try:
        return subprocess.call(argv)
    finally:
        try:
            os.remove(lock)
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
