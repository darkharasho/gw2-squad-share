# Test vectors

`vectors.json` holds byte-exact blobs: the 8-byte `evtc_rpc` header plus the body. Legacy
vectors (types 1–5) follow the healing stats addon's packed structs. SquadShare vectors (type 16)
are protobuf `squadshare.v1.Frame`s.

- `python3 gen.py` regenerates them with no dependencies.
- `python3 gen.py --check` also parses each type-16 vector with the protobuf library and checks
  it re-encodes to the same bytes. It needs `protobuf` installed and `squadshare_pb2.py`, made
  with `protoc -Iproto --python_out=test-vectors proto/squadshare.proto`.

Pairs that a translating server must map onto each other (SPEC §6):

| SquadShare | Legacy |
| --- | --- |
| `squadshare.batch.heal` | `legacy.combat_event.direct_heal` (except `time`) |
| `squadshare.batch.barrier_forwarded` | `legacy.combat_event.barrier_tick` (except `time`) |
