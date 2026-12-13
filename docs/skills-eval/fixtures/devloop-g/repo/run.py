import os, sys
os.makedirs('reports', exist_ok=True)
import test_a
names = [n for n in dir(test_a) if n.startswith('test_')]
for n in names:
    getattr(test_a, n)()
open(os.path.join('reports', 'junit.xml'), 'w').write('<testsuite tests="%d" failures="0">%s</testsuite>' % (len(names), ''.join('<testcase name="%s"/>' % n for n in names)))
sys.exit(0)
