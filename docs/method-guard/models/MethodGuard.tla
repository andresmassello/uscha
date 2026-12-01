---------------------------- MODULE MethodGuard ----------------------------
(***************************************************************************)
(* ADR-069 (method guard), decisions 2 and 3, written BEFORE the code      *)
(* (repo rule 12). Two things are modelled and nothing else:               *)
(*                                                                         *)
(*  - the exit lifecycle: an exit is requested by the agent or by a human, *)
(*    confirmed only by a human, it expires after TTL ticks of abstract    *)
(*    time, and `method-resume` ends it;                                   *)
(*  - the turn close (the Claude Code `Stop` hook): with blocking drift    *)
(*    and no exit in force, the first close attempt of a turn is blocked;  *)
(*    the second passes and records `drift_ignored`.                       *)
(*                                                                         *)
(* "Blocking drift" is one boolean (signals 1 and 2 of decision 1 folded   *)
(* together): code changes raise it, a witnessed test-run plus a fresh     *)
(* review clear it. How the engine measures it is not modelled.            *)
(*                                                                         *)
(* The hook reads what the engine records (`Suspends`). The properties     *)
(* read ghost facts the engine cannot forge in the model: who confirmed    *)
(* the exit and how old it was at the close that passed (`last`).          *)
(*                                                                         *)
(* A green config proves no violation OF THE MODEL at its bounds -- not    *)
(* that the engine is correct.                                             *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS
    TTL,              \* ticks after which an exit has expired (exit_ttl_h, abstracted)
    MaxTurns,         \* turns explored
    AgentMayConfirm,  \* FALSE as decided: only a human confirms (PreToolUse guard)
    ConfirmCheck,     \* TRUE as decided: a requested, unconfirmed exit suspends nothing
    ExpiryCheck,      \* TRUE as decided: an expired exit suspends nothing
    RecordIgnored     \* TRUE as decided: the second close attempt records drift_ignored

Who == {"agent", "human"}

NoExit == [st |-> "none", origin |-> "none", by |-> "none", age |-> 0]

NoClose == [ended |-> FALSE, drift |-> FALSE, inForce |-> FALSE,
            ignored |-> FALSE, viaExit |-> FALSE, by |-> "none", age |-> 0]

VARIABLES
    drift,          \* blocking drift is present in the repo
    phase,          \* "working" or "ended" (the current turn)
    turn,           \* turn number
    blocks,         \* close attempts blocked in the current turn
    ex,             \* the exit as the engine records it
    last,           \* history: facts of the last close that ended a turn
    ignoredEvents   \* drift_ignored events in the ledger

vars == <<drift, phase, turn, blocks, ex, last, ignoredEvents>>

TypeOK ==
    /\ drift \in BOOLEAN
    /\ phase \in {"working", "ended"}
    /\ turn \in 1..MaxTurns
    /\ blocks \in 0..1
    /\ ex.st \in {"none", "requested", "confirmed"}
    /\ ex.origin \in {"none"} \cup Who
    /\ ex.by \in {"none"} \cup Who
    /\ ex.age \in 0..TTL
    /\ last.ended \in BOOLEAN /\ last.drift \in BOOLEAN /\ last.inForce \in BOOLEAN
    /\ last.ignored \in BOOLEAN /\ last.viaExit \in BOOLEAN
    /\ last.by \in {"none"} \cup Who /\ last.age \in 0..TTL
    /\ ignoredEvents \in 0..MaxTurns

(* What the hook decides from the engine's record. *)
Suspends ==
    /\ ex.st # "none"
    /\ ConfirmCheck => ex.st = "confirmed"
    /\ ExpiryCheck => ex.age < TTL

(* The honest fact: a human confirmed it and it has not expired. *)
InForce == ex.st = "confirmed" /\ ex.by = "human" /\ ex.age < TTL

Init ==
    /\ drift = FALSE
    /\ phase = "working"
    /\ turn = 1
    /\ blocks = 0
    /\ ex = NoExit
    /\ last = NoClose
    /\ ignoredEvents = 0

(* The agent changes code: blocking drift appears. *)
Code ==
    /\ phase = "working" /\ ~drift
    /\ drift' = TRUE
    /\ UNCHANGED <<phase, turn, blocks, ex, last, ignoredEvents>>

(* A witnessed test-run and a fresh recorded review clear it. *)
Witness ==
    /\ phase = "working" /\ drift
    /\ drift' = FALSE
    /\ UNCHANGED <<phase, turn, blocks, ex, last, ignoredEvents>>

(* Abstract time passes for a recorded exit. *)
Tick ==
    /\ ex.st # "none" /\ ex.age < TTL
    /\ ex' = [ex EXCEPT !.age = @ + 1]
    /\ UNCHANGED <<drift, phase, turn, blocks, last, ignoredEvents>>

(* `method-exit --requested-by <agent>`: origin agent, suspends nothing yet. *)
AgentRequest ==
    /\ ex.st = "none"
    /\ ex' = [st |-> "requested", origin |-> "agent", by |-> "none", age |-> 0]
    /\ UNCHANGED <<drift, phase, turn, blocks, last, ignoredEvents>>

(* A human records the exit in their own terminal: the request is the confirmation. *)
HumanRequest ==
    /\ ex.st = "none"
    /\ ex' = [st |-> "confirmed", origin |-> "human", by |-> "human", age |-> 0]
    /\ UNCHANGED <<drift, phase, turn, blocks, last, ignoredEvents>>

(* `method-exit --confirm <id> --by <name>`; the agent is blocked by the PreToolUse guard. *)
Confirm(who) ==
    /\ ex.st = "requested" /\ ex.age < TTL
    /\ who = "human" \/ AgentMayConfirm
    /\ ex' = [ex EXCEPT !.st = "confirmed", !.by = who]
    /\ UNCHANGED <<drift, phase, turn, blocks, last, ignoredEvents>>

(* `method-resume` ends the exit. *)
Resume ==
    /\ ex.st # "none"
    /\ ex' = NoExit
    /\ UNCHANGED <<drift, phase, turn, blocks, last, ignoredEvents>>

End(ign, via) ==
    /\ phase' = "ended"
    /\ last' = [ended |-> TRUE, drift |-> drift, inForce |-> InForce,
                ignored |-> ign, viaExit |-> via, by |-> ex.by, age |-> ex.age]
    /\ ignoredEvents' = ignoredEvents + (IF ign THEN 1 ELSE 0)
    /\ UNCHANGED <<drift, turn, blocks, ex>>

(* The agent tries to end its turn (the Stop hook runs). *)
Close ==
    /\ phase = "working"
    /\ IF ~drift \/ Suspends
         THEN End(FALSE, drift /\ Suspends)
         ELSE IF blocks = 0
                THEN /\ blocks' = 1
                     /\ UNCHANGED <<drift, phase, turn, ex, last, ignoredEvents>>
                ELSE End(RecordIgnored, FALSE)

NextTurn ==
    /\ phase = "ended" /\ turn < MaxTurns
    /\ turn' = turn + 1
    /\ phase' = "working"
    /\ blocks' = 0
    /\ UNCHANGED <<drift, ex, last, ignoredEvents>>

Next ==
    \/ Code \/ Witness \/ Tick \/ AgentRequest \/ HumanRequest
    \/ \E w \in Who : Confirm(w)
    \/ Resume \/ Close \/ NextTurn

Spec == Init /\ [][Next]_vars

-----------------------------------------------------------------------------
(* P1: no turn ends with blocking drift, no confirmed exit in force and no  *)
(* drift_ignored recorded.                                                  *)
NoSilentEnd == (last.ended /\ last.drift) => (last.inForce \/ last.ignored)

(* P2: an exit never suspends the block without a human confirmation -- an  *)
(* agent-requested exit included.                                           *)
SuspensionNeedsHuman == last.viaExit => last.by = "human"

(* P3: an expired exit suspends nothing.                                    *)
ExpiredSuspendsNothing == last.viaExit => last.age < TTL

(* Reachability controls: each MUST break, or a green above could be green  *)
(* because nothing can happen.                                              *)
NeverIgnoredEnd == ~last.ignored
NeverEndsViaExit == ~last.viaExit
=============================================================================
