// gw2-squad-share messages. DRAFT 0.2: layouts may still change until draft 1 is agreed.
//
// Same style as the healing stats addon's networking/evtc_rpc_messages.h: packed, little-endian,
// one message per blob, read in place. Every blob starts with the 8-byte evtc_rpc Header
// { uint32_t MessageVersion = 1; uint32_t MessageType }. Types 1-5 are the addon's and unchanged;
// 6-15 stay free for the addon; 16-31 are this proposal's. See SPEC.md.
//
// Strings are never NUL-terminated: a length byte, then that many bytes of UTF-8. They appear only
// in session messages and once per account in a Batch, so a reader can point into the blob
// (std::string_view) and allocate nothing.

#pragma once
#include <stdint.h>

#pragma pack(push, 1)

namespace squadshare
{
enum class Type : uint32_t
{
	// 1-5: RegisterSelf, SetSelfId, AddPeer, RemovePeer, CombatEvent (healing stats, unchanged)
	Hello = 16,         // client -> server, first message (replaces RegisterSelf)
	Welcome = 17,       // server -> client
	ClearPeers = 18,    // client -> server: forget my AddPeer list (send after a map change)
	Presence = 19,      // server -> client
	Error = 20,         // server -> client
	Batch = 21,         // both ways: events
	Sealed = 22,        // both ways: an encrypted Batch blob (optional, OPEN-QUESTIONS.md "Sealing")
	VerifyAccount = 23, // client -> server, optional: a GW2 API key, checked once and forgotten
};

// Capabilities (Hello.Capabilities: what the client sends and wants; Welcome.Capabilities: what
// the server supports). Unknown bits are ignored.
enum Capability : uint32_t
{
	CapHeal = 1u << 0,       // MUST
	CapCombat = 1u << 1,     // MUST
	CapCondition = 1u << 2,
	CapCbtEvent = 1u << 3,   // raw local cbtevents (the addon's non-budget mode)
	CapOverheal = 1u << 4,
	CapTranslate = 1u << 16, // server: translates between types 1-5 and 21 (SPEC.md 6)
	CapRoom = 1u << 17,      // server: routes by Hello.Room (SPEC.md 4)
	CapWebSocket = 1u << 18, // server: also listens on wss://<host>/squadshare/v1
	CapVerify = 1u << 19,    // server: accepts VerifyAccount
};

// ---- session ----

struct Hello
{
	uint16_t SelfId;           // own instance id on this map (as RegisterSelf.SelfId)
	uint32_t Capabilities;
	uint8_t ResumeToken[32];   // from an earlier Welcome for this account; zeros on first join
	uint8_t Room[16];          // the squad/party chat channel GUID, as is (SPEC.md 4); zeros = no room
	uint8_t AccountNameLength; // "Name.1234", no leading colon
	uint8_t ClientLength;      // "arcdps_healing_stats/2.21.0", "axidps/1.1.0"
	// char AccountName[AccountNameLength]; char Client[ClientLength];
};

struct Welcome
{
	uint8_t ResumeToken[32];
	uint32_t Capabilities;
	uint32_t MaxBlobBytes;
};

// ClearPeers has no body: the blob is the 8-byte header alone.

struct PresenceEntry
{
	uint8_t Flags;             // bit 0: account checked with an API key
	uint8_t AccountNameLength;
	uint8_t ClientLength;
	// char AccountName[]; char Client[];
};

struct Presence
{
	uint16_t Count;            // the full list of connected accounts in my audience
	// PresenceEntry Entries[Count] (variable length)
};

enum class ErrorCode : uint16_t
{
	AccountBound = 1,    // account in use by another connection in the last 30 s, no token
	Replaced = 2,        // a newer connection with the token took this account
	AccountMismatch = 3, // VerifyAccount: the key belongs to another account
	TooLarge = 4,
	BadMessage = 5,
	Rate = 6,
};

struct Error
{
	ErrorCode Code;
	uint8_t MessageLength;
	// char Message[];
};

struct VerifyAccount
{
	uint8_t ApiKeyLength;
	// char ApiKey[];
};

// ---- events ----

enum class AgentKind : uint8_t
{
	Unknown = 0, // only InstanceId is meaningful
	Player = 1,  // Account = the player
	Minion = 2,  // Account = the owner, Species = the minion's species id
	Npc = 3,     // Species
	Foe = 4,     // an enemy player: Species = profession | elite << 8 | team << 16
};

struct Agent // 8 bytes
{
	uint16_t InstanceId; // the sender's map instance id; a hint, valid only on the same map
	AgentKind Kind;
	uint8_t Account;     // index into the Batch's account table (Player, Minion), else 0
	uint32_t Species;
};

enum class EventKind : uint8_t
{
	Heal = 1,
	ConditionTick = 2,
	CombatState = 3,
	CbtEvent = 4,
};

// Every event is EventHeader + Size bytes of body. A reader skips kinds it doesn't know, and reads
// only the prefix it knows of a body that is longer than it expects; new fields go at the end.
struct EventHeader
{
	EventKind Kind;
	uint8_t Size;
};

enum HealFlags : uint8_t
{
	HealOverTime = 1u << 0,     // a tick (arcdps buff_dmg), not a direct heal (value)
	HealTargetDowned = 1u << 1,
	HealOverhealKnown = 1u << 2,
};

struct Heal // 41 bytes
{
	uint64_t TimeUnixMs; // sender's wall clock
	Agent Src;
	Agent Dst;
	uint32_t SkillId;
	uint32_t Healing;    // health restored, barrier excluded
	uint32_t Barrier;
	uint32_t Overheal;   // valid only with HealOverhealKnown
	uint8_t Flags;
};

struct ConditionTick // 48 bytes
{
	uint64_t TimeUnixMs;
	Agent Src;
	Agent Dst;
	uint32_t BuffId;
	uint32_t Damage;      // to health
	uint32_t ToBarrier;   // absorbed by the target's barrier
	int32_t DstPosition[3]; // game units, only when Dst.Kind == Foe, else zeros
};

struct CombatState // 18 bytes
{
	uint64_t TimeUnixMs;
	uint64_t LastDamageUnixMs; // on exit: when the sender last dealt or took damage
	uint8_t InCombat;
	uint8_t Subgroup;          // on enter: the sender's squad subgroup, 0 if unknown
};

struct CbtEvent // 72 bytes
{
	uint64_t TimeUnixMs;
	uint8_t Event[64];         // raw arcdps cbtevent from the local stream
};

struct Batch
{
	uint64_t BatchId;          // random, non-zero, chosen by the sender
	uint16_t SenderInstanceId; // 0 when a client sends; the server fills it in, as for CombatEvent
	uint8_t AccountCount;      // account table; index 0 is always the sender
	uint16_t EventCount;
	// then AccountCount x { uint8_t Length; char Name[Length]; }  (a client sends its own name too)
	// then EventCount x { EventHeader; body[Size] }, in time order
};

struct Sealed
{
	uint8_t KeyId[8];   // first 8 bytes of SHA-256(key)
	uint8_t Nonce[24];  // XChaCha20-Poly1305
	// uint8_t Ciphertext[]; an encrypted Batch blob, header included
};

static_assert(sizeof(Hello) == 56, "Hello");
static_assert(sizeof(Welcome) == 40, "Welcome");
static_assert(sizeof(Agent) == 8, "Agent");
static_assert(sizeof(Heal) == 41, "Heal");
static_assert(sizeof(ConditionTick) == 48, "ConditionTick");
static_assert(sizeof(CombatState) == 18, "CombatState");
static_assert(sizeof(CbtEvent) == 72, "CbtEvent");
static_assert(sizeof(Batch) == 13, "Batch");
} // namespace squadshare

#pragma pack(pop)
