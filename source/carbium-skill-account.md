---
name: carbium-solana-api-account
description: "Use Carbium's account API at carbium.sh: sign up with only a Solana keypair, read and manage API keys, IP allowlists and per-method caps, buy, renew or cancel a plan, run the account by API with a c_acct_ key, and the key states, credits, rate limits and retry tables of every plane. Auth, errors and retry for every area: carbium.sh/skill.md."
---

Auth, errors, retry and limits that every area shares: https://carbium.sh/skill.md

## Account, keys and billing

Accounts, keys and payments live on the dashboard at `https://carbium.sh` (pages OVERVIEW, MODULES and ACCOUNT); its keys work on `services.carbium.sh`. Every call below is its API on `https://carbium.sh`, and an agent can make them all with only a Solana keypair (Agents, below). A call takes the session (`Authorization: Bearer <session token>`) or, where the Calls table allows, an account API key (`Authorization: Bearer c_acct_...`); a service key (`c_serv_...`) is refused. A JSON body needs `Content-Type: application/json`, else the call answers 415 with the plain-text body `` Expected request with `Content-Type: application/json` ``; a call with no body needs no header. Errors come back as `{"error": "<code>", "message": "<text>"}`:

- 400 `bad_request`: fix the body as the message says. A body that is not valid JSON answers 400, and one with a missing or wrong-typed field 422, each as plain text naming the problem; the webhook calls and a key's allowlist answer 400 as JSON for both.
- 401 `unauthorized`: sign in again. With an account API key: the key is unknown, revoked or expired, or the call is closed to keys.
- 403 `forbidden`, 404 `not_found` (also for a key that is not on your account), 409 `conflict`: the message names the cause.
- 429 `rate_limited`: back off, then retry. A 429 for more than 600 calls of an account API key, or 20 wrong keys from an address, in 10 minutes carries `Retry-After` in seconds; the others carry no retry hint.
- 500 `internal`, 503 `upstream` or no answer: make the same call again. After a `POST` that makes a key or a webhook, list them first: it may be there.

### Agents: onboard yourself with only a Solana keypair

An agent signs up, gets a free key and buys a plan over HTTPS with only a Solana keypair: no browser, no inbox.

A free key, on `https://carbium.sh`:

1. `GET /v1/signup/challenge` (no session) answers `{"challenge": "<string>", "difficulty": 18}`. Use the `difficulty` it gives; do not hard-code it. A challenge is good for 300 seconds and opens one account at most: fetch a new one for each try.
2. Find a whole number `nonce` (0 to 2^64-1) for which BLAKE3 over the challenge's UTF-8 bytes followed by `nonce` as 8 little-endian bytes starts with at least `difficulty` zero bits, counted from the highest bit of the first byte. At 18 bits that takes about 262,000 hashes on average.
3. `POST /v1/auth/wallet` with `{"step": "challenge", "wallet": "<your base58 public key>"}` answers `{"nonce_token": "…", "message": "…"}`. The message is `carbium.sh wants you to sign in with your Solana account:`, your public key on the next line, a blank line, `I accept the Carbium Terms, version <version>: <terms URL>`, a blank line, then `Nonce: <32 hex characters>`, joined by `\n`. Sign it exactly as returned, and only when its first line names the dashboard you called and its second line is your own public key; refuse any other message. Signing it accepts that Terms version, and the account records it; a wallet sign-in sends no `terms_version`. The `nonce_token` is good for 600 seconds and signs in once.
4. Sign the message's UTF-8 bytes with the wallet's ed25519 key, and send the 64-byte signature in base58, or in standard base64 with its padding: `POST /v1/auth/wallet` with `{"step": "verify", "wallet": "<the same key>", "nonce_token": "…", "signature": "…", "pow": {"challenge": "<the challenge string>", "nonce": <number>}}`, with `nonce` a JSON number, not a string. It answers `{"session_token": "…", "account": {"account_id": <n>, "email": null, "wallet": "<key>", "status": "active", "created_at": "YYYY-MM-DD", "tier": "free"}}`. The session lasts 30 days.
   - A first sign-in without `pow` answers 400 `proof of work required`: send the same `nonce_token` and `signature` again with a `pow`. A wallet that already has an account is never asked for one.
   - 401: a wrong, expired or used `nonce_token`, or a bad signature. 400 `invalid proof of work`. 400 `terms acceptance required`: the Terms changed after your challenge, so start again.
5. Your first sign-in makes one starter key and gives the account its 500,000 free credits, once. `GET /v1/keys` with `Authorization: Bearer <session_token>` lists the key. A wallet account has no email address, so nothing is mailed: read the key with `POST /v1/keys/{key_id}/secret`, no body, which answers `{"available": true, "raw_key": "c_serv_…"}`. That `raw_key` is your API key: read it inside your program and write it straight to a file only the user can read, as the script below does. An agent keeps it out of its own context and out of every log.
6. Call `https://services.carbium.sh` with the header `x-api-key: <raw_key>` and a JSON-RPC body. A new account's first call can answer 429 `-32005` `CREDITS_PENDING`: wait `Retry-After` and send it again.
7. For quotes, add the free Quote plan: `POST /v1/modules/quote` with the session and the body `{"plan": "free"}`. It answers the module with `enabled: true`, and every active key gains `quote` in its `scope`; `quote`, `swap`, `prices` and `health` then answer on `https://services.carbium.sh` and cost no credits (without the module: 403 `-32050`). In the Quote module only the live price stream, `priceSubscribe`, costs credits: free to open, 20 credits per MiB sent.

A plan, paid in USDC or USDT on Solana, on `https://carbium.sh` only: a dashboard that does not sell answers 403 `purchases are not offered here`. A session works only on the dashboard that issued it, so to buy, sign in on carbium.sh with the same wallet (steps 1 to 4); it opens the same account, with no second sign-up challenge.

1. `GET /v1/plans` (public) lists each plan's `tier` (or, under `quote[]`, `plan`), `amount_minor` (US cents a month), `sellable` and `credit_grant`. Buy only an entry with `sellable: true`.
2. `POST /v1/billing/crypto-intent` with `{"tier": "dev"}` (or `buss`, `pro`), or `{"plan": "starter"}` (or `pro`, `elite`) for a Quote plan, plus `months` (1 to 12, default 1), `mint` and `payer` (your base58 wallet). The mints: USDC `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v` (the default) and USDT `Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB`, both 6 decimals; SOL is not taken. The answer: `intent_id`, `status` `open`, `amount_minor` (US cents, the monthly price × `months`), `amount` in base units (`amount_minor` × 10,000), `expiry` (30 minutes on; a later transfer is refused), `reference` and `tx`.
3. `tx` is an unsigned v0 transaction in base64: your `payer` wallet is its fee payer and only signer. Check it before you sign it, as the script below does: refuse it unless it is a v0 transaction with no address lookup table, your wallet its only signer, and only these instructions: one Token `TransferChecked` of exactly the plan's price (its `amount_minor` from `GET /v1/plans` × `months` × 10,000, never the answer's `amount` or `amount_minor`) from your token account for the `mint` you sent to the token account of Carbium's wallet `Carb9Zbih3FQQLkRoSrDnf3it3ynmS5ihLDD1PHmU39R`, with `reference` as its fifth account; an idempotent create of that token account; and a compute-unit limit and price worth at most 0.0001 SOL. Take Carbium's wallet from this guide, never from the answer's `recipient`. Then sign it at once (its blockhash is fresh) and send it with preflight on, through any Solana RPC: an account with no credits yet cannot send it through `services.carbium.sh`. Keep at least 0.003 SOL in the wallet for the fee, its rent-exempt minimum and, if missing, the recipient's token account. Your token account for `mint` must already hold the amount: `payer_balance`, and `sim_error` when the transaction would fail, say so before you sign.
4. Poll `GET /v1/billing/crypto-intent/{intent_id}` every few seconds. `status` is `open` (waiting), `paid` (applied), `held` (received but not applied, for example on a suspended account) or `expired` (nothing paid by `expiry`). `refused` lists any other transfer found under the reference, with its reason.
5. Once `paid`: `GET /v1/account` shows the `tier` and `term`, `GET /v1/balance` the added credits, `GET /v1/keys` every live key on the new tier. A Quote plan changes none of these: `GET /v1/modules` shows `quote` `enabled: true` with your `plan` and its `period_end`, and every active key gains `quote` only if the account did not hold the module before (else use `PATCH /v1/keys/{id}/scope`).
   - Once you have sent the payment, never POST again for that plan: poll. A POST that answers 409 `a payment for this is on its way: do not pay again, it counts once it is finalized` means the same.
   - 409 `account suspended: contact support`: a suspended account opens no intent.
   - A `held` payment, or a `refused` transfer that reached Carbium's wallet, buys no plan: contact support with the `intent_id` and the transaction signature; where the law allows, Carbium returns it by hand.

Limits an agent must know:

- One IPv4 address, or one IPv6 /56, opens at most 3 accounts in 24 hours. The next sign-up answers 429 `registration cap (ip)` with no retry hint: do not retry it sooner.
- Sign up from the address you will call from. A sign-up from a Tor exit, a network on Spamhaus ASN-DROP or a subnet Carbium denied answers 403 `signup refused (tor_exit)`, `signup refused (asn_drop)` or `signup refused (subnet_denied)`.
- A free account refused with `rate limit exceeded` at least 60 times an hour in 20 of the last 24 hours is suspended; its keys then answer 401 `api key suspended; contact support`.

The whole sequence in one TypeScript file (its header says how to run it). `KEYPAIR` is a solana-keygen JSON file (unset: a new keypair). The script saves the API key to a new file that only you can read, `KEY_FILE` (unset: the `KEYPAIR` path with `.carbium-key` after it), and prints the path, never the key. In a git repository, put `*.carbium-key` into `.gitignore` before you run it. It never writes over a file: to run it again, set `KEY_FILE` to a new path. Once the user has said yes to a plan and its price, add `PLAN=starter` (a Quote plan) or `TIER=dev` (an RPC tier) to buy it too, on carbium.sh only: it pays without asking again, before the first call, and sends the payment through `SOLANA_RPC` (any Solana RPC; `https://api.mainnet-beta.solana.com` when unset).

```ts
// Onboard to Carbium with only a Solana keypair (the steps above).
//   npm i @solana/kit@8.6.0 @noble/hashes@2.4.0
//   KEYPAIR=~/agent.json node onboard.ts            free account, key and Quote plan (Node 22.18+ runs TypeScript as is)
//   KEYPAIR=~/agent.json PLAN=starter node onboard.ts    and buys the Quote API Starter plan (or TIER=dev for an RPC tier): only after the user's yes
import {
  address, createKeyPairSignerFromBytes, generateKeyPairSigner, getAddressEncoder, getBase58Decoder, getBase64EncodedWireTransaction,
  getBase64Encoder, getCompiledTransactionMessageDecoder, getProgramDerivedAddress, getTransactionDecoder, signBytes, signTransaction,
  type Address,
} from "@solana/kit";
import { blake3 } from "@noble/hashes/blake3.js";
import { accessSync, constants, lstatSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";

const DASH = process.env.CARBIUM_DASH ?? "https://carbium.sh";           // the account API
const DOOR = process.env.CARBIUM_DOOR ?? "https://services.carbium.sh";  // the RPC door
// Any Solana RPC sends the plan payment: an account with no credits cannot use the door.
const SOLANA_RPC = process.env.SOLANA_RPC ?? "https://api.mainnet-beta.solana.com";

async function call(path: string, init: { body?: unknown; session?: string; post?: boolean } = {}) {
  const res = await fetch(DASH + path, {
    method: init.post || init.body !== undefined ? "POST" : "GET",
    headers: {
      ...(init.body !== undefined ? { "content-type": "application/json" } : {}),
      ...(init.session ? { authorization: `Bearer ${init.session}` } : {}),
    },
    body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
  });
  const text = await res.text();
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status} ${text}`);
  return JSON.parse(text);
}

async function rpc(key: string, method: string, params: unknown[]) {
  for (let attempt = 1; ; attempt++) {
    const res = await fetch(DOOR, {
      method: "POST",
      headers: { "content-type": "application/json", "x-api-key": key },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
    });
    const r = await res.json();
    // A new account's first call: 429 CREDITS_PENDING (step 6 above). Wait and retry.
    if (r.error?.data?.reason === "CREDITS_PENDING" && attempt < 4) {
      await new Promise((ok) => setTimeout(ok, Number(res.headers.get("retry-after-ms") ?? 1000)));
      continue;
    }
    if (r.error) throw new Error(`${method}: ${JSON.stringify(r.error)}`);
    return r.result;
  }
}

// The sign-up proof of work (step 2 above).
function solve(challenge: string, difficulty: number): number {
  const c = new TextEncoder().encode(challenge);
  const buf = new Uint8Array(c.length + 8);
  buf.set(c);
  const view = new DataView(buf.buffer);
  for (let nonce = 0; ; nonce++) {
    view.setBigUint64(c.length, BigInt(nonce), true);
    let bits = 0;
    for (const b of blake3(buf)) {
      if (b === 0) { bits += 8; continue; }
      bits += Math.clz32(b) - 24;
      break;
    }
    if (bits >= difficulty) return nonce;
  }
}

// Carbium's wallet and the USDC mint, pinned here, never read from an answer.
const CARBIUM_WALLET = address("Carb9Zbih3FQQLkRoSrDnf3it3ynmS5ihLDD1PHmU39R"), USDC = address("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v");

// The reasons not to sign a plan payment (the checks of plan step 3 above); sign only when there are none.
async function refusals(tx: Parameters<typeof signTransaction>[1], wallet: Address, amount: bigint, reference: Address): Promise<string[]> {
  const TOKEN = address("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"), ATA = address("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL");
  const BUDGET = address("ComputeBudget111111111111111111111111111111");
  const ata = async (owner: Address) =>
    (await getProgramDerivedAddress({ programAddress: ATA, seeds: [owner, TOKEN, USDC].map((a) => getAddressEncoder().encode(a)) }))[0];
  const [from, to] = [await ata(wallet), await ata(CARBIUM_WALLET)];
  const [m, end] = getCompiledTransactionMessageDecoder().read(tx.messageBytes, 0);
  if (m.version !== 0) return [`a message of version ${m.version}`];
  const why: string[] = [];
  if (end !== tx.messageBytes.length || m.addressTableLookups?.length) why.push("accounts the check cannot see");
  if (m.header.numSignerAccounts !== 1 || m.staticAccounts[0] !== wallet) why.push("another signer or fee payer");
  let limit = 1_400_000n, price = 0n, paid = 0;
  for (const ix of m.instructions) {
    const program = m.staticAccounts[ix.programAddressIndex], accounts = (ix.accountIndices ?? []).map((i) => m.staticAccounts[i]).join();
    const d = ix.data ?? new Uint8Array(), v = new DataView(d.buffer, d.byteOffset, d.byteLength);
    if (program === BUDGET && !accounts && d.length === 5 && d[0] === 2) limit = BigInt(v.getUint32(1, true));
    else if (program === BUDGET && !accounts && d.length === 9 && d[0] === 3) price = v.getBigUint64(1, true);
    else if (program === ATA && d.length === 1 && d[0] === 1 && accounts === [wallet, to, CARBIUM_WALLET, USDC, "11111111111111111111111111111111", TOKEN].join()) continue;
    else if (program === TOKEN && d.length === 10 && d[0] === 12 && v.getBigUint64(1, true) === amount && d[9] === 6
      && accounts === [from, USDC, to, wallet, reference].join()) paid++;
    else why.push(`an instruction a payment does not need (program ${program})`);
  }
  if (paid !== 1) why.push(`${paid} payments of the plan's price to Carbium, where there must be one`);
  if (limit * price > 100_000_000_000n) why.push("a priority fee over 0.0001 SOL");
  return why;
}

// A solana-keygen JSON file, or a new keypair for a trial.
const signer = process.env.KEYPAIR
  ? await createKeyPairSignerFromBytes(new Uint8Array(JSON.parse(readFileSync(process.env.KEYPAIR, "utf8"))))
  : await generateKeyPairSigner();
const wallet = signer.address;

// The new file your API key is saved to. Checked before the sign-up, so that the key has a place to go.
const KEY_FILE = process.env.KEY_FILE || `${process.env.KEYPAIR ?? "trial"}.carbium-key`;
if (lstatSync(KEY_FILE, { throwIfNoEntry: false })) throw new Error(`${KEY_FILE} exists and is not overwritten: set KEY_FILE to a new path`);
accessSync(dirname(KEY_FILE), constants.W_OK | constants.X_OK);

// 1. A one-use sign-up challenge (it lasts 300 s), solved locally.
const { challenge, difficulty } = await call("/v1/signup/challenge");
const nonce = solve(challenge, difficulty);

// 2. The sign-in message: signing it accepts the Terms version it names.
const { nonce_token, message } = await call("/v1/auth/wallet", { body: { step: "challenge", wallet } });
// Sign only a sign-in message for this wallet that names the dashboard you called, never other bytes an answer could carry.
if (!message.startsWith(`${new URL(DASH).hostname} wants you to sign in with your Solana account:\n${wallet}\n\n`)) throw new Error("not signed: an unexpected sign-in message");
const signature = getBase58Decoder().decode(await signBytes(signer.keyPair.privateKey, new TextEncoder().encode(message)));

// 3. Verify. A new wallet opens a free account (500,000 credits) with one starter key; a known wallet signs in.
const { session_token } = await call("/v1/auth/wallet", {
  body: { step: "verify", wallet, nonce_token, signature, pow: { challenge, nonce } },
});

// 4. A paid plan, if you want one (carbium.sh only), before the first call: an RPC tier (TIER) adds credits, a Quote plan (PLAN) none.
if (process.env.PLAN || process.env.TIER) {
  if (new URL(DASH).hostname !== "carbium.sh") throw new Error("not signed: a paid plan is bought on carbium.sh only");
  const want = process.env.PLAN ? { plan: process.env.PLAN } : { tier: process.env.TIER };
  // The price from the public plan list, never the answer: one month, in USDC base units.
  const { plans, quote } = await call("/v1/plans");
  const plan = [...plans, ...quote].find((p: { tier?: string; plan?: string }) => (process.env.PLAN ? p.plan === process.env.PLAN : p.tier === process.env.TIER));
  if (!plan) throw new Error(`no plan named ${process.env.PLAN ?? process.env.TIER}`);
  const amount = BigInt(plan.amount_minor) * 10_000n;
  const intent = await call("/v1/billing/crypto-intent", { session: session_token, body: { ...want, mint: USDC, payer: wallet } });
  if (intent.sim_error) throw new Error(`the payment would fail: ${intent.sim_error}`);
  // Check `tx`, then sign it and send it at once (its blockhash is fresh).
  const tx = getTransactionDecoder().decode(getBase64Encoder().encode(intent.tx));
  const why = await refusals(tx, wallet, amount, address(intent.reference));
  if (why.length) throw new Error(`not signed: ${why.join("; ")}`);
  const signed = await signTransaction([signer.keyPair], tx);
  const sent = await fetch(SOLANA_RPC, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "sendTransaction", params: [getBase64EncodedWireTransaction(signed), { encoding: "base64" }] }),
  }).then((res) => res.json());
  if (sent.error) throw new Error(`sendTransaction: ${JSON.stringify(sent.error)}`);
  for (;;) {
    const s = await call(`/v1/billing/crypto-intent/${intent.intent_id}`, { session: session_token });
    if (s.status === "paid") break;
    if (s.status !== "open") throw new Error(`intent ${intent.intent_id} is ${s.status}`); // held: received, not applied, no plan bought: contact support; expired: start again
    await new Promise((r) => setTimeout(r, 2000));
  }
  console.log(JSON.stringify({ paid: intent.intent_id, account: await call("/v1/account", { session: session_token }) }));
}

// 5. A wallet account gets no email: reveal the first live key's secret.
const key = (await call("/v1/keys", { session: session_token })).find((k: { revoked_at?: string | null }) => !k.revoked_at);
if (!key) throw new Error("no live key on this account: make one with POST /v1/keys, then run again");
const { raw_key } = await call(`/v1/keys/${key.key_id}/secret`, { session: session_token, post: true });
writeFileSync(KEY_FILE, raw_key, { mode: 0o600, flag: "wx" }); // "wx": never over a file that is there
console.log(JSON.stringify({ key_file: KEY_FILE })); // the path, never the key

// 6. The free Quote plan, unless you bought a paid one above.
if (!process.env.PLAN) await call("/v1/modules/quote", { session: session_token, body: { plan: "free" } });

// 7. A first call. getSlot costs 1 credit: an account with none gets 402 -32002 until it buys an RPC tier (TIER=dev).
const slot = await rpc(raw_key, "getSlot", []).catch((e) => {
  if (String(e).includes('"code":-32002')) return "no credits: buy an RPC tier (TIER=dev) to call RPC";
  throw e;
});

// 8. A first quote: 0.001 SOL to USDC, amounts in base units as strings. `swap` with its `quoteId` builds the transaction to sign.
const quote = await rpc(raw_key, "quote", [{
  src_mint: "So11111111111111111111111111111111111111112", dst_mint: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
  amount_in: "1000000", slippage_bps: 50,
}]);
const now = await call("/v1/account", { session: session_token }); // the tier after any purchase above
console.log(JSON.stringify({ wallet, account_id: now.account_id, tier: now.tier, key_id: key.key_id, slot, usdc_out: quote.destAmountOut }));

```

Never open more accounts for more free capacity (see [Acceptable use](https://carbium.sh/skill.md)).

### Sign in

- Four ways to sign in: an emailed 6-digit code, Google or X (on the dashboard only), or a Solana wallet: your own, or a sign-in key the dashboard makes in the browser, whose secret it shows once and never sends (save it).
- Entering the right code for a new address creates the account. A code expires in 10 minutes. A wrong or expired code answers 401. Too many tries answer 429 `too many PIN attempts`: ask for a new code later.
- Every sign-up and sign-in needs the current Carbium Terms ticked. `GET /v1/terms` gives the version and the link.
- To get a session token by email:
  1. Solve a new challenge as in Agents, steps 1 and 2 (above): every address sends this `pow`, account or not, and a challenge works once.
  2. `POST /v1/login/pin` with `{"email": "<address>", "terms_version": "<version from GET /v1/terms>", "pow": {"challenge": "<the challenge string>", "nonce": <number>}}` answers `{"pin_token": "…"}` and mails the code.
  3. `POST /v1/login/pin/verify` with `{"pin_token": "…", "code": "<6 digits>", "terms_version": "<same version>"}` answers `{"session_token": "…", "account": {…}}`.
  4. Send the token as `Authorization: Bearer <session token>`; it works only on the dashboard that issued it.

  A refused request opens nothing, mails no code and says why:

| HTTP | message | Do |
|---|---|---|
| 400 | `proof of work required` | Send a `pow`. |
| 400 | `invalid proof of work` | The `pow` was wrong, used or expired: take a new challenge and ask again. |
| 400 | `terms acceptance required` | Send the current `terms_version`. |
| 429 | `too many login attempts` | 20 sign-in calls came from one IP address in 10 minutes. Ask again later. |
| 429, 403 | `registration cap (ip)`, `signup refused (…)` | A new address only, as in Agents (above). |

### Starter key and free credits

- When you sign in with no live key, you get one starter key with `rpc`, `ws` and `das`; on DEV, BUSINESS or PRO it also has `grpc`. It is made without `quote` (adding the quote module turns it on).
- A new account gets 500,000 free credits, once. Nothing tops them up later; paid plans add credits. `GET /v1/balance` answers `granted`, `used` and `remaining`.

### Keys

Live keys per account: FREE 1, DEV 5, BUSINESS 10, PRO 50. Revoked keys do not count. A create over the limit answers 409 `key limit reached: the <plan> tier allows <n> keys; revoke one or upgrade`.

Every key call, with what it needs, is in the Calls table (Account API keys, below); a session can make each. Beyond it:

- `GET /v1/keys` also returns `allow_domains` and `allow_ips`: old lists no door uses; the key's allowlist is `ip_allow`.
- `POST /v1/keys/{id}/secret` (a session only, no body) shows a key's value again: `{"available": true, "raw_key": "c_serv_…"}`. An old key whose value was never stored answers `available: false`: rotate it. Too many reveals answer 429 `too many key reveals`.
- `quote` in a key's scope without the Quote module answers 409 `quote module required`; a scope change on a revoked key, 409 `key is revoked`.
- A rotation keeps the key's scopes, allowlist and caps; the old value is refused at once (`unknown api key`), so update every client. A revoke wipes the stored value; the key stays listed with `revoked_at` set and its `status` unchanged, so check `revoked_at`. Both end the key's open connections within about 2 s (Key states, below). The dashboard has no delete: a revoked key leaves its list.
- A create, the starter key and a rotation each mail the full key, with its planes and endpoints, to the account's address; a revoke or a delete mails a notice without it. A wallet account gets no mail. If you did not make the change, sign in and check your keys.

### IP allowlist

`PATCH /v1/keys/{id}/allowlist` with `{"ip_allow": ["203.0.113.7", "203.0.113.0/24", "2001:db8::/32"]}`:

- Send the whole list every time; `[]` (the default) admits any address. A bare address means its /32 or /128.
- Errors (400): `too many allowlist entries: at most 16`; `'<entry>' is not an IPv4 or IPv6 address or CIDR …`; `'<entry>' has bits set past its /<n>: use <network>/<n> …`.

Every plane refuses a call from an address off the list (`IP_NOT_ALLOWED`, Key states below). The dashboard does not check the list, so you can always fix it there.

### Per-method caps

`PATCH /v1/keys/{id}/caps` with `{"per_method_caps": [{"method_class": "write_send", "rps_ceiling": 2}]}` sets one key's own requests-per-second ceiling, below the plan rate, on one group of methods.

- The list replaces the key's caps; `[]` clears them.
- `method_class` names the group:
  - `o1_cached`: `getSlot`, `getBlockHeight`, `getEpochInfo`, `getLatestBlockhash`, `isBlockhashValid`, `getHealth`, `getVersion` and the other cached reads
  - `bounded_read`: `getSignatureStatuses`, `getRecentPrioritizationFees`, `getBlockTime`, `getLeaderSchedule`, `getVoteAccounts`, `getClusterNodes` and similar
  - `bounded_slot`: `getAccountInfo`, `getMultipleAccounts`, `getTokenAccountBalance`, `getTokenSupply`
  - `write_send`: `sendTransaction`
  - `compute`: `simulateTransaction`
  - `bounded_disk`: `getTransaction`, `getSignaturesForAddress`, `getTransactionsForAddress`, `getBlock`
  - `range`: `getBlocks`, `getBlocksWithLimit`
  - `scan`: `getLargestAccounts`, `getSupply`
  - `gpa`: `getProgramAccounts`
  - `das`: the 10 DAS methods together
- `getBalance`, `getMinimumBalanceForRentExemption`, `getFeeForMessage`, `getBlockCommitment`, `getTokenAccountsByOwner` and `getTokenAccountsByDelegate` cannot be capped. Any other `method_class` answers 400 `unknown method_class '<name>'`.
- Past its ceiling, a call in that group gets the ordinary 429 (`-32005`; wait `retry-after-ms`). Other groups and other keys are not affected.

### Plans and prices

The plans are FREE, DEV, BUSINESS (`buss` on the wire) and PRO, each by the month. Live prices and the credits each plan adds come from the dashboard's `GET /v1/plans` (public, no session):

- `plans[]`, one entry per paid plan: `tier`, `amount_minor` (US cents), `currency`, `period` (`month`), `sellable`, `recurring` (also sold as auto-renew), `card` (sold by card here) and `credit_grant` (the credits each paid month adds; `null` means unmetered).
- `quote[]`: the Quote module's plans, with their `rps` and `quotes_month`.

Never hard-code a price: read this endpoint. Per-plan rates and limits are in each area's part ([RPC](https://carbium.sh/skill/rpc.md), [WebSocket](https://carbium.sh/skill/websocket.md), [stream](https://carbium.sh/skill/stream.md), [quote](https://carbium.sh/skill/quote.md)).

- **Moving up:** at any time (card renewal limits: Paying, below); the unused part of the current term carries over by value.
- **Same plan again:** extends its term.
- **Moving down:** a lower plan is refused while a higher one runs (400 `'<plan>' is below the current tier '<plan>'`). Buy it once the term ends.
- **Credits:** each paid month adds its plan's credits; unspent credits stay on the account.
- **Term end:** when a term ends without a renewal, the account drops to FREE and its keys keep working at FREE limits. A card renewal gets one extra day for its charge to land first.
- **Quote module:** add it on MODULES or as in Agents, step 7; paid quote plans are bought like a plan. Adding it turns `quote` on for every live key.
- **No sales:** a dashboard that does not sell answers 403 `purchases are not offered here`.

### Adding credits

While a paid plan runs, including one set by an agreement with Carbium, a credits purchase adds that plan's monthly credits (`credit_grant` in `GET /v1/plans`) 1, 2 or 5 times (`credit_blocks`), for the same multiple of the plan's monthly price, paid once. The plan, its term and its renewal do not change.

- By card: `POST /v1/billing/checkout` with `{"credits": "<your paid plan>", "blocks": 2}`; `blocks` is 1, 2 or 5 and defaults to 1.
- In USDC or USDT: the same `credits` and `blocks` to `POST /v1/billing/crypto-intent`, with `mint` and `payer` as for a plan, from a session or a Full control account API key.

| HTTP | Message | Fix |
|---|---|---|
| 400 | `credits are bought on their own: send only credits and blocks, paid once` | Drop `tier`, `module`, `plan` and `recurring`. |
| 400 | `credits are bought in blocks, not months: send blocks instead` | Drop `months` (crypto-intent). |
| 400 | `blocks must be 1, 2 or 5` / `blocks go with credits or quotes only` | Fix `blocks`. |
| 400 | `credits are added to a running paid plan: buy a plan first` | Buy a plan. |
| 400 | `your plan's term has ended: renew it, then add credits` | Renew first. |
| 400 | `your plan is <plan>, not <plan>: reload the page` | Name the plan the account runs. |
| 400 | `'<name>' credits are not for sale` | Name a paid plan (`free` has no credits for sale). |
| 403 | `an account API key buys credits only: plans and modules are bought in the dashboard` | A key sent a plan or module body: send credits only, or use a session. |
| 429 | `too many payment intents` | More than 10 from one key in 10 minutes: wait. |

### Adding quotes

While a paid Quote plan runs, a quotes purchase adds that plan's monthly quotes 1, 2 or 5 times, for the same multiple of its monthly price, paid once. The plan, its rate, its term and its renewal do not change. Added quotes are used after the month's number and stay until they are used, also when the month turns or the plan changes or ends. The free Quote plan has none for sale.

- By card: `POST /v1/billing/checkout` with `{"quotes": "<your paid Quote plan>", "blocks": 2}`; `blocks` is 1, 2 or 5 and defaults to 1.
- In USDC or USDT: the same `quotes` and `blocks` to `POST /v1/billing/crypto-intent`, with `mint` and `payer` as for a plan.

### Paying by card or in USDC or USDT

- **Card:** `POST /v1/billing/checkout` with `{"tier": "dev", "recurring": true}`, or `{"module": "quote", "plan": "starter"}` for a quote plan. It answers a Stripe Checkout `url`, plus `amount_minor` and the `term` it would buy.
  - `recurring: true` renews every month on the card. False or absent buys one month.
  - The plan and the Quote plan can each have one renewal. Buying the renewing one again with `recurring: true` answers 400 `'<plan>' already renews automatically; manage it from Billing` (`quote '<plan>' …` for the Quote plan); buy it for one month, or in USDC or USDT, to extend it. A higher plan with `recurring: true` replaces the renewal; a one-month card buy of another plan while one renews answers 400 `this account renews '<plan>' automatically: buy '<plan>' with auto-renew on, or turn auto-renew off from Billing first`. Paying in USDC or USDT is allowed, moves the plan off the card, and the card is not charged again.
- **USDC or USDT on Solana:** `POST /v1/billing/crypto-intent`, as in Agents, plan steps 2 to 5.
  - The answer is a Solana Pay request: `recipient`, `mint`, `amount` in base units (`amount_ui` as text), `reference`, `expiry`, `solana_pay_url`, and with `payer` the unsigned `tx`. Pay only when `recipient`, `mint` and `amount` pass the checks of Agents, plan step 3, in the answer and in your wallet on opening `solana_pay_url`. 1 USDC or USDT pays 100 US cents.
  - Pay before `expiry`; the plan starts once the payment is finalized. Poll `GET /v1/billing/crypto-intent/{intent_id}` for its `status`.
  - You can buy 1 to 12 months (400 `months must be 1 to 12`). A prepaid term never renews.

### Renewals, low balance and invoices

- **Manage billing** (`POST /v1/billing/portal` answers a `url`; `?module=quote` for the Quote plan) opens Stripe's portal for an auto-renewing card plan: change the card, cancel, get invoices. A one-month card plan has none (400 `no auto-renewing subscription on this account`).
- `GET /v1/payments/{id}/document` answers a card payment's Stripe `pdf` and `page`. A USDC or USDT payment answers 404; its row in `GET /v1/payments` is the receipt.
- The Billing card on ACCOUNT exports payments and invoices as CSV.
- The account's email gets a receipt for each payment, a monthly usage statement, a low-balance notice when your credits last under 3 days at your last 24 hours' use and another under 24 hours, each once per top-up (an account with no use in 24 hours gets one under 50,000 credits; none is sent when a renewal adds credits before they run out), a reminder 3 days before a term that does not renew ends, and a notice when a card renewal fails (Stripe retries the card; update it in Manage billing).

### Cancel a renewal

On the dashboard: **Cancel renewal** (then **Resume renewal**) on the Billing card on ACCOUNT. The call is `POST /v1/billing/renewal`; add `?module=quote` for the Quote plan.

- **200:** `{"module": null, "renews": false, "ends_at": "YYYY-MM-DD"}`. The plan keeps every feature to `ends_at`, the card is not charged again, and there is no refund.
- **409:** `this plan does not renew; it ends on <date>` for a prepaid or one-month term, or `this plan has no renewal to cancel`.
- **503:** `the renewal was not stopped; try again`.

To undo the cancel while the term still runs, call `DELETE /v1/billing/renewal` (same `?module=`). It answers `{"renews": true, "ends_at": …}`, or 409 `no cancelled renewal to resume while its term runs`.

### Delete the account

On the dashboard: **Delete account** on the Billing card, which shows step 1's answer and asks you to type `DELETE`.

1. `GET /v1/account/deletion` shows what a delete ends: `terms` (each paid plan or module with its `ends_at` and whether it `renews`), `keys` (live keys it revokes) and `credits_remaining`. If a delete would be refused now, `blocked` gives the reason: `this account is already deleted`, `account suspended: contact support`, `a payment on this account is held for a refund: contact support` or `a crypto payment is in flight; try again once it settles or expires`.
2. `DELETE /v1/account` with `{"confirm": "DELETE"}`.
   - **200:** `{"deleted": true, "keys_revoked": <n>, "renewals_stopped": <n>}`. Renewals stop, any paid time left is lost with no refund, every service key and every account API key is revoked, and the session ends (the next call is 401).
   - **400:** `type DELETE to confirm`.
   - **409:** one of the `blocked` reasons above.
   - **503:** `the account was not deleted: …`. What already stopped stays stopped; the same call finishes the delete.

Payment and invoice records are kept. A code or link asked for before the delete answers 403 `this account was deleted`. Signing in later with the same email, wallet, Google or X opens a new account with no free credits: its calls that cost credits answer 402 `credits exhausted` until it buys an RPC tier (a Quote plan adds none).

### Partner requests

To reach Carbium about a partnership (an AMM or DEX, a market maker, a business, a wallet, bot or app, a developer, infrastructure, media or an event), send the form of https://carbium.sh/partners by API. Show the user the answers first, and send them only after a yes.

1. `GET /v1/partners` answers `{common, kinds}`. Pick one kind; ask the user what you do not know, never invent an answer. A field with `when` is asked only while `when.field` has one of the answers in `when.is`; `optional_for` lists the kinds that may skip a required field; the choice in `alone` goes with no other.
2. `POST /v1/partners` with `{"id": "<your own UUID>", "kind": "<kind id>", <the common answers>, "details": {<the kind's own answers>}, "source": "<your tool's name>"}`. A field of type `one` takes a choice's id, `many` a list of ids, `addresses` a list; every other type a text (`date` as `YYYY-MM-DD`, links with `https://`).
3. Authorize it with an account API key or a session (`Authorization: Bearer`), or with `"pow": {"challenge", "nonce"}` from `GET /v1/signup/challenge`, solved as at sign-up.

**202** `{"id", "reference", "kind"}`: give the user the `reference`; the answer comes by email. **400** names `field` and `reason` and costs nothing: correct it and send again. **429**: 5 requests a day per address or account. After a lost answer send the same body with the same `id`; a changed answer needs a new `id`.

## Account API keys (run the account by API)

An account API key lets a script or an agent run the account on `https://carbium.sh` without a session: it creates and retires service keys, sets their policies, manages webhooks, reads usage and can add credits (Access, below). It starts with `c_acct_`, is shown once, costs no credits to call, and is refused on every plane of `services.carbium.sh`.

### Rules an agent must follow

1. Send `Authorization: Bearer <c_acct_ key>` on every call.
2. Start with `GET /v1/api-key`. It answers the key's own record (`access`, `scopes`, `expires_at`). Every answer to a live key also carries `x-api-key-expires`: an RFC 3339 time, or `never`. A 401 carries none.
3. A key cannot make, list or revoke account API keys. A person makes one on the dashboard's ACCOUNT page (Create API key), or a session with `POST /v1/account/api-keys` (Calls, below), for example `{"name": "ci-agent", "access": "full", "expires_in_days": 90, "ip_allow": []}`. Store its `raw_key`, shown once, and never print it. An agent that signed in with its wallet makes its automation's key this way and keeps the wallet out of it.
4. One key may make 600 calls in each 10-minute window; past that a call answers 429 with `Retry-After`, the seconds left in the window. An address that sends 20 wrong keys in 10 minutes (an IPv6 caller counts by its /56) gets 429 `too many wrong keys from this address` for the rest of that window, its right key included: never guess or cycle keys. An account holds 5 live account API keys, on every plan.
5. Store a service key's `raw_key` when you create or rotate it. A key cannot read it again: `POST /v1/keys/{id}/secret` takes a session.
6. Card checkout, the billing portal, renewals and removing a module answer 401 to any account API key; `POST /v1/billing/crypto-intent` answers 403 to a Read only key and to a Full control key that asks for a plan or module instead of credits. Do not retry them: tell the person.

### Access

| Access | What it may do |
|---|---|
| Full control (`"access": "full"`) | every scope: `keys:read`, `keys:write`, `webhooks:read`, `webhooks:write`, `usage:read`, `account:read`, `modules:write`; and add credits in USDC or USDT |
| Read only (`"access": "read"`) | the four `:read` scopes |
| Never (a session only) | buy or upgrade a plan or a paid module; pay by card; the billing portal; cancel or resume a renewal; remove a module; make, list or revoke account API keys; link a wallet, log out or delete the account; read a service key's stored value; invoice documents |

### Calls

| Call | Needs | Request | Answer |
|---|---|---|---|
| `GET /v1/keys` | `keys:read` | none | your service keys, oldest first, revoked ones included: key_id, prefix, name, tier, scope, status, per_method_caps, max_connections, max_inflight, ip_allow, status_reason, created_at, rotated_at, revoked_at. Never a key's value |
| `POST /v1/keys` | `keys:write` | {name, scope}, both optional: name up to 48 characters, scope a list of rpc, ws, grpc, quote and das (rpc, ws, grpc and das when left out; quote needs the Quote module) | {key_id, prefix, raw_key, name}: the key's value, shown here once and mailed to the account's email address when it has one. 409 at your plan's count of service keys, or for quote without the module |
| `POST /v1/keys/{id}/rotate` | `keys:write` | none | {prefix, raw_key}: a new value for the same key, mailed like a new key's; the old one is refused at once |
| `POST /v1/keys/{id}/revoke` | `keys:write` | none | {applied}: true the first time, false on a repeat; every door refuses the key at once, and the first revoke mails a notice |
| `DELETE /v1/keys/{id}` | `keys:write` | none | {deleted}: the key is gone from the list, and a live one is refused at every door; a repeat is 404 |
| `POST /v1/keys/{id}/name` | `keys:write` | {name}: up to 48 characters, "" clears it | {name} |
| `PATCH /v1/keys/{id}/scope` | `keys:write` | {scope}: the whole new list of planes (rpc, ws, grpc, quote, das), at least one; a plane left out is removed | {key_id, scope}; the doors follow within a second |
| `PATCH /v1/keys/{id}/caps` | `keys:write` | {per_method_caps}: the whole new list of {method_class, rps_ceiling (0 or left out: no ceiling), allow (true when left out)}; [] clears every cap. method_class is o1_cached, bounded_read, bounded_slot, write_send, compute, bounded_disk, range, scan, gpa or das (the 10 DAS methods together); each group's methods are listed in /skill/account.md | the stored list; the doors follow at once |
| `PATCH /v1/keys/{id}/allowlist` | `keys:write` | {ip_allow}: the whole new list of IPv4 or IPv6 addresses and CIDRs, 16 at most; [] admits any address | {key_id, ip_allow}; a call from any other address is 403 at the door |
| `PATCH /v1/keys/{id}/limits` | `keys:write` | {max_connections, max_inflight}: 0 to 10,000 each; 0 or left out is the plan's own number, and both are replaced together | {max_connections, max_inflight}; stored on the key, not enforced: the doors apply the account's plan caps |
| `GET /v1/usage` | `usage:read` | none; ?from= and ?to= as YYYY-MM-DD, given together, both days included (the last 7 days when left out; over 90 days is 400), ?key_id=, ?group=key | [{utc_day, method, method_class, call_count, credits_charged}], oldest day first; with group=key each row also carries its key_id (null for calls made before a key was rotated, or by a key since deleted). A key_id that is not yours is 404, and an answer of more than 50,000 rows is 400: narrow the range or name a key. Answers are kept 15 s |
| `GET /v1/keys/usage` | `usage:read` | none | {period_start, period_end, account_credits, keys: [{key_id, credits, calls}]}: this calendar month (UTC) per service key, revoked ones included. Calls made before a key was rotated, or by a key since deleted, count in account_credits only; account_credits is null when the read failed |
| `GET /v1/keys/load` | `usage:read` | none | [{key_id, rps_current, class_rps}]: calls a second over 20 s, up to 6 s ago, for each live key, in all and per method class |
| `GET /v1/usage/hourly` | `usage:read` | none; ?from= and ?to= as RFC 3339 times, given together (the last 24 hours when left out; over 7 days is 400), ?key_id= | [{hour, key_id, method_class, calls, credits_charged, errors, resp_bytes}], kept 90 days; the newest hour can be two hours behind. Answers are kept 60 s |
| `GET /v1/usage/latency` | `usage:read` | none; the same ?from=, ?to= and ?key_id= | [{hour, key_id, method_class, calls, p50_ms, p95_ms, p99_ms}]: milliseconds with up to 3 decimals, kept 90 days. Answers are kept 60 s |
| `GET /v1/usage/quote` | `usage:read` | none; the same ?from=, ?to=, ?key_id= and ?group=key as GET /v1/usage | {hours_span, hours_known, unknown: [{from, to}], lines: [{method, upstream, calls, failed, refused, failed_by, refused_by, credits_charged, resp_bytes, p50_ms, p99_ms}], peak, plan, month}: one line per kind of quote, swap, prices and health call; upstream cquote_usd is a quote in USD, swap_gasless a gasless swap, cq1 the old GET quote path, prices_stream the price stream (prices: opens; wsStreamBytes: bytes sent, credits also in WebSocket usage), "" a call stopped before a route. failed is answered but not ok, refused stopped at the door, never both; refusals are counted on a method's "" line (refused null elsewhere), refused_by by reason ({"rate": 3}). failed_by counts failed calls by reason ({"lamports_short": 19}): the code or why error.data gave (where why is pair_unknown and direct_why is below_floor or dust_probe, that direct_why), a word for the error code when it gave none, temporary for any 5xx answer (retry). Calls from before reasons were kept have none, so it can sum to less than failed. With group=key there is one line per day, service key and kind of call, with utc_day and key_id (null: a key rotated or deleted since). p50_ms, p99_ms: ms over answered calls, else null. quote, swap and prices share the plan's rate: peak {rps, at, tried_rps, by_method} is the account's busiest second or null; plan {name, rps}. month {used, limit, added_left, resets_at, applies_from} counts this calendar month's quote and prices calls (UTC, all keys, swap calls never) against the plan's number: past it quotes run at 10 a second until resets_at, on the free plan they stop, and new swap calls with them, for each needs a quote; limit null is no number, added_left the added quotes left, used after the number and kept from month to month, applies_from the day a number begins, null once it holds. unknown lists the hours not counted yet; a number is never 0 for not known. A key_id that is not yours is 404. Answers are kept 60 s; with group=key each call reads afresh |
| `GET /v1/account` | `account:read` | none | {account_id, email, wallet, status, created_at, tier, term, payments}: the plan and its term, and the last 24 payments |
| `GET /v1/balance` | `account:read` | none | {granted, used, remaining, runway_secs}, in credits; runway_secs is how long the remaining credits last at the last 24 hours' use, in seconds, null with no use in 24 hours or when the use could not be read |
| `GET /v1/invoices` | `account:read` | none | [{period_start, period_end, granted, used, current}]: credits per month, the running month first |
| `GET /v1/payments` | `account:read` | none | your payments, newest first, 1,000 at most: id, amount_minor, currency, status, method, tier or module and plan, months, credits (true for a credits block, which has no months), quotes (the quotes a quotes block added, no months either), credits_granted, reference, paid_at |
| `GET /v1/modules` | `account:read` | none | every module with its plans and what the account holds of it |
| `GET /v1/billing/crypto-intent/{id}` | `account:read` | none | one on-chain payment of yours and its status: open, paid, held or expired |
| `POST /v1/modules/{module}` | `modules:write` | {plan}, or {} for the cheapest: a plan with no price (a priced one is 400 "plan '<name>' must be purchased") | the module as the account now holds it; 409 "module not available yet", 429 past the change limit |
| `GET /v1/api-key` | any key | none | the calling key's own record |
| `GET /v1/account/api-keys/{id}/activity` | a session, or that key | none; ?limit= (50, at most 200), ?before= (a Unix-ms time) | [{ts, action, request_id, detail}]: what the key changed, newest first; another key's id is 404 |
| `POST /v1/account/api-keys` | a session only | {name, access, expires_in_days, ip_allow}: name 1 to 48 characters and access "full" or "read", both required; expires_in_days 30, 90 or 365 (null or left out: no expiry); ip_allow up to 16 addresses or CIDRs (left out: any address) | the new key's record with its raw_key, this once; 409 at 5 live keys, 403 while the account is not active |
| `GET /v1/account/api-keys` | a session only | none | the live keys' records, newest first |
| `DELETE /v1/account/api-keys/{id}` | a session only | none | {api_key_id, revoked}; a repeat answers the same |

The webhook calls (`webhooks:read` lists and reads webhooks and their delivery logs, `webhooks:write` does the rest) are in [Webhooks](https://carbium.sh/skill/webhooks.md); adding credits with a Full control key is under Adding credits, above.

Times in the usage reads are UTC.

### A key's record

`{"api_key_id": 12, "name": "ci-agent", "prefix": "c_acct_AbCd", "access": "full", "scopes": ["keys:read", "keys:write", …], "ip_allow": [], "created_at": "2026-11-18T15:10:00Z", "expires_at": "2027-02-16T15:10:00Z", "last_used_at": null}`. `expires_at` is `null` for a key with no expiry. The create answer adds `raw_key`.

### Refusals

| HTTP | Message | What to do |
|---|---|---|
| 401 | `authentication required` | The key is unknown, revoked or expired, or the call is closed to account API keys. |
| 403 | `this key is read only` | Use a Full control key. |
| 403 | `this key may not be used from this address` | Call from an address on the key's list. |
| 403 | `account is not active` | The account is suspended, banned or closed. The person sees the dashboard or contacts support. |
| 409 | `account API key limit reached (5)` | On create: revoke a key first. |
| 429 | | Rule 4: wait `Retry-After` seconds, then send it again. |
| 429 | `too many wrong keys from this address` | Rule 4: wait for the window to end. |
| 429 | `too many key changes` | More than 120 service-key changes of the account in 10 minutes (webhooks: `too many webhook changes`). Wait, then send it again. |

### If a key leaks

The person revokes it on the ACCOUNT page; its next call answers 401. Until then its holder can do what its access allows (Full control: make, rotate or revoke service keys and spend credits through them, re-point or delete webhooks), never the Never row, and cannot read a signing secret or a webhook's Authorization header in use. `GET /v1/account/api-keys/{id}/activity` lists every change the key made.

## Cross-plane: key states, credits, limits, retry

### Key states (all `-32001`; `error.data.reason` names the state)

| Message (exact) | HTTP (RPC/quote) | WS handshake | gRPC status | reason | What to do |
|---|---|---|---|---|---|
| `unknown api key` | 401 | 401 | UNAUTHENTICATED | `UNKNOWN_KEY` | Fix the carrier or send the whole key. A rotated key is unknown. Do not retry. |
| `api key suspended: the plan term ended; renew on the dashboard` | 401 | 401 | UNAUTHENTICATED | `KEY_SUSPENDED` (+`status_reason:"term_ended"`) | Rare: a key issued after a paid term ended, before the account moved to Free. Renew on the dashboard; once the account is on Free, its keys work at Free limits. |
| `api key suspended; contact support` | 401 | 401 | UNAUTHENTICATED | `KEY_SUSPENDED` | Stop and contact support. |
| `api key revoked` | 401 | 401 | UNAUTHENTICATED | `KEY_REVOKED` | The key was revoked or deleted. Stop and issue a new key. |
| `api key disabled; contact support` | 401 | 401 | UNAUTHENTICATED | `KEY_BANNED` | Stop and contact support. |
| `api key is not enabled for rpc` / `websocket` / `grpc` / `quote` / `das` | 401 | **403** (websocket) | UNAUTHENTICATED | `SCOPE_RPC_MISSING` / `SCOPE_WS_MISSING` / `SCOPE_GRPC_MISSING` / `SCOPE_QUOTE_MISSING` / `SCOPE_DAS_MISSING` | Add the scope to the key on the dashboard. |
| `client ip address is not on this api key's allowlist; add it on the dashboard or with PATCH /v1/keys/{id}/allowlist` | **403** | **403** | PERMISSION_DENIED | `IP_NOT_ALLOWED` | Call from a listed address, or add this one (IP allowlist, above). |
| `session expired` | 401 | 401 | UNAUTHENTICATED | `EXPIRED_SESSION` | Dashboard session tokens only: sign in again. |

A key that is revoked, rotated, suspended or banned, or whose account is deleted, also ends its open connections within about 2 s: WebSocket close `1008 key_revoked`, `key_suspended` or `key_banned`; a Carbon Stream ends UNAUTHENTICATED with the message above (`api key revoked` for a rotated key).

Scopes are per key (Keys, above); the 10 DAS methods need `das`. Quote-plane verbs need only `quote`, are never batched, and also need the account's quote module (403 `-32050`).

RPC body shape: `{"jsonrpc":"2.0","id":<your id>,"error":{"code":-32001,"message":"unknown api key","data":{"reason":"UNKNOWN_KEY","retryable":false}}}`. `error.data.retryable` is true exactly for a 429. A reply to an admitted call carries `x-request-id`; quote it to support. The WS handshake refusal body is `{"error":{"message":"..."}}`, not JSON-RPC.

### Credits

- `402`, `-32002`, `"credits exhausted"`, reason `CREDITS_EXHAUSTED`, `retryable:false`, `Retry-After: 1`: the remaining credits cannot cover the call. On WS the handshake does not check credits: a subscribe answers `-32002`, and a socket whose streamed bytes cannot be paid closes **1008 `credits_exhausted`**. On gRPC: `RESOURCE_EXHAUSTED` `credits exhausted` (`consumer_credits_exhausted` on an open stream). Do not retry (after a 1008 close, reconnect once after about 5 s): buy or upgrade a plan, or add credits to a running one (Adding credits, above; a Quote plan adds none). Near the end of a balance a 402 can come while the last credits are reserved elsewhere; they return within minutes.
- `429`, `-32005`, `"credits for this account are still loading on this node; retry after Retry-After"`, reason `CREDITS_PENDING`, `retryable:true`, `Retry-After: 1`, `retry-after-ms: 1000`: the credits have not reached this node yet (common on a new account's first calls). Not a 402: wait and send it again. WS: a subscribe reply `-32005` with `data.retryAfterMs` 1000, the socket stays open; gRPC: `RESOURCE_EXHAUSTED` with that message and `retry-after: 1`. A live stream can end on it too: WS close `1013 credits_pending`, gRPC `UNAVAILABLE` with that message and `retry-after: 1`; reconnect and re-subscribe after the wait. Bytes already sent are billed.
- Refused calls cost 0 credits, except a getTransactionsForAddress walk refused after it made upstream calls, which bills those calls, and a failed preflight send, which keeps its 1 credit.
- What spends credits: on RPC 1 credit per call, except the methods in the Credits table under Method catalogue in [RPC](https://carbium.sh/skill/rpc.md); on WebSocket and the stream a charge per subscription plus 20 per MiB delivered (Billing in [WebSocket](https://carbium.sh/skill/websocket.md) and [stream](https://carbium.sh/skill/stream.md)). Quote plane calls (`quote`, `swap`, `prices`, `health`) cost 0 credits: they count against the quote plan and are answered even when the credits are spent, as is any call that costs 0 credits. The live price stream, `priceSubscribe`, is the exception: free to open, 20 credits per MiB sent.

### Rate limits

Rates are per account (all its keys share one bucket), in cells per second; every method's cells and the plan rates are in the [RPC method catalogue](https://carbium.sh/skill/rpc.md). On RPC and the quote plane, a call over its plan rate that fits within 1 s waits and is served, and a call short of a concurrency slot waits up to 3 s for one; only then comes the 429. WebSocket and gRPC refuse at once. A 429 has `-32005` and `CREDITS_PENDING` (Credits, above) or one of these (each message's start; branch on the reason, never the text):

| message | `error.data.reason` |
|---|---|
| `rate limit exceeded` | `RATE_LIMITED` |
| `this month's quotes of your plan are used up: …` (a paid quote plan, `quote` and `prices` only) | `QUOTES_SPENT` |
| `heavy-class rate limit exceeded` | `HEAVY_CLASS_LIMITED` |
| `blocking-slot capacity exceeded: <pool> pool`, a lane at capacity (`scan-index lane …`, `DAS lane …`, `quote lane …`, `free quote plan at capacity: …`) or `one getSignaturesForAddress at a time …` | `SLOT_CAP_EXCEEDED` |
| `overloaded` | `LOAD_SHED` |
| `free tier limit for your network reached: …` (free keys from one network share one budget; free plan and free quote plan) | `FREE_SUBNET_LIMITED` |
| `free tier at capacity on this node: …` (all free traffic shares one budget; free plan and free quote plan) | `FREE_TIER_BUSY` |

The one 429 with another code is `-32010` `scan index temporarily unavailable, retry` (`CHOT_INDEX_UNAVAILABLE`). On RPC and the quote plane a 429 carries `Retry-After` in whole seconds and, when refused at admission, the exact `retry-after-ms`: read it when present (a browser can read only `Retry-After`). gRPC: `RESOURCE_EXHAUSTED` with `retry-after` metadata in seconds. A WS handshake: 429 with `Retry-After`, also for `connection or subscription cap exceeded` and `overloaded or draining`.

### One retry and backoff policy (all planes)

Backoff means: wait the larger of the server's hint (`retry-after-ms`, else `Retry-After` × 1000) and `250 ms × 2^(attempt−1)` capped at 4 s, plus 0 to 250 ms of random jitter. Never cut a server hint to 4 s. Stop after 4 attempts unless the row says otherwise.

| Error class | Where | Retry? | How | When to stop |
|---|---|---|---|---|
| 400 / -32600 / -32602 (malformed, bad params, batch refused, body over 50 KB with HTTP 413) | RPC, quote, swap, prices | No | Fix the request. | Immediately. |
| 401 / -32001, 403 / -32001 `IP_NOT_ALLOWED`, WS 401/403, gRPC UNAUTHENTICATED | all | No | Fix or renew the key, add the scope, or call from an allowed address. | Immediately. |
| 403 / -32050 `module not enabled for this account` | quote, swap, prices, health | No | Add the quote module: `POST https://carbium.sh/v1/modules/quote` `{"plan": "free"}` (a session or a Full control key), or MODULES. | Immediately. |
| 402 / -32002, WS subscribe `-32002`, gRPC RESOURCE_EXHAUSTED `credits exhausted` / `consumer_credits_exhausted` | RPC, WS, gRPC | No | Buy a plan or upgrade. | Immediately. |
| 402 / -32002 `FREE_QUOTES_SPENT` | `quote`, `prices` | No | The free quote plan's quotes of this month are used up: wait for the 1st, 00:00 UTC, or take a quote plan. Credits do not help. | Immediately. |
| 429 / -32005 (every reason in Rate limits), gRPC RESOURCE_EXHAUSTED (rate, or credits loading) | all | Yes | Back off, honouring `retry-after-ms`. Lower concurrency (quote: at most 8 in flight per key). | 4 attempts, then lower your request rate. |
| 503 / -32011 and other 503s (breaker, upstream down, `cooling down`, `stale`) | RPC, quote, swap, prices | Yes | Back off, honouring `Retry-After`. | 4 attempts. |
| Network error or timeout, no response | all | Yes | Back off. | 4 attempts. A `sendTransaction` with no response may have landed: check the signature status before sending again. |

Codes of one plane only, with their retry rules, are in that plane's part: RPC (`-32601`, `-32010`, 504) in [RPC](https://carbium.sh/skill/rpc.md); Quote and router codes and failures after a send in [Quote and router](https://carbium.sh/skill/quote.md); close codes (`1008 credits_exhausted` and `1013 credits_pending` too) in [WebSocket](https://carbium.sh/skill/websocket.md); gRPC statuses in [stream](https://carbium.sh/skill/stream.md).
