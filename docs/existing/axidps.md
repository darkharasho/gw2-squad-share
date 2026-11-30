# axidps: how sharing works today

axidps is a GW2 combat overlay with its own game hook (it doesn't run on arcdps). Sharing is on by
default. Its user guide is
[docs/guide/healing.md](https://github.com/darkharasho/axidps/blob/main/docs/guide/healing.md).

## Where the numbers come from

- The hook reports every heal the game reports to the local player: heals that player (or its
  pets and minions) gives or receives. Each heal carries source, target, skill, the total amount,
  the barrier part, and whether it was a heal over time.
- Healing and barrier are kept apart (`healing = total - barrier`). Pets and minions count for
  their owner.
- Logs carry healing rows in the healing stats addon's EVTC format: signature `0x9c9b3c99`,
  negative amounts, barrier marked with `is_shields`.

## Transport

- WebSocket over TLS (443): `wss://<relay>/v1/room/<room>`.
- A client connects while it is in a squad or party and knows its account name, whether or not
  it's in a fight.
- After a dropped connection it waits 1 s, doubling each time up to 30 s.
- It pings every 2 s (30 s when idle); the connection counts as dead after 6 s without an answer.
- Messages are at most 16 KiB.
- Batches go out at most every 250 ms. Anything that couldn't be sent within 5 s is dropped.

## Rooms

- The hook reads a 16-byte key that is the same for every member of a squad or party; it comes
  from game memory, not from arcdps.
- The room id is the lowercase hex `SHA-256("axidps-room-v1:" + key)`, so the relay never sees
  the key.
- An all-zero key means "solo", and the client doesn't connect.

## Messages (JSON text, `"v": 1`)

```text
→ {"v":1,"hello":{"account":"Name.1234","client":"axidps-core/<ver>","token":null}}
← {"v":1,"welcome":{"token":"<64 hex>"}}
← {"v":1,"members":["A.1234","B.5678"]}   {"v":1,"join":"C.9012"}   {"v":1,"leave":"…"}
← {"v":1,"error":{"code":"account_bound"|"replaced","message":"…"}}
→ {"v":1,"from":"Name.1234",
   "heals":[[t_unix_ms, src, dst, skill, heal, barrier, flags], …],   // flags: 1 = over time, 2 = target downed
   "heal_ids":[[src_instid, dst_instid], …],
   "condi":[[t_unix_ms, src, dst, buff, damage, barrier], …], "condi_ids":[…],
   "combat":[[t_unix_ms, 0|1], …]}
↔ {"v":1,"ping":1} / {"v":1,"pong":1}
```

Endpoints are described, not given as ids:

| Kind | JSON |
| --- | --- |
| Player | `"Name.1234"` |
| Minion or pet | `["Owner.1234", species]` |
| Other NPC | `[null, species]` |
| Enemy player | `[prof, elite, team, x, y, z]` (where they stood at the time) |

The instance ids travel alongside (`heal_ids`), so a receiver on the same map can tell apart two
minions of one kind.

## Accounts

- The first join of an account in a room binds the name to that connection. The relay hands
  back a token, which the client keeps in memory and must show to rejoin under that name.
- The binding ends about 30 s after the account's socket closes, if others are still in the room.

## Receiving

- A batch's times are mapped onto the receiver's fight clock using the Unix time.
- Endpoints are resolved first by instance id, if that id is live locally and matches the
  description. Otherwise they are resolved by the description: a minion falls back to its
  owner, and an enemy player is matched to the nearest one of that build within 600 units.
- A heal is accepted only if the sender, or the sender's minion, is its source or its target.
- **Each heal's copies are alternatives, never added together.** For each player the meter shows
  the player's own copy if there is one, and otherwise the largest copy any sender reported.
  This is Elite Insights' rule.
- A sender's condition damage is estimated until that sender shares its ticks; then it is exact.

## What it doesn't do (yet)

- There is no end-to-end encryption; the relay sees account names and events.
- It has no way to talk to healing stats users.
