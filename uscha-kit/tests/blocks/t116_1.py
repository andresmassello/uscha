import io, os, re, sys
p = sys.argv[1]
if not os.path.isfile(p):
    print("BAD publish workflow missing")
    raise SystemExit
t = io.open(p, encoding="utf-8").read()
bad = []
# Check the EXECUTABLE content, never the prose: this workflow explains in comments what it
# refuses to do (NODE_AUTH_TOKEN, the old npm publish by hand), and a raw-text scan reads
# those explanations as the thing itself. First version of this test did exactly that and
# failed a correct file -- the same false-match class a fresh review caught in T115.
lines = []
for ln in t.splitlines():
    if ln.lstrip().startswith("#"):
        continue
    lines.append(ln.split(" #")[0].rstrip() if " #" in ln else ln)
code = "\n".join(lines)
# a token would defeat the entire point -- and would be a real credential in a public repo
# chr(36) instead of a literal: an unescaped ${ inside a heredoc-in-$() makes bash 3.2 (macOS)
# start a parameter expansion while hunting for the closing paren, lose track of where the
# heredoc ends, and parse the next Python line as a command. Caught by the macOS CI cell --
# bash 4/5 (Linux, git-bash) parse it fine, so it is invisible locally. Same family as the
# quote-in-character-class trap CLAUDE.md already records.
if chr(36) + "{{ secrets." in code: bad.append("references a secret (trusted publishing needs none)")
if "NODE_AUTH_TOKEN" in code: bad.append("sets NODE_AUTH_TOKEN")
# OIDC needs id-token: write; anything more is privilege this job has no use for
if "id-token: write" not in code: bad.append("no id-token: write (OIDC cannot mint)")
if re.search(r"contents:\s*write", code): bad.append("contents: write (only read is needed)")
# a moving tag can be repointed at new code by whoever controls the action
for ref in re.findall(r"uses:\s*(\S+)", code):
    if not re.search(r"@[0-9a-f]{40}$", ref): bad.append("unpinned action: " + ref)
# fail-closed: an undeclared or disagreeing version must never publish
if "REFUSING TO PUBLISH" not in code: bad.append("no tag-vs-version guard")
# and the bytes must be measured BEFORE they leave, not after
i_smoke, i_pub = code.find("smoke-engine.sh"), code.find("npm publish")
if i_smoke < 0: bad.append("does not run the smoke suite")
elif i_pub < 0: bad.append("no publish step")
elif i_smoke > i_pub: bad.append("publishes BEFORE running the suite")
print("OK publish workflow tokenless + pinned + gated" if not bad else "BAD " + "; ".join(bad))
