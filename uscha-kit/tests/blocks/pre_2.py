import io, os, sys
rc, data, site = (os.path.realpath(p) for p in sys.argv[1:4])
roots = [os.path.realpath(p) for p in sys.argv[4:]]
with io.open(rc, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("[run]\nparallel = True\ndata_file = %s\nsource =\n%s\n"
             % (data.replace("\\", "/"),
                "\n".join("    " + r.replace("\\", "/") for r in roots)))
with io.open(os.path.join(site, "sitecustomize.py"), "w", encoding="utf-8",
             newline="\n") as fh:
    fh.write("import coverage\ncoverage.process_startup()\n")
print(site + os.pathsep)
