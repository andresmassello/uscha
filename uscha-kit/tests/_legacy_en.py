"""2.21.0: the engine messages moved from Spanish to English. A reference engine from an older tag still
prints the Spanish ones, so the tests that compare today's output with a tag's output read the tag through this
table: each (old, new) pair is a source snippet that moved, applied only where the old source holds it. The
language moved, the structure did not -- that is the claim the comparing tests keep."""
pairs = []


def R(old, new, count=1):
    pairs.append((old, new))


DOTAPP = "." + "appro" + "ved"


def R(old, new, count=1):
    pairs.append((old, new, count))


# --- load / integrity -------------------------------------------------------------------------
R('''            f"[qa_ledger] {path} corrupto (JSON invalido: {exc}). Es un artefacto "
            f"fuente-de-verdad del loop — restauralo desde git "
            f"(`git checkout -- {path}`) o desde el ultimo backup; no lo edites a mano.")''',
  '''            f"[qa_ledger] {path} is corrupt (invalid JSON: {exc}). It is a "
            f"source-of-truth artifact of the loop — restore it from git "
            f"(`git checkout -- {path}`) or from the latest backup; do not edit it by hand.")''')
R('''                f"[qa_ledger] {path} NO pasa el checksum de integridad "
                f"(esperado {str(want)[:12]}…, calculado {got[:12]}…): fue mutado "
                f"fuera de qa_ledger o quedo a medio escribir. Restauralo desde git; "
                f"si la edicion externa fue deliberada y la aceptas, borra el campo "
                f"'integrity' del JSON (acto humano explicito).")''',
  '''                f"[qa_ledger] {path} does NOT pass the integrity checksum "
                f"(expected {str(want)[:12]}…, computed {got[:12]}…): it was mutated "
                f"outside qa_ledger or left half-written. Restore it from git; "
                f"if the external edit was deliberate and you accept it, delete the "
                f"'integrity' field from the JSON (an explicit human act).")''')

# --- derived phase ----------------------------------------------------------------------------
R('''        return "escalated", [f"{len(open_esc)} escalacion(es) sin resolver "
                             f"(la resolucion es un acto humano registrado)"]''',
  '''        return "escalated", [f"{len(open_esc)} unresolved escalation(s) "
                             f"(resolving one is a recorded human act)"]''')
R('''        return "escalated", [f"spec-doubt abierto ({ids}): la SPEC requiere "
                             f"revision humana antes de PR"]''',
  '''        return "escalated", [f"open spec-doubt ({ids}): the SPEC requires "
                             f"human review before PR"]''')
R('''        return "escalated", [f"spec-change-request abierto ({ids}): requiere "
                             f"decision humana y SPEC/ADR amended antes de PR"]''',
  '''        return "escalated", [f"open spec-change-request ({ids}): requires "
                             f"a human decision and an amended SPEC/ADR before PR"]''')
R('''        return "escalated", [f"production finding abierto ({ids}): feedback real "
                             f"debe entrar al proximo discovery"]''',
  '''        return "escalated", [f"open production finding ({ids}): real feedback "
                             f"must enter the next discovery"]''')
# translated at the owner's request; the devloop-entry golden is re-approved by a human (INV-GOLDEN-01)
R('reasons.append("falta evidencia medida de tests")', 'reasons.append("no measured test evidence")')
R('reasons.append("la evidencia medida no contiene tests ejecutados")',
  'reasons.append("the measured evidence contains no executed tests")')
R('_bits.append(BEHAVIOR_LEDGER_FILE + " malformado")', '_bits.append(BEHAVIOR_LEDGER_FILE + " malformed")')
R('_bits.append(BEHAVIOR_LEDGER_FILE + " editado (append-only)")',
  '_bits.append(BEHAVIOR_LEDGER_FILE + " edited (append-only)")')
R('''            reasons.append("curation invalida: " + "; ".join(_bits)
                           + " -- corregir antes de avanzar")''',
  '''            reasons.append("invalid curation: " + "; ".join(_bits)
                           + " -- fix before advancing")''')
R('''            reasons.append("candidata(s) sin veredicto humano: "''',
  '''            reasons.append("candidate(s) without a human verdict: "''')
R('''                           + " -- INV-CURATION-01: sin juicio no hay promocion")''',
  '''                           + " -- INV-CURATION-01: no judgment, no promotion")''', 2)
R('''            reasons.append("CANDIDATE-DELTA invalido: " + "; ".join(_dl["malformed"][:3])
                           + " -- corregir antes de avanzar")''',
  '''            reasons.append("invalid CANDIDATE-DELTA: " + "; ".join(_dl["malformed"][:3])
                           + " -- fix before advancing")''')
R('''            reasons.append("OBS sin veredicto humano: "''', '''            reasons.append("OBS without a human verdict: "''')
R('''            reasons.append("clean-room declarado pero no se pudo resolver HEAD "
                           "(no se mide, no se aprueba)")''',
  '''            reasons.append("clean-room declared but HEAD could not be resolved "
                           "(not measured, not approved)")''')
R('''            reasons.append("falta clean-room verde para %s (evidencia del arbol no "
                           "certifica el commit)" % _head[:8])''',
  '''            reasons.append("no green clean-room for %s (tree evidence does not "
                           "certify the commit)" % _head[:8])''')
R('''        evidence = ["ciclo de agente limpio", "tests verdes (medidos)",
                    "0 BLOCKER/CRITICAL abiertos"]''',
  '''        evidence = ["clean agent cycle", "green tests (measured)",
                    "0 open BLOCKER/CRITICAL"]''')
R('evidence.insert(1, "static gates registrados sin findings gateados")',
  'evidence.insert(1, "static gates recorded with no gated findings")')
R('reasons or ["pasos de QA registrados, aun sin converger"]', 'reasons or ["QA steps recorded, not yet converged"]')
R('return "build", ["snapshots medidos, ningun paso de QA todavia"]', 'return "build", ["measured snapshots, no QA step yet"]')
R('return "plan", ["ledger virgen para el repo — nada medido aun"]', 'return "plan", ["virgin ledger for the repo — nothing measured yet"]')

# --- readiness / caps -------------------------------------------------------------------------
R('caps_active.append(("golden requerido: sin golden aprobado", GOLDEN_REQUIRED_CEILING))',
  'caps_active.append(("golden required: no approved golden", GOLDEN_REQUIRED_CEILING))')
R('''        caps_active.append((f"golden requerido: sin golden aprobado en "''',
  '''        caps_active.append((f"golden required: no approved golden in "''')
R('''            cap_source = (f"requerimiento (perfil {profile})"
                          if (from_profile and profile) else "requerimiento (config)")''',
  '''            cap_source = (f"requirement (profile {profile})"
                          if (from_profile and profile) else "requirement (config)")''')
R('''            cap_source = ("requerimiento (config)" if cap_key in declared_caps
                          else "default del kit")''',
  '''            cap_source = ("requirement (config)" if cap_key in declared_caps
                          else "kit default")''')
R('print(f"  acceptance medido: UNMEASURED (0/{total} measured',
  'print(f"  acceptance measured: UNMEASURED (0/{total} measured')
R('print(f"  acceptance medido: {out[\'acceptance\'][\'measured_pct\']}% "',
  'print(f"  acceptance measured: {out[\'acceptance\'][\'measured_pct\']}% "')
R('''    acc_str = (f"medida {len(measured_closed)}/{total}" if acc_traceable
               else "sin trazar")
    thr_src = ("declarado" if "coverage_threshold" in defaults else "default del kit")''',
  '''    acc_str = (f"measured {len(measured_closed)}/{total}" if acc_traceable
               else "untraced")
    thr_src = ("declared" if "coverage_threshold" in defaults else "kit default")''')
R('''              f"({fty['repos_first_time']}/{fty['repos_through_qa']} repos limpios al 1er "
              f"ciclo, sin regresiones ni escalacion — Lean, informativo, no gatea)")''',
  '''              f"({fty['repos_first_time']}/{fty['repos_through_qa']} repos clean on the 1st "
              f"cycle, no regressions or escalation — Lean, informative, does not gate)")''')

# --- mirador data -----------------------------------------------------------------------------
R('("verify", "Verify", "06"), ("prod", "Produccion", "07"),', '("verify", "Verify", "06"), ("prod", "Production", "07"),')
R('''    "READY": "Listo para release",
    "RELEASE CANDIDATE": "Casi listo para release",
    "IN PROGRESS": "En construccion",''',
  '''    "READY": "Ready for release",
    "RELEASE CANDIDATE": "Almost ready for release",
    "IN PROGRESS": "Under construction",''')
R('''_MIRADOR_INV = ["Seguridad", "Dominio", "Simplicidad", "Reuso", "Golden",
                "Tests efectivos", "Integridad del gate"]
_INV_GATE = {"Simplicidad": "simplicity", "Reuso": "waste", "Golden": "golden",
             "Tests efectivos": "pit-check", "Integridad del gate": "gate-check"}''',
  '''_MIRADOR_INV = ["Security", "Domain", "Simplicity", "Reuse", "Golden",
                "Effective tests", "Gate integrity"]
_INV_GATE = {"Simplicity": "simplicity", "Reuse": "waste", "Golden": "golden",
             "Effective tests": "pit-check", "Gate integrity": "gate-check"}''')
R('''        _title = ("Todavia sin evidencia medida" if (score or 0) < 1
                  else "En construccion -- evidencia insuficiente")''',
  '''        _title = ("Still no measured evidence" if (score or 0) < 1
                  else "Under construction -- insufficient evidence")''')
R('''bits.append(f"{_esc} escalado" + ("s" if _esc != 1 else ""))''',
  '''bits.append(f"{_esc} escalated")''')
R('bits.append("convergido")', 'bits.append("converged")')
R('''        _l = [f"archivo: {_esc(acceptance.get('file'))}",
              f"criterios: {acceptance.get('total')} "
              f"({len(acceptance.get('items') or [])} con ID AC-nn)",
              f"cerrados por test verde: <span class='g'>"''',
  '''        _l = [f"file: {_esc(acceptance.get('file'))}",
              f"criteria: {acceptance.get('total')} "
              f"({len(acceptance.get('items') or [])} with an AC-nn ID)",
              f"closed by a green test: <span class='g'>"''')
R('''            _l.append(f"<span class='a'>{acceptance['untagged']} sin ID</span> "
                      f"— no pueden cerrarse medidos")''',
  '''            _l.append(f"<span class='a'>{acceptance['untagged']} without an ID</span> "
                      f"— they cannot close as measured")''')
R('''        ev["spec"] = {"ey": "acceptance · medido",
                      "title": "SPEC — criterios de aceptacion",
                      "desc": "La moneda del engine: un AC-nn cierra solo con un "
                              "testcase verde que lleva su nombre.",''',
  '''        ev["spec"] = {"ey": "acceptance · measured",
                      "title": "SPEC — acceptance criteria",
                      "desc": "The engine's currency: an AC-nn closes only with a "
                              "green testcase that carries its name.",''')
R('''        ev["adr"] = {"ey": "decisiones · docs/adr",
                     "title": f"{len(adrs)} ADR registrados",
                     "desc": "Cada decision con su archivo fuente.",''',
  '''        ev["adr"] = {"ey": "decisions · docs/adr",
                     "title": f"{len(adrs)} ADRs recorded",
                     "desc": "Each decision with its source file.",''')
R('''f"{t.get('executed')}</span> · evidencia {_fr}")''',
  '''f"{t.get('executed')}</span> · evidence {_fr}")''')
R('''        ev["build"] = {"ey": "snapshot · medido",
                       "title": "Build — ultimo snapshot por repo",
                       "desc": "Lo que el engine midio del arbol: tests, coverage y "
                               "tamano, con sus reportes y frescura.",''',
  '''        ev["build"] = {"ey": "snapshot · measured",
                       "title": "Build — latest snapshot per repo",
                       "desc": "What the engine measured of the tree: tests, coverage and "
                               "size, with their reports and freshness.",''')
R('''        _l.append(f"{_esc(l['mod'])}: {l['iters']} ciclo(s) · fase {l.get('phase')} "''',
  '''        _l.append(f"{_esc(l['mod'])}: {l['iters']} cycle(s) · phase {l.get('phase')} "''')
R('''        _l.append(f"gates persistidos: {len(_gates)} "''', '''        _l.append(f"persisted gates: {len(_gates)} "''')
R('''        ev["qa"] = {"ey": "loop · medido",
                    "title": "QA loop — pasadas y gates",
                    "desc": "El burn-down por ciclo sale de los pasos registrados; "
                            "los gates, de los reportes ingeridos.",''',
  '''        ev["qa"] = {"ey": "loop · measured",
                    "title": "QA loop — passes and gates",
                    "desc": "The per-cycle burn-down comes from the recorded steps; "
                            "the gates, from the ingested reports.",''')
R('''        _l = [f"ultimo registro: {_fmtd(_last.get('date'))} — "''',
  '''        _l = [f"last record: {_fmtd(_last.get('date'))} — "''')
R('''              f"ahora: <span class='{'g' if (score or 0) >= 80 else 'a'}'>"''',
  '''              f"now: <span class='{'g' if (score or 0) >= 80 else 'a'}'>"''')
R('''        _l.append(f"historial: {len(snapshots)} registro(s) de `readiness --record`")''',
  '''        _l.append(f"history: {len(snapshots)} record(s) of `readiness --record`")''')
R('''        ev["verify"] = {"ey": "readiness · medido",
                        "title": "Verify — el numero y su historia",
                        "desc": "Cada registro es una corrida real de readiness; "
                                "el time-lapse los reproduce.",''',
  '''        ev["verify"] = {"ey": "readiness · measured",
                        "title": "Verify — the number and its history",
                        "desc": "Each record is a real readiness run; "
                                "the time-lapse replays them.",''')
R('''    ev["prod"] = {"ey": "gate humano · por diseno",
                  "title": "Produccion — sin evidencia, a proposito",
                  "desc": "El metodo se detiene en el PR: mergear y deployar son "
                          "actos humanos que el ledger no registra.",
                  "pre": "el agente propone, mide y frena;\\n"
                         "<span class='m'>el humano decide</span>."}''',
  '''    ev["prod"] = {"ey": "human gate · by design",
                  "title": "Production — no evidence, on purpose",
                  "desc": "The method stops at the PR: merging and deploying are "
                          "human acts the ledger does not record.",
                  "pre": "the agent proposes, measures and brakes;\\n"
                         "<span class='m'>the human decides</span>."}''')
R('''        ev["disc"] = {"ey": "intake · abierto",
                      "title": "Discovery intake — feedback esperando",
                      "desc": "Hechos post-produccion que deben entrar al proximo "
                              "ciclo de discovery.",''',
  '''        ev["disc"] = {"ey": "intake · open",
                      "title": "Discovery intake — feedback waiting",
                      "desc": "Post-production facts that must enter the next "
                              "discovery cycle.",''')
R('''            _desc = "Cerrado MEDIDO: estos testcases verdes llevan su nombre."
            _pre = "\\n".join(_l) or "cerrado por test verde"''',
  '''            _desc = "Closed as MEASURED: these green testcases carry its name."
            _pre = "\\n".join(_l) or "closed by a green test"''')
R('''            _desc = ("NO cierra: la evidencia roja veta (fail-closed) — un criterio "
                     "cierra con >=1 testcase verde y 0 rojos.")
            _pre = "<span class='r'>veto rojo</span>\\n" + "\\n".join(_l)''',
  '''            _desc = ("Does NOT close: the red evidence vetoes (fail-closed) — a criterion "
                     "closes with >=1 green testcase and 0 red.")
            _pre = "<span class='r'>red veto</span>\\n" + "\\n".join(_l)''')
R('''                _pre += ("\\n<span class='a'>ademas esta tildado a mano</span> — "
                         "el checkbox no anula un rojo.")''',
  '''                _pre += ("\\n<span class='a'>it is also ticked by hand</span> — "
                         "the checkbox does not override a red.")''')
R('''            _pre = (f"<span class='a'>tildado a mano</span> — ningun testcase "
                    f"'{_esc(it.get('id'))}_...' lo respalda.\\n"
                    "El checkbox es relato; el test es hecho.")
            _desc = "Narrado: el humano lo marco, la evidencia no lo confirma."''',
  '''            _pre = (f"<span class='a'>ticked by hand</span> — no testcase "
                    f"'{_esc(it.get('id'))}_...' backs it.\\n"
                    "The checkbox is narrative; the test is fact.")
            _desc = "Narrated: a human ticked it, the evidence does not confirm it."''')
R('''            _pre = "sin test y sin tilde — criterio abierto."
            _desc = "Abierto: nada lo respalda todavia."''',
  '''            _pre = "no test and no tick — open criterion."
            _desc = "Open: nothing backs it yet."''')
R('''else "MIRADOR: sin readiness medido")''', '''else "MIRADOR: no measured readiness")''')

# --- simplicity / waste / pit -----------------------------------------------------------------
R('''f"{b['max_nesting_depth']} — aplanar: guard clauses / extraer función "''',
  '''f"{b['max_nesting_depth']} — flatten: guard clauses / extract a function "''')
R('''        f.append(f"{m['new_abstractions']} tipos/capas nuevos > "
                 f"{b['max_new_abstractions']} — ¿todos pedidos? "
                 f"(YAGNI / generalidad especulativa)")''',
  '''        f.append(f"{m['new_abstractions']} new types/layers > "
                 f"{b['max_new_abstractions']} — were all of them asked for? "
                 f"(YAGNI / speculative generality)")''')
R('''        f.append(f"densidad {m['abstraction_density']}/100 LOC > "
                 f"{b['max_abstraction_density']} — mucha abstracción por línea útil")''',
  '''        f.append(f"density {m['abstraction_density']}/100 LOC > "
                 f"{b['max_abstraction_density']} — too much abstraction per useful line")''')
R('''        f.append(f"+{m['lines_added']} líneas > {b['max_lines_added']} — "
                 f"¿el cambio es más chico que esto?")''',
  '''        f.append(f"+{m['lines_added']} lines > {b['max_lines_added']} — "
                 f"could the change be smaller than this?")''')
R('''        f.append(f"crecimiento neto +{m['net_lines']} > {b['max_net_lines']} — "
                 f"restar antes de sumar")''',
  '''        f.append(f"net growth +{m['net_lines']} > {b['max_net_lines']} — "
                 f"subtract before adding")''')
R('''        f.append(f"hunk de +{m['max_hunk_added']} > {b['max_hunk_added']} — "
                 f"un bloque gigante; partir en piezas legibles")''',
  '''        f.append(f"hunk of +{m['max_hunk_added']} > {b['max_hunk_added']} — "
                 f"one giant block; split it into readable pieces")''')
R('''        f.append(f"{m['files_changed']} archivos > {b['max_files_changed']} — "
                 f"cambio disperso; ¿una sola responsabilidad?")''',
  '''        f.append(f"{m['files_changed']} files > {b['max_files_changed']} — "
                 f"scattered change; a single responsibility?")''')
R('''        flags.append(f"bloque de {b['window_size']}+ lineas ya existe en "
                     f"{ex['clone_of']} (agregado en {ex['added_in']}) — reusar, "
                     f"no reimplementar (DRY / CWE-1041)")''',
  '''        flags.append(f"a block of {b['window_size']}+ lines already exists in "
                     f"{ex['clone_of']} (added in {ex['added_in']}) — reuse it, "
                     f"do not reimplement (DRY / CWE-1041)")''')
R('''        flags.append(f"{m['dup_windows_internal']} ventana(s) de {b['window_size']}+ "
                     f"lineas duplicadas DENTRO del cambio — extraer un helper")''',
  '''        flags.append(f"{m['dup_windows_internal']} window(s) of {b['window_size']}+ "
                     f"lines duplicated INSIDE the change — extract a helper")''')
R('''print(f"  ({m['excluded']} excluidos NON_VIABLE/RUN_ERROR — fuera del score, como PIT)")''',
  '''print(f"  ({m['excluded']} excluded NON_VIABLE/RUN_ERROR — outside the score, like PIT)")''')
R('''print(f"  ! {f}: {c['survived']} sobreviven, {c['no_coverage']} sin cubrir")''',
  '''print(f"  ! {f}: {c['survived']} survive, {c['no_coverage']} uncovered")''')
R('''        print(f"  nota: {m['no_coverage']} mutante(s) sin NINGÚN test "
              f"(coverage-gap, distinto de assertion-gap)")''',
  '''        print(f"  note: {m['no_coverage']} mutant(s) with NO test at all "
              f"(coverage-gap, different from assertion-gap)")''')
R('''secrets.append(f"{path}: contenedor de claves agregado/modificado")''',
  '''secrets.append(f"{path}: key container added/modified")''')
R('''secrets.append(f"{m.group(1)}: contenedor de claves agregado/modificado (binario)")''',
  '''secrets.append(f"{m.group(1)}: key container added/modified (binary)")''')

# --- spec-check / rubric ----------------------------------------------------------------------
R('''blockers.append("falta sección de alcance/exclusiones (out-of-scope) — sin ella no hay oráculo para 'scoped-but-absent'")''',
  '''blockers.append("missing scope/exclusions (out-of-scope) section — without it there is no oracle for 'scoped-but-absent'")''')
R('''blockers.append("sin criterios de aceptación testables (falta sección Acceptance/Criterios o está vacía)")''',
  '''blockers.append("no testable acceptance criteria (the Acceptance/Criteria section is missing or empty)")''')
R('''blockers.append(f"acceptance no encontrado: {path}")''', '''blockers.append(f"acceptance not found: {path}")''')
R('''blockers.append("acceptance sin criterios (cero checkboxes)")''', '''blockers.append("acceptance has no criteria (zero checkboxes)")''')
R('''        blockers.append("cero criterios trazables — cada criterio lleva ID "
                        "estable: '- [ ] AC-01 — cuando X entonces Y' "
                        "(o con familia: '- [ ] AC-BC-01 — ...')")''',
  '''        blockers.append("zero traceable criteria — each criterion carries a "
                        "stable ID: '- [ ] AC-01 — when X then Y' "
                        "(or with a family: '- [ ] AC-BC-01 — ...')")''')
R('''blockers.append(f"IDs duplicados (normalizados): {', '.join(dupes)}")''',
  '''blockers.append(f"duplicate IDs (normalized): {', '.join(dupes)}")''', 2)
R('''        advisory.append(f"{untagged} criterio(s) sin AC-ID — no podran "
                        f"cerrar MEDIDO en el readiness")''',
  '''        advisory.append(f"{untagged} criterion/criteria without an AC-ID — they cannot "
                        f"close as MEASURED in readiness")''')
R('''return [f"rubrica no encontrada: {path}"]''', '''return [f"rubric not found: {path}"]''')
R('''blockers.append("rubrica sin criterios positivos ('- [ ] RB-01 (peso N) — ...')")''',
  '''blockers.append("rubric has no positive criteria ('- [ ] RB-01 (weight N) — ...')")''')
R('''        raise SystemExit(f"[qa_ledger] reporte del grader invalido ({args.report}): {exc} "
                         f'— contrato: {{"criteria": [{{"id","verdict","evidence","note"}}]}}')''',
  '''        raise SystemExit(f"[qa_ledger] invalid grader report ({args.report}): {exc} "
                         f'— contract: {{"criteria": [{{"id","verdict","evidence","note"}}]}}')''')
R('''        raise SystemExit(f"[qa_ledger] IDs del reporte que no existen en la rubrica: "
                         f"{', '.join(unknown)} — el grader no inventa criterios.")''',
  '''        raise SystemExit(f"[qa_ledger] report IDs that do not exist in the rubric: "
                         f"{', '.join(unknown)} — the grader does not invent criteria.")''')
R('''        raise SystemExit(f"[qa_ledger] IDs duplicados en el reporte (normalizados): "
                         f"{', '.join(rep_dupes)} — un veredicto por criterio.")''',
  '''        raise SystemExit(f"[qa_ledger] duplicate IDs in the report (normalized): "
                         f"{', '.join(rep_dupes)} — one verdict per criterion.")''')
R('''({n_pos - len(failed_pos)}/{n_pos} positivos con evidencia)"''',
  '''({n_pos - len(failed_pos)}/{n_pos} positives with evidence)"''')
R('''(" [GATE declarado]" if gated else " [advisory]")''', '''(" [GATE declared]" if gated else " [advisory]")''')
R('''({m['n_criteria']} criterios de aceptación)")''', '''({m['n_criteria']} acceptance criteria)")''')
R('''print(f"  ! estructura (FACT — bloquea): {b}")''', '''print(f"  ! structure (FACT — blocks): {b}")''')
R('''print(f"  ! trazabilidad (FACT — bloquea): {b}")''', '''print(f"  ! traceability (FACT — blocks): {b}")''')
R('''print(f"  · trazabilidad (advisory): {a}")''', '''print(f"  · traceability (advisory): {a}")''')
R('''print(f"  ~ testabilidad ({len(m['untestable'])}): criterios vagos sin métrica —")''',
  '''print(f"  ~ testability ({len(m['untestable'])}): vague criteria with no metric —")''')

# --- golden / scrub ---------------------------------------------------------------------------
R('''raise TypeError('se espera {"rules": [{"pattern": ..., "replace": ...}]}')''',
  '''raise TypeError('expected {"rules": [{"pattern": ..., "replace": ...}]}')''')
R('''print('[qa_ledger] golden labels invalidos: se espera {"fixtures": {...}}',''',
  '''print('[qa_ledger] invalid golden labels: expected {"fixtures": {...}}',''')
R('"sin ' + DOTAPP + ' ? fixture nuevo, requiere aprobaci?n humana"',
  '"no approved file -- new fixture, requires human approval"')
R('diverged.append((rec, "diff NO aprobado contra ' + DOTAPP + '"))',
  'diverged.append((rec, "diff NOT approved against the approved file"))')
R('''(" (volatiles declarados enmascarados)" if matched_scrubbed else ""))''',
  '''(" (declared volatiles masked)" if matched_scrubbed else ""))''')

# --- doctor -----------------------------------------------------------------------------------
R('''    mode = ("instalacion como PLUGIN (~/.claude/plugins, 1.24.0)" if is_plugin
            else "instalacion global (~/.claude/skills)" if is_global''',
  '''    mode = ("installed as a PLUGIN (~/.claude/plugins, 1.24.0)" if is_plugin
            else "global installation (~/.claude/skills)" if is_global''')
R('''err(f"skills faltantes en {skills_root}: {', '.join(missing)}",''',
  '''err(f"missing skills in {skills_root}: {', '.join(missing)}",''')
R('''err(f"SKILL.md con frontmatter name distinto al directorio: {', '.join(mismatched)}")''',
  '''err(f"SKILL.md with a frontmatter name different from its directory: {', '.join(mismatched)}")''')
R('''"instala pwsh, o usa el hook .py (portable) via `uscha install`: "''',
  '''"install pwsh, or use the .py hook (portable) via `uscha install`: "''')
R('''ok(f"toolchain {r['name']} (gradle): gradlew del repo")''', '''ok(f"toolchain {r['name']} (gradle): the repo's gradlew")''')
R('''{tool} NO esta on PATH",''', '''{tool} NOT on PATH",''')
R('''warn(f"rubrica {rub_cfg['file']} con estructura invalida",''', '''warn(f"rubric {rub_cfg['file']} has an invalid structure",''')
R('''ok(f"rubrica declarada: {rub_cfg['file']}"''', '''ok(f"rubric declared: {rub_cfg['file']}"''')
R('''warn(f"rubrica declarada pero ausente: {rub_cfg['file']}",''', '''warn(f"rubric declared but absent: {rub_cfg['file']}",''')
R('''ok(f"QA tools del loop resueltas: {shown}")''', '''ok(f"loop QA tools resolved: {shown}")''')
R('("clave privada PEM", re.compile(', '("PEM private key", re.compile(')
R('threshold ausente (linea \'threshold: 0.NN\')', 'threshold missing (line \'threshold: 0.NN\')')
R('threshold {threshold} fuera de (0, 1]', 'threshold {threshold} outside (0, 1]')
R('QA tools no instaladas: ', 'QA tools not installed: ')
R('"ey": f"criterio · {_st}"', '"ey": f"criterion · {_st}"')



def to_english(src):
    """the source (str or bytes) of an older engine with the 2.21.0 message translation applied where it fits"""
    raw = isinstance(src, bytes)
    text = src.decode("utf-8") if raw else src
    for pair in pairs:
        old, new = pair[0], pair[1]
        text = text.replace(old, new)
    return text.encode("utf-8") if raw else text
