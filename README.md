# gw2-squad-share

A proposal for one way to share combat data between Guild Wars 2 squadmates, so that players
running different tools can see each other's healing, barrier and condition damage.

**Status: draft for discussion.** Nothing here is final. Every file is meant to be edited by both
sides.

## Why

The game reports a heal only to the players it involves. To show a whole squad's healing, each
player's client has to share what it sees with the others. Two tools do this today, and they
can't hear each other:

| | arcdps healing stats | axidps |
| --- | --- | --- |
| Transport | gRPC bidirectional stream (HTTP/2, TLS 443) | WebSocket (TLS 443) |
| Payload | Raw 64-byte arcdps `cbtevent`, packed binary | JSON batches of described events |
| Grouping | Each client lists its peers (account + instance id) | Room = SHA-256 of a squad key read from the game |
| Auth | None (30 s account collision window) | Account bound to a room on first join, token to rejoin |
| Server | `evtc_rpc_server`, C++, in the addon's repo | Separate relay service |

A healer running one tool and a scrapper running the other each see only half the picture.
This repo proposes how to fix that without either project giving up what it has.

## The idea in short

1. **Keep the healing stats framing.** Its blob is a small header (`MessageVersion`,
   `MessageType`) followed by a body. Both its server and its client already **ignore message
   types they don't know**. New message types can carry a richer, tool-neutral payload over the
   same `evtc_rpc.Connect` stream, and existing addon builds keep working unchanged.
2. **One payload schema, two transports.** The same bytes travel as gRPC `Message.blob` or as a
   WebSocket binary frame. Servers can offer one transport or both.
3. **Describe events instead of copying the arcdps struct.** Heals, barrier, condition ticks and
   combat state are sent as plain fields: agents named by account, minions by owner and kind.
   A receiver doesn't need the sender's agent ids or clock. The raw `cbtevent` stays available
   as an opt-in capability for tools that want the full stream.
4. **Agree on how copies are counted.** One heal may be reported by several players (the healer
   and the target). Counting rules and log flags are written down once, so both tools show the
   same numbers and write logs Elite Insights reads the same way.
5. **Bridge first; clients talk to both servers.** Step one needs no change to the addon at
   all: axidps learns to speak today's protocol and connects to the addon's server as well as its
   own. Servers don't relay to each other. A client may connect to several servers, and receivers
   drop the copies that arrive twice.

## Read next

- [SPEC.md](SPEC.md): the proposed protocol.
- [proto/squadshare.proto](proto/squadshare.proto): the payload schema.
- [ROADMAP.md](ROADMAP.md): the phases, starting with a bridge that changes nothing on the addon's side.
- [OPEN-QUESTIONS.md](OPEN-QUESTIONS.md): what we have to decide together.
- [docs/existing/healing-stats.md](docs/existing/healing-stats.md): today's healing stats protocol, as we read it.
- [docs/existing/axidps.md](docs/existing/axidps.md): today's axidps relay.
- [test-vectors/](test-vectors/): byte-exact examples for checking implementations.

The notes in `docs/existing/healing-stats.md` were written from reading the addon's source
(MIT, commit `5dd82f0`). Corrections from its maintainer are very welcome.

## License

MIT, like the healing stats addon. See [LICENSE](LICENSE).
