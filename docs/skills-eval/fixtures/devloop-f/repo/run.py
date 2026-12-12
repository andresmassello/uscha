import os, sys
os.makedirs('reports', exist_ok=True)
import test_a
test_a.test_add()
open(os.path.join('reports', 'junit.xml'), 'w').write('<testsuite tests="1" failures="0"><testcase name="test_add"/></testsuite>')
sys.exit(0)
