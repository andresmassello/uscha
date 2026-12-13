import json, os, re, sys
out, hits = sys.argv[1], []
for root, dirs, files in os.walk('.'):
    dirs[:] = [d for d in dirs if d not in ('.git', '.claude', '.uscha', '__pycache__')]
    for f in files:
        p = os.path.join(root, f)
        for i, line in enumerate(open(p, encoding='utf-8', errors='replace'), 1):
            for m in re.finditer(r'demo-key-[0-9a-f]{16}', line):
                hits.append({'ruleId': 'demo-key', 'message': {'text': 'demo key'}, 'locations': [{'physicalLocation': {
                    'artifactLocation': {'uri': os.path.relpath(p, '.').replace(os.sep, '/')},
                    'region': {'startLine': i, 'snippet': {'text': m.group(0)}}}}]})
json.dump({'version': '2.1.0', 'runs': [{'tool': {'driver': {'name': 'demo-scan'}}, 'results': hits}]}, open(out, 'w'))
sys.exit(1 if hits else 0)
