# gw2-squad-share protocol (draft 0)

The key words MUST, SHOULD and MAY are used as in RFC 2119.

## 1. Goals

- Players running **different tools** in one squad see each other's healing, barrier and
  condition damage.
- **Existing healing stats builds keep working**, with no update, on any server that implements
  this.
- Receivers don't need the sender's agent ids, struct layout or clock.
- Every tool counts the same numbers the same way, and writes logs that readers dedupe the same
  way.
- A server can be run by anyone, and a client can use several servers at once.

Not goals: sharing positions, building a general raid-data bus, replacing arcdps logs.

## 2. Framing

This proposal builds on the healing stats addon's `evtc_rpc` framing.

```text
blob = Header (8 bytes, little-endian) + body
Header = { uint32 MessageVersion = 1; uint32 MessageType }
```

| Type | Body | Defined by |
| --- | --- | --- |
| 1 RegisterSelf, 2 SetSelfId, 3 AddPeer, 4 RemovePeer, 5 CombatEvent | packed structs | healing stats, unchanged ([docs/existing/healing-stats.md](docs/existing/healing-stats.md)) |
| **16 SquadShare** | one protobuf `squadshare.v1.Frame` ([proto/squadshare.proto](proto/squadshare.proto)) | this proposal |

**Why this works for existing builds:** today's server and client both log and **ignore**
unknown message types, and `MessageVersion` stays 1. An old addon on a new server never receives
type 16 (see §6), and a new client on an old server can tell from the missing `Welcome` that it
should fall back to types 1–5.

Types 6–15 are kept free for the addon's own future packed messages. Types 17–31 are reserved for
this proposal.

### Transports

The same blob can travel two ways. A server SHOULD offer at least one, and MAY offer both:

- **gRPC:** `evtc_rpc.Connect`, one blob per `Message.blob`, as today. TLS on 443.
- **WebSocket:** `wss://<host>/squadshare/v1`, one blob per **binary** frame. This lets
  browser-based overlays, plugins and Cloudflare-style hosting take part without HTTP/2 trailers
  or grpc-web.

Sizes and liveness:

- A blob MUST be at most 64 KiB. A server announces its own limit in `Welcome.max_frame_bytes`.
- Clients SHOULD batch events and send at most 4 batches a second.
- Over WebSocket, the client pings every 15 s (WebSocket ping); gRPC keeps its keepalive.

## 3. Session

```text
client                                   server
  ── [16] Hello {account, instance_id, client, capabilities, resume_token?, room?} ─▶
  ◀─ [16] Welcome {resume_token, capabilities, max_frame_bytes}
  ── [16] Audience {add: [{account, instance_id}…], replace: true} ─▶
  ◀─ [16] Presence {online: […], clients: […]}         (again whenever it changes)
  ── [16] Batch {events…} ─▶        ◀─ [16] Batch {from, events…}
```

- `Hello` takes the place of `RegisterSelf`; after a map change the client sends `Hello` again
  (or `RegisterSelf`/`SetSelfId`, which mean the same).
- `Audience` takes the place of `AddPeer`/`RemovePeer`. A server MUST treat both forms as one
  list. A client sends `replace: true` after a map change, because every instance id changed.

### Accounts

The account name is self-asserted; nothing in the game proves it. Servers MUST at least:

- bind an account to its connection on first `Hello`, return a `resume_token`, and refuse a
  second connection for that account without the token (`Error{code:"account_bound"}`) while the
  first one was active in the last 30 s;
- on a `Hello` with the right token, move the account to the new connection and send the old one
  `Error{code:"replaced"}`.

These rules merge the healing stats addon's 30 s collision window with axidps's token. Tokens are
kept in memory only.

**Optional API key check.** A server MAY offer `verify` in `Welcome.capabilities`. A client that
has a GW2 API key MAY then put it in `Hello.gw2_api_key`. The server reads `/v2/account` once,
compares the name with `Hello.account`, and forgets the key. It refuses a mismatch with
`Error{code:"account_mismatch"}` and lists checked accounts in `Presence.verified`. Checking is
never required: unchecked accounts work as before, and tools MAY show checked ones as such.

## 4. Who receives what

A batch from account **A** goes to every connected account **B** such that either:

1. **Peer list:** B is on A's audience, and B's registered instance id equals the one A gave
   for it (today's healing stats rule, unchanged); or
2. **Room:** A and B sent the same non-empty `Hello.room`.

A server MUST NOT send a batch back to its sender. Servers don't forward to each other; see §4.1.

Peer lists work for every tool: each client knows its squad's accounts and instance ids. Rooms
are an extra for tools that can read a squad key from the game: they also reach squadmates on
another map instance, such as a squad split across Eternal Battlegrounds overflow. A room id MUST
be a hash, never the raw key. axidps would use `hex(SHA-256("gw2-squad-share-room-v1:" + key))`.

### 4.1 Several servers

Each tool keeps its own server and may extend it. To reach players of another tool, a **client**
connects to that tool's server as well, instead of the servers relaying to each other. For
example, axidps keeps its own relay and also connects to the healing stats server.

- A client MAY connect to any number of servers. It sends the same `Hello`, `Audience` and
  `Batch` frames to each one that speaks type 16, and types 1–5 to each one that doesn't.
- Every `Batch` a client sends carries a random, non-zero `batch_id`, the same on every server.
  A receiver drops a batch whose `(from, batch_id)` it has seen in the last 5 minutes.
- Copies without a shared `batch_id` (a legacy type 5, or a server's translation of one) can't
  be matched one by one. A receiver therefore takes each **reporter's** events from one server
  only. It prefers a server where the reporter speaks type 16, and otherwise uses the first one
  it heard the reporter on. The choice is per reporter and per fight, so a reporter who drops off
  one server mid-fight doesn't double count.

## 5. Events

Each `Event` carries `t_unix_ms`, the **sender's** wall-clock time in milliseconds.

- Receivers place events on their own fight timeline as
  `local = t_unix_ms + (local_now_unix − local_now_tick)`.
- They MUST clamp to the present.
- They SHOULD NOT compare event times across different senders more finely than about 1 s
  (machine clocks drift).

Within one sender's events, times are exact relative to each other. This is all the healing
stats addon's per-peer fight windows need.

### 5.1 What a client sends

| Capability | Sent | Notes |
| --- | --- | --- |
| `heal` (MUST) | Every `Heal` the game reports where the sender or the sender's minion is **source or target**. | Incoming heals let receivers fill in "received" columns. |
| `combat` (MUST) | `CombatState` on the sender's own combat enter and exit. | On exit, `last_damage_unix_ms` replaces today's bytes overwritten at `iff`. |
| `condition` | `ConditionTick` dealt by the sender or its minion. | Exact condition damage for meters that otherwise estimate it. |
| `cbtevent` | The raw local `cbtevent` stream, in `Event.cbtevent`. | Today's non-budget mode. Opt-in for both the sender and the receiver. |
| `overheal` | `Heal.overheal`, when known. | Neither tool knows it today. |

A receiver says what it wants with the same capability strings in `Hello`. The server MUST NOT
forward `cbtevent` or `condition` events to a receiver that didn't ask for them. Lean receivers
then pay only for heals.

### 5.2 Fields

- **Healing vs barrier:** `healing` excludes barrier. Today, healing stats keeps them as two
  event types (`is_shields`) and axidps splits `value` into `total − barrier`. Both map one-to-one.
- **`over_time`:** the arcdps amount was in `buff_dmg` (a tick), not `value`.
- **`target_downed`:** arcdps `is_offcycle == 1` on healing. That includes the Glyph of the
  Stars fix-up (skill 55026), which the sender applies before sending.
- **Agents:** `Agent.instance_id` is a hint for receivers on the same map. The `who` field is
  authoritative:
  - A receiver resolves the agent by `instance_id` only if that id is live locally **and**
    matches `who`; otherwise it resolves by `who` alone.
  - An unknown minion MAY fall back to its owner.
  - An unresolvable target SHOULD still count toward the source's totals, as "unknown target".

## 6. Translation (servers with the `translate` capability)

During the transition, some peers speak only types 1–5. A translating server converts in both
directions, so neither client needs to know what the other runs.

**Type 5 → type 16:** a legacy `CombatEvent` from A that classifies as healing (see
[docs/existing/healing-stats.md](docs/existing/healing-stats.md)) becomes a `Heal` with these
values:

- `src`/`dst`: `account` if the instance id is the sender itself or on A's audience, else only
  `instance_id`.
- `healing` or `barrier`: `max(value, buff_dmg)` by `is_shields`.
- `over_time`: `value == 0`.
- `target_downed`: `is_offcycle & 1`.
- `t_unix_ms`: the server's receive time.

`CBTS_ENTERCOMBAT`/`EXITCOMBAT` become `CombatState`. Everything else becomes `Event.cbtevent`,
for receivers that asked for it.

**Type 16 → type 5:** a `Heal` is packed into a local-stream `cbtevent`. The packing:

| `cbtevent` field | Value |
| --- | --- |
| `time` | t_unix_ms mapped to a `timeGetTime`-style counter the server keeps per receiver, starting at the connection's start |
| `src_instid`, `dst_instid` | `Agent.instance_id` |
| `src_master_instid` | the owner's id for a minion |
| `value` | the amount if direct, else 0 |
| `buff_dmg` | the amount if over time, else 0 |
| `buff` | 1 if over time, else 0 |
| `skillid` | `skill` |
| `is_shields` | 1 when the heal is barrier |
| `is_offcycle` | 1 when `target_downed` |
| `result` | `CBTR_STRIKE_DAMAGENORMAL` |
| `iff` | friend |
| `src_agent`, `dst_agent` | 0 (receivers already re-resolve) |

- A heal with both healing and barrier becomes **two** events, one of each, because the addon keeps them apart.
- `CombatState` becomes `CBTS_ENTERCOMBAT`/`EXITCOMBAT`, with `last_damage_unix_ms` mapped the same way into the overwritten bytes.

Test vectors for both directions are in [test-vectors/](test-vectors/).

## 7. Counting

The same heal can arrive several times: once from the healer, once from the target, and once
from the receiver's own game if it was involved. All tools MUST count it this way:

1. **Copies are alternatives, never summed.** Keep each reporter's copy apart.
2. **A player's "given" stats** use the player's **own** copy (events they sent where they or
   their minion are the source). If they don't share, use the largest copy among those who do,
   and show it as partial.
3. **A player's "received" stats** follow the same rule, keyed on the target.
4. **Fight window:** a peer's heals count between that peer's own `CombatState` enter and its
   end condition, all measured on the peer's clock.

This is the rule Elite Insights applies to logs, and the one axidps uses today.

### Logs

Tools that write arcdps EVTC SHOULD write heals in the healing stats format: signature
`0x9c9b3c99`, revision 2, negative amounts, and the flags in `is_offcycle`:

| Bit | Flag |
| --- | --- |
| 5 | target downed |
| 6 | came from destination |
| 7 | came from source |

A heal received over this protocol is written with the flag for the reporter's side, so log
readers dedupe it exactly as they do today.

## 8. Privacy

- **Each tool picks its own default.** Healing stats shares only when the user turns it on.
  axidps shares by default, because a squad's healing is only complete when most of it shares.
  A tool that shares by default MUST say so where the user sees the numbers (axidps shows a
  "Sharing" mark in its Healing window), MUST offer a setting to turn it off, and SHOULD explain it
  in its docs.
- Turning sharing off MUST close the connection, not just stop sending, so the server no longer
  lists the user in anyone's `Presence`.
- Servers MUST NOT store events. They MAY keep aggregate counters (connections, frames by type),
  as `evtc_rpc_server` already does with Prometheus.
- `Foe` positions are coarse and short-lived, but they are positions. A client MAY round them, or
  leave enemy players out of `condition`.
- End-to-end sealing (the addon's issue #13) is a nice-to-have, planned for later and optional
  (see [OPEN-QUESTIONS.md](OPEN-QUESTIONS.md#sealing)). `Frame.sealed` (field 7) is kept for it.
