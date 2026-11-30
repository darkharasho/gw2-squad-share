# Roadmap

Each phase is useful on its own. Nobody has to finish everything before players benefit.

## Phase 0: agree on the facts (this repo)

- [ ] The healing stats maintainer checks [docs/existing/healing-stats.md](docs/existing/healing-stats.md).
- [ ] Both sides go through [OPEN-QUESTIONS.md](OPEN-QUESTIONS.md) and settle the ones marked *blocking*.
- [x] Draft 0.2 after the maintainer's first review: packed structs instead of protobuf, rooms
      from the channel GUID, one shared server preferred (2026-11-30).
- [ ] Freeze draft 1 of [SPEC.md](SPEC.md) and [include/squadshare_messages.h](include/squadshare_messages.h).

## Phase 1: axidps speaks today's protocol (no addon change)

axidps keeps its own relay and **also** connects to the healing stats server,
`evtc-rpc.kappa322.com`, with the maintainer's permission. On that second link it speaks
`evtc_rpc` types 1–5 exactly as the addon does today, in budget mode (heals, barrier, combat
enter/exit).

- **Sending:** `RegisterSelf`, an `AddPeer` for each squad member, and its heals packed as local
  `cbtevent`s (SPEC §6 "Type 21 → type 5" describes the packing).
- **Receiving:** `CombatEvent` from addon users is turned into heals in axidps's meter and logs.
- **Duplicates:** an axidps squadmate reaches the receiver over both servers. The receiver takes
  each reporter from one server only, preferring axidps's own relay (SPEC §4.1).

The result: addon users see axidps users' healing and the other way round, with today's addon
builds.

## Phase 2: SquadShare messages (types 16–23)

- [ ] Reference encoder and decoder plus test vectors (Rust and C++).
- [ ] Propose a pull request to the healing stats repo: `evtc_rpc_server` accepts
      `Hello`/`ClearPeers`/`Batch`, routes them by peer list and room, and translates for legacy
      peers (SPEC §6).
- [ ] unofficial extras exposes the squad/party chat channel GUID, so the addon can fill
      `Hello.Room`; axidps reads it from game memory.
- [ ] The addon sends types 16+ when the server's `Welcome` says it can, and falls back to types
      1–5 otherwise.
- [ ] axidps moves its relay to the same frames, and keeps its JSON relay for older axidps
      builds until they age out.
- [ ] Optionally, a WebSocket frontend for `evtc_rpc_server`: its `ConnectionInterface` and the
      new `networking/Socket.*` look like room for one.

## Phase 3: one shared server

Cross-tool traffic goes over one server both sides agree on, so every copy of an event takes one
path (SPEC §4.1). Each tool's own server is free to carry its own users' extras.

If clients do connect to several servers after all:

- [ ] `Batch.BatchId` on every batch, and receivers drop the copy that arrives second.
- [ ] Receivers pick one server per reporter when copies can't be matched.

## Phase 4: extras

- [ ] Optional GW2 API key check of account names (`verify`, SPEC §3).
- [ ] Sealing (end-to-end encryption, the addon's issue #13). Nice to have, optional.
- [ ] `overheal`, if either tool learns to compute it.
