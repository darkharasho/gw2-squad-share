# Test vectors

`vectors.json` holds byte-exact blobs: the 8-byte `evtc_rpc` header plus the body. Legacy
vectors (types 1–5) follow the healing stats addon's packed structs. SquadShare vectors (types
16–23) follow [include/squadshare_messages.h](../include/squadshare_messages.h).

- `python3 gen.py` regenerates them with no dependencies.
- `python3 gen.py --check` also compiles the header, so its `static_assert`s confirm the sizes the
  script packs. It needs a C++ compiler (`c++`).
- `squadshare.batch.unknown_event_kind` checks that a reader skips an event kind it doesn't know.

Pairs that a translating server must map onto each other (SPEC §6):

| SquadShare | Legacy |
| --- | --- |
| `squadshare.batch.heal` | `legacy.combat_event.direct_heal` (except `time`) |
| `squadshare.batch.barrier_forwarded` | `legacy.combat_event.barrier_tick` (except `time`) |
