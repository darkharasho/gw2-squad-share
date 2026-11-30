# Roadmap

Each phase is useful on its own. Nobody has to finish everything before players benefit.

## Phase 0: agree on the facts (this repo)

- [ ] The healing stats maintainer checks [docs/existing/healing-stats.md](docs/existing/healing-stats.md).
- [ ] Both sides go through [OPEN-QUESTIONS.md](OPEN-QUESTIONS.md) and settle the ones marked *blocking*.
- [ ] Freeze draft 1 of [SPEC.md](SPEC.md) and [proto/squadshare.proto](proto/squadshare.proto).

## Phase 1: axidps speaks today's protocol (no addon change)

axidps adds a second sharing link that speaks `evtc_rpc` types 1–5 exactly as the addon does
today, in budget mode (heals, barrier, combat enter/exit).

- **Sending:** `RegisterSelf`, an `AddPeer` for each squad member, and its heals packed as local
  `cbtevent`s (SPEC §6 "Type 16 → type 5" describes the packing).
- **Receiving:** `CombatEvent` from addon users is turned into heals in axidps's meter and logs.
- **Server:** whichever one the healing stats maintainer agrees to. That could be the default
  `evtc-rpc.kappa322.com` (it carries extra load, so only with permission), or a second
  `evtc_rpc_server` run by axidps.

The result: addon users see axidps users' healing and the other way round, with today's addon
builds.

## Phase 2: SquadShare frames (type 16)

- [ ] Reference encoder and decoder plus test vectors (Rust and C++).
- [ ] `evtc_rpc_server` accepts `Hello`/`Audience`/`Batch`, routes them like `AddPeer`, and
      translates for legacy peers (SPEC §6).
- [ ] Optionally, a WebSocket frontend: the server's `ConnectionInterface` and the new
      `networking/Socket.*` look like room for one.
- [ ] The addon sends type 16 when the server's `Welcome` says it can, and falls back to types 1–5
      otherwise.
- [ ] axidps moves its relay to the same frames, and keeps its JSON relay for older axidps
      builds until they age out.

## Phase 3: link servers together

Each tool keeps its own default server; the servers trade batches for accounts they share.

- A server connects to another as a client with the `relay` capability. It sends one
  `Audience` covering all of its users' peers, and passes on batches with `from` set.
- It never forwards back to the server a batch came from (SPEC §4).
- To decide: which servers trust each other, and how (OPEN-QUESTIONS "Federation").

## Phase 4: extras

- [ ] Sealing (end-to-end encryption, the addon's issue #13).
- [ ] Optional GW2 API key check of account names.
- [ ] `overheal`, if either tool learns to compute it.
