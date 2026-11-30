# Open questions

Answers go here, with who agreed and when. *Blocking* means draft 1 needs an answer.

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
6. **Should servers verify accounts with a GW2 API key?** It would stop impersonation, but every
   user would have to paste a key. One option is to make it optional, with checked accounts
   shown as such.

## Data

7. *Blocking.* **Incoming heals:** should clients send heals where they are only the **target**?
   - axidps does today; it fills in "received" columns and helps estimate non-sharers' "given".
   - The addon ignores them. With the `heal` capability, they cost about one more event per heal received.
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
    The hard part is a key that every squad member knows and the server doesn't:
    - axidps can read a per-squad key from the game, but the addon can't through arcdps.
    - A key typed in by the commander works for both, but adds a step.
    - A key derived from squad member account names is guessable, so it isn't real secrecy.
    
    Proposed: optional sealing with XChaCha20-Poly1305 and `key_id` to pick the key. Each tool
    chooses where its key comes from, and batches are sealed only when every receiver has a key.

## Federation

13. **Which servers link, and on what trust?** One option: a short list of known servers with
    shared secrets, each forwarding only batches for its own users' audiences.
14. **Who runs servers, and how is cost shared?** Today's load numbers (from the addon's
    tooltip) and axidps's relay numbers would help size this.

## Process

15. Where should this live long term: this repo, a GitHub org shared by both, or a doc in the
    addon's repo? Who can merge?
