import importlib.util, sys
spec = importlib.util.spec_from_file_location("q", sys.argv[1].replace("qa_ledger.py", "_qa_ledger_impl.py"))
q = importlib.util.module_from_spec(spec); spec.loader.exec_module(q)
# Windows toma lo anterior al PRIMER punto: 'nul.tar.gz' es tan reservado como 'nul.txt'
reserved = all(q._reserved_name(n) for n in ("nul", "NUL.txt", "con", "aux", "com3", "lpt9",
                                             "nul.tar.gz", "con.spec.ts", "aux.d.ts"))
sane = not any(q._reserved_name(n) for n in ("normal.java", "nullable.py", "console.ts",
                                             "com1x.go", "auxiliary.md"))
sys.exit(0 if (reserved and sane) else 1)
