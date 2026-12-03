import importlib.util, io, os, sys, tempfile
# a block run alone makes its temp dirs in a root of its own, removed at exit (AC-TM-04); inside the suite this does nothing
_d = os.path.abspath(sys.argv[1])
while not os.path.isfile(os.path.join(_d, "tests", "_suite_tmp.py")) and _d != os.path.dirname(_d): _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, "tests")); import _suite_tmp; _suite_tmp.ensure_block_root()
spec = importlib.util.spec_from_file_location("ql", sys.argv[1].replace("qa_ledger.py", "_qa_ledger_impl.py"))
ql = importlib.util.module_from_spec(spec); spec.loader.exec_module(ql)
bad = []
if not hasattr(ql, "_parse_xml"):   bad.append("sin _parse_xml")
if getattr(ql, "MAX_REPORT_BYTES", 0) <= 0: bad.append("sin MAX_REPORT_BYTES")
# every parse site must go through the guard
src = io.open(sys.argv[1].replace("qa_ledger.py", "_qa_ledger_impl.py"), encoding="utf-8").read()
direct = src.count("ET.parse(")
if direct != 1:   # exactly one: the helper's own call
    bad.append("quedan %d ET.parse directos (deben ir por _parse_xml)" % (direct - 1))
d = tempfile.mkdtemp()
small = os.path.join(d, "ok.xml")
io.open(small, "w", encoding="utf-8").write("<testsuite name=\'x\'><testcase name=\'a\'/></testsuite>")
try:
    ql._parse_xml(small).getroot()
except Exception as exc:
    bad.append("un reporte normal fallo: %s" % exc)
# an oversized report must raise, not be parsed
big = os.path.join(d, "big.xml")
with io.open(big, "wb") as fh:
    fh.write(b"<testsuite>")
    fh.write(b" " * (ql.MAX_REPORT_BYTES + 16))
    fh.write(b"</testsuite>")
try:
    ql._parse_xml(big)
    bad.append("un reporte sobre el techo se parseo igual")
except ql.ReportTooLarge:
    pass
except Exception as exc:
    bad.append("techo: excepcion inesperada %s" % type(exc).__name__)
import shutil; shutil.rmtree(d, ignore_errors=True)
print("OK" if not bad else "BAD " + " | ".join(bad[:4]))
