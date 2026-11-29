---- MODULE Sync ----
\* Two devices edit one shared note through a server.
\* Promise 1: an edit that the server accepted is never lost.
\* Promise 2: every device's edit is eventually saved.
EXTENDS Naturals, FiniteSets

CONSTANTS
  Devices,        \* the devices that edit the note
  CheckVersion,   \* assumption: the server rejects a save based on a stale version
  Retry           \* assumption: a rejected device loads again and retries

VARIABLES
  version,        \* the server's version of the note
  content,        \* the devices whose edits the server's note holds
  phase,          \* per device: "idle", "loaded", "saved", or "rejected"
  base,           \* per device: the version it loaded
  seen            \* per device: the content it loaded

vars == <<version, content, phase, base, seen>>

Init ==
  /\ version = 0 /\ content = {}
  /\ phase = [d \in Devices |-> "idle"]
  /\ base = [d \in Devices |-> 0]
  /\ seen = [d \in Devices |-> {}]

\* GET /note: a device loads the note and its version.
Load(d) ==
  /\ phase[d] = "idle" \/ (Retry /\ phase[d] = "rejected")
  /\ phase' = [phase EXCEPT ![d] = "loaded"]
  /\ base' = [base EXCEPT ![d] = version]
  /\ seen' = [seen EXCEPT ![d] = content]
  /\ UNCHANGED <<version, content>>

\* PUT /note: a device saves its edit on top of what it loaded.
Save(d) ==
  /\ phase[d] = "loaded"
  /\ IF CheckVersion /\ base[d] # version
       THEN /\ phase' = [phase EXCEPT ![d] = "rejected"]
            /\ UNCHANGED <<version, content>>
       ELSE /\ phase' = [phase EXCEPT ![d] = "saved"]
            /\ content' = seen[d] \cup {d}
            /\ version' = version + 1
  /\ UNCHANGED <<base, seen>>

Next == \E d \in Devices : Load(d) \/ Save(d)

Spec == Init /\ [][Next]_vars /\ \A d \in Devices : WF_vars(Load(d)) /\ WF_vars(Save(d))

TypeOK ==
  /\ version \in 0..Cardinality(Devices)
  /\ content \subseteq Devices
  /\ phase \in [Devices -> {"idle", "loaded", "saved", "rejected"}]
  /\ base \in [Devices -> 0..Cardinality(Devices)]
  /\ seen \in [Devices -> SUBSET Devices]

NoLostEdit == \A d \in Devices : phase[d] = "saved" => d \in content
EventuallyAllSaved == <>(\A d \in Devices : phase[d] = "saved")
====
