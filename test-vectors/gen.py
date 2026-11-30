#!/usr/bin/env python3
"""Generate test-vectors/vectors.json. No dependencies.

    python3 gen.py            # write vectors.json
    python3 gen.py --check    # also compare the type-16 frames against the protobuf library
                              # (needs `pip install protobuf` and squadshare_pb2 from
                              #  `protoc -Iproto --python_out=test-vectors proto/squadshare.proto`)
"""
import json, struct, sys, pathlib

HERE = pathlib.Path(__file__).resolve().parent

# ---- evtc_rpc framing (healing stats, unchanged) ----
REGISTER_SELF, SET_SELF_ID, ADD_PEER, REMOVE_PEER, COMBAT_EVENT, SQUADSHARE = 1, 2, 3, 4, 5, 16

def header(t):
    return struct.pack("<II", 1, t)

def name_body(instid, account):
    a = account.encode()
    return struct.pack("<HB", instid, len(a)) + a

# arcdps cbtevent, 64 bytes, packed little-endian, x64
CBT = struct.Struct("<QQQiiIIHHHH" + "B" * 12 + "4x")
assert CBT.size == 64

def cbtevent(time=0, src_agent=0, dst_agent=0, value=0, buff_dmg=0, overstack=0, skill=0,
             src=0, dst=0, src_master=0, dst_master=0, iff=0, buff=0, result=0,
             is_activation=0, is_buffremove=0, is_ninety=0, is_fifty=0, is_moving=0,
             is_statechange=0, is_flanking=0, is_shields=0, is_offcycle=0):
    return CBT.pack(time, src_agent, dst_agent, value, buff_dmg, overstack, skill,
                    src, dst, src_master, dst_master, iff, buff, result, is_activation,
                    is_buffremove, is_ninety, is_fifty, is_moving, is_statechange,
                    is_flanking, is_shields, is_offcycle)

# ---- minimal protobuf encoder (proto3, only what squadshare.proto uses) ----
def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)

def f_varint(field, n):
    return varint(field << 3) + varint(n) if n else b""

def f_bytes(field, b):
    if isinstance(b, str):
        b = b.encode()
    return varint(field << 3 | 2) + varint(len(b)) + b if b else b""

def f_fixed64(field, n):
    return varint(field << 3 | 1) + struct.pack("<Q", n) if n else b""

def f_msg(field, b):  # sub-messages are written even when empty
    return varint(field << 3 | 2) + varint(len(b)) + b

def agent(instid, account=None, minion=None):
    out = f_varint(1, instid)
    if account is not None:
        out += f_bytes(2, account)
    if minion is not None:
        out += f_msg(3, f_bytes(1, minion[0]) + f_varint(2, minion[1]))
    return out

def hello(account, instid, client, caps, room=""):
    body = f_bytes(1, account) + f_varint(2, instid) + f_bytes(3, client)
    for c in caps:
        body += f_bytes(4, c)
    body += f_bytes(6, room)
    return f_msg(1, body)

def heal(src, dst, skill, healing, barrier, over_time=False, downed=False):
    return (f_msg(1, src) + f_msg(2, dst) + f_varint(3, skill) + f_varint(4, healing)
            + f_varint(5, barrier) + f_varint(6, int(over_time)) + f_varint(7, int(downed)))

def event(t, kind_field, kind):
    return f_varint(1, t) + f_msg(kind_field, kind)

def batch(events, batch_id, sender=""):
    body = f_bytes(1, sender)
    for e in events:
        body += f_msg(2, e)
    body += f_fixed64(3, batch_id)
    return f_msg(4, body)

# ---- the vectors ----
HEALER, SCRAPPER = "Healer.1234", "Scrapper.5678"
T0 = 1_796_000_000_000  # a Unix-ms timestamp in late 2026

vectors = []
def add(name, note, blob):
    vectors.append({"name": name, "note": note, "hex": blob.hex()})

add("legacy.register_self", "Type 1: Healer.1234 is instance 42 on this map.",
    header(REGISTER_SELF) + name_body(42, HEALER))
add("legacy.add_peer", "Type 3: share with Scrapper.5678, instance 77.",
    header(ADD_PEER) + name_body(77, SCRAPPER))
add("legacy.combat_event.direct_heal",
    "Type 5 from a client: 42 heals 77 for 1500 with skill 9083, direct (value), local-stream sign.",
    header(COMBAT_EVENT) + cbtevent(time=1000, value=1500, skill=9083, src=42, dst=77) + struct.pack("<H", 0))
add("legacy.combat_event.barrier_tick",
    "Type 5: 42 gives 77 barrier 800 over time (buff_dmg, is_shields=1), target downed (is_offcycle=1).",
    header(COMBAT_EVENT) + cbtevent(time=1250, buff_dmg=800, skill=9083, src=42, dst=77, buff=1,
                                    is_shields=1, is_offcycle=1) + struct.pack("<H", 0))

H = hello(HEALER, 42, "example/0.1", ["heal", "combat"])
add("squadshare.hello", "Type 16 Hello: Healer.1234, instance 42, capabilities heal + combat, no room.",
    header(SQUADSHARE) + H)

B = batch([event(T0, 2, heal(agent(42, account=HEALER), agent(77, account=SCRAPPER), 9083, 1500, 0))], batch_id=0x5EEDF00D00000001)
add("squadshare.batch.heal",
    f"Type 16 Batch (as sent, no 'from'): one Heal at t={T0}, Healer.1234 (42) → Scrapper.5678 (77), "
    "skill 9083, healing 1500, batch_id 0x5EEDF00D00000001. A translating server turns it into legacy.combat_event.direct_heal "
    "(with time per its counter for the receiver).",
    header(SQUADSHARE) + B)

B2 = batch([event(T0 + 250, 2, heal(agent(42, account=HEALER), agent(77, account=SCRAPPER), 9083, 0, 800,
                                    over_time=True, downed=True))],
           batch_id=0x5EEDF00D00000002, sender=HEALER)
add("squadshare.batch.barrier_forwarded",
    "Type 16 Batch as forwarded by a server (from = Healer.1234): barrier 800 over time to a downed "
    "Scrapper.5678. Translates to legacy.combat_event.barrier_tick.",
    header(SQUADSHARE) + B2)

M = batch([event(T0 + 400, 2, heal(agent(91, minion=(HEALER, 6519)), agent(77, account=SCRAPPER), 12345, 320, 0, over_time=True))],
          batch_id=0x5EEDF00D00000003)
add("squadshare.batch.minion_heal",
    "Type 16 Batch: Healer.1234's minion (species 6519, instance 91) heals Scrapper.5678 for 320 over time.",
    header(SQUADSHARE) + M)

out = {"about": "Byte-exact blobs (Header + body). Regenerate with `python3 gen.py`.", "vectors": vectors}
(HERE / "vectors.json").write_text(json.dumps(out, indent=2) + "\n")
print(f"wrote {len(vectors)} vectors")

if "--check" in sys.argv:
    sys.path.insert(0, str(HERE))
    import squadshare_pb2 as pb
    for v in vectors:
        if not v["name"].startswith("squadshare."):
            continue
        blob = bytes.fromhex(v["hex"])
        f = pb.Frame()
        f.ParseFromString(blob[8:])
        assert f.SerializeToString() == blob[8:], v["name"]
        print("ok", v["name"], f.WhichOneof("body"))
