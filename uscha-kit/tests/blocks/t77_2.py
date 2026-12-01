import base64
import json
import os
import pathlib
import stat
import sys

root = pathlib.Path(sys.argv[1])
snapshot = []
for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
    relative = path.relative_to(root).as_posix()
    info = path.lstat()
    if path.is_symlink():
        snapshot.append([relative, "symlink", os.readlink(path)])
    elif path.is_dir():
        snapshot.append([relative, "dir", stat.S_IMODE(info.st_mode)])
    else:
        snapshot.append([relative, "file", stat.S_IMODE(info.st_mode),
                         base64.b64encode(path.read_bytes()).decode("ascii")])
json.dump(snapshot, sys.stdout, separators=(",", ":"))
sys.stdout.write("\n")
