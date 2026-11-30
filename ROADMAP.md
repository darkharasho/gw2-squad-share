# Roadmap

Each phase is useful on its own. Nobody has to finish everything before players benefit.

## Phase 0: agree on the facts (this repo)

- [ ] The healing stats maintainer checks [docs/existing/healing-stats.md](docs/existing/healing-stats.md).
- [ ] Both sides go through [OPEN-QUESTIONS.md](OPEN-QUESTIONS.md) and settle the ones marked *blocking*.
- [ ] Freeze draft 1 of [SPEC.md](SPEC.md) and [proto/squadshare.proto](proto/squadshare.proto).

## Phase 1: axidps speaks today's protocol (no addon change)

axidps keeps its own relay and **also** connects to the healing stats server,
`evtc-rpc.kappa322.com`, with the maintainer's permission. On that second link it speaks
`evtc_rpc` types 1–5 exactly as the addon does today, in budget mode (heals, barrier, combat
enter/exit).

- **Sending:** `RegisterSelf`, an `AddPeer` for each squad member, and its heals packed as local
  `cbtevent`s (SPEC §6 "Type 16 → type 5" describes the packing).
- **Receiving:** `CombatEvent` from addon users is turned into heals in axidps's meter and logs.
- **Duplicates:** an axidps squadmate reaches the receiver over both servers. The receiver takes
  each reporter from one server only, preferring axidps's own relay (SPEC §4.1).

The result: addon users see axidps users' healing and the other way round, with today's addon
builds.

## Phase 2: SquadShare frames (type 16)

- [ ] Reference encoder and decoder plus test vectors (Rust and C++).
- [ ] Propose a pull request to the healing stats repo: `evtc_rpc_server` accepts
      `Hello`/`Audience`/`Batch`, routes them like `AddPeer`, and translates for legacy peers
      (SPEC §6).
- [ ] The addon sends type 16 when the server's `Welcome` says it can, and falls back to types 1–5
      otherwise.
- [ ] axidps moves its relay to the same frames, and keeps its JSON relay for older axidps
      builds until they age out.
- [ ] Optionally, a WebSocket frontend for `evtc_rpc_server`: its `ConnectionInterface` and the
      new `networking/Socket.*` look like room for one.

## Phase 3: one client, several servers

Servers don't relay to each other. A client that wants to reach another tool's players connects
to that tool's server too (SPEC §4.1).

- [ ] `Batch.batch_id` on every batch, and receivers drop the copy that arrives second.
- [ ] Receivers pick one server per reporter when copies can't be matched.
- [ ] Each tool keeps its own server, free to extend it; type 16 is the common language between them.

## Phase 4: extras

- [ ] Optional GW2 API key check of account names (`verify`, SPEC §3).
- [ ] Sealing (end-to-end encryption, the addon's issue #13). Nice to have, optional.
- [ ] `overheal`, if either tool learns to compute it.
