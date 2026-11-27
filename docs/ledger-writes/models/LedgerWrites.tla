---- MODULE LedgerWrites ----
(***************************************************************************)
(* ADR-065 (concurrent writers on QA-LEDGER.json), modelled BEFORE the     *)
(* engine changes (repo rule 12). One ledger file, two short commands and  *)
(* one two-phase long command (test-run), plus an optional OldWriter: an   *)
(* engine at 2.18.3 or older, which takes no lock and checks nothing.      *)
(*                                                                         *)
(* The ledger is a set of records [id, n, kind]. `n` is what the engine    *)
(* allocates from the copy it holds (a step number, a review id, a TR id): *)
(* n = the largest n in that copy, plus one. `ver` counts writes: two      *)
(* writes never leave the same bytes (every save stamps `updated_at`), so  *)
(* comparing the raw sha256 of the file is comparing `ver`.                *)
(*                                                                         *)
(* The processes:                                                          *)
(*   s1, s2  short commands (review-start, log-step...): main() takes the  *)
(*           lock around the whole command, then Load, Validate, Allocate, *)
(*           Save, Release. s2 may write an "inval" record: a fact the     *)
(*           long command's record depends on (Pre below).                 *)
(*   L       the long command: phase A loads and validates WITHOUT the     *)
(*           lock, runs the external process (LongRun) WITHOUT the lock,   *)
(*           then phase B takes the lock, reloads, re-validates, allocates *)
(*           and saves twice (the run record, then the snapshot step).     *)
(*   O       (OldWriter) loads at any time and later replaces the file     *)
(*           with its copy plus one record: no lock, no check.             *)
(* A save is two steps, as in the engine: Check (assert the lock, compare  *)
(* the file against the copy's version) and Replace (os.replace). Only a   *)
(* writer outside the protocol can write between the two.                  *)
(*                                                                         *)
(* Flags (each one a rule of the ADR that can be switched off):            *)
(*   LockOn           the OS lock exists at all (FALSE: the 2.18.3 engine) *)
(*   PhaseBReload     phase B reloads the file under the lock              *)
(*   AllocInPhaseB    phase B allocates n from the fresh copy (FALSE: n    *)
(*                    comes from the phase-A copy, like review id = len+1) *)
(*   ValidateInPhaseB phase B re-runs the validations on the fresh copy    *)
(*   SaveCheck        _save refuses when the file is not the version the   *)
(*                    writer loaded (the raw-sha256 compare)               *)
(*   AssertLock       _save raises when the lock is not held               *)
(*   WrapAll          main() wraps every short writer (FALSE: s2 is a      *)
(*                    writer the implementation forgot to classify)        *)
(*   KernelRelease    a crash releases the lock (the OS lock; FALSE: a     *)
(*                    create-exclusive lock file that a crash leaves)      *)
(*   LockWholeLong    alternative (i): the long command holds the lock for *)
(*                    the whole command, external process included         *)
(*   SelfInvoke       the long command's external process calls the engine *)
(*                    (s1) on the same ledger and waits for it             *)
(*   Timeouts         a waiter may give up (USCHA_LEDGER_LOCK_TIMEOUT)      *)
(*   OldWriter        process O exists                                     *)
(*   MaxCrash         how many protocol processes may crash                *)
(***************************************************************************)
EXTENDS Naturals, FiniteSets

CONSTANTS LockOn, PhaseBReload, AllocInPhaseB, ValidateInPhaseB, SaveCheck, AssertLock,
          WrapAll, KernelRelease, LockWholeLong, SelfInvoke, Timeouts, OldWriter, MaxCrash

NONE == "none"
Shorts == {"s1", "s2"}
Protocol == Shorts \cup {"L"}
Procs == Protocol \cup (IF OldWriter THEN {"O"} ELSE {})
\* main() takes the lock around this short command
Wrapped(p) == LockOn /\ (WrapAll \/ p /= "s2")

Rec(i, m, k) == [id |-> i, n |-> m, kind |-> k]
MaxN(S) == IF S = {} THEN 0 ELSE CHOOSE m \in {r.n : r \in S} : \A r \in S : r.n <= m
\* the long command's precondition: no record has invalidated it
Pre(S) == \A r \in S : r.kind /= "inval"

WaitPc == {"wait", "waitA", "waitB"}
CheckPc == {"check", "check1", "check2"}
ReplacePc == {"replace", "replace1", "replace2"}

VARIABLES file, ver, lock, pc, local, seenVer, alive, pend, kind, res, checkVer,
          landed, foreign, duringRun, crashes, unlockedWrite, badLanding, clobbered,
          runLost, runReused
vars == <<file, ver, lock, pc, local, seenVer, alive, pend, kind, res, checkVer,
          landed, foreign, duringRun, crashes, unlockedWrite, badLanding, clobbered,
          runLost, runReused>>
\* ghosts (the engine cannot see them): landed = every record a save ever wrote; foreign = the
\* versions O wrote; duringRun = short saves that landed while L's external process ran;
\* unlockedWrite / badLanding / clobbered = a rule was broken at some step; runLost / runReused =
\* the LONG command's save dropped a record / reused an n (the field's own trace)
ghosts == <<landed, foreign, duringRun, unlockedWrite, badLanding, clobbered, runLost, runReused>>

Init ==
  /\ file = {}
  /\ ver = 0
  /\ lock = NONE
  /\ pc = [p \in Procs |-> "idle"]
  /\ local = [p \in Procs |-> {}]
  /\ seenVer = [p \in Procs |-> 0]
  /\ alive = [p \in Procs |-> TRUE]
  /\ pend = [p \in Procs |-> 0]
  /\ kind = [p \in Procs |-> "plain"]
  /\ res = [p \in Procs |-> "none"]
  /\ checkVer = [p \in Procs |-> 0]
  /\ landed = {}
  /\ foreign = {}
  /\ duringRun = 0
  /\ crashes = 0
  /\ unlockedWrite = FALSE
  /\ badLanding = FALSE
  /\ clobbered = FALSE
  /\ runLost = FALSE
  /\ runReused = FALSE

SetPc(p, v) == pc' = [pc EXCEPT ![p] = v]

(* ---------------- short commands ---------------- *)
SStart(p) ==
  /\ p \in Shorts /\ alive[p] /\ pc[p] = "idle"
  /\ SetPc(p, IF Wrapped(p) THEN "wait" ELSE "load")
  /\ UNCHANGED <<file, ver, lock, local, seenVer, alive, pend, kind, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

SLoad(p) ==
  /\ p \in Shorts /\ alive[p] /\ pc[p] = "load"
  /\ local' = [local EXCEPT ![p] = file]
  /\ seenVer' = [seenVer EXCEPT ![p] = ver]
  /\ SetPc(p, "validate")
  /\ UNCHANGED <<file, ver, lock, alive, pend, kind, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

\* a short command validates under the lock, on the copy it just loaded: nothing can move it
SValidate(p) ==
  /\ p \in Shorts /\ alive[p] /\ pc[p] = "validate"
  /\ SetPc(p, "alloc")
  /\ UNCHANGED <<file, ver, lock, local, seenVer, alive, pend, kind, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

SAllocate(p) ==
  /\ p \in Shorts /\ alive[p] /\ pc[p] = "alloc"
  /\ \E k \in (IF p = "s2" THEN {"plain", "inval"} ELSE {"plain"}) :
       kind' = [kind EXCEPT ![p] = k]
  /\ pend' = [pend EXCEPT ![p] = MaxN(local[p]) + 1]
  /\ SetPc(p, "check")
  /\ UNCHANGED <<file, ver, lock, local, seenVer, alive, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

(* ---------------- the lock ---------------- *)
Acquire(p) ==
  /\ alive[p] /\ pc[p] \in WaitPc /\ lock = NONE
  /\ lock' = p
  /\ SetPc(p, CASE pc[p] = "wait" -> "load"
                [] pc[p] = "waitA" -> "loadA"
                [] pc[p] = "waitB" -> "reload")
  /\ UNCHANGED <<file, ver, local, seenVer, alive, pend, kind, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

\* the wait ran out while another process holds the lock: a short command exits 2 and writes
\* nothing; phase B writes its computed record to the recovery file and exits non-zero
Timeout(p) ==
  /\ Timeouts /\ alive[p] /\ pc[p] \in WaitPc /\ lock /= NONE
  /\ res' = [res EXCEPT ![p] = IF pc[p] = "waitB" THEN "recovered" ELSE "timeout"]
  /\ SetPc(p, "done")
  /\ UNCHANGED <<file, ver, lock, local, seenVer, alive, pend, kind, checkVer, crashes>>
  /\ UNCHANGED ghosts

Release(p) ==
  /\ alive[p] /\ pc[p] = "release"
  /\ lock' = IF lock = p THEN NONE ELSE lock
  /\ SetPc(p, "done")
  /\ UNCHANGED <<file, ver, local, seenVer, alive, pend, kind, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

(* ---------------- _save: Check, then Replace ---------------- *)
Raise(p) == AssertLock /\ lock /= p
Stale(p) == SaveCheck /\ ver /= seenVer[p]

Check(p) ==
  /\ p \in Protocol /\ alive[p] /\ pc[p] \in CheckPc
  /\ res' = [res EXCEPT ![p] = IF Raise(p) THEN "raised"
                                 ELSE IF Stale(p) THEN "refused" ELSE res[p]]
  /\ SetPc(p, IF Raise(p) \/ Stale(p) THEN "release"
              ELSE CASE pc[p] = "check" -> "replace"
                     [] pc[p] = "check1" -> "replace1"
                     [] pc[p] = "check2" -> "replace2")
  /\ checkVer' = [checkVer EXCEPT ![p] = ver]
  /\ UNCHANGED <<file, ver, lock, local, seenVer, alive, pend, kind, crashes>>
  /\ UNCHANGED ghosts

RecOf(p) == CASE pc[p] = "replace" -> Rec(p, pend[p], kind[p])
              [] pc[p] = "replace1" -> Rec("L1", pend[p], "run")
              [] pc[p] = "replace2" -> Rec("L2", pend[p], "snap")

Replace(p) ==
  /\ p \in Protocol /\ alive[p] /\ pc[p] \in ReplacePc
  /\ LET new == local[p] \cup {RecOf(p)} IN
       /\ file' = new
       /\ local' = [local EXCEPT ![p] = new]
  /\ ver' = ver + 1
  /\ seenVer' = [seenVer EXCEPT ![p] = ver + 1]
  /\ landed' = landed \cup {RecOf(p)}
  /\ duringRun' = duringRun + (IF p \in Shorts /\ pc["L"] = "run" THEN 1 ELSE 0)
  /\ unlockedWrite' = (unlockedWrite \/ lock /= p)
  \* the run record lands on a file whose facts no longer allow it
  /\ badLanding' = (badLanding \/ (pc[p] = "replace1" /\ ~Pre(file)))
  \* a foreign version was ALREADY on disk when this writer compared, and it had not loaded it
  /\ clobbered' = (clobbered \/ (checkVer[p] /= seenVer[p] /\ checkVer[p] \in foreign))
  /\ runLost' = (runLost \/ (p = "L" /\ ~(landed \subseteq local[p] \cup {RecOf(p)})))
  /\ runReused' = (runReused \/ (p = "L" /\ \E r \in landed : r.n = RecOf(p).n /\ r.id /= RecOf(p).id))
  /\ res' = IF pc[p] = "replace1" THEN res ELSE [res EXCEPT ![p] = "ok"]
  /\ SetPc(p, CASE pc[p] = "replace" -> "release"
                [] pc[p] = "replace1" -> "alloc2"
                [] pc[p] = "replace2" -> "release")
  /\ UNCHANGED <<lock, alive, pend, kind, checkVer, crashes, foreign>>

(* ---------------- the long command ---------------- *)
LStart ==
  /\ alive["L"] /\ pc["L"] = "idle"
  /\ SetPc("L", IF LockOn /\ LockWholeLong THEN "waitA" ELSE "loadA")
  /\ UNCHANGED <<file, ver, lock, local, seenVer, alive, pend, kind, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

\* phase A: load, validate, and (AllocInPhaseB = FALSE) allocate, all on the pre-run copy
LoadA ==
  /\ alive["L"] /\ pc["L"] = "loadA"
  /\ local' = [local EXCEPT !["L"] = file]
  /\ seenVer' = [seenVer EXCEPT !["L"] = ver]
  /\ IF Pre(file)
       THEN /\ SetPc("L", "run")
            /\ pend' = [pend EXCEPT !["L"] = IF AllocInPhaseB THEN pend["L"] ELSE MaxN(file) + 1]
            /\ UNCHANGED res
       ELSE /\ SetPc("L", "release")
            /\ res' = [res EXCEPT !["L"] = "invalidA"]
            /\ UNCHANGED pend
  /\ UNCHANGED <<file, ver, lock, alive, kind, checkVer, crashes>>
  /\ UNCHANGED ghosts

\* the external process (the declared test command), minutes long, without the lock
LongRun ==
  /\ alive["L"] /\ pc["L"] = "run"
  /\ SelfInvoke => (pc["s1"] = "done" \/ ~alive["s1"])
  /\ SetPc("L", IF LockOn /\ ~LockWholeLong THEN "waitB" ELSE "reload")
  /\ UNCHANGED <<file, ver, lock, local, seenVer, alive, pend, kind, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

\* phase B, under the lock
Reload ==
  /\ alive["L"] /\ pc["L"] = "reload"
  /\ local' = [local EXCEPT !["L"] = IF PhaseBReload THEN file ELSE local["L"]]
  /\ seenVer' = [seenVer EXCEPT !["L"] = IF PhaseBReload THEN ver ELSE seenVer["L"]]
  /\ SetPc("L", "validB")
  /\ UNCHANGED <<file, ver, lock, alive, pend, kind, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

ValidB ==
  /\ alive["L"] /\ pc["L"] = "validB"
  /\ IF ValidateInPhaseB /\ ~Pre(local["L"])
       THEN /\ SetPc("L", "release")
            /\ res' = [res EXCEPT !["L"] = "invalidB"]
       ELSE /\ SetPc("L", "alloc1")
            /\ UNCHANGED res
  /\ UNCHANGED <<file, ver, lock, local, seenVer, alive, pend, kind, checkVer, crashes>>
  /\ UNCHANGED ghosts

Alloc1 ==
  /\ alive["L"] /\ pc["L"] = "alloc1"
  /\ pend' = [pend EXCEPT !["L"] = IF AllocInPhaseB THEN MaxN(local["L"]) + 1 ELSE pend["L"]]
  /\ SetPc("L", "check1")
  /\ UNCHANGED <<file, ver, lock, local, seenVer, alive, kind, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

\* the snapshot step: allocated from the copy the first save just wrote
Alloc2 ==
  /\ alive["L"] /\ pc["L"] = "alloc2"
  /\ pend' = [pend EXCEPT !["L"] = MaxN(local["L"]) + 1]
  /\ SetPc("L", "check2")
  /\ UNCHANGED <<file, ver, lock, local, seenVer, alive, kind, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

(* ---------------- an engine at 2.18.3 or older ---------------- *)
OLoad ==
  /\ "O" \in Procs /\ pc["O"] = "idle"
  /\ local' = [local EXCEPT !["O"] = file]
  /\ seenVer' = [seenVer EXCEPT !["O"] = ver]
  /\ SetPc("O", "osave")
  /\ UNCHANGED <<file, ver, lock, alive, pend, kind, res, checkVer, crashes>>
  /\ UNCHANGED ghosts

OSave ==
  /\ "O" \in Procs /\ pc["O"] = "osave"
  /\ LET r == Rec("O", MaxN(local["O"]) + 1, "plain") IN
       /\ file' = local["O"] \cup {r}
       /\ landed' = landed \cup {r}
  /\ ver' = ver + 1
  /\ foreign' = foreign \cup {ver + 1}
  /\ res' = [res EXCEPT !["O"] = "ok"]
  /\ SetPc("O", "done")
  /\ UNCHANGED <<lock, local, seenVer, alive, pend, kind, checkVer, crashes>>
  /\ UNCHANGED <<duringRun, unlockedWrite, badLanding, clobbered, runLost, runReused>>

(* ---------------- a crash ---------------- *)
Crash(p) ==
  /\ p \in Protocol /\ alive[p] /\ pc[p] /= "done" /\ crashes < MaxCrash
  /\ alive' = [alive EXCEPT ![p] = FALSE]
  /\ lock' = IF KernelRelease /\ lock = p THEN NONE ELSE lock
  /\ crashes' = crashes + 1
  /\ UNCHANGED <<file, ver, pc, local, seenVer, pend, kind, res, checkVer>>
  /\ UNCHANGED ghosts

(* ---------------- the system ---------------- *)
\* what a process does on its own; Crash and Timeout are excluded from fairness
Step(p) ==
  \/ SStart(p) \/ SLoad(p) \/ SValidate(p) \/ SAllocate(p)
  \/ Acquire(p) \/ Release(p) \/ Check(p) \/ Replace(p)
  \/ (p = "L" /\ (LStart \/ LoadA \/ LongRun \/ Reload \/ ValidB \/ Alloc1 \/ Alloc2))
  \/ (p = "O" /\ (OLoad \/ OSave))

Terminated == \A p \in Procs : pc[p] = "done" \/ ~alive[p]

Next ==
  \/ \E p \in Procs : Step(p) \/ Crash(p) \/ Timeout(p)
  \/ (Terminated /\ UNCHANGED vars)

Spec == Init /\ [][Next]_vars
FairSpec == Spec /\ \A p \in Procs : WF_vars(Step(p))

(* ---------------- the rules ---------------- *)
TypeOK ==
  /\ lock \in Procs \cup {NONE}
  /\ ver \in Nat
  /\ alive \in [Procs -> BOOLEAN]
  /\ crashes \in 0..MaxCrash
  /\ \A r \in file : r.n \in Nat /\ r.kind \in {"plain", "inval", "run", "snap"}

\* 1. a record a save wrote is never silently dropped by a later save
NoLostRecord == landed \subseteq file
\* 2. an allocated n (step number, review id, TR id) is never given to two records
UniqueN == \A a, b \in landed : a.id /= b.id => a.n /= b.n
\* 3. a protocol writer replaces the file only while it holds the lock
SaveUnderLock == ~unlockedWrite
\* 4. the run record never lands on a ledger whose facts no longer allow it
ValidAtLanding == ~badLanding
\* 5. the lock is never held while the external process runs (no deadlock with a test command
\*    that calls the engine, no reviews blocked for minutes)
LockNotHeldAcrossRun == ~(lock = "L" /\ pc["L"] = "run")
\* 6. the lock is never held by a dead process (no stale lock)
NoOrphanLock == lock /= NONE => alive[lock]
\* 7. a protocol save never replaces a foreign write that was already on disk when it compared
ForeignCaught == ~clobbered
\* 1 and 2 restricted to the long command's saves: the field's trace (a short command's record
\* dropped, or its n reused, by the run's save); implied by NoLostRecord / UniqueN
RunKeepsRecords == ~runLost
RunTakesFreshN == ~runReused

\* liveness: a live waiter is eventually served -- it holds the lock, or it gave up (timeout,
\* recovery file), or it died
WaiterServed == \A p \in Procs :
  (alive[p] /\ pc[p] \in WaitPc) ~> (lock = p \/ pc[p] = "done" \/ ~alive[p])

(* ---------------- reachability controls (MUST be violated) ---------------- *)
\* the field trace: both short commands land while the external process runs, and the run then
\* lands both of its records with nothing lost
FieldScenario == duringRun = 2 /\ (\E r \in file : r.id = "L2") /\ landed \subseteq file
NeverFieldScenario == ~FieldScenario
\* phase B's re-validation refuses a run whose facts moved during the external process
NeverInvalidB == res["L"] /= "invalidB"
\* phase B could not take the lock in time and wrote the recovery file
NeverRecovered == res["L"] /= "recovered"
\* alternative (ii), compare-and-swap with no lock: the run is refused at its save
NeverLongRefused == res["L"] /= "refused"
====
