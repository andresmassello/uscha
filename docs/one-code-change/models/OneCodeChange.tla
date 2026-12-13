--------------------------- MODULE OneCodeChange ---------------------------
(***************************************************************************)
(* ADR-083 (one definition of "did the code change since?"), written       *)
(* BEFORE the code (repo rule 12). Modelled, and nothing else:             *)
(*                                                                         *)
(*  - two paths. `src` is a source file that carries a version value.      *)
(*    `data` is a file with no source extension that an ignore rule may    *)
(*    hide and that may sit in git by mistake;                             *)
(*  - per path, the content in HEAD, whether the index has it, and the     *)
(*    content on disk;                                                     *)
(*  - the last pass, as the engine RECORDS it (`rec`);                     *)
(*  - the release record (`rel`): the bytes the ritual left in `src`;      *)
(*  - two ghosts the engine never reads: `saw`, what the pass truly saw,   *)
(*    and `rit`, what the ritual truly did (from which bytes to which);    *)
(*  - three reads of "changed since the pass" -- the seal, the merge gate  *)
(*    and the static dimension -- each in the work tree and in a clean     *)
(*    clone (disk = HEAD, nothing else on disk). A read writes nothing, so *)
(*    it is a function of the state and not an action.                     *)
(*                                                                         *)
(* RULES THE ADR TEXT DOES NOT STATE. Decision 2 says how a path carrying  *)
(* the `removed` mark is read. It does not say how a path the pass saw IN  *)
(* git is read once it has left git with its bytes still on disk: "compares*)
(* by content" finds no difference there. "What must never pass", item 2,  *)
(* needs it red. Two switches hold what is missing, and each has a tooth:  *)
(*   LeftGitRule -- in the commit at the pass and out of git now is a      *)
(*                  change, whatever is on disk;                           *)
(*   AddedMark   -- the same for a path that was only STAGED at the pass:  *)
(*                  the stamp must say that the index had it.              *)
(*                                                                         *)
(* PRECONDITION OF CloneAgrees. "Everything committed" means two things:   *)
(*   1. `git status` prints nothing: a path in the index holds on disk the *)
(*      bytes HEAD holds, a path out of the index is not in HEAD, and an   *)
(*      untracked file is there only when a committed ignore rule hides it;*)
(*   2. an ignored copy the pass LISTED still holds the bytes the pass saw.*)
(* Point 2 is not implied by point 1. Without it the property is false for *)
(* the design (`CloneAgreesAnyCopy`, a config that must break): the pass   *)
(* sees a removal, the ignored copy on disk is rewritten, the work tree    *)
(* reads red and the clone green. No commit can carry those bytes, so the  *)
(* clone cannot know them. Red is on the safe side, but the answer does    *)
(* depend on the machine there.                                            *)
(*                                                                         *)
(* Out of the model: a path the review counts and the floor does not call  *)
(* code (ADR-083 decision 1 keeps today's comparison for it), records      *)
(* without `floor_tree` or without the mark (decision 4), line endings and *)
(* clean filters, staged bytes that differ from the bytes on disk, an      *)
(* ignore rule that changes after the pass (the ignore file is code        *)
(* itself), and the several passes a real seal asks for.                   *)
(*                                                                         *)
(* A green config proves no violation OF THE MODEL at its bounds -- not    *)
(* that the engine is correct.                                             *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS
    Removable,     \* paths that may leave git, come back or be deleted: {"data"} in ci, both in deep
    Compare,       \* TRUE as decided: a read compares at all (FALSE = one pass is green for ever)
    AnchorShared,  \* TRUE as decided: the merge gate reads the floor's comparison (decision 1)
    StaticShared,  \* TRUE as decided: the static dimension reads it too (decision 1)
    RemovedMark,   \* TRUE as decided: the stamp marks a path HEAD has and the index does not (decision 2)
    BackRule,      \* TRUE as decided: a marked path that is in git again is a change, whatever its bytes
    LeftGitRule,   \* TRUE as needed by "What must never pass" 2; NOT in the decision text (see above)
    AddedMark,     \* TRUE as needed by the same item for a staged path; NOT in the decision text
    BodyCheck,     \* TRUE as decided: the excuse covers a version value and nothing else
    BytesCheck,    \* TRUE as decided: the excuse covers only the bytes the ritual left
    RecordCheck    \* TRUE as decided: the excuse covers only a path the release record names

None == "none"                                  \* absent
Paths == {"src", "data"}
\* a `src` content is a body (x, y) and a version value (1, 2); a `data` content is opaque
Contents(p) == IF p = "src" THEN {"x1", "x2", "y1", "y2"} ELSE {"d", "e"}
Body(c) == CASE c \in {"x1", "x2"} -> "x" [] c \in {"y1", "y2"} -> "y" [] OTHER -> c
Bumped(c) == IF c = "x1" THEN "x2" ELSE "y2"    \* what the ritual writes over x1 / y1

NoRec == [c |-> None, blob |-> None, listed |-> FALSE, mark |-> FALSE, added |-> FALSE]
NoSaw == [git |-> None, copy |-> None, listed |-> FALSE, new |-> FALSE]
NoRit == [from |-> None, to |-> None]

VARIABLES
    head,    \* [Paths -> content]: what HEAD holds
    idx,     \* [Paths -> BOOLEAN]: the index has the path
    disk,    \* [Paths -> content]: what the work tree holds
    ign,     \* a COMMITTED ignore rule matches `data` (fixed per behaviour)
    passed,  \* a pass was recorded
    rec,     \* [Paths -> the engine's stamp]: c = content in the stamp's commit, blob = content compared,
             \* listed = the stamp names the path, mark = `removed`, added = staged and not in the commit
    rel,     \* the release record: the bytes the ritual left in `src` (None = no record)
    saw,     \* ghost, [Paths -> what the pass truly saw]: git = what git holds once all the pass saw is
             \* committed, copy = the bytes on disk, listed = the pass was shown the path, new = in no commit
    rit      \* ghost: the last bump the ritual truly made, from which bytes to which

vars == <<head, idx, disk, ign, passed, rec, rel, saw, rit>>

Opt(p) == Contents(p) \cup {None}

TypeOK ==
    /\ \A p \in Paths : head[p] \in Opt(p) /\ disk[p] \in Opt(p) /\ idx[p] \in BOOLEAN
    /\ ign \in BOOLEAN /\ passed \in BOOLEAN
    /\ \A p \in Paths : rec[p].c \in Opt(p) /\ rec[p].blob \in Opt(p)
                        /\ rec[p].listed \in BOOLEAN /\ rec[p].mark \in BOOLEAN /\ rec[p].added \in BOOLEAN
    /\ \A p \in Paths : saw[p].git \in Opt(p) /\ saw[p].copy \in Opt(p)
                        /\ saw[p].listed \in BOOLEAN /\ saw[p].new \in BOOLEAN
    /\ rel \in Opt("src") /\ rit.from \in Opt("src") /\ rit.to \in Opt("src")

Ignored(p) == p = "data" /\ ign

------------------------------------------------------------------------------
Init ==
    /\ \E d \in {None, "d"} : head = [src |-> "x1", data |-> d]
    /\ idx = [p \in Paths |-> head[p] # None]
    /\ disk = head
    /\ ign \in BOOLEAN
    /\ passed = FALSE
    /\ rec = [p \in Paths |-> NoRec]
    /\ saw = [p \in Paths |-> NoSaw]
    /\ rel = None
    /\ rit = NoRit

(* Write a file: an edit, a new file, or a copy that a tool writes again. *)
Edit(p, c) ==
    /\ disk[p] # c
    /\ disk[p] # None \/ p \in Removable
    /\ disk' = [disk EXCEPT ![p] = c]
    /\ UNCHANGED <<head, idx, ign, passed, rec, rel, saw, rit>>

Delete(p) ==
    /\ p \in Removable /\ disk[p] # None
    /\ disk' = [disk EXCEPT ![p] = None]
    /\ UNCHANGED <<head, idx, ign, passed, rec, rel, saw, rit>>

(* `git rm --cached`: the path leaves the index and stays on disk. *)
Untrack(p) ==
    /\ p \in Removable /\ idx[p]
    /\ idx' = [idx EXCEPT ![p] = FALSE]
    /\ UNCHANGED <<head, disk, ign, passed, rec, rel, saw, rit>>

(* `git add` (with -f for an ignored file), or `git reset` of a staged removal. *)
Add(p) ==
    /\ p \in Removable /\ ~idx[p]
    /\ disk[p] # None \/ head[p] # None
    /\ idx' = [idx EXCEPT ![p] = TRUE]
    /\ UNCHANGED <<head, disk, ign, passed, rec, rel, saw, rit>>

(* A commit of one path: what the index has, at the bytes on disk. Several paths are several steps. *)
Commit(p) ==
    LET c == IF idx[p] THEN disk[p] ELSE None IN
    /\ c # head[p]
    /\ head' = [head EXCEPT ![p] = c]
    /\ idx' = [idx EXCEPT ![p] = c # None]
    /\ UNCHANGED <<disk, ign, passed, rec, rel, saw, rit>>

(* The release ritual rewrites the version value and records the bytes it left (`release-bump`). *)
Bump ==
    /\ idx["src"] /\ disk["src"] \in {"x1", "y1"}
    /\ disk' = [disk EXCEPT !["src"] = Bumped(@)]
    /\ rel' = Bumped(disk["src"])
    /\ rit' = [from |-> disk["src"], to |-> Bumped(disk["src"])]
    /\ UNCHANGED <<head, idx, ign, passed, rec, saw>>

(* The engine lists a path at the pass: git status names it, or it is untracked and no committed *)
(* ignore rule hides it. A staged removal IS named, even when a rule matches the file.          *)
Listed(p) ==
    \/ head[p] # None /\ (~idx[p] \/ disk[p] # head[p])
    \/ head[p] = None /\ idx[p]
    \/ head[p] = None /\ ~idx[p] /\ disk[p] # None /\ ~Ignored(p)

Review ==
    /\ passed' = TRUE
    /\ rec' = [p \in Paths |-> [c      |-> head[p],
                                blob   |-> IF Listed(p) THEN disk[p] ELSE head[p],
                                listed |-> Listed(p),
                                mark   |-> head[p] # None /\ ~idx[p],
                                added  |-> head[p] = None /\ idx[p]]]
    /\ saw' = [p \in Paths |->
                 LET hid == head[p] = None /\ ~idx[p] /\ Ignored(p)
                     gone == head[p] # None /\ ~idx[p] IN
                 [git    |-> IF hid \/ gone THEN None ELSE disk[p],
                  copy   |-> IF hid THEN None ELSE disk[p],
                  listed |-> ~hid,
                  new    |-> ~hid /\ head[p] = None /\ disk[p] # None]]
    /\ <<rec', saw'>> # <<rec, saw>>
    /\ UNCHANGED <<head, idx, disk, ign, rel, rit>>

Next ==
    \/ \E p \in Paths :
         \/ \E c \in Contents(p) : Edit(p, c)
         \/ Delete(p) \/ Untrack(p) \/ Add(p) \/ Commit(p)
    \/ Bump
    \/ Review

Spec == Init /\ [][Next]_vars

------------------------------------------------------------------------------
(* Where a read happens. A clean clone has HEAD and nothing else. *)
Places == {"work", "clone"}
N(p, at) == IF at = "work" THEN disk[p] ELSE head[p]
InGit(p, at) == IF at = "work" THEN idx[p] ELSE head[p] # None

(* The floor's comparison as ADR-083 leaves it, from `rec` and `rel` only.                          *)
(* Not asked about: an untracked file an ignore rule hides (or no file at all), that the stamp does *)
(* not name and its commit does not have.                                                           *)
NotAsked(p, at) == ~rec[p].listed /\ rec[p].c = None /\ ~InGit(p, at) /\ (Ignored(p) \/ N(p, at) = None)

Excused(p, at) ==
    LET n == N(p, at) b == rec[p].blob IN
    /\ p = "src" /\ n # None /\ b # None
    /\ RecordCheck => rel # None
    /\ (BytesCheck /\ rel # None) => rel = n
    /\ BodyCheck => Body(b) = Body(n)

Marked(p) == RemovedMark /\ rec[p].mark

WasInGit(p) == rec[p].blob # None /\ (\/ rec[p].c # None /\ ~Marked(p)
                                      \/ AddedMark /\ rec[p].added)

FloorMoved(p, at) ==
    IF NotAsked(p, at) THEN FALSE
    ELSE IF Marked(p) /\ BackRule /\ InGit(p, at) THEN TRUE
    ELSE IF Marked(p) /\ ~InGit(p, at) /\ N(p, at) = None THEN FALSE
    ELSE IF LeftGitRule /\ WasInGit(p) /\ ~InGit(p, at) THEN TRUE
    ELSE rec[p].blob # N(p, at) /\ ~Excused(p, at)

(* The other two comparisons as 2.29.0 has them. The review's own: no excuse, and a new file with  *)
(* no source extension is not seen while it is untracked. The static run's: source files only.      *)
ReviewBlobThen(p) == IF p = "data" /\ rec[p].c = None /\ ~rec[p].added THEN None ELSE rec[p].blob
ReviewBlobNow(p, at) == IF p = "data" /\ head[p] = None /\ ~InGit(p, at) THEN None ELSE N(p, at)
ReviewMoved(p, at) == ReviewBlobThen(p) # ReviewBlobNow(p, at)
SourceMoved(p, at) == p = "src" /\ rec[p].blob # N(p, at)

Reads == {"seal", "merge", "static"}
Moved(r, p, at) ==
    Compare /\ (CASE r = "merge"  /\ ~AnchorShared -> ReviewMoved(p, at)
                  [] r = "static" /\ ~StaticShared -> SourceMoved(p, at)
                  [] OTHER -> FloorMoved(p, at))
Green(r, at) == passed /\ \A p \in Paths : ~Moved(r, p, at)

------------------------------------------------------------------------------
(* The honest side: ghosts and the tree, never `rec` or `rel`. *)
SameCode(p, then, now) == then = now \/ (p = "src" /\ now # None /\ rit = [from |-> then, to |-> now])

Seen(p, at) ==
    LET n == N(p, at) s == saw[p] IN
    IF InGit(p, at) THEN SameCode(p, s.git, n)
    ELSE IF n = None THEN s.git = None
    ELSE IF s.git # None THEN s.new /\ SameCode(p, s.git, n)      \* still the untracked file the pass read
    ELSE IF s.listed THEN SameCode(p, s.copy, n)                  \* the copy the pass saw left behind
    ELSE Ignored(p)                                               \* never shown to the pass, never code

(* P1. No read is green when the code there differs from what the last pass truly saw, apart from   *)
(* the version value the ritual wrote over exactly the bytes the pass saw. That exemption also      *)
(* covers a copy out of git: the pass sees a removal, the path is added back, the ritual bumps it    *)
(* and it leaves git again. The copy then differs by the version value alone and reads green.        *)
NoUnseenChange == \A r \in Reads, at \in Places : Green(r, at) => \A p \in Paths : Seen(p, at)

(* `git status` prints nothing. *)
StatusClean == \A p \in Paths : IF idx[p] THEN head[p] # None /\ disk[p] = head[p]
                                ELSE head[p] = None /\ (disk[p] # None => Ignored(p))

(* P2. The three reads give one answer. *)
OneAnswer == \A r \in Reads, at \in Places : Green(r, at) = Green("seal", at)

(* P2 at the two moments ADR-083 measured: a release after the pass, and a new file committed as    *)
(* the pass read it. Both follow from OneAnswer; they give the teeth the trace the ADR describes.   *)
Released == rit.to # None /\ saw["src"].git = rit.from /\ head["src"] = rit.to
NewFileCommitted == saw["data"].new /\ ~rec["data"].added /\ head["data"] = saw["data"].git
OneAnswerAfterRelease == (StatusClean /\ Released) => OneAnswer
OneAnswerAfterNewFile == (StatusClean /\ NewFileCommitted) => OneAnswer

(* P3. With everything committed (the precondition above), a clean clone answers what this tree does. *)
CopiesAsSeen == \A p \in Paths : (~idx[p] /\ disk[p] # None /\ saw[p].listed) => disk[p] = saw[p].copy
SameBoth == \A r \in Reads : Green(r, "work") = Green(r, "clone")
CloneAgrees == (StatusClean /\ CopiesAsSeen) => SameBoth

------------------------------------------------------------------------------
(* The same without point 2 of the precondition: MUST break (a limit of the design, shown). *)
CloneAgreesAnyCopy == StatusClean => SameBoth

(* Reachability controls: each MUST break, or a green above could be green because nothing happens. *)
NeverGreenAfterBump ==
    ~(StatusClean /\ Released
      /\ \A r \in Reads, at \in Places : Green(r, at))
NeverGreenAfterSeenRemoval ==
    ~(StatusClean /\ rec["data"].mark /\ disk["data"] # None
      /\ \A r \in Reads, at \in Places : Green(r, at))
NeverGreenAfterNewFileCommitted ==
    ~(StatusClean /\ NewFileCommitted
      /\ \A r \in Reads, at \in Places : Green(r, at))
=============================================================================
