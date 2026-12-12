import importlib.util, json, os, subprocess, sys
kit, home = sys.argv[1], sys.argv[2]
sk = os.path.join(home, ".agents", "skills")
present = sum(1 for d in os.listdir(sk) if d.startswith("uscha-")
              and os.path.isfile(os.path.join(sk, d, "SKILL.md"))) if os.path.isdir(sk) else 0
marker = os.path.isfile(os.path.join(sk, "uscha-install.json"))
def doc(h):
    r = subprocess.run([sys.executable, os.path.join(kit, "install-uscha.py"),
                        "doctor", "--target", "pi", "--home", h, "--json"],
                       stdout=subprocess.PIPE, text=True)
    return json.loads(r.stdout)["targets"]["pi"]
pi_status = doc(home)
healthy = pi_status["healthy"]
# golden_guard: pi is ADVISORY (the tool_call extension ships but its block is not measured here)
pi_guard = pi_status.get("golden_guard")
empty = os.path.join(home, "empty"); os.makedirs(empty, exist_ok=True)
unhealthy = doc(empty)["healthy"]        # a home with no install must read unhealthy
# a Claude install reports golden_guard ENFORCED (the PreToolUse hook is registered)
ch = os.path.join(home, "claudehome"); os.makedirs(ch, exist_ok=True)
subprocess.run([sys.executable, os.path.join(kit, "install-uscha.py"),
                "install", "--target", "claude", "--home", ch], stdout=subprocess.DEVNULL)
r = subprocess.run([sys.executable, os.path.join(kit, "install-uscha.py"),
                    "doctor", "--target", "claude", "--home", ch, "--json"],
                   stdout=subprocess.PIPE, text=True)
cl_guard = json.loads(r.stdout)["targets"]["claude"]["golden_guard"]
ext = os.path.isfile(os.path.join(kit, "pi", "golden-guard.js"))  # the extension artifact ships
# `all` lists pi; `both` does not (legacy)
spec = importlib.util.spec_from_file_location("iu", os.path.join(kit, "install-uscha.py"))
iu = importlib.util.module_from_spec(spec); spec.loader.exec_module(iu)
ok = (present == 10 and marker and healthy is True and unhealthy is False
      and pi_guard == "advisory" and cl_guard == "enforced" and ext
      # scoped to pi: `all` must INCLUDE it, `both` must not. Pinning the whole list here made
      # this test break every time a target was added -- that roster is T107's subject (1.53.0).
      and "pi" in iu.selected_targets("all")
      and iu.selected_targets("both") == ["codex", "claude"])
print("OK" if ok else "BAD present=%s marker=%s healthy=%s unhealthy=%s pi_guard=%s cl_guard=%s ext=%s"
      % (present, marker, healthy, unhealthy, pi_guard, cl_guard, ext))
