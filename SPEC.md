# gw2-squad-share protocol (draft 0.2)

The key words MUST, SHOULD and MAY are used as in RFC 2119.

**Changes from draft 0.1** (after the healing stats maintainer's first review, 2026-11-30):

- No protobuf. New messages are packed structs in the addon's own style, read in place; strings
  only in session messages and once per account in a batch
  ([include/squadshare_messages.h](include/squadshare_messages.h)).
- Rooms are the squad's (or party's) chat channel GUID, sent as is (§4).
- One shared server is preferred to clients connecting to several (§4.1).

## 1. Goals

- Players running **different tools** in one squad see each other's healing, barrier and
  condition damage.
- **Existing healing stats builds keep working**, with no update, on any server that implements
  this.
- Receivers don't need the sender's agent ids, struct layout or clock.
- Every tool counts the same numbers the same way, and writes logs that readers dedupe the same
  way.
- Decoding is as cheap as today's types 1–5: fixed layouts, no allocation per event.

Not goals: sharing positions, building a general raid-data bus, replacing arcdps logs.

## 2. Framing

This proposal keeps the healing stats addon's `evtc_rpc` framing and adds message types to it.

```text
blob = Header (8 bytes, little-endian) + body
Header = { uint32 MessageVersion = 1; uint32 MessageType }
```

| Type | Message | Direction |
| --- | --- | --- |
| 1–5 | RegisterSelf, SetSelfId, AddPeer, RemovePeer, CombatEvent | healing stats, unchanged ([docs/existing/healing-stats.md](docs/existing/healing-stats.md)) |
| 16 | Hello | client → server |
| 17 | Welcome | server → client |
| 18 | ClearPeers | client → server |
| 19 | Presence | server → client |
| 20 | Error | server → client |
| 21 | Batch | both |
| 22 | Sealed | both (optional) |
| 23 | VerifyAccount | client → server (optional) |

Layouts are in [include/squadshare_messages.h](include/squadshare_messages.h): packed,
little-endian, like `networking/evtc_rpc_messages.h`.

- **Strings** are a length byte and that many bytes of UTF-8, with no NUL. They occur only in
  `Hello`, `Presence`, `Error`, `VerifyAccount` and a batch's account table. A reader can use
  views into the blob and needn't allocate.
- **Lengths are checked as today:** a blob whose body doesn't match its declared counts and
  lengths is invalid.
- **Old builds keep working:** today's server and client both log and **ignore** unknown message
  types, and `MessageVersion` stays 1. An old addon on a new server never receives types 16+
  (see §6), and a new client on an old server can tell from the missing `Welcome` that it should
  fall back to types 1–5.
- **Growth without a version bump:** each event in a `Batch` carries its kind and size, so a
  reader skips kinds it doesn't know and reads only the prefix it knows of a longer body. New
  fields go at the end of a body.

Types 6–15 are kept free for the addon's own future messages. Types 24–31 are reserved for this
proposal.

### Transports

The same blob can travel two ways. A server SHOULD offer at least one, and MAY offer both:

- **gRPC:** `evtc_rpc.Connect`, one blob per `Message.blob`, as today. TLS on 443.
- **WebSocket:** `wss://<host>/squadshare/v1`, one blob per **binary** frame, for browser-based
  overlays and serverless hosting. A server that offers it sets `CapWebSocket`.

Sizes and liveness:

- A blob MUST be at most 64 KiB. A server announces its own limit in `Welcome.MaxBlobBytes`.
- Clients SHOULD batch events and send at most 4 batches a second.
- Over WebSocket, the client pings every 15 s (WebSocket ping); gRPC keeps its keepalive.

## 3. Session

```text
client                                     server
  ── Hello {SelfId, Capabilities, ResumeToken, Room, account, client} ─▶
  ◀─ Welcome {ResumeToken, Capabilities, MaxBlobBytes}
  ── AddPeer {PeerId, account} …   (RemovePeer, ClearPeers as things change) ─▶
  ◀─ Presence {connected accounts in my audience}   (again whenever it changes)
  ── Batch {events…} ─▶            ◀─ Batch {SenderInstanceId, accounts, events…}
```

- `Hello` takes the place of `RegisterSelf`. After a map change the client sends `SetSelfId` as
  today, then `ClearPeers` and its new `AddPeer`s, because every instance id changed.
- The audience is the addon's own `AddPeer`/`RemovePeer` list.
- `Hello.Capabilities` says what the client sends and wants to receive. `Welcome.Capabilities`
  says what the server supports.

### Accounts

The account name is self-asserted; nothing in the game proves it. Servers MUST at least:

- bind an account to its connection on first `Hello`, return a `ResumeToken`, and refuse a
  second connection for that account without the token (`Error AccountBound`) while the first
  one was active in the last 30 s;
- on a `Hello` with the right token, move the account to the new connection and send the old one
  `Error Replaced`.

These rules merge the healing stats addon's 30 s collision window with axidps's token. Tokens are
kept in memory only.

**Optional API key check.** A server MAY set `CapVerify`. A client that has a GW2 API key MAY then
send `VerifyAccount`. The server reads `/v2/account` once, compares the name with the `Hello`
account, and forgets the key. It refuses a mismatch with `Error AccountMismatch` and marks checked
accounts in `Presence`. Checking is never required: unchecked accounts work as before.

## 4. Who receives what

A batch from account **A** goes to every connected account **B** such that either:

1. **Peer list:** A listed B with `AddPeer`, and B's registered instance id equals the one A gave
   for it (today's healing stats rule, unchanged); or
2. **Room:** A and B sent the same non-zero `Hello.Room`.

A server MUST NOT send a batch back to its sender.

Rule 2 lets a batch reach squadmates on another map instance, such as a squad split across
Eternal Battlegrounds overflow, where instance ids can't match.

**Room:** the 16-byte GUID of the squad's (or party's) chat channel, as the game sends it over
STS, sent as is.
- It survives map and instance changes.
- It changes when the squad is re-created, or when a player leaves and joins another.
- Every member reads the same value, so clients don't have to agree on one.
- This is **not** unofficial extras' `SquadMessageInfo::ChannelId`, which is a counter local to
  that addon. The GUID would reach the addon through a new unofficial extras field, and axidps
  reads it from game memory (OPEN-QUESTIONS.md question 7).

The GUID is 128 bits, so a room can't be guessed: to join one, a client has to have been in that
squad. A player who left still knows it until the squad is re-created; data is self-reported
either way (§3 "Accounts").

### 4.1 One server or several

Two tools reach each other most simply over **one shared server**: every copy of an event then
takes one path, and nothing needs matching. Draft 0.2 proposes this as the default. The healing
stats server (or another one both sides agree on) carries cross-tool traffic, and each tool's own
server is free to carry its own users' extras.

If a client does connect to several servers, these rules apply:

- It sends the same `Hello`, audience and `Batch` messages to each server that speaks types 16+,
  and types 1–5 to each one that doesn't.
- Every `Batch` it sends carries a random, non-zero `BatchId`, the same on every server. A
  receiver drops a batch whose `(sender account, BatchId)` it has seen in the last 5 minutes.
- Copies without a shared `BatchId` (a legacy type 5, or a server's translation of one) can't be
  matched one by one. A receiver therefore takes each **reporter's** events from one server only.
  It prefers a server where the reporter speaks types 16+, and otherwise uses the first one it heard
  the reporter on. The choice is per reporter and per fight, so a reporter who drops off one
  server mid-fight doesn't double count.

## 5. Events

A `Batch` is a header, an **account table** and a list of events. Index 0 of the table is the
sender. Agents refer to accounts by index, so each name is sent once per batch.

- On a forwarded batch, the server fills in `SenderInstanceId` as it does for `CombatEvent`.
- Receivers on the sender's map can look up `SenderInstanceId` in their own agent table, as the
  addon does today. Others use account 0.

Each event carries `TimeUnixMs`, the **sender's** wall-clock time in milliseconds.

- Receivers place events on their own fight timeline as
  `local = TimeUnixMs + (local_now_unix − local_now_tick)`.
- They MUST clamp to the present.
- They SHOULD NOT compare event times across different senders more finely than about 1 s
  (machine clocks drift).

Within one sender's events, times are exact relative to each other. This is all the healing
stats addon's per-peer fight windows need.

### 5.1 What a client sends

| Capability | Event | Notes |
| --- | --- | --- |
| `CapHeal` (MUST) | `Heal` for every heal the game reports where the sender or the sender's minion is **source or target**. | Incoming heals let receivers fill in "received" columns. |
| `CapCombat` (MUST) | `CombatState` on the sender's own combat enter and exit. | On exit, `LastDamageUnixMs` replaces today's bytes overwritten at `iff`. |
| `CapCondition` | `ConditionTick` dealt by the sender or its minion. | Exact condition damage for meters that otherwise estimate it. |
| `CapCbtEvent` | The raw local `cbtevent` stream, as `CbtEvent`. | Today's non-budget mode. Opt-in for both the sender and the receiver. |
| `CapOverheal` | `Heal.Overheal` with `HealOverhealKnown`. | Neither tool knows it today. |

A receiver says what it wants with the same bits in `Hello`. The server MUST NOT forward
`CbtEvent` or `ConditionTick` events to a receiver that didn't ask for them. Lean receivers then
pay only for heals. A server filters by dropping those events from the copy and rewriting
`EventCount`.

### 5.2 Fields

- **Healing vs barrier:** `Healing` excludes barrier. Today, healing stats keeps them as two
  event types (`is_shields`) and axidps splits `value` into `total − barrier`. Both map one-to-one.
- **`HealOverTime`:** the arcdps amount was in `buff_dmg` (a tick), not `value`.
- **`HealTargetDowned`:** arcdps `is_offcycle == 1` on healing. That includes the Glyph of the
  Stars fix-up (skill 55026), which the sender applies before sending.
- **Agents:** `Agent.InstanceId` is a hint for receivers on the same map. `Kind`, `Account` and
  `Species` are authoritative:
  - A receiver resolves the agent by `InstanceId` only if that id is live locally **and**
    matches them; otherwise it resolves by `Kind`, `Account` and `Species` alone.
  - An unknown minion MAY fall back to its owner.
  - An unresolvable target SHOULD still count toward the source's totals, as "unknown target".
  - `Foe` agents pack profession, elite spec and team into `Species`. `ConditionTick.DstPosition`
    says where they stood, so receivers can match the nearest one.

## 6. Translation (servers with `CapTranslate`)

During the transition, some peers speak only types 1–5. A translating server converts in both
directions, so neither client needs to know what the other runs.

**Type 5 → type 21:** a legacy `CombatEvent` from A that classifies as healing (see
[docs/existing/healing-stats.md](docs/existing/healing-stats.md)) becomes a `Heal` with these
values:

- `Src`/`Dst`: `Player` with the account if the instance id is the sender itself or on A's
  audience, `Minion` if its master is, else `Unknown` with only `InstanceId`.
- `Healing` or `Barrier`: `max(value, buff_dmg)` by `is_shields`.
- `HealOverTime`: `value == 0`.
- `HealTargetDowned`: `is_offcycle & 1`.
- `TimeUnixMs`: the server's receive time.

`CBTS_ENTERCOMBAT`/`EXITCOMBAT` become `CombatState`. Everything else becomes `CbtEvent`, for
receivers that asked for it.

**Type 21 → type 5:** a `Heal` is packed into a local-stream `cbtevent`. The packing:

| `cbtevent` field | Value |
| --- | --- |
| `time` | TimeUnixMs mapped to a `timeGetTime`-style counter the server keeps per receiver, starting at the connection's start |
| `src_instid`, `dst_instid` | `Agent.InstanceId` |
| `src_master_instid` | the owner's id for a minion |
| `value` | the amount if direct, else 0 |
| `buff_dmg` | the amount if over time, else 0 |
| `buff` | 1 if over time, else 0 |
| `skillid` | `SkillId` |
| `is_shields` | 1 when the heal is barrier |
| `is_offcycle` | 1 when `HealTargetDowned` |
| `result` | `CBTR_STRIKE_DAMAGENORMAL` |
| `iff` | friend |
| `src_agent`, `dst_agent` | 0 (receivers already re-resolve) |

- A heal with both healing and barrier becomes **two** events, one of each, because the addon
  keeps them apart.
- `CombatState` becomes `CBTS_ENTERCOMBAT`/`EXITCOMBAT`, with `LastDamageUnixMs` mapped the same
  way into the overwritten bytes.
- Only heals whose agents have an `InstanceId` on the receiver's map can be translated; the
  others are dropped for legacy receivers.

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
- Servers MUST NOT store events. They MAY keep aggregate counters (connections, messages by
  type), as `evtc_rpc_server` already does with Prometheus.
- The server sees each room's channel GUID. It MUST NOT log or store it.
- `Foe` positions are coarse and short-lived, but they are positions. A client MAY round them, or
  leave enemy players out of `ConditionTick`.
- End-to-end sealing (the addon's issue #13) is a nice-to-have, planned for later and optional
  (see [OPEN-QUESTIONS.md](OPEN-QUESTIONS.md#sealing)). Type 22 is kept for it.
