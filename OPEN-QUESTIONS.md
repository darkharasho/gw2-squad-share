# Open questions

Answers go here, with who agreed and when. *Blocking* means draft 1 needs an answer.
**Decided** items record axidps's answer; each still needs the healing stats maintainer's view.

## Framing and transport

1. *Blocking.* **Is MessageType 16 free, and is reusing `evtc_rpc` framing acceptable?**
   - Proposed: 16 for the protobuf frame; 6–15 stay with the addon.
   - The alternative is a separate `squadshare.v1` gRPC service on the same server. It is
     cleaner, but old servers would refuse it outright instead of ignoring it.
2. **Protobuf for the payload?** The addon already links protobuf through gRPC, and axidps can
   use `prost`. Hand-packed structs like types 1–5 would also work, but every new field would then
   need a version bump.
3. **WebSocket in the shared server, or only in axidps's relay?** WebSocket matters for
   browser-based tools and serverless hosting; gRPC is what the addon has.

## Identity

4. *Blocking.* **Account names: leading colon or not?** arcdps gives `":Name.1234"`. Proposed: no colon on the wire.
5. **Is the token rule (bind on first join, refuse without the token for 30 s) acceptable to
   the addon?** It means the addon keeps one token per account in memory.
6. **Should servers verify accounts with a GW2 API key?**
   - **Decided (axidps, 2026-11-30): optional.** A server may offer it, a client may use it, and
     checked accounts are listed as such. See SPEC §3 "Optional API key check".

## Data

7. **Incoming heals:** should clients send heals where they are only the **target**?
   - **Decided (axidps, 2026-11-30): yes, keep them.** They fill in "received" columns and help
     estimate non-sharers' "given". They cost about one more event per heal received, and a
     receiver that doesn't want them can ignore them.
8. **Fight window:** the addon makes the end condition configurable (last damage by default),
   while axidps uses combat exit. Is `CombatState.last_damage_unix_ms` enough for both, or do
   receivers also need "last heal"?
9. **Raw `cbtevent` passthrough:** is anyone using the full (non-budget) stream for more than
   healing? If not, it could be dropped from the shared protocol to save bandwidth.
10. **Condition damage** (`condition` capability): useful to the addon, or axidps-only?
11. **Log flags:** should a heal received over this protocol from a **different tool** be marked
    in the EVTC log, so that Elite Insights can tell it apart if counts ever disagree?

## Sealing

12. **End-to-end encryption** (issue #13). The server would forward `Sealed` frames it can't read.
    - **Decided (axidps, 2026-11-30): nice to have, not blocking.** Planned for phase 4, optional.
    - Still open: a key that every squad member knows and the server doesn't. axidps can read a
      per-squad key from the game, but the addon can't through arcdps. A key typed in by the
      commander works for both, but adds a step. A key derived from squad member account names is
      guessable, so it isn't real secrecy.
    - Proposed: XChaCha20-Poly1305 with `key_id` to pick the key. Each tool chooses where its key
      comes from, and batches are sealed only when every receiver has a key.

## Servers

13. **Do servers link to each other?**
    - **Decided (axidps, 2026-11-30): no.** Each tool keeps its own server, and the **client**
      connects to every server it wants to reach (SPEC §4.1). This needs no trust between
      servers and lets each tool extend its own.
    - axidps keeps its relay and also connects to the healing stats server, with the
      maintainer's permission (ROADMAP phase 1).
14. **Who runs servers, and how is cost shared?** With clients connecting to both, each tool's
    server carries the other tool's users that share with its own. Today's load numbers (from the
    addon's tooltip) and axidps's relay numbers would show whether that matters.

## Process

15. **Where does this live?**
    - **Decided (axidps, 2026-11-30):** start in this repo. Once draft 1 is agreed, propose a
      pull request to the healing stats repo for the server and addon side (ROADMAP phase 2).

## Sharing by default

16. **Each tool picks its default.** Healing stats shares only when turned on. axidps shares by
    default, disclosed in its Healing window, with a setting to turn it off (SPEC §8). Is the
    maintainer comfortable with axidps users appearing on the healing stats server by default?
