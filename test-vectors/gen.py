#!/usr/bin/env python3
"""Generate test-vectors/vectors.json. No dependencies.

    python3 gen.py            # write vectors.json
    python3 gen.py --check    # also compile include/squadshare_messages.h (needs c++) so its
                              # static_asserts confirm the sizes packed here
"""
import json, struct, sys, pathlib

HERE = pathlib.Path(__file__).resolve().parent

# ---- evtc_rpc framing (healing stats, unchanged) ----
REGISTER_SELF, SET_SELF_ID, ADD_PEER, REMOVE_PEER, COMBAT_EVENT = 1, 2, 3, 4, 5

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

# ---- squadshare packed messages (include/squadshare_messages.h) ----
HELLO, WELCOME, CLEAR_PEERS, PRESENCE, ERROR, BATCH = 16, 17, 18, 19, 20, 21
CAP_HEAL, CAP_COMBAT = 1 << 0, 1 << 1
PLAYER, MINION, NPC, FOE = 1, 2, 3, 4
EV_HEAL, EV_CONDITION, EV_COMBAT, EV_CBTEVENT = 1, 2, 3, 4
OVER_TIME, TARGET_DOWNED = 1, 2

def string(s):
    b = s.encode()
    assert len(b) < 256
    return b

def hello(self_id, caps, account, client, token=bytes(32), room=bytes(16)):
    a, c = string(account), string(client)
    fixed = struct.pack("<HI32s16sBB", self_id, caps, token, room, len(a), len(c))
    assert len(fixed) == 56
    return fixed + a + c

AGENT = struct.Struct("<HBBI")
assert AGENT.size == 8

def agent(instid, kind, account=0, species=0):
    return AGENT.pack(instid, kind, account, species)

HEAL = struct.Struct("<Q8s8sIIIIB")
assert HEAL.size == 41

def heal(t, src, dst, skill, healing, barrier, flags=0, overheal=0):
    body = HEAL.pack(t, src, dst, skill, healing, barrier, overheal, flags)
    return struct.pack("<BB", EV_HEAL, len(body)) + body

def batch(batch_id, accounts, events, sender_instid=0):
    out = struct.pack("<QHBH", batch_id, sender_instid, len(accounts), len(events))
    assert len(out) == 13
    for a in accounts:
        b = string(a)
        out += struct.pack("<B", len(b)) + b
    return out + b"".join(events)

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

add("squadshare.clear_peers", "Type 18 ClearPeers: header only, sent after a map change.",
    header(CLEAR_PEERS))

CHANNEL = bytes(range(0x10, 0x20))  # an example channel GUID, 16 raw bytes as the game holds them
add("squadshare.hello",
    f"Type 16 Hello: Healer.1234, instance 42, CapHeal|CapCombat, first join (zero token), "
    f"room = channel GUID {CHANNEL.hex()} as is, client example/0.1.",
    header(HELLO) + hello(42, CAP_HEAL | CAP_COMBAT, HEALER, "example/0.1", room=CHANNEL))

B = batch(0x5EEDF00D00000001, [HEALER, SCRAPPER],
          [heal(T0, agent(42, PLAYER, 0), agent(77, PLAYER, 1), 9083, 1500, 0)])
add("squadshare.batch.heal",
    f"Type 21 Batch as sent (SenderInstanceId 0), accounts [Healer.1234, Scrapper.5678]: one Heal at "
    f"t={T0}, Healer.1234 (42) -> Scrapper.5678 (77), skill 9083, healing 1500, BatchId 0x5EEDF00D00000001. "
    "A translating server turns it into legacy.combat_event.direct_heal (with time per its counter for "
    "the receiver).",
    header(BATCH) + B)

B2 = batch(0x5EEDF00D00000002, [HEALER, SCRAPPER],
           [heal(T0 + 250, agent(42, PLAYER, 0), agent(77, PLAYER, 1), 9083, 0, 800,
                 flags=OVER_TIME | TARGET_DOWNED)],
           sender_instid=42)
add("squadshare.batch.barrier_forwarded",
    "Type 21 Batch as forwarded by a server (SenderInstanceId 42): barrier 800 over time to a downed "
    "Scrapper.5678. Translates to legacy.combat_event.barrier_tick.",
    header(BATCH) + B2)

M = batch(0x5EEDF00D00000003, [HEALER, SCRAPPER],
          [heal(T0 + 400, agent(91, MINION, 0, 6519), agent(77, PLAYER, 1), 12345, 320, 0, flags=OVER_TIME)])
add("squadshare.batch.minion_heal",
    "Type 21 Batch: Healer.1234's minion (species 6519, instance 91) heals Scrapper.5678 for 320 over time.",
    header(BATCH) + M)

U = batch(0x5EEDF00D00000004, [HEALER],
          [struct.pack("<BB", 99, 3) + b"\x01\x02\x03",
           heal(T0 + 500, agent(42, PLAYER, 0), agent(42, PLAYER, 0), 9083, 200, 0)])
add("squadshare.batch.unknown_event_kind",
    "Type 21 Batch with an event of unknown kind 99 (size 3) before a self-heal of 200. "
    "A reader skips the unknown event and reads the heal.",
    header(BATCH) + U)

out = {"about": "Byte-exact blobs (Header + body). Regenerate with `python3 gen.py`.", "vectors": vectors}
(HERE / "vectors.json").write_text(json.dumps(out, indent=2) + "\n")
print(f"wrote {len(vectors)} vectors")

if "--check" in sys.argv:
    # Compile the C++ header so its static_asserts check the sizes this script packs.
    import subprocess, tempfile
    src = '#include "squadshare_messages.h"\nint main() { return 0; }\n'
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "check.cpp"
        f.write_text(src)
        subprocess.run(["c++", "-std=c++17", "-fsyntax-only", "-I", str(HERE.parent / "include"), str(f)],
                       check=True)
    print("ok header sizes")
