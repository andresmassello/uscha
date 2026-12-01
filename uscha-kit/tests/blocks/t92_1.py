import os, re, sys
kit = sys.argv[1]
src = open(os.path.join(kit, "install-uscha.py"), encoding="utf-8").read()
m = re.search(r"SKILLS = \[(.*?)\]", src, re.DOTALL)
listed = set(re.findall(r'"(uscha-[a-z-]+)"', m.group(1)))
ondisk = {d for d in os.listdir(os.path.join(kit, ".claude", "skills"))
          if d.startswith("uscha-")}
front = open(os.path.join(kit, ".claude", "skills", "uscha-status", "SKILL.md"),
             encoding="utf-8").read()
ok = (listed == ondisk
      and re.search(r"^name: uscha-status$", front, re.MULTILINE)
      and "read-only" in front.lower())
sys.exit(0 if ok else 1)
