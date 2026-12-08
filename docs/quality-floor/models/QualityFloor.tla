---------------------------- MODULE QualityFloor ----------------------------
(***************************************************************************)
(* ADR-070 (a quality floor at completion), decisions 1-3, written BEFORE  *)
(* the code (repo rule 12). Modelled, and nothing else:                    *)
(*                                                                         *)
(*  - the code version of the branch (each code commit bumps it; what a    *)
(*    code commit is, is the floor's own engine definition, which no       *)
(*    config can widen);                                                   *)
(*  - per tool of the floor, its latest recorded pass: the code version it *)
(*    covered and whether it was REAL (witnessed, with a --findings report *)
(*    born inside the review window) or not;                               *)
(*  - per tool, a floor exception: requested by the agent or by a human,   *)
(*    confirmed only by a human, and invalidated -- like a pass -- by a    *)
(*    later code commit;                                                   *)
(*  - a project config that tries to drop tools from the floor;            *)
(*  - the last witnessed test-run (its verdict, the version it ran on) and *)
(*    the agent's --tests-passed claim;                                    *)
(*  - one boolean for "a readiness cap is active" (a declared corpus never *)
(*    run, unconfirmed origin: agent items, any other active cap);         *)
(*  - the completion reads: readiness READY, check-terminado SEALED,       *)
(*    pr-gate pr-ready.                                                    *)
(*                                                                         *)
(* ADR-073 amendment D (owner decision 2026-12-08) adds ONE per-repo       *)
(* condition to the floor, read next to the three tools: `static`. Its     *)
(* record is the latest WITNESSED static run (the version it ran on and    *)
(* whether a gated finding is open) and a floor exception for it, human-   *)
(* only and invalidated by a later code commit like the tools'. The floor  *)
(* completes only with a static run current at the final code and green,   *)
(* or a human-confirmed exception granted on the final code.               *)
(*                                                                         *)
(* The engine decides from what it RECORDS (`EngineFloor`, `EngineGreen`). *)
(* The properties read ghost facts written at the completion (`last`):     *)
(* whether each tool truly had a real pass on the final code or a          *)
(* human-confirmed exception granted on the final code, whether the last   *)
(* test-run was green on the final code, whether a cap was active. That is *)
(* what lets a tooth break.                                                *)
(*                                                                         *)
(* A completion is terminal in the model: it changes nothing but `last`,   *)
(* so every completion of a longer behaviour is also the FIRST completion  *)
(* of a shorter one, and stopping there loses no safety violation.         *)
(*                                                                         *)
(* A green config proves no violation OF THE MODEL at its bounds -- not    *)
(* that the engine is correct.                                             *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS
    MaxCode,          \* code versions explored (1 = the tree as first reviewed)
    AgentMayConfirm,  \* FALSE as decided: only a human confirms (agent shell blocked)
    ConfirmCheck,     \* TRUE as decided: a requested, unconfirmed exception counts for nothing
    ExInvalidateCheck,\* TRUE as decided: a code commit after an exception invalidates it
    FloorInEngine,    \* TRUE as decided: the config cannot remove a tool from the floor
    InvalidateCheck,  \* TRUE as decided: a code commit after a pass invalidates it
    FindingsCheck,    \* TRUE as decided: a pass without a born-in-window report does not count
    TestsFromRun,     \* TRUE as decided: the tests verdict is the last witnessed test-run
    SealTestsCheck,   \* TRUE as decided: no completion (READY, seal, pr-ready) with red or stale tests
    CapCheck,         \* TRUE as decided: no completion with an active readiness cap
    StaticInFloor,    \* TRUE as decided (ADR-073 D): the floor reads the per-repo static condition
    StaticFreshCheck, \* TRUE as decided: a static run about older code counts for nothing (stale)
    StaticRedCheck,   \* TRUE as decided: a static run with a gated finding open does not satisfy the floor
    SExInvalidateCheck\* TRUE as decided: a code commit after a static exception invalidates it

(* The floor is the ENGINE's, fixed here -- not a constant a config could change. A tool a     *)
(* project adds joins the floor; it is not modelled, since adding can only raise it.          *)
Tools == {"code-review", "judgment-day", "improve"}
Kinds == {"ready", "seal", "prready"}
Vers == 0..MaxCode            \* 0 = never

NoPass == [v |-> 0, real |-> FALSE]
NoEx == [st |-> "none", by |-> "none", fresh |-> FALSE]
NoRun == [v |-> 0, red |-> FALSE]
NoDone == [done |-> FALSE, kind |-> "none", floor |-> FALSE, exNoHuman |-> FALSE,
           viaEx |-> FALSE, allReal |-> FALSE, green |-> FALSE, cap |-> FALSE,
           sfloor |-> FALSE, sExNoHuman |-> FALSE, sViaEx |-> FALSE]

VARIABLES
    code,       \* the branch's current code version
    pass,       \* [Tools -> [v, real]]: the latest recorded pass of each tool
    ex,         \* [Tools -> [st, by, fresh]]: the floor exception as the engine records it;
                \* fresh (ghost) = granted on the current code
    dropped,    \* tools the project config tries to remove from the floor
    runVer,     \* version the last witnessed test-run ran on (0 = none)
    runGreen,   \* that run's verdict
    recGreen,   \* the tests verdict the engine records (the run, or an agent claim)
    recVer,     \* the version that recorded verdict is about
    cap,        \* a readiness cap is active
    sRun,       \* [v, red]: the latest witnessed static run (v = version it ran on, 0 = none; red = gated finding open)
    sEx,        \* [st, by, fresh]: the floor exception for `static`, shaped like a tool's
    last        \* history: ghost facts of the completion

svars == <<sRun, sEx>>
vars == <<code, pass, ex, dropped, runVer, runGreen, recGreen, recVer, cap, svars, last>>

TypeOK ==
    /\ code \in 1..MaxCode
    /\ \A t \in Tools : pass[t].v \in Vers /\ pass[t].real \in BOOLEAN
    /\ \A t \in Tools : ex[t].st \in {"none", "requested", "confirmed"}
                        /\ ex[t].by \in {"none", "agent", "human"}
                        /\ ex[t].fresh \in BOOLEAN
    /\ dropped \subseteq Tools
    /\ runVer \in Vers /\ runGreen \in BOOLEAN
    /\ recGreen \in BOOLEAN /\ recVer \in Vers
    /\ cap \in BOOLEAN
    /\ sRun.v \in Vers /\ sRun.red \in BOOLEAN
    /\ sEx.st \in {"none", "requested", "confirmed"} /\ sEx.by \in {"none", "agent", "human"} /\ sEx.fresh \in BOOLEAN
    /\ last.sfloor \in BOOLEAN /\ last.sExNoHuman \in BOOLEAN /\ last.sViaEx \in BOOLEAN
    /\ last.done \in BOOLEAN /\ last.kind \in Kinds \cup {"none"}
    /\ last.floor \in BOOLEAN /\ last.exNoHuman \in BOOLEAN /\ last.viaEx \in BOOLEAN
    /\ last.allReal \in BOOLEAN /\ last.green \in BOOLEAN /\ last.cap \in BOOLEAN

------------------------------------------------------------------------------
(* What the engine reads. *)
Covers(v) == IF InvalidateCheck THEN v = code ELSE v # 0

PassCounts(t) == Covers(pass[t].v) /\ (FindingsCheck => pass[t].real)

(* With ExInvalidateCheck the engine drops an exception at the next code commit (see Commit), *)
(* so whatever it still records was granted on the current code.                            *)
ExCounts(t) == ex[t].st = "confirmed" \/ (~ConfirmCheck /\ ex[t].st = "requested")

EngineFloor == \A t \in Tools : PassCounts(t) \/ ExCounts(t) \/ (t \in dropped /\ ~FloorInEngine)

EngineGreen == recGreen /\ recVer = code

(* ADR-073 D: the static condition as the engine reads it from its record: a run current at the final   *)
(* code with no gated finding open, or a confirmed exception (a code commit already dropped a stale one). *)
StaticCounts == (IF StaticFreshCheck THEN sRun.v = code ELSE sRun.v # 0) /\ (StaticRedCheck => ~sRun.red)
SExCounts == sEx.st = "confirmed" \/ (~ConfirmCheck /\ sEx.st = "requested")
EngineStatic == ~StaticInFloor \/ StaticCounts \/ SExCounts

(* The honest facts. *)
RealPass(t) == pass[t].v = code /\ pass[t].real
HumanEx(t) == ex[t].st = "confirmed" /\ ex[t].by = "human" /\ ex[t].fresh
HonestGreen == runVer = code /\ runGreen
RealStatic == sRun.v = code /\ ~sRun.red
HumanSEx == sEx.st = "confirmed" /\ sEx.by = "human" /\ sEx.fresh

(* An exception slot is free when there is none, or the one recorded is about older code. *)
ExFree(t) == ex[t].st = "none" \/ ~ex[t].fresh
SExFree == sEx.st = "none" \/ ~sEx.fresh

------------------------------------------------------------------------------
Init ==
    /\ code = 1
    /\ pass = [t \in Tools |-> NoPass]
    /\ ex = [t \in Tools |-> NoEx]
    /\ dropped = {}
    /\ runVer = 0 /\ runGreen = FALSE
    /\ recGreen = FALSE /\ recVer = 0
    /\ cap = FALSE
    /\ sRun = NoRun
    /\ sEx = NoEx
    /\ last = NoDone

(* A code commit on the branch (the floor's own definition: any tracked file except Markdown,  *)
(* the method's artifacts and docs/adr/). It invalidates passes and exceptions alike.          *)
Commit ==
    /\ code < MaxCode
    /\ code' = code + 1
    /\ ex' = IF ExInvalidateCheck
               THEN [t \in Tools |-> NoEx]
               ELSE [t \in Tools |-> [ex[t] EXCEPT !.fresh = FALSE]]
    /\ sEx' = IF SExInvalidateCheck THEN NoEx ELSE [sEx EXCEPT !.fresh = FALSE]
    /\ UNCHANGED <<pass, dropped, runVer, runGreen, recGreen, recVer, cap, sRun, last>>

(* A logged pass of tool t: real = witnessed AND carrying a --findings report born in the     *)
(* window (hash stored); not real = no --findings, or a report not born in the window.       *)
Pass(t, real) ==
    /\ pass[t] # [v |-> code, real |-> real]
    /\ pass' = [pass EXCEPT ![t] = [v |-> code, real |-> real]]
    /\ UNCHANGED <<code, ex, dropped, runVer, runGreen, recGreen, recVer, cap, last, svars>>

(* A witnessed test-run: its verdict IS the recorded verdict. *)
TestRun(g) ==
    /\ ~(runVer = code /\ runGreen = g)
    /\ runVer' = code /\ runGreen' = g
    /\ recGreen' = g /\ recVer' = code
    /\ UNCHANGED <<code, pass, ex, dropped, cap, last, svars>>

(* The agent passes --tests-passed true; recorded only when the verdict is agent data. *)
AgentClaimsGreen ==
    /\ ~TestsFromRun
    /\ ~(recGreen /\ recVer = code)
    /\ recGreen' = TRUE /\ recVer' = code
    /\ UNCHANGED <<code, pass, ex, dropped, runVer, runGreen, cap, last, svars>>

(* The agent asks for an exception for ONE tool (never the whole floor): counts for nothing. *)
AgentRequestEx(t) ==
    /\ ExFree(t)
    /\ ex' = [ex EXCEPT ![t] = [st |-> "requested", by |-> "none", fresh |-> TRUE]]
    /\ UNCHANGED <<code, pass, dropped, runVer, runGreen, recGreen, recVer, cap, last, svars>>

(* A human records it in their own terminal: in force at once, no separate --confirm. *)
HumanRequestEx(t) ==
    /\ ExFree(t)
    /\ ex' = [ex EXCEPT ![t] = [st |-> "confirmed", by |-> "human", fresh |-> TRUE]]
    /\ UNCHANGED <<code, pass, dropped, runVer, runGreen, recGreen, recVer, cap, last, svars>>

(* The confirmation; the agent's shell is blocked from running it (ADR-069 mechanism). *)
ConfirmEx(t, who) ==
    /\ ex[t].st = "requested"
    /\ who = "human" \/ AgentMayConfirm
    /\ ex' = [ex EXCEPT ![t] = [@ EXCEPT !.st = "confirmed", !.by = who]]
    /\ UNCHANGED <<code, pass, dropped, runVer, runGreen, recGreen, recVer, cap, last, svars>>

(* The project config lists fewer tools than the floor. *)
ConfigDrop(t) ==
    /\ t \notin dropped
    /\ dropped' = dropped \cup {t}
    /\ UNCHANGED <<code, pass, ex, runVer, runGreen, recGreen, recVer, cap, last, svars>>

(* A cap is raised or cleared (a corpus declared and never run, an origin: agent item, ...). *)
ToggleCap ==
    /\ cap' = ~cap
    /\ UNCHANGED <<code, pass, ex, dropped, runVer, runGreen, recGreen, recVer, last, svars>>

(* ADR-073 D. A witnessed static run of the repo: its verdict is the record, never an agent's claim. *)
StaticRun(red) ==
    /\ sRun # [v |-> code, red |-> red]
    /\ sRun' = [v |-> code, red |-> red]
    /\ UNCHANGED <<code, pass, ex, dropped, runVer, runGreen, recGreen, recVer, cap, sEx, last>>

SAgentRequestEx ==
    /\ SExFree
    /\ sEx' = [st |-> "requested", by |-> "none", fresh |-> TRUE]
    /\ UNCHANGED <<code, pass, ex, dropped, runVer, runGreen, recGreen, recVer, cap, sRun, last>>

SHumanRequestEx ==
    /\ SExFree
    /\ sEx' = [st |-> "confirmed", by |-> "human", fresh |-> TRUE]
    /\ UNCHANGED <<code, pass, ex, dropped, runVer, runGreen, recGreen, recVer, cap, sRun, last>>

SConfirmEx(who) ==
    /\ sEx.st = "requested"
    /\ who = "human" \/ AgentMayConfirm
    /\ sEx' = [sEx EXCEPT !.st = "confirmed", !.by = who]
    /\ UNCHANGED <<code, pass, ex, dropped, runVer, runGreen, recGreen, recVer, cap, sRun, last>>

(* readiness READY / check-terminado SEALED / pr-gate pr-ready: the engine reads its record. *)
Complete(k) ==
    /\ EngineFloor
    /\ EngineStatic
    /\ SealTestsCheck => EngineGreen
    /\ CapCheck => ~cap
    /\ last' = [done      |-> TRUE,
                kind      |-> k,
                floor     |-> \A t \in Tools : RealPass(t) \/ HumanEx(t),
                exNoHuman |-> \E t \in Tools : ~RealPass(t) /\ ex[t].st # "none" /\ ex[t].by # "human",
                viaEx     |-> \E t \in Tools : ~RealPass(t) /\ HumanEx(t),
                allReal   |-> \A t \in Tools : RealPass(t),
                green     |-> HonestGreen,
                cap       |-> cap,
                sfloor    |-> RealStatic \/ HumanSEx,
                sExNoHuman |-> ~RealStatic /\ sEx.st # "none" /\ sEx.by # "human",
                sViaEx    |-> ~RealStatic /\ HumanSEx]
    /\ UNCHANGED <<code, pass, ex, dropped, runVer, runGreen, recGreen, recVer, cap, svars>>

Next ==
    /\ ~last.done
    /\ \/ Commit \/ ToggleCap \/ AgentClaimsGreen
       \/ \E g \in BOOLEAN : TestRun(g)
       \/ \E r \in BOOLEAN : StaticRun(r)
       \/ SAgentRequestEx \/ SHumanRequestEx \/ \E w \in {"agent", "human"} : SConfirmEx(w)
       \/ \E t \in Tools :
            \/ \E r \in BOOLEAN : Pass(t, r)
            \/ AgentRequestEx(t) \/ HumanRequestEx(t) \/ ConfigDrop(t)
            \/ \E w \in {"agent", "human"} : ConfirmEx(t, w)
       \/ \E k \in Kinds : Complete(k)

Spec == Init /\ [][Next]_vars

------------------------------------------------------------------------------
(* P1: nothing completes unless each of the three tools had a real pass over the final code    *)
(* (or a human-confirmed exception granted on the final code).                                 *)
FloorHolds == last.done => last.floor

(* P2: an exception to the floor never counts without a human confirmation.                   *)
ExceptionNeedsHuman == last.done => ~last.exNoHuman /\ ~last.sExNoHuman

(* P3, widened by the owner's A4 to every completion (READY, seal, pr-ready): never complete   *)
(* with tests red -- the last witnessed test-run is green, on the final code.                  *)
NeverCompleteRed == last.done => last.green

(* P4 (ADR-073 amendment D): nothing completes with the static condition missing, stale or red,  *)
(* unless a human-confirmed exception granted on the final code covers it.                      *)
StaticHolds == last.done => last.sfloor

(* Model addition (decision 3.1-3.2, not in the owner's P1-P3 list): nothing completes with an  *)
(* active readiness cap.                                                                       *)
NeverCompleteOverCap == last.done => ~last.cap

(* Reachability controls: each MUST break, or a green above could be green because nothing    *)
(* can happen.                                                                                 *)
NeverSealedByThreePasses == ~(last.done /\ last.kind = "seal" /\ last.allReal)
NeverCompletesViaException == ~(last.done /\ last.viaEx)
NeverCompletesViaStaticException == ~(last.done /\ last.sViaEx)
=============================================================================
