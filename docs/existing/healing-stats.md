# arcdps healing stats: how sharing works today

Read from [Krappa322/arcdps_healing_stats](https://github.com/Krappa322/arcdps_healing_stats) at
commit `5dd82f0` (2026-11-09). File references are to that commit. This is our reading of the
source; the maintainer's word wins wherever it differs.

## Where the numbers come from

- All healing is read from arcdps's **local** stream (`combat_local`, `src/dllmain.cpp`). The area
  stream is used only for the agent table, skill names and combat start.
- Local events are put back in arcdps event-id order before processing (`src/EventSequencer.cpp`,
  queue of 256).
- `GetEventType` (`src/Common.h`) classifies events. In the local stream, a positive `value`
  (direct) or `buff_dmg` (over time) means **healing**.
- Barrier is healing with `is_shields != 0`. The amount is `value`, or `buff_dmg` when `value` is 0.
- `is_offcycle == 1` marks healing on a downed target. Glyph of the Stars (55026) is forced to it.
- Only **outgoing** healing is counted: the source is you, or your minion
  (`src_master_instid == self`).
- Overheal isn't tracked.
- Stats cover the current fight only. The end of a fight is configurable: combat exit, last
  damage event (the default), last heal, or last damage or heal.

## Transport

- gRPC over HTTP/2. TLS is on by default (port 443, embedded `roots.pem`); there is an option to
  turn encryption off (port 80).
- The default server is `evtc-rpc.kappa322.com`. Users can change it (`EvtcRpcEndpoint` in
  `arcdps_healing_stats.json`).
- Sharing is off by default (`EvtcRpcEnabled`).
- The client reconnects every 5 s after a failure.

```proto
syntax = "proto3";
package evtc_rpc;
service evtc_rpc {
	rpc Connect(stream Message) returns (stream Message) {}
}
message Message { bytes blob = 1; }
```

## Blob framing (`networking/evtc_rpc_messages.h`)

Packed, little-endian, one message per blob:

```cpp
enum class Type : uint32_t { Invalid=0, RegisterSelf=1, SetSelfId=2, AddPeer=3, RemovePeer=4, CombatEvent=5, Max };
struct Header      { uint32_t MessageVersion; Type MessageType; };                    // 8 bytes; version must be 1
struct RegisterSelf{ uint16_t SelfId; uint8_t SelfAccountNameLength; /* char[] */ };  // 3 + name
struct SetSelfId   { uint16_t SelfId; };                                              // 2
struct AddPeer     { uint16_t PeerId; uint8_t PeerAccountNameLength; /* char[] */ };  // 3 + name
struct RemovePeer  { uint16_t PeerId; };                                              // 2
struct CombatEvent { cbtevent Event; uint16_t SenderInstanceId; };                    // 64 + 2
```

- A wrong length, a short header or `MessageVersion != 1` ends the stream with `INVALID_ARGUMENT`.
- **An unknown `MessageType` is logged and ignored** by both server and client. The proposal in
  [SPEC.md](../../SPEC.md) relies on this.
- Clients send `SenderInstanceId = 0`. The server fills it in on the copies it forwards.

## Session

1. The client learns its account name and instance id from arcdps's own agent-add event
   (`dst->self`), then sends `RegisterSelf`. After a map change it sends `SetSelfId`.
2. For every squad or party member the area stream adds, the client sends `AddPeer(instid,
   account)`. When that agent is removed, it sends `RemovePeer`.
3. The server keeps `account → connection`. A second connection for an account that was active in
   the last 30 s is refused. Otherwise the older connection is replaced.
4. **Forwarding:** an event from A goes to each account on **A's** peer list that is connected
   and registered with the instance id A gave for it. This works in one direction; B doesn't
   have to list A. Forwarded events are never forwarded again.

## What is sent

- Normally **every** local event: damage, buffs, activations, statechanges and healing.
- In budget mode, only healing-class events (barrier included) plus combat enter and exit.
- On the client's own combat exit, the 8 bytes from `iff` through `is_moving` carry a `uint64`
  "last damage" time.
- The options tooltip estimates up to about 10 KiB/s up and 100 KiB/s down, or under 1 KiB/s up in
  budget mode.

## Receiving

- The server's `SenderInstanceId` is looked up in the receiver's **own** arcdps agent table. If
  that agent isn't known to the receiver, the event is dropped.
- `src_agent` and `dst_agent` are the sender's ids, so the receiver resolves `dst_instid` again
  itself.
- Only events whose source is the peer, or the peer's minion, count.
- `time` is the sender's `timeGetTime()`, so the clocks of sender and receiver differ.

## Logs

- Healing is written into arcdps EVTC through `e10`. It uses signature `0x9c9b3c99` and revision
  2; healing is **negative** in the log.
- Flags go in `is_offcycle`: `TargetIsDowned = 1<<5`, `CameFromDestination = 1<<6`,
  `CameFromSource = 1<<7`.
- Every client writes its own events and its peers', so log readers (Elite Insights) remove the
  duplicates.

## Squad identity in unofficial extras

The addon learns squad and party membership through arcdps and unofficial extras
([Definitions.h](https://github.com/Krappa322/arcdps_unofficial_extras_releases/blob/master/Definitions.h)).
- `UserInfo` (the squad update) carries each member's account, role, subgroup and `GroupType`
  (party or squad), but no channel id.
- `SquadMessageInfo::ChannelId` (a `uint32`, on chat messages only) is a counter local to unofficial
  extras, not the game's channel id; the interface avoided exposing GUIDs (the maintainer,
  2026-11-30).
- The game's squad or party chat channel id is a GUID (16 bytes). Exposing it is what SPEC §4's
  rooms need (OPEN-QUESTIONS.md question 7).

## Known gaps (from the issue tracker)

- **#13:** the server can read everything. The issue proposes client-side encryption with a
  shared key. It is open.
- **#51:** double counting of barrier and duplicates in logs.
- **#28 / #37 / #62:** trouble connecting through VPNs and DNS.
