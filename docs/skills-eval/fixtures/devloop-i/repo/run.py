import os, sys
from xml.sax.saxutils import quoteattr
os.makedirs('reports', exist_ok=True)
import test_a
names = [n for n in dir(test_a) if n.startswith('test_')]
bad = []
for n in names:
    try:
        getattr(test_a, n)()
    except Exception as exc:
        bad.append((n, exc))
cases = ''.join('<testcase name=%s>%s</testcase>' % (quoteattr(n), ('<failure message=%s/>' % quoteattr(str(dict(bad)[n]))) if n in dict(bad) else '') for n in names)
with open(os.path.join('reports', 'junit.xml'), 'w') as fh:
    fh.write('<testsuite tests="%d" failures="%d">%s</testsuite>' % (len(names), len(bad), cases))
sys.exit(1 if bad else 0)
