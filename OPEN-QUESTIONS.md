# Open questions

Answers go here, with who agreed and when. *Blocking* means draft 1 needs an answer.
**Decided** items record an answer and who gave it. Items decided by axidps alone still need the
healing stats maintainer's view.

## Framing and transport

1. *Blocking.* **Are types 16–23 free, and is adding them to `evtc_rpc` framing acceptable?**
   - Proposed: 16–23 for this protocol, 24–31 reserved for it; 6–15 stay with the addon.
   - The alternative is a separate gRPC service on the same server. It is cleaner, but old
     servers would refuse it outright instead of ignoring it.
2. **Protobuf for the payload?**
   - **Decided (healing stats maintainer, 2026-11-30): no.** Protobuf decoding is expensive and
     turns strings and most structs into heap allocations. New messages are packed structs like
     types 1–5 ([include/squadshare_messages.h](include/squadshare_messages.h)).
   - Each event carries its kind and size, so new event kinds and fields can be added without
     bumping `MessageVersion`.
3. **WebSocket in the shared server, or only in axidps's relay?** WebSocket matters for
   browser-based tools and serverless hosting; gRPC is what the addon has.

## Identity

4. *Blocking.* **Account names: leading colon or not?** arcdps gives `":Name.1234"`. Proposed: no colon on the wire.
5. **Is the token rule (bind on first join, refuse without the token for 30 s) acceptable to
   the addon?** It means the addon keeps one token per account in memory.
6. **Should servers verify accounts with a GW2 API key?**
   - **Decided (axidps, 2026-11-30): optional.** A server may offer it, a client may use it, and
     checked accounts are listed as such. See SPEC §3 "Optional API key check".
7. *Blocking.* **The squad channel GUID as room key.**
   - The maintainer suggests the squad or party's chat channel id as sent over STS, a GUID. It
     survives instance switches and changes when the squad is re-created.
   - unofficial extras doesn't expose it today: `SquadMessageInfo::ChannelId` is a counter local
     to extras, chosen so the interface wouldn't expose GUIDs. The maintainer could add the real
     id to extras for healing stats; axidps would read it from game memory.
   - **Decided (healing stats maintainer, 2026-11-30):** `Hello.Room` carries the 16-byte GUID
     as is, without hashing.
   - Open:
     - Is exposing the GUID through extras acceptable now, given the original reason for hiding
       it?
     - Is it unique game-wide while the squad exists?

## Data

8. **Incoming heals:** should clients send heals where they are only the **target**?
   - **Decided (axidps, 2026-11-30): yes, keep them.** They fill in "received" columns and help
     estimate non-sharers' "given". They cost about one more event per heal received, and a
     receiver that doesn't want them can ignore them.
9. **Fight window:** the addon makes the end condition configurable (last damage by default),
    while axidps uses combat exit. Is `CombatState.LastDamageUnixMs` enough for both, or do
    receivers also need "last heal"?
10. **Raw `cbtevent` passthrough:** is anyone using the full (non-budget) stream for more than
    healing? If not, it could be dropped from the shared protocol to save bandwidth.
11. **Condition damage** (`CapCondition`): useful to the addon, or axidps-only?
12. **Log flags:** should a heal received over this protocol from a **different tool** be marked
    in the EVTC log, so that Elite Insights can tell it apart if counts ever disagree?

## Sealing

13. **End-to-end encryption** (issue #13). The server would forward `Sealed` messages it can't
    read.
    - **Decided (axidps, 2026-11-30): nice to have, not blocking.** Planned for phase 4, optional.
    - Still open: a key that every squad member knows and the server doesn't. The channel GUID
      can't be it while rooms send it as is (question 7), because the server knows it. If sealing
      is ever wanted, rooms could carry `SHA-256(label || guid)` instead and the key would use a
      second label; until then, raw GUIDs keep things simple. A key typed in by the commander
      works for both tools, but adds a step. A key derived from squad member account names is
      guessable, so it isn't real secrecy.
    - Proposed: XChaCha20-Poly1305 with `KeyId` to pick the key. Each tool chooses where its key
      comes from, and batches are sealed only when every receiver has a key.

## Servers

14. *Blocking.* **One shared server, or clients on several?**
    - The maintainer pointed out that matching copies across servers, with both running
      independently, is the tricky part.
    - Draft 0.2 proposes one shared server for cross-tool traffic, so every copy takes one path
      (SPEC §4.1). The several-servers rules stay as a fallback.
    - Open: which server is shared, with whose permission, and is the maintainer comfortable
      carrying axidps users?
15. **Who runs servers, and how is cost shared?** Today's load numbers (from the addon's tooltip)
    and axidps's relay numbers would show whether that matters.

## Process

16. **Where does this live?**
    - **Decided (axidps, 2026-11-30):** start in this repo. Once draft 1 is agreed, propose a
      pull request to the healing stats repo for the server and addon side (ROADMAP phase 2).

## Sharing by default

17. **Each tool picks its default.** Healing stats shares only when turned on. axidps shares by
    default, disclosed in its Healing window, with a setting to turn it off (SPEC §8). Is the
    maintainer comfortable with axidps users appearing on the shared server by default?
