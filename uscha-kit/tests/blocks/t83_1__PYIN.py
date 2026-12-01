import importlib.util, sys
spec = importlib.util.spec_from_file_location("q", sys.argv[1].replace("qa_ledger.py", "_qa_ledger_impl.py"))
q = importlib.util.module_from_spec(spec); spec.loader.exec_module(q)
tc = q.test_count("t83-ant", "ant")          # Ant escribe TEST-*.xml donde diga el build
cov = q.coverage("t83-ant", "ant")           # y jacoco.xml fuera de target/site/
files = q._junit_files_for("t83-ant", "ant")  # trazabilidad AC-n sobre los mismos reportes
# los dos reportes inservibles se descartan SIN abortar, y quedan REGISTRADOS en el
# resultado (stderr no alcanza: dashboard --json captura stdout, no stderr)
reasons = {d["reason"] for d in tc["skipped_reports"]}
sys.exit(0 if (tc["total"] == 2 and tc["report_found"] is True
               and cov["pct"] == 70.0 and cov["report_found"] is True
               and not any("node_modules" in f for f in files)
               and len(tc["skipped_reports"]) == 2
               and "malformed JUnit counters" in reasons) else 1)
