---
name: carbium-solana-api-quote
description: "Use Carbium's quote API and its router at services.carbium.sh: the methods quote, swap, prices and health, over JSON-RPC or gRPC, return route quotes and unsigned transactions across 32 on-chain venue families for your own wallet to sign, with params, errors, the quote plans and a complete quote, sign, send and confirm recipe. Auth, errors and retry for every area: carbium.sh/skill.md."
---

Auth, errors, retry and limits that every area shares: https://carbium.sh/skill.md

## Quote and router (`quote`, `swap`, `prices`, `health`)

The quote plane uses JSON-RPC 2.0 over HTTPS at `POST https://services.carbium.sh`, on RPC's endpoint with RPC's key carriers, or with no key at 30 calls a minute per IP address. It has four verbs: `quote`, `swap`, `prices` and `health`, served over gRPC too ([Quotes over gRPC](#quotes-over-grpc-carbon-quotes)). `POST /quote` answers the same calls: the method name in the JSON body counts, not the path. `GET /cq1/quote` is the old path: move to `quote` (see Moving off `GET /cq1/quote`).

Rules an agent must follow:
- Send one quote-plane call per HTTP request. A batch that contains `quote`, `swap` or `prices` is refused whole with HTTP 400 `-32600 "quote is not batchable"`, and each element of the batch gets that error. A batch with `health` gets the same, with `-32602`.
- Params are snake_case, except `txVersion`, `swapTag` and `maxAccounts`. You can send them positionally (`"params":[{...}]`) or by name (`"params":{...}`). Results are camelCase.
- Every amount is a decimal string in base units (atoms or lamports). Parse amounts with `BigInt`, never `Number`.
- Do not treat HTTP 200 as success: answers about the pair itself (no route, no live pool, an input past what the pool pays, some `swap` refusals) come as HTTP 200 with an `error`: read `error.code` with the HTTP status. `swap`'s `-32093` at HTTP 503: retry with backoff. At HTTP 200 it is a final answer about this quote or wallet, so act on `error.data.code`: the `token_*` codes, `lamports_short`, `payer_absent` and `payer_not_system` are final (the wallet cannot pay), and with `fee_payer` so are the `gasless_payer_*` codes, `gasless_unsupported`, `gasless_not_to_sol`, `fee_payer_short` and `integrator_fee_invalid`; `gasless_out_short` needs a larger amount or less slippage; any other code means quote again.
- A name not listed here goes to the router as you sent it, with `quote` and with `swap`. The router does nothing with a name it does not know, or refuses it (`-32602` with its reason in `error.data.code`), so a misspelled option can have no effect: check the answer. Refused with `-32602` before the router: another spelling of a name listed here (`inputMint`, `amount`, `slippageBps`; for `platformFeeBps` with `feeAccount`, use `integrator_fee_bps` with `integrator_fee_account`), a name an API key travels under, a name sent twice, more than 8 such names, a name over 32 or a value over 512 characters, and a value that is an object, an array or a string with anything but letters, digits, `.`, `_`, `-` and commas. `fft`, in any letter case, is dropped.

A first quote (0.01 SOL to USDC); the full quote, swap, sign and send flow is the Recipe below:

```bash
curl -s https://services.carbium.sh -H "x-api-key: $CARBIUM_KEY" -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"quote","params":{"src_mint":"So11111111111111111111111111111111111111112","dst_mint":"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v","amount_in":"10000000","slippage_bps":50}}'
```

### `quote`: params

| Param | Type | Rule |
|---|---|---|
| `src_mint` | base58 string | The input mint. Must decode to exactly 32 bytes. |
| `dst_mint` | base58 string | The output mint. Must differ from `src_mint`. |
| `amount_in` | u64, as a JSON number or a decimal string | The input amount, in base units. Must be non-zero. Use a string above 2^53. |
| `slippage_bps` | integer 0 to 5000 | Sets `minAmountOut`: 50 means 0.5%. Values above 5000 are refused. |
| `dex` (optional; `dexes` is an alias) | a label string, or an array of 1 to 64 labels | Restricts the quote to these venue families (labels from the venue table), one hop from `src_mint` to `dst_mint` (it may split across their pools), never falling back to another venue. Each label is at most 32 characters from `[A-Za-z0-9._-]` and matches case-insensitively. Send `dex` or `dexes`, never both. Omit it to search every family, multi-hop and split. |
| `txVersion` (optional) | number, 0 or 1 | 0 (default): a v0 transaction with address lookup tables, at most 1,232 B. 1: a v1 transaction with every address inline (no lookup tables), at most 4,096 B, for routes v0 cannot fit. v1 lifts the byte limit, not the 64-account limit: a route that needs more than 64 accounts is refused in both versions. v1 is built for every family; it has not yet been landed on `r-cpmm`, `m-dbc` or `m-dbc-hook` routes. Any other value is refused: `-32602` `txVersion must be 0 or 1`. |
| `swapTag` (optional) | number, 0 or 1 | 0 (default): the router picks its instruction's form. 1: the plain form: its data starts with tag `0x01` and has no middle block, and each middle token account is created by its own idempotent instruction, paid and owned by your wallet and left open. Route, price, fee and floor are the same. v0 only: with `txVersion: 1` the quote is refused `-32602` `the quote upstream refused the request` with `error.data.code` `swap_tag_format`. Any other value is refused: `-32602` `swapTag must be 0 or 1`. |
| `maxAccounts` (optional) | number, 1 to 64 | Account cap: the transaction loads, or the router instruction lists, at most this many. Omitted: none, but 64 under `swapTag: 1`. Out of range, it is refused `-32602` `the quote upstream refused the request` with `error.data.code` `bad_max_accounts`; any value that is not a whole number is refused `-32602` `maxAccounts must be a whole number`. |
| `integrator_fee_bps` (optional; `fee_bps` is an alias) | whole number 0 to 5000, as a JSON number or a decimal string | Your own fee, in basis points: 50 is 0.5%. 0 means no fee. Send it with `integrator_fee_account`, or send neither. Above 0, not with `swapTag: 1`. |
| `integrator_fee_account` (optional; `treasury` is an alias) | base58, 32 bytes | The wallet that receives your fee: a wallet address, not a token account. |
| `xmm` (optional) | number, 0 or 1 | 0 keeps the xMM venue out of the route. 1 or omitted: the router may take an xMM leg (SOL/USDC) where it pays more. A quote with `txVersion: 1`, `swapTag: 1` or an integrator fee never takes one, so `dex: "xmm"` finds no route there. Any other value is refused `-32602`. |
| `user_pubkey` (optional) | base58, 32 bytes | The wallet that will sign the swap. One on Carbium's fee list is quoted with no router fee (`platformFee` absent, `feeSkipped` `waived`), except on a quote with an integrator fee, which always pays it. Any other wallet gets the quote it would get without `user_pubkey`, except a buy of a token whose hook admits only holders of a gate token this wallet lacks: `-32098`. Not a valid key: `-32602`. |
| `usd` (optional) | `true` or `false` | `true` adds `srcAmountUsd` and `dstAmountUsd` to the result, and to the `error.data` of a refusal from the router (`-32051`, `-32053`, or a `-32602` such as amount too small) its `srcAmountUsd`, or `usdUnavailable: true` when unpriced. Still one quote, but slower: ask it only where you show the value. |

Wrapped SOL is `So11111111111111111111111111111111111111112`. Use it for SOL at either end.

### Venue families (`dex` labels)

| Label | Venue |
|---|---|
| `r-amm` | Raydium AMM v4 |
| `r-cpmm` | Raydium CPMM |
| `r-clmm` | Raydium CLMM |
| `r-lpad` | Raydium LaunchLab |
| `o-whirlpool` | Orca Whirlpool |
| `o-orca-v1` | Orca legacy pools (token-swap v1) |
| `o-orca-v2` | Orca legacy pools (token-swap v2) |
| `m-dlmm` | Meteora DLMM |
| `m-damm` | Meteora DAMM v1 |
| `m-damm-v2` | Meteora DAMM v2 |
| `m-dbc` | Meteora Dynamic Bonding Curve |
| `m-dbc-hook` | Meteora DBC, Token-2022 transfer-hook mints |
| `pump-curve` | pump.fun bonding curve |
| `pump-amm` | PumpSwap |
| `manifest` | Manifest |
| `pancakeswap-v3` | PancakeSwap v3 |
| `byreal` | Byreal CLMM |
| `xmm` | Carbium xMM (SOL/USDC) |
| `caracal` | Caracal stable-coin pools |
| `saber` | Saber stable-swap pools |
| `metadao` | MetaDAO futarchy pools |
| `sendfun-curve` | send.fun bonding curve |
| `sendfun-amm` | send.fun AMM |
| `zerofi` | ZeroFi |
| `bonkswap` | Bonkswap |
| `guacswap` | GuacSwap |
| `saros` | Saros |
| `cropper` | Cropper |
| `fluxbeam` | FluxBeam |
| `dexyos` | 1DEX |
| `ordr` | ORDR |
| `sanctum-lst` | Stake pool deposit: into a staked coin's own stake pool, always a route's last leg |

Pin one family with `"dex":"o-whirlpool"` or several with `"dex":["o-whirlpool","r-clmm"]`. The same labels appear in `routePlan[].swapInfo.label`. An unpinned quote searches every family the router serves. The router decides which labels exist: a label it does not serve answers `-32052`, and its `error.data.known_dex` lists the labels it serves.

Bonding-curve pools:
- A token quotes on its curve and, after it migrates, on its pool (for example `pump-curve`, then `pump-amm`); no parameter is needed.
- A token on its curve can be the first or the last hop of a longer route (USDC, then SOL, then the curve), and a route can go from one curve token to another. Each comes back from `swap` as one transaction; no parameter is needed.
- Just after a curve completes, `quote` waits briefly for the new pool (250 ms on `pump-curve`, 600 ms on `r-lpad` and `m-dbc`). If it is not serving yet: HTTP 503 `-32011` `quote upstream stale`, `error.data.why` `graduating`; retry after `Retry-After`.
- A `pump-curve` pin on a migrated token answers `-32051` why `no_route_in_pinned_dex`: drop the pin, or pin `pump-amm`.
- A chain of pump hops (a PumpSwap pool or a SOL curve, then curves quoted in each other) is quoted and lands as ONE pump multi_hop_swap step: `routePlan` still lists each hop, with the one-step amounts (the protocol fee at the SOL-end hop, nothing on the curves in between, and the creator fee at the hop farthest from SOL, plus the LP fee when that hop is a `pump-amm` pool).

### `quote`: result

| Field | Type | Meaning |
|---|---|---|
| `srcAmountIn` | string | The input amount, gross: what the wallet is debited. On a partial fill it is the part that fills. |
| `destAmountOut` | string | The amount received, net of `platformFee`, of `integratorFee` when you asked one, and of any Token-2022 transfer fee on the route's mints. Do not subtract them again. |
| `minAmountOut` | string | The floor `swap` lays, exactly, rounded down. When the fee comes off the input (see On-chain router fee) it is `floor(destAmountOut × (10000 − slippageBps) / 10000)`. When it comes off the output the slippage is taken on the gross output (`destAmountOut + platformFee.amount`), `G = floor(gross × (10000 − slippageBps) / 10000)`, then the fee, `G − floor(G × feeBps / 10000)`. With an `integratorFee` both fees come off `G` together: `floor(G × (10000 − feeBps − integratorFee.feeBps) / 10000)`, the gross output being `destAmountOut + platformFee.amount + integratorFee.amount`. |
| `slippageBps` | number | Your slippage. |
| `swapMode` | string | Always `"BaseIn"` (exact in). |
| `inputMint`, `outputMint` | base58 | The pair. |
| `routePlan[]` | array | One entry per leg: `{hop, percent, swapInfo:{ammKey, label, inputMint, outputMint, inAmount, outAmount}}`. `hop` is the depth: 0 is the first stage, 1 spends the output of hop 0, and so on. `percent` is a string giving that leg's share of its hop's input. Legs in the same hop are a split. |
| `quoteId` | 32 lowercase hex | The handle `swap` takes. It is valid for 30 s, can be evicted sooner under load and is forgotten when the service restarts. Reusable within 30 s, e.g. to rebuild at another priority price. |
| `platformFee` | object, present only when a fee is charged | `{amount, feeBps, mint}`: the router fee (see On-chain router fee). |
| `integratorFee` | object, present only when you asked a fee above 0 | `{amount, feeBps, mint, account}`: your own fee (see Integrator fee). `amount` is a string in base units of `mint`; `account` is the wallet you sent. |
| `feeSkipped` | string, present only when the route carries no router fee | `waived`: `user_pubkey` is on Carbium's fee list. `no_sol`: no router fee is due on this route. |
| `txVersion` | number, present only on a v1 quote | `1`: the transaction built from it is v1. |
| `swapTag` | number, present only on a tagged quote | `1`: the transaction built from it is the plain form. |
| `srcAmountUsd`, `dstAmountUsd` | number or `null`; `usd: true` only | USD value of `amount_in` and of `destAmountOut` (net of fees). `null`: that side has no market price, and `dstAmountUsd` on a partial fill. |
| `usdUnavailable` | `true`; `usd: true` only | The router could not price this quote: it is served without either USD field. |
| `partial`, `requestedAmountIn` | `true`, string; present only on a partial fill | Only part of your `amount_in` can fill: an input past what its one pool can pay (any venue family; the part is that bound less 3%), or a route with SOL in that cannot fill it whole (why `first_hop_unfilled`; asked again at half the amount, up to 6 times, down to 1/64, and the first part that fills is served). `srcAmountIn` is that part, `requestedAmountIn` is what you asked for, and `swap` builds the part. |

Example: 0.01 SOL to USDC.

```json
{"srcAmountIn":"10000000","destAmountOut":"594941","minAmountOut":"591966","slippageBps":50,"swapMode":"BaseIn",
 "inputMint":"So11111111111111111111111111111111111111112","outputMint":"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
 "routePlan":[{"hop":0,"percent":"100","swapInfo":{"ammKey":"<pool address>","label":"dexyos",
   "inputMint":"So11111111111111111111111111111111111111112","outputMint":"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
   "inAmount":"9998000","outAmount":"594941"}}],
 "quoteId":"4579cc7e1b1ec3ead63e9c1cbbfe8e19",
 "platformFee":{"amount":"2000","feeBps":2,"mint":"So11111111111111111111111111111111111111112"}}
```

### On-chain router fee (`platformFee`)

The router fee goes by the pair. It is 0 between USDC and USDT, either way, and when SOL or USDC buys SPDR (`SPDRqi64yCd5seujmhHs6sdzCkkS5BqgJ4BN3arDDWA`). It is 2 bps (0.02%) between SOL and USDC, either way, and between any other two of these six: USDC, USDT, PYUSD, USDG, USD1 and USDS. Every other pair pays 5 bps (0.05%), selling SPDR included. It is an on-chain fee inside the transaction your software signs and sends: `platformFee.feeBps` names the rate, and `destAmountOut` is what you receive.

| Route | Fee | How the quote shows it |
|---|---|---|
| SOL in (`src_mint` = wSOL) | `floor(amount_in × feeBps / 10000)` lamports, taken before the route | `srcAmountIn` = `amount_in` (gross). The hop-0 `inAmount` values add up to `amount_in − fee`. Example: 10,000,000 in at 2 bps gives a fee of 2,000 and the leg routes 9,998,000. |
| SOL out (`dst_mint` = wSOL) | `floor(gross_out × feeBps / 10000)` lamports | `destAmountOut` and `minAmountOut` are net of the fee. The last leg's `outAmount` is gross. Example at 5 bps: leg out 9,144,480, fee 4,572, `destAmountOut` 9,139,908. |
| USDC or USDT out (no wSOL at either end) | `floor(gross_out × feeBps / 10000)` in `dst_mint` | `platformFee.mint` is `dst_mint`; `destAmountOut` and `minAmountOut` are net of the fee. Example: 5 PYUSD -> USDC at 2 bps, gross 5,000,585, fee 1,000, `destAmountOut` 4,999,585. |
| Any other token route (no wSOL at either end, destination not USDC or USDT) | `floor(amount_in × feeBps / 10000)` in `src_mint`, taken before the route | `platformFee.mint` is `src_mint`. `srcAmountIn` = `amount_in` (gross); the hop-0 `inAmount` values add up to `amount_in − fee`. |

The fee is 0, and the quote carries no `platformFee`, in three cases: when the pair's rate is 0, when it rounds down to 0 atoms (a fee base under 2,000 atoms at 5 bps, under 5,000 at 2 bps: `amount_in` when the fee comes off the input, the gross output when it comes off the output), and on a route with no wSOL at either end and a destination other than USDC or USDT, when the input is a Token-2022 mint with a transfer hook program set (an empty hook still pays), frozen by default, or non-transferable. With SOL at either end, or USDC or USDT out, such a token still pays the fee.

The fee is paid inside the router instruction of the built transaction, at the quoted bps; there is no separate transfer instruction for it. On SOL out, and on USDC or USDT out with no SOL in, it is a share of the output the route actually delivers, so a fill better than the quote pays slightly more than `platformFee.amount` and a worse one (slippage, or a reroute) slightly less.

### Integrator fee (`integratorFee`)

Send `integrator_fee_bps` with `integrator_fee_account` on `quote`, and the transaction built from that quote pays your wallet that share on chain, beside the router fee. `swap` takes nothing new: it carries the fee from the quote.

- Token and side follow the router fee's rule (the table above); `integratorFee.mint` names the token.
- Amount: `floor(base × integrator_fee_bps / 10000)`, on the router fee's base (`amount_in` off the input, the gross output off the output). The router fee does not change. `integratorFee` is present whenever the bps is above 0, even when `amount` is `"0"`.
- Off the input, `srcAmountIn` stays gross and the hop-0 `inAmount` values add up to `amount_in` less both fees. Off the output, `destAmountOut` is net of both.
- A SOL fee is paid to the wallet in lamports. A token fee is paid to the wallet's associated token account for `integratorFee.mint`. When the wallet has none, the swap opens it and the signer pays its rent, once; `ataCreates` and `rentLamports` count it.
- Skipped, never failed: when that token account cannot receive, or a SOL fee would leave the wallet below the rent-exempt minimum (a fee under 329,600 lamports to a wallet that holds no SOL), the fee is not paid, the transaction still lands and the signer keeps the amount. The same holds, for both fees, when the fee is due in an input token that is a Token-2022 mint with a transfer hook program set, frozen by default or non-transferable (the tokens that pay no router fee, above). `integratorFee` shows the amount in every one of these cases.
- Off the output the fee is a share of the output the route actually delivers, so `integratorFee.amount` is an estimate there and exact off the input, where it is what leaves the input: a Token-2022 input mint's own transfer fee is held back from what reaches the wallet.
- The fee wallet is one more account in the instruction, on v0 and v1, and counts toward `maxAccounts`.

### `quote`: errors

| HTTP | code | message (exact) | What to do |
|---|---|---|---|
| 400 | -32602 | a params message: a missing, malformed, misspelled or out-of-range param, an alias sent beside its name, or `swapTag 1 carries no integrator fee` | Fix the request: the message names the param and its rule (see the params table). |
| 400 | -32602 | `dex must be a venue-family label, or an array of them, matching [A-Za-z0-9._-]` | Fix the shape: 1 to 64 labels, each at most 32 characters. |
| 400 | -32602 | `amount too small: the output rounds to nothing` | `error.data` = `{status, code, why?, min_out_atoms?, min_amount_in?, srcAmountUsd?, usdUnavailable?}`; `code` `dust_amount` (`why` `out_within_rounding`, `min_out_atoms` = the smallest output that fills) or `sell_below_one_atom`: send at least `error.data.min_amount_in`, or clearly more. |
| 400 | -32602 | `the quote upstream refused the request` | The router refused this request; `error.data.code` says why (`amount_exceeds_max_fill`: past what one transaction fills; quote at most `error.data.max_amount_in`). Change it before resending. |
| 400 | -32052 | `dex names a venue family the quote upstream does not have` | `error.data.known_dex` lists the labels the router serves now: pin one of them or leave out `dex`. |
| 400 | -32600 | `quote is not batchable` | Send one quote per request. |
| 401 | -32001 | `unknown api key` / `api key is not enabled for quote` / other key states (see [Key states](https://carbium.sh/skill/account.md)) | Fix the key. Do not retry. |
| 403 | -32050 | `module not enabled for this account` | The account lacks the quote module. Add it (see the [retry table](https://carbium.sh/skill/account.md)). Do not retry until it is added. |
| 429 | -32005 | `rate limit exceeded` | Over your rate. A call that fits within 1 s waits and is served instead of getting this. Wait `retry-after-ms` (or `Retry-After`), then retry. |
| 429 | -32005 | `this month's quotes of your plan are used up: …` (`QUOTES_SPENT`) | A paid quote plan past its month's number: `quote` and `prices` run at 10 a second until the 1st of the next month, 00:00 UTC. `swap` is not counted and not slowed, but each new one needs a quote, so up to 10 new ones a second. Wait `retry-after-ms`, then retry; add quotes or take a larger plan for the full rate now. |
| 402 | -32002 | `this month's quotes of the free plan are used up: …` (`FREE_QUOTES_SPENT`) | The free quote plan's number is used: `quote` and `prices` stop until the 1st of the next month, 00:00 UTC. A `swap` with a quote you still hold is built; a new one needs a quote. Do not retry; take a quote plan. |
| 429 | -32005 | `quote lane capacity exceeded: quote_lane` | More than 8 quote-plane calls were in flight on this key and none finished within 3 s. Lower your concurrency, wait `retry-after-ms` (100), then retry. |
| 429 | -32005 | `free tier limit for your network reached: …` / `free tier at capacity on this node: …` / `free quote plan at capacity: …` | Free quote plan only. Wait `Retry-After`, or buy a plan. Free keys on one network share 20 req/s (/24, /56 on IPv6). |
| 200 | -32051 | `no route` | No path for this pair and size. `error.data` = `{reason, why, direct_why?, message?, srcAmountUsd?, usdUnavailable?}`; act on `why` (table below). `message`: the router's reason, for logs. |
| 200 | -32053 | `sell exceeds what the curve can pay` | `error.data` = `{code:"sell_exceeds_real_sol", why?, requested?, max_amount_in?, max_out?, real_sol_reserves?, real_quote_reserves?, quote_mint?, srcAmountUsd?, usdUnavailable?}`. An input past what its one pool can pay, any venue family; its `partial` try (`max_amount_in` less 3%) failed too. `max_out` is the most it pays at `max_amount_in`. If `why` is `partial_below_fee`, that part pays less than the transaction costs to land: stop. If `max_amount_in` is 0, nothing pays: stop. With no `why`, that part did not route or the bound moved: quote again well under `max_amount_in`, or stop. |
| 200 | -32054 | `token has no live pool` | Nothing routes this token (`why:"no_live_pool"`). Stop polling it; check again after minutes, not seconds. |
| 200 | -32055 | `no route fits the account cap` | The cap (`maxAccounts`, or 64 under `swapTag: 1`) left no route (`error.data.why` `accounts_over_cap`). Raise `maxAccounts` (at most 64), lower `amount_in`, or quote without both `maxAccounts` and `swapTag`; even then the pair may have no route. |
| 200 | -32098 | `token's hook admits only a wallet holding its gate token` | Only with `user_pubkey`. `error.data` = `{code:"hook_token_gate", gate_mint, gate_min, holding, gate_decimals}`; `gate_min` and `holding` are in base units of `gate_mint`. Final for this wallet: hold at least `gate_min` of `gate_mint`, then quote again. |
| 503 | -32011 | `quote upstream ` and one of `stale`, `refused`, `cooling down`, `timed out`, `unreachable`, `error`, `response shape`, `response too large`, `read failed` | Momentary. Retry with jittered backoff after `Retry-After`, at most 4 tries. `error.data` names the cause, for logs (`graduating`: a bonding curve just migrated). |
| 503 | -32011 | `quote upstream not configured` (`swap upstream not configured` on `swap`; `quote plane upstream not configured` on `prices` and `health`) | This endpoint has no quote service behind it. Stop. |
| 503 | -32057 | `the upstream has the integrator fee switched off` | Retry later, or quote without the fee. |

#### `-32051` `error.data.why`: what an agent can act on

| why | Meaning | What to do |
|---|---|---|
| `hook_launch_window` | The token's transfer hook admits only allowlisted wallets for now. | Retry later, no faster than every 30 s, or stop. |
| `hook_market_closed` | The token's transfer hook allows transfers only on a schedule its issuer sets, in both directions. | Retry when the schedule allows. |
| `hook_sells_only` | The token's transfer hook allows routes out of the token only. | Do not quote into this token; routes out of it may still be served. |
| `hook_sell_refused` | The token's transfer hook refuses routes out of the token. | Stop: this direction has no route. |
| `hook_not_tradable`, `hook_program_refused`, `hook_program_not_admitted` | The token's hook program is not supported by this router. | Stop. |
| `below_floor` | Every pool of the token that the router can value is under USD 500, and none could fill this request. The router uses such a pool mostly when no larger one can fill. It must have a swap on record in the last 3 days and be deep enough for the size. | Do not repeat the same request. Try a different `amount_in` once, or ask again after 10 minutes or more: a new swap in the pool can make it usable. |
| `route_below_floor` | Every route runs through a pool under USD 500, and that pool could not fill this swap (same rule). | Try another pair or a different `amount_in` once, or ask again after 10 minutes or more. |
| `no_way_back` | A route into SOL whose only pools (m-dlmm) cannot pay a leg's cost at this size or at any tenth of it. | Stop. |
| `leg_one_way` | A non-SOL route whose leg back through SOL does not price. | Try another pair; do not re-ask the same mint, side and amount within 2 s. |
| `pair_unknown` | No pool is known for this pair (`direct_why:"no_body"` is the common form). | Check the mints and try another pair. Retry no faster than every 30 s. |
| `insufficient_liquidity` | The route's pools are too thin for this size: at this size the quote would keep under 1 % of the small-size price. `max_amount_in`, when present, is the largest input that passes. | Ask again at or under `max_amount_in`, or stop. |
| `no_candidate`, `hub_refused`, `hub_none_fits`, `hub_leg_too_wide`, `partner_no_liquidity`, `via_sol_unchained` | No path at this size right now. | Try a smaller `amount_in` once. Otherwise retry no faster than every 30 s, or stop. |
| `first_hop_unfilled`, `tail_unfilled`, `curve_room_exceeded` | The route cannot fill this amount (`curve_room_exceeded`: the amount is more than the bonding curve has left before it completes). With SOL in, any part that fills is already served as a `partial` quote, so there `first_hop_unfilled` means no part filled, or the part that filled spends less SOL than the transaction's fee. | With SOL in, quote under 1/64 of this `amount_in` or stop for this pair. Otherwise quote a smaller `amount_in`. |
| `transaction_too_large`, `legs_over_cap`, `trace_too_long` | The route does not fit in one transaction. `direct_why`, if sent, says why the direct route was not served. | Quote a smaller `amount_in`, or pin fewer families with `dex`. For `transaction_too_large`, also try `txVersion: 1`. |
| `xmm_state_unfit`, `xmm_leg_unlandable` | The xMM leg no longer pays its floor, or cannot be built with this route. | Quote again; for the second, with `xmm: 0`. |
| `pool_dead` | The route needs a pool that is held out for 30 s after a failed build. | Retry after 30 s, or try another pair. |
| `no_route_in_pinned_dex` | No one-hop route from `src_mint` to `dst_mint` in the families you pinned; a pin never falls back to another venue. With one family pinned, `direct_why` may say: `insufficient_liquidity` (ask less), `zero_floor` (ask more), `accounts_over_cap` (raise `maxAccounts`). | Ask again once after a second: an order book exchange such as `ordr` can have no order for a moment, while its market maker renews them. Else drop the pin, or pin other families. |
| `dust_gate` | Every pool for this token holds under 0.001 SOL on its SOL side; a route into this token would drain it. `direct_why` names the pool and its reserve (`pool <address> sol_reserve <n> lamports`). | Stop for this token; check again after minutes, not seconds. |
| `dust_reserve` | The pool for this pair is under the liquidity floor, whatever the size: its SOL, USDC or USDT side, valued twice, is under USD 500 (Meteora DAMM v2, into the token: the paid-out token side at the pool's price, doubled). | Stop for this pair; check again after minutes, not seconds. |
| `drained` | A pool of this token was emptied or closed, and no other route is left. | Stop for this pair; check again after minutes, not seconds. |
| `dead_one_sided` | The Manifest order book for this pair has orders on one side only and has not changed for about a day. | Stop for this pair; check again after minutes, not seconds. |
| `sell_exceeds_real_quote` | The route runs through several pump pools that cannot pay out this amount. | Try a smaller `amount_in` once; if the amount is tiny, try a larger one. Otherwise stop. |
| `hook_amount_cap` | The token's transfer hook caps how much can move in one transfer, and this amount is over it. `swap` can answer it too, as `error.data.code`. | Quote a smaller `amount_in`. |
| `t22_unadmitted` | A Token-2022 mint whose extensions the router has not judged yet. | Retry after a few minutes: the mint then quotes, or answers `t22_void` or `t22_fee_over_cutoff`. |
| `t22_fee_over_cutoff`, `t22_void`, `lpad_t22_drop`, `unregistered_quote_mint`, `quote_mint_on_curve` | The router's safeguards: a Token-2022 mint it does not admit (a transfer fee over the cutoff, or a mint LaunchLab does not support), a pump curve 3 or more curves from SOL, or a bonding curve that is not chainable. | Stop for this pair. |
| any other value | No path. | Treat it as `pair_unknown`. |

### `swap`: params

| Param | Type | Rule |
|---|---|---|
| `quote_id` | 32 lowercase hex | The `quoteId` from a `quote` less than 30 s old. |
| `user_pubkey` | base58, 32 bytes | The wallet that signs, pays fees (unless `fee_payer`) and owns the token accounts. |
| `compute_unit_price_micro_lamports` | whole JSON number 0 to 300000, optional (`null` means absent) | The priority price per compute unit. When you omit it, `swap` sets it from the network: the 75th percentile of recent priority fees on the pools the router serves most, refreshed every 10 s, kept between 10,000 and 300,000 micro-lamports per compute unit, and 10,000 when the sample is more than 60 s old. A value you pass always wins (with `fee_payer`, a price over 100,000, yours or the network's, is laid as 100,000, not refused). A string, a fraction, a duplicate key or a value above 300000 is refused `-32602`, never clamped. |
| `fee_payer` | base58, 32 bytes, or `{"key": "<base58, 32 bytes>", "repaid": false}`, optional (`null` means absent) | As a string: a payer on Carbium's list, for a gasless swap to SOL: it signs key 0, pays the fees and is paid back from your SOL out. As the object, exactly these two fields: your own payer, on any pair; it pays the network fee and every account rent for the user and is not paid back (see Fee payer). |

### `swap`: result

| Field | Type | Meaning |
|---|---|---|
| `transaction` | base64 string | One unsigned transaction: v0 (with lookup tables) by default, v1 (no lookup tables) when the quote asked `txVersion: 1`. `user_pubkey` is the fee payer and the only signer (1 signature); with `fee_payer`, 2: key 0 the payer, key 1 `user_pubkey`. |
| `blockhash` | string | The blockhash it was built on. |
| `lastValidBlockHeight` | number | The transaction is dead once the block height (commitment `confirmed`) passes this value. |
| `minAmountOut` | string | The floor the transaction enforces. It equals the quote's `minAmountOut`, after a reroute too. |
| `computeUnitLimit` | number | The compute limit set in the transaction. |
| `priorityFeeLamports` | string | The priority fee the transaction pays: `computeUnitLimit × price / 1,000,000`, rounded up on v0 and down on v1 (a v1 transaction carries the fee in lamports in its config). Example: 161,000 CU at 10,000 micro-lamports per CU is 1,610 lamports. |
| `rentLamports` | string or null | An upper bound on the rent of every account the transaction opens or grows at the wallet's cost: the token accounts it creates, whose rent comes back when you close them, and a program's own accounts on a wallet's first use of it (Pump's volume account on a first buy), which stay open. `null` when unknown. |
| `ataCreates` | number | How many token accounts it creates. |
| `txVersion` | number, present only on a v1 build | `1`. |
| `routeRerouted` | object, present only after a reroute | `{why, deadPool, quotedOut, reroutedOut, floor}`, the three amounts as strings; see Reroute. |
| `swapTag` | number, present only on a tagged build | `1`. A route that has no plain form is refused `-32093` with `error.data.code` `swap_tag_unroutable`: pin `dex`, change the amount, or quote without `swapTag`. |
| `feePayer` | string, present only with `fee_payer` | The payer. |
| `gaslessAdvanceLamports`, `gaslessReimburseLamports` | string, present only with `fee_payer` as a string | The lamports the payer advances and what the swap pays it back. |
| `repaid` | boolean, present only with `fee_payer` as the object | `false`. |
| `networkFeeLamports`, `lendLamports`, `payerMaxLamports` | string, present only with `fee_payer` as the object | The network fee (two signatures and the priority fee), what the router lends the user during the swap, and the most the payer can be out: both, and the rents in `payerAccounts`. |
| `payerAccounts` | array, present only with `fee_payer` as the object | Each token account the payer opens itself: `{address, owner, mint, lamports}`, `lamports` its rent as a string. |
| `feeSkipped` | string, present only when the transaction carries no router fee | As in the `quote` result. |

**Reroute.**
- Trigger: a quoted pool is gone at build time (closed, a pump curve migrated, or its keys or a fee recipient's token account missing; that pool is held out of every quote for 30 s), or the build is too large or over the account cap (that route shape is held out for 60 s), or a leg cannot be laid in this build (an `xmm` leg with `fee_payer` as the object, for example).
- `swap` then quotes once more with the same params and builds only if `srcAmountIn` holds, the held pool or route is avoided and the floor is at least the original `minAmountOut`. The transaction no longer follows `routePlan`: it can deliver less than `destAmountOut`, never less than `minAmountOut`.
- Success: `routeRerouted` = `{why, deadPool, quotedOut, reroutedOut, floor}`. `why` is the refusal that set it off (`pool_state_missing`, `pool_keys_missing`, `fee_recipient_ata_missing`, `pcurve_graduated`, `transaction_too_large`, `accounts_over_cap`; a leg this build cannot lay, `xmm_leg_unlandable` or `caracal_leg_unlandable`, or whose state no longer fits the quote, `xmm_state_unfit` or `caracal_state_unfit`; `gasless_out_short`; or `gasless`: a build with `fee_payer` as a string always takes a fresh route at the quote's floor, and a further reroute names its own). The list is open: read any other word as the name of the refusal behind the reroute. `deadPool` is the pool held out, absent when no pool was held out. `quotedOut` is the quote's `destAmountOut`, `reroutedOut` the new route's expected out, `floor` the floor held (equal to `minAmountOut`).
- Failure: the first build's refusal at HTTP 200: `-32081` (`pool_state_missing`), `-32083` (`transaction_too_large`), `-32055` (`accounts_over_cap`), or `-32093` with `error.data` = `{status: 422, code}` for any other word but one. Quote again (with `xmm: 0` after `xmm_leg_unlandable`). The one is `gasless_out_short`, `-32093` with `{status: 200, code}`: quoting the same ask again does not change it, so act on it as in the wallet codes below.

Without `fee_payer`, a v0 build holds 3 instructions: SetComputeUnitLimit, SetComputeUnitPrice and the router's, on program `cqXpiki8fwAWY72xtzqPLmstzf3MZ4kjJBhRatZrWMs`; some add an idempotent token-account create.

Without `fee_payer`, the swap costs the wallet: the input amount (if the input is SOL), the 5,000-lamport signature fee, `priorityFeeLamports` and `rentLamports`. While it runs, a swap with SOL as input, output or a step in between needs more in the wallet: the rent of a temporary wrapped SOL account (`getMinimumBalanceForRentExemption` of 165 bytes, 754,475 lamports on 25 December 2026), which comes back in the same transaction. A wallet without it can get a transaction that fails, so check for it, or simulate, before you send.

**Fee payer.** Both forms give a transaction with two signatures: the payer's (key 0) and the user's (key 1, `user_pubkey`).

As a string, a gasless swap to SOL, paid back from the SOL out:
- Only on a quote to SOL without `txVersion: 1`, `swapTag: 1`, `maxAccounts`, an integrator fee or a `dex: "xmm"` pin (else `gasless_unsupported`; a quote with an xMM leg is built from a fresh route without it). The payer must be on Carbium's list (else `gasless_payer_unlisted`).
- Instruction 2 (from 0) is the payer's advance, if any, and the last instruction repays it from your SOL out.
- Sign only when both checks in `@carbium/sdk` 0.2.11 or later, given `feePayer`, return no reason. They hold: payer at key 0 and you at key 1, both writable, no other signer; the payer named only in the advance and the last-instruction repayment, the router just before it; your token-account creates paid and owned by you; one compute-unit limit; a repayment of at most the advance plus 10,000 lamports and the priority fee; and every check of a plain build.
- In the recipe's `swap`, add `fee_payer` to the call and `feePayer` to `check`, then `await tx.sign([payer, wallet])`.

As `{"key": "<your payer>", "repaid": false}`, your app pays for its user, on any pair:
- The user needs no SOL, or on a swap from SOL only the SOL being sold. The payer is any key of yours but `user_pubkey`. `txVersion: 1`, `swapTag: 1`, `maxAccounts` and an integrator fee work as on any swap, and that fee may go to the payer.
- The payer pays the network fee and the rent of every account the swap leaves open, and gets neither back. `payerMaxLamports` is the most one swap can cost it; keep that and a wallet's rent minimum in it (else `fee_payer_short`). What is left of `lendLamports` returns to it in the same transaction. A transaction that fails on chain costs it the network fee and nothing else.
- An account opened for the user is the user's, who can close it and keep its rent: set a limit on what you pay per user.
- Before the payer signs, read the bytes, with every lookup table resolved from the chain, and sign only when all of this holds: exactly two signatures, the payer at key 0 and the user at key 1; no program but the compute budget, the associated token account program and the router, the router once and last; the fee in the bytes equal to `networkFeeLamports`: 10,000 lamports for the two signatures plus the priority fee, on v0 the compute unit limit × the price / 1,000,000, rounded up, with a price of at most 100,000 micro-lamports per compute unit, and on v1 the priority fee in lamports the transaction's config carries, at most the config's compute unit limit × 100,000 / 1,000,000, rounded down; every token-account create funded by the payer and named in `payerAccounts` with the same address, owner and mint; the router's data starting with byte `0x06`, then `lendLamports` as a little-endian u64; the payer named nowhere else but as the last account but one of the router's instruction, and, when it takes the integrator fee, as the fee's account or that account's owner.
- Before the user signs, your app checks the swap itself, since the list above covers only what the payer spends. After its first 9 bytes the router's data is a plain build's: hold it to the quote as for a plain build, that is the amount in, `minAmountOut`, the router fee and your integrator fee, the input and output mints, and the user's own token accounts. Or simulate the transaction and compare the user's balances before and after: the input down by no more than `srcAmountIn`, the output up by at least `minAmountOut`, nothing else of the user's down. Show the user those amounts.
- `@carbium/sdk` 0.2.12 or later checks this by itself, for the payer and the user alike. Sign only when both return no reason: `swapRefusals(transaction, { user, quote, feePayer, repaid: false, maxLamportsSpent })` reads the bytes, and `await swapBalanceRefusals(rpc, transaction, { user, quote, feePayer, repaid: false, maxLamportsSpent })` simulates both wallets' balances on an RPC you trust. `maxLamportsSpent` is the most lamports you let the payer spend on this swap (10,000,000 when left out): they hold the fee, the loan and up to 1,000,000 for each account opened to that total, and do not compare `networkFeeLamports` and `payerAccounts` one by one. With an integrator fee, add `integrator: { account, bps }`.
- Both signatures are needed, the payer's and the user's, over the same bytes and in either order: the network refuses the transaction with one missing. Send it once both are in.

### Signing, sending and confirming

1. Decode `transaction` from base64 as a **VersionedTransaction (v0 or v1, the version the quote asked for)**. For v1 the wire order is the message, then the signatures, so sign it with a v1-capable SDK (web3.js 3.0, kit 8.4). Sign it with the `user_pubkey` keypair only, after checking it (`swapRefusals` and `swapBalanceRefusals` in `@carbium/sdk` 0.2.11 or later return no reason; they read v0 and v1 builds, and take `integrator: { account, bps }` when you asked a fee: they check the bps, not the account the fee is paid into; for a `fee_payer` build see Fee payer). Do not change our instructions or the blockhash; if you do, the floor and the fee are no longer the quoted ones. To add a tip, see [the section below](#adding-a-tip-or-an-instruction-of-your-own).
2. Send it with `sendTransaction`, on the same endpoint or through any other Solana RPC: `[base64, {"encoding":"base64","skipPreflight":true}]`. On this endpoint it costs 20 cells and 1 credit. Without `skipPreflight:true` the call is admitted as a preflight send (70 cells, still 1 credit) and runs slower.
3. Confirm by polling `getSignatureStatuses([[sig]])` until `confirmationStatus` is `confirmed` or `finalized`, or until `err` is non-null. Alternatively, subscribe with `signatureSubscribe` over WSS (one notification, then the subscription closes). For full detail, call `getTransaction(sig, {"encoding":"base64","maxSupportedTransactionVersion":1,"commitment":"confirmed"})`.
4. Expiry: while you are not confirmed, read `getBlockHeight({commitment:"confirmed"})`. Once it is above `lastValidBlockHeight`, make one last status check with `searchTransactionHistory:true`. If the transaction still has not landed, it never will. **Quote again**; do not re-sign the old message.
5. Resending the *same signed bytes* before expiry is safe because it has the same signature and cannot execute twice. Never re-sign a rebuilt transaction while the first one might still land.
6. On-chain failure `{"InstructionError":[i,{"Custom":6004}]}` is the router's own error: the output was under the slippage floor (the price moved). Quote again, and widen `slippage_bps` only if you mean to. Any other `Custom` code belongs to the program named in the first log line `Program <id> failed`, the router or a venue it calls, and https://carbium.sh/docs/errors/programs.md says what it means: quote again and resend. On insufficient funds, stop and fund the wallet.

### Adding a tip or an instruction of your own

On a build without `fee_payer` you may add instructions before you sign. Put them after ours, leave ours and the blockhash as they are, and compile with the same lookup tables: the minimum output and both fees sit inside the router's instruction, so they stay as quoted. A transfer to one new address takes 80 bytes of the 1,232 a v0 transaction holds; keep a tip account out of lookup tables. Run `swapRefusals` on our bytes before you add anything. Or leave our transaction untouched and put the tip into a second transaction of the same bundle.

### `swap`: refusals

| code | HTTP | message (exact) | What to do |
|---|---|---|---|
| -32602 | 400 | `params must carry quote_id and user_pubkey` / `params reads quote_id, user_pubkey, compute_unit_price_micro_lamports, fee_payer, each under its own name; the fee and the slippage are the quote's, and another spelling of one, an api key, a name sent twice or a value that is not plain is refused` / `user_pubkey must be a base58 32-byte pubkey` / `fee_payer must be a base58 32-byte pubkey` / `fee_payer must be a base58 32-byte pubkey, or an object of exactly key (that pubkey) and repaid (false)` / `quote_id must be the 32-character quoteId of a served quote` / `compute_unit_price_micro_lamports must be a whole number from 0 to 300000` | Fix the request. |
| -32095 | 400 | `swap quote_id is unknown or expired; request a new quote` | Quote again. |
| -32074 | 400 | `swap quote route carries a leg family the builder refuses` | Quote again, pinning other families with `dex`. |
| -32081 | 200 | `swap route pool state is not loaded upstream` | Quote again. |
| -32082 | 200 | `swap route mint is not resolvable on chain` | Quote again. If it repeats, stop for this pair. |
| -32083 | 200 | `swap transaction exceeds the size limit` | Quote again, with a smaller size or with `dex` pinned to fewer families (fewer legs). |
| -32096 | 200 | `swap route has a leg the on-chain router cannot execute` | Quote again, pinning other families. |
| -32098 | 200 | `swap route's token hook admits only a wallet holding its gate token` | As for `quote`'s `-32098`: final for this wallet. |
| -32099 | 200 | `swap route has a hook account the builder cannot derive` | Final: stop for this token. |
| -32055 | 200 | `swap route needs more accounts than the quote's account cap` | Already re-routed once under the cap. Quote again with a higher `maxAccounts` (at most 64) or a smaller `amount_in`. |
| -32093 | 200 or 503 | `swap upstream refused for an unmapped reason`; for `lamports_short`, `the wallet does not hold enough SOL for this swap`; for `fee_payer_short`, `the fee payer does not hold payerMaxLamports and a wallet's rent minimum, or is not a plain wallet` | `error.data` = `{status, code}`. At HTTP 200, act on `error.data.code` (rules at the top; with `xmm: 0` after `xmm_leg_unlandable`). At HTTP 503, retry with backoff. |
| -32094 | 503 | `swap upstream returned a floor that is not the one sent` | Retry once with backoff. If it repeats, quote again. |
| -32065 | 200 | `swap quote floor is zero` | Final for this quote: its floor is zero at this amount and slippage. Quote a larger `amount_in` or a wider `slippage_bps`. |
| -32056, -32058 … -32064, -32066 … -32073, -32075 … -32080 | 503 | the build disagrees with its quote | Quote again. |
| -32057, -32084 … -32092, -32097 | 503 | the builder is temporarily unavailable | Retry with backoff after `Retry-After`; quote again if more than 30 s have passed since the quote. |
| -32011 | 503 | `swap upstream ` and one of `timed out` (5 s bound), `unreachable`, `response shape`, `status disagrees with its body`, `response too large`, `read failed`, `not configured` | Retry with backoff. Stop after 4 tries. |
| -32001 / -32050 / -32005 | 401 / 403 / 429 | as for `quote` | as for `quote` |

Wallet codes of `-32093` at HTTP 200. `swap` does not check every wallet, so a transaction it returns is no proof that the wallet can pay: check, or simulate, before you send.

| error.data.code | Meaning | What to do |
|---|---|---|
| `token_short` | The wallet's account for the input token holds less than the input amount. | Quote a smaller `amount_in`, or fund the wallet and quote again. |
| `token_account_absent` | The wallet has no token account of its own for the input token. | Stop for this wallet until it holds the token. |
| `token_frozen` | The wallet's account for the input token is frozen. | Stop for this wallet and token. |
| `gasless_payer_is_user` | `fee_payer` is the same wallet as `user_pubkey`. | Leave out `fee_payer`, or name another payer (as a string, one on Carbium's list). |
| `gasless_payer_in_route` | The payer is an account of the swap itself. | Name another payer. |
| `fee_payer_short` | With `fee_payer` as the object: the payer does not hold `payerMaxLamports` and a wallet's rent minimum, or is not a plain wallet. | Fund the payer, then call `swap` again. |
| `gasless_out_short` | As a string: the SOL out does not cover what the payer is paid back. As the object: the swap would leave the user with some SOL, but less than a wallet's rent minimum. | Quote a larger amount or less slippage; with the object on a swap from SOL, sell all of it or leave the minimum. |
| `integrator_fee_invalid` | With `fee_payer` as the object: the integrator fee goes to an account of the user's that this swap closes. | Quote with another `integrator_fee_account`. |

### Moving off `GET /cq1/quote`

Send the same `src_mint`, `dst_mint`, `amount_in` and `slippage_bps` as `quote` params on `POST https://services.carbium.sh`, then call `swap` with the `quoteId`.

| Old path | Here |
|---|---|
| `fee_bps`, `treasury` | The same names on `quote`: aliases of `integrator_fee_bps` and `integrator_fee_account` |
| `user_account` | `swap`'s `user_pubkey` |
| `txn` | `swap`'s `transaction` |
| `destAmountOutMin` | `minAmountOut` |
| `feeBps` (the router's plus yours) | `platformFee.feeBps` and `integratorFee.feeBps` |
| `fee_payer` | `swap`'s `fee_payer` as a string: not with an integrator fee; an unlisted payer or the user is refused, not ignored |

Fees differ: here `integrator_fee_bps` is 0 to 5000, both values or neither, paid in the router fee's token and side, and the swap opens the fee wallet's token account when it has none (see Integrator fee).

### `prices`

The params are none, `{}`, or `{"mints":[...]}` with at most 64 base58 mints. The result is `{solUsd, builtUnix, priced, stale, noroute, total, rows}`. Each row is `[mint, priceUsd | null, tvlUsd, quoteMint]`. A mint the table lacks is absent from `rows`, not an error. The table is periodic, not a per-call price oracle: rebuilt about every 5 s, first served about 0.2 to 2 s after its build (`builtUnix`), and cached for 1 s. `total` is `priced` plus `stale`; `noroute` counts the tokens the table tracks that had no route at that rebuild, and those are not in `rows` or `total`. Poll it on a timer and never call it once per quote, or take it pushed as it changes with `priceSubscribe` below. Errors:

| HTTP | code | message | What to do |
|---|---|---|---|
| 400 | -32602 | `params accepts only mints, or no params at all` | Fix the request. |
| 400 | -32602 | `mints must be an array of at most 64 base58 32-byte pubkeys` | Send at most 64, or omit `mints` to get the whole table. |
| 503 | -32011 | `prices upstream unreachable` / `timed out` / `read failed` / `response too large` (4 MiB ceiling) / `prices upstream response shape` / `prices upstream row shape` | Retry with backoff. |

### `priceSubscribe`

The `prices` table pushed as it changes, on `wss://services.carbium.sh` with the same key. `params`: none or `[]` for the whole table, or `[{"mints":[...]}]` with 1 to 1,000 base58 mints. The reply's `result` is the subscription id; `priceUnsubscribe` with `[<id>]` ends it. Each `priceNotification` carries in `params.result`:

- first `{"snapshot":true, solUsd, builtUnix, priced, stale, noroute, total, rows}`, rows in the `prices` shape `[mint, priceUsd | null, tvlUsd, quoteMint]`;
- then `{"snapshot":false, rows}` with the changed rows only. A `null` price: no price now; `[mint, null, null, null]`: the mint left the table;
- about once a minute the server re-reads the table, and that notification carries the header too.

A price change reaches you about 0.1 to 1.3 s after the table's rebuild, about every 5 s (Raydium AMM tokens within about 2 s); a mint leaving the table, a price going null and a tvl or quoteMint change alone can wait for the next re-read. `quote` stays the price to act on. It needs the quote module and QUOTE scope. Streams at once per account, by quote plan: free 0, starter 1, pro 2, elite 5. The subscribe is free; its bytes bill at 20 credits per MiB (a rebuild can re-send about 690 KB: name your mints). A reader too slow to answer pings is closed `1001 no_pong` within about 330 s: give it a socket of its own. Losing the price source for 30 s closes the socket `1012 stream_gap_reseed_required`, with every subscription on it: reconnect and subscribe again.

| code | message | What to do |
|---|---|---|
| -32050 | `module not enabled for this account` / `price streams are not included in this quote plan` | Get the module, or a quote plan with streams. Stop. |
| -32001 | `api key is not enabled for quote` | Give the key the QUOTE scope. Stop. |
| -32005 | `this account holds all the price streams its quote plan includes; close one first` | Unsubscribe one. |
| -32005 | `price stream upstream is unavailable, retry` | Resend after `data.retryAfterMs`. |
| -32602 | `priceSubscribe params accept only mints, or no params at all` / `mints must be an array of 1 to 1000 base58 32-byte pubkeys` | Fix the request. |

### `health`

There are no params. The result is `{ok, quoteUpstream, canBuild, families[], poolStore, chainRpc, priced, total, stale, tableAgeSecs, quote_refusal_ratio}`, cached for 2 s. It reports the quote plane's own readiness. `getHealth` is the validator's liveness, which is a different question. A dependency that is down shows up as `ok:false` with its own fields zeroed, never as a 503. It costs 1 cell at your subscription tier's cached-read rate, 5 / 30 / 100 / 500 req/s (FREE / DEV / BUSINESS / PRO), and needs the quote module and the QUOTE scope. **It is advisory.** Do not gate a `swap` call on `canBuild`; call `swap` and act on its answer.

### Quote plans and what counts

Each `quote`, `swap` and `prices` call spends 60 cells of the quote plan's rate. Each `quote` and `prices` call that is not refused also counts as one of the month's quotes; `swap` and `health` calls do not. The plan is shared by all the account's keys and is the same at every subscription tier.

| Quote plan | Price | Calls per account, up to (burst: one second of it) | Quotes a month |
|---|---|---|---|
| FREE | $0 | 10 / s | 1.3 million |
| STARTER | $7 | 50 / s | 10 million |
| PRO | $28 | 150 / s | 40 million |
| ELITE | $104 | 500 / s | 150 million |

- Prices are a month, in US dollars; `GET /v1/plans` lists the same in `quote[]`.
- The rate is the plan's highest speed, on capacity all customers share.
- **Quotes a month** are counted by calendar month in UTC. Past the number, `quote` and `prices` of a paid plan run at up to 10 a second until the month turns, quotes are added or a larger plan is bought. On the Free plan, which is there to try and test, they get HTTP 402 (`FREE_QUOTES_SPENT`) until the month turns or a plan is bought: stop, do not retry. A `swap` needs a quote less than 30 s old, so no new one can start either. On a paid plan `swap` keeps the plan's rate, each with a quote of its own. Every plan's number starts on 1 January 2027.
- **More quotes** can be added to a running paid quote plan (Adding quotes in [account.md](https://carbium.sh/skill/account.md)). They are used after the month's number and stay until they are used. Nothing is bought by itself.
- Concurrency: at most **8 quote-plane calls in flight per key**.
- Free quote plan: the free budgets in the free-tier 429 row of `quote`: errors also apply; a paid quote plan has none.
- Quote-plane calls cost **0 credits**; the plan is the meter, so they are answered even when the account's credits are spent. The exception is the live price stream, `priceSubscribe`: free to open, 20 credits per MiB sent. The `sendTransaction`, `getSignatureStatuses` and `getBlockHeight` calls, and the check's `simulateTransaction` (1 credit, one in flight per key), are ordinary RPC and spend credits and RPC rate.

### Recipe: quote, swap, check, sign, send, confirm (Node 22.12+, `npm i @solana/web3.js @carbium/sdk`)

Pass `dryRun: true` to stop before the signature: the checks have simulated the build by then, and its quote and amounts come back for you to show. Pass `minOut`, the least the user said yes to, and `maxPriorityLamports`: a transaction that brings less or pays a higher priority fee is not signed. Leave `cuPrice` unset for the default priority price; set it to pay your own.

```js
// carbium-swap.mjs
import { VersionedTransaction } from "@solana/web3.js";
import { swapRefusals, swapBalanceRefusals } from "@carbium/sdk";

const DOOR = "https://services.carbium.sh";
const KEY = process.env.CARBIUM_KEY?.trim(); // the FULL raw key, never the short c_serv_ prefix the dashboard lists
if (/[^!-~]/.test(KEY ?? "")) throw new Error("CARBIUM_KEY holds a character no key has"); // fetch would print the key
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// One JSON-RPC call. Retries ONLY 429 and 503 (and network errors), honouring retry-after-ms / Retry-After, max `tries`.
// Every other answer is returned or thrown at once: branch on error.code, never on the HTTP status alone.
export async function call(method, params, { tries = 4 } = {}) {
  for (let i = 1; ; i++) {
    let r, j = null;
    try {
      r = await fetch(DOOR, {
        method: "POST",
        headers: { "content-type": "application/json", "x-api-key": KEY },
        body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
      });
      j = await r.json().catch(() => null);
    } catch (netErr) {
      if (i >= tries) throw netErr;
    }
    if (j && "result" in j && !j.error) return j.result;
    const status = r ? r.status : 0;
    const e = j?.error ?? { code: status, message: "HTTP " + status + " without a JSON-RPC body" };
    const retryable = status === 0 || status === 429 || status === 503 || (status >= 500 && !j?.error);
    if (!retryable || i >= tries) {
      throw Object.assign(new Error(`${method} ${e.code}: ${e.message}`), { http: status, code: e.code, data: e.data });
    }
    const hinted = Number(r?.headers.get("retry-after-ms")) || Number(r?.headers.get("retry-after")) * 1000 || 0;
    const backoff = Math.min(250 * 2 ** (i - 1), 4000);
    await sleep(Math.max(hinted, backoff) + Math.random() * 250); // jitter
  }
}

// Swap answers that mean "this quote is dead, quote again".
const REQUOTE = new Set([-32095, -32074, -32081, -32082, -32083, -32096]);
// -32093 at HTTP 200 codes that quoting again does not fix (gasless_out_short: ask a larger amount or less slippage).
const FINAL_93 = /^(gasless_payer_|token_)|^(gasless_unsupported|gasless_not_to_sol|payer_not_system|payer_absent|lamports_short|gasless_out_short|fee_payer_short|integrator_fee_invalid)$/;

// Poll until confirmed, failed, or the blockhash expires (block height past lastValidBlockHeight).
export async function confirm(sig, lastValidBlockHeight, pollMs = 1000) {
  for (;;) {
    const { value: [st] } = await call("getSignatureStatuses", [[sig]]);
    if (st?.err) return { status: "failed", err: st.err, slot: st.slot };
    if (st && (st.confirmationStatus === "confirmed" || st.confirmationStatus === "finalized")) {
      return { status: "confirmed", slot: st.slot };
    }
    const height = await call("getBlockHeight", [{ commitment: "confirmed" }]);
    if (height > lastValidBlockHeight) {
      const { value: [last] } = await call("getSignatureStatuses", [[sig], { searchTransactionHistory: true }]);
      if (last?.err) return { status: "failed", err: last.err, slot: last.slot };
      if (last?.confirmationStatus) return { status: "confirmed", slot: last.slot };
      return { status: "expired" }; // never landed; safe to quote again
    }
    await sleep(pollMs);
  }
}

// quote -> swap -> sign -> send -> confirm. Quotes again (max `rounds`) on a dead quote, expiry, or slippage (6004).
export async function swap(wallet, { src, dst, amountIn, slippageBps = 50, dex, cuPrice, rounds = 3, minOut, maxPriorityLamports, dryRun = false }) {
  for (let round = 1; round <= rounds; round++) {
    let q;
    try {
      q = await call("quote", [{ src_mint: src, dst_mint: dst, amount_in: String(amountIn), slippage_bps: slippageBps, ...(dex ? { dex } : {}) }]);
    } catch (e) {
      if (e.code === -32053 && e.data?.max_amount_in) throw Object.assign(e, { hint: "send well under " + e.data.max_amount_in });
      throw e; // -32051 (read e.data.why) / -32054 / -32055 / -32602 / 401 / 403: retrying now changes nothing
    }
    if (q.partial) console.warn(`partial: fills ${q.srcAmountIn} of ${q.requestedAmountIn}`);

    let s;
    try {
      s = await call("swap", [{ quote_id: q.quoteId, user_pubkey: wallet.publicKey.toBase58(), ...(cuPrice != null ? { compute_unit_price_micro_lamports: cuPrice } : {}) }]);
    } catch (e) {
      if (REQUOTE.has(e.code) || (e.code === -32093 && e.http === 200 && !FINAL_93.test(e.data?.code ?? ""))) continue;
      throw e; // -32098 gate (see e.data), -32099, a final -32093 code, -32602, or 503s that outlived retries
    }

    const check = { user: wallet.publicKey.toBase58(), quote: q, ...(minOut ? { minAmountOut: minOut } : {}), ...(maxPriorityLamports ? { maxPriorityLamports } : {}) };
    const rpc = { simulateTransaction: (t, c) => call("simulateTransaction", [t, c]) }; // to check independently, simulate on an RPC another party runs
    const why = [...swapRefusals(s.transaction, check), ...(await swapBalanceRefusals(rpc, s.transaction, check))];
    if (why.length) throw new Error(`not signed: ${why.join("; ")}`);
    if (dryRun) return { quote: q, build: s }; // checked and simulated, not signed
    const tx = VersionedTransaction.deserialize(Buffer.from(s.transaction, "base64"));
    await tx.sign([wallet]); // wallet = Keypair for user_pubkey: fee payer and only signer (web3.js 3 signs asynchronously)
    const wire = Buffer.from(tx.serialize()).toString("base64");

    const sig = await call("sendTransaction", [wire, { encoding: "base64", skipPreflight: true }]);
    const res = await confirm(sig, s.lastValidBlockHeight);
    if (res.status === "confirmed") return { sig, ...res, quote: q, build: s };
    if (res.status === "expired") continue;
    const custom = res.err?.InstructionError?.[1]?.Custom;
    if (custom === 6004) continue; // under the slippage floor: the price moved, quote again
    throw Object.assign(new Error("swap failed on chain: " + JSON.stringify(res.err)), { sig, err: res.err });
  }
  throw new Error(`no landed swap after ${rounds} rounds`);
}
```

Usage:

```js
import fs from "node:fs";
import { Keypair } from "@solana/web3.js";
import { swap } from "./carbium-swap.mjs";

const wallet = await Keypair.fromSecretKey(Uint8Array.from(JSON.parse(fs.readFileSync(process.env.WALLET_PATH, "utf8")))); // solana-keygen JSON; web3.js 3 builds it asynchronously
const { AMOUNT_IN, MIN_OUT, MAX_PRIORITY } = process.env; // what the user said yes to: what leaves, the least that arrives, the most the priority fee may be
try {
  const r = await swap(wallet, {
    src: "So11111111111111111111111111111111111111112",   // SOL
    dst: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  // USDC
    amountIn: AMOUNT_IN ?? 10_000_000,                     // 0.01 SOL in lamports
    slippageBps: MIN_OUT ? 25 : 50,                        // tighter after the yes, so that a small move of the price does not undo it
    rounds: 1,                                             // each further round quotes again, at a new price
    minOut: MIN_OUT,
    maxPriorityLamports: Number(MAX_PRIORITY) || undefined,
    dryRun: !MIN_OUT,                                      // without a yes nothing is signed
  });
  if (!MIN_OUT) {
    const priority = 2 * r.build.priorityFeeLamports; // room for the network's price to move
    console.log(`not signed. Leaves: ${r.quote.srcAmountIn}. Arrives, at least: ${r.build.minAmountOut}. Fees in lamports: 5000 network, up to ${priority} priority, up to ${r.build.rentLamports} rent.`);
    console.log(`After the user's yes, run it again with AMOUNT_IN=${r.quote.srcAmountIn} MIN_OUT=${r.build.minAmountOut} MAX_PRIORITY=${priority}`);
  }
  else console.log("landed", r.sig, "slot", r.slot, "got at least", r.build.minAmountOut);
} catch (e) {
  if (e.code === -32051) console.log("no route:", e.data?.why);           // see the why table
  else if (e.code === -32098) console.log("token gate:", e.data);         // hold gate_min of gate_mint
  else if (e.http === 402) console.log(e.data?.reason === "FREE_QUOTES_SPENT" ? "this month's free quotes are used up: take a quote plan" : "credits exhausted: buy a plan or upgrade");
  else if (e.http === 401 || e.http === 403) console.log("key/scope/module:", e.message);
  else throw e;
}
```

`@solana/kit` variant of the signing step (`npm i @solana/kit @carbium/sdk`):

```js
import {
  getBase64Encoder, getTransactionDecoder, signTransaction,
  getBase64EncodedWireTransaction, getSignatureFromTransaction,
} from "@solana/kit";
import { swapRefusals, swapBalanceRefusals } from "@carbium/sdk";

// keyPair: CryptoKeyPair for user_pubkey (createKeyPairFromBytes)
// check: { user: its address, quote: q, minAmountOut: the least the user said yes to }
// rpc: the recipe's rpc (kit's createSolanaRpc answers bigint balances the check does not read)
export async function signSwap(b64, keyPair, check, rpc) {
  const why = [...swapRefusals(b64, check), ...(await swapBalanceRefusals(rpc, b64, check))];
  if (why.length) throw new Error(`not signed: ${why.join("; ")}`);
  const tx = getTransactionDecoder().decode(getBase64Encoder().encode(b64));
  const signed = await signTransaction([keyPair], tx);
  return { wire: getBase64EncodedWireTransaction(signed), sig: getSignatureFromTransaction(signed) };
}
// then: call("sendTransaction", [wire, { encoding: "base64", skipPreflight: true }]) and confirm(sig, s.lastValidBlockHeight)
```

### Agent checklist (quote plane)

- [ ] The key has the QUOTE scope and the account has the quote module.
- [ ] Check with `swapRefusals` and `swapBalanceRefusals`, then sign only as `user_pubkey`; never change our instructions or the blockhash (a tip of your own goes after them).
- [ ] Respect `partial`: the transaction spends `srcAmountIn`, not what you asked for.
- [ ] At most 8 quote-plane calls in flight per key.

### Quotes over gRPC (Carbon Quotes)

Carbon Quotes serves `quote`, `swap`, `prices` and `health` over gRPC, with the key, quote plan, limits and answers of the JSON-RPC methods. A quote made on one can be swapped on the other: `Swap` takes a `quoteId` from JSON-RPC, and JSON-RPC's `swap` takes a `quote_id` from gRPC.

- Address: `services.carbium.sh:2053`, TLS. Port 443 answers too, for networks that let only 443 out; 2053 is the direct way. The service is `carbium.quotes.v1.CarbonQuotes`, with four calls of one request and one answer: `Quote`, `Swap`, `Prices` and `Health`.
- Contract: [quotes.proto](https://carbium.sh/proto/carbium/quotes/v1/quotes.proto). Clients and `grpcurl` read the calls from this file.
- Key: metadata `x-token`, `x-api-key` or `authorization` (`Bearer <key>`), the same full key. With no key, a call counts against the no-key allowance per IP address at the top of this file, one allowance for both ways.
- The Carbon Stream on port 9443 is a separate service, with its own `.proto` and its own plans.

With a Carbium SDK you need no `.proto` file. Install the gRPC part, import it where the language needs it, and change the line that makes the client. Methods, params, answers, errors and retries stay the same, and every other call goes over HTTP as before.

| SDK | Install | The client |
|---|---|---|
| [TypeScript](https://carbium.sh/sdk/typescript#typescript-quotes-grpc), Node only | `npm install @connectrpc/connect@^2.4.2 @connectrpc/connect-node@^2.4.2 @bufbuild/protobuf@^2.17.0` | `createCarbium({ apiKey, fetch: carbonQuotes() })` |
| [Python](https://carbium.sh/sdk/python#python-quotes-grpc) | `pip install 'carbium[quotes]'` | `Carbium(os.environ.get("CARBIUM_KEY"), http_client=http)`, with `http` from `carbon_quotes()` |
| [Rust](https://carbium.sh/sdk/rust#rust-quotes-grpc) | `cargo add carbium --features quotes` | `Carbium::new(ClientOptions::default())?.with_carbon_quotes()?` |
| [Go](https://carbium.sh/sdk/go#go-quotes-grpc) | `go get github.com/carbium-sh/carbium-go/quotes` | `carbium.NewClient(os.Getenv("CARBIUM_KEY"), &carbium.Options{HTTPClient: quotes.HTTPClient()})` |

The SDKs connect to `services.carbium.sh` on port 443. To make a client of your own, go on here.

Get the file and ask a first quote (0.01 SOL to USDC):

```bash
curl -s --create-dirs -o proto/carbium/quotes/v1/quotes.proto https://carbium.sh/proto/carbium/quotes/v1/quotes.proto
grpcurl -import-path proto -proto carbium/quotes/v1/quotes.proto -H "x-token: $CARBIUM_KEY" \
  -d '{
    "src_mint": "So11111111111111111111111111111111111111112",
    "dst_mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
    "amount_in": "10000000",
    "slippage_bps": 50
  }' \
  services.carbium.sh:2053 carbium.quotes.v1.CarbonQuotes/Quote
```

#### Fields

The fields are the JSON-RPC params and results in snake_case (`txVersion` is `tx_version`, `minAmountOut` is `min_amount_out`), and the rules in the tables above hold for them.

- Amounts are `uint64` in base units, where JSON-RPC has decimal strings. In JavaScript load them as strings and count with `BigInt`.
- `transaction` is the bytes that JSON-RPC sends as base64. A row of `Prices` is a message with `mint`, `price_usd`, `tvl_usd` and `quote_mint`.
- A field marked `optional` tells unset from 0. `slippage_bps` is required: unset is refused, never read as 0. `compute_unit_price_micro_lamports` at 0 is a price of 0; unset, it is the network's.
- An unset field of an answer is one that JSON-RPC leaves out or answers as `null`: `price_usd` unset means no price, `rent_lamports` unset means not known.
- An empty `dex` list means every venue, and an empty `mints` list the whole price table. If your code fills the list, check that it is not empty before you send it.
- `fee_payer` on `SwapRequest` is the string form alone, the gasless swap to SOL. The object form, a payer that is not paid back, is JSON-RPC's `swap` only.
- `more`, on `QuoteRequest` and `SwapRequest`, carries a param newer than your copy of the file, under its JSON-RPC name: `{"more":{"<name>":{"whole":1}}}`. A value is one of `text`, `flag`, `whole` and `fraction`, and a call takes at most 8. The rules for a name not listed (top of this file) hold here too.

#### Refusals

A refusal is a gRPC status with JSON-RPC's `error.message` as its text. Its details hold a `QuoteError` with JSON-RPC's `code` and `http_status`, so the refusal tables above apply, and with `reason`, `why`, `retryable`, `retry_after_ms` and `data_json` (`error.data` as JSON text; with `data_cut` true it was too large and is left out). When JSON-RPC sends `Retry-After`, `retry_after_ms` holds that wait and the details also hold a `google.rpc.RetryInfo` with it. The answer's metadata carries `x-request-id`.

| Status | JSON-RPC's HTTP status and code | What to do |
|---|---|---|
| `INVALID_ARGUMENT` | 400 `-32600`, `-32602`, `-32052` | Fix the request: the message names the param. Do not send it again unchanged. |
| `UNAUTHENTICATED` | 401 `-32001` | The key is wrong or revoked, or lacks the QUOTE scope. Fix the key. |
| `PERMISSION_DENIED` | 403 `-32001`, `-32050` | The key's IP allowlist does not hold this address, or the account lacks the quote module. |
| `NOT_FOUND` | 200 `-32051`, `-32054` | No route, or no live pool. Act on `why`. |
| `FAILED_PRECONDITION` | 200 `-32053`, `-32055`, `-32065`, `-32098`, `-32099`, and `-32093` with a final code; 402 `-32002` | Nothing to wait for: act on `code` and `reason` (another amount, account cap or wallet), or stop. `FREE_QUOTES_SPENT`: take a quote plan. |
| `ABORTED` | 400 `-32074`, `-32095`; 200 `-32081` … `-32083`, `-32096`, and `-32093` with any other code; 503 `-32056`, `-32058` … `-32064`, `-32066` … `-32073`, `-32075` … `-32080` | This quote is over. Ask for a new quote and call `Swap` with its `quote_id`. Never send the same `quote_id` again. |
| `UNAVAILABLE` | 503 `-32005`, `-32011`, `-32057`, `-32084` … `-32094`, `-32097` | Wait as told, then send the call again. A `Swap` whose quote is over 30 s old needs a new quote. |
| `RESOURCE_EXHAUSTED` | 429 `-32005` | Over a rate or a concurrency limit. Wait as told, and lower your rate. |
| `DEADLINE_EXCEEDED` | 408, 504 | Not answered in time, by the service or by your client's own deadline. Send the call again once, then stop. A `Swap` whose quote is over 30 s old needs a new quote. |
| `OUT_OF_RANGE` | 413 `-32600` | The request message is too large. Send a smaller one. |
| `UNIMPLEMENTED` | 200 `-32601`; 503 `-32011` whose message ends in `not configured` | This address does not serve the call. Check the name, then stop, also when a wait is given. |
| `INTERNAL` | 500, and any server error not named here | Send the call again once, then write to support with the `x-request-id`. |

The final codes of `-32093` are the ones the rules at the top of this file call final, and `gasless_out_short`, which needs a larger amount or less slippage.

Wait `retry_after_ms` before you send an `UNAVAILABLE` or `RESOURCE_EXHAUSTED` call again, with the backoff of the JSON-RPC recipe where it is unset, for at most 4 tries. On `ABORTED` wait it, where it is set, before you ask for the new quote. If your client retries by a policy of its own, leave `ABORTED` out of it.

#### Check, then sign

The transaction is the one JSON-RPC builds, and the rules of "Signing, sending and confirming" hold: check it before you sign it, and sign it as `user_pubkey` only. Never sign two builds of one swap: a second build is a second swap, so while a signed one can still land, resend its same bytes. The Node.js program below runs the first check, `swapRefusals`; before you sign, run `swapBalanceRefusals` too, as the recipe does.

#### Make a client

Each program quotes 0.01 SOL to USDC and builds the swap for the address in `WALLET`. It signs and sends nothing. The key comes from `CARBIUM_KEY`, and the file from `proto/`, where the first command put it.

Node.js (`npm i @grpc/grpc-js @grpc/proto-loader protobufjs @carbium/sdk`):

```js
// quotes.mjs
import grpc from "@grpc/grpc-js";
import loader from "@grpc/proto-loader";
import protobuf from "protobufjs";
import { swapRefusals } from "@carbium/sdk";

const FILE = "carbium/quotes/v1/quotes.proto";
const def = loader.loadSync(FILE, { includeDirs: ["proto"], keepCase: true, longs: String, bytes: Buffer });
const { CarbonQuotes } = grpc.loadPackageDefinition(def).carbium.quotes.v1;
const client = new CarbonQuotes("services.carbium.sh:2053", grpc.credentials.createSsl());
const meta = new grpc.Metadata();
const key = process.env.CARBIUM_KEY?.trim();
if (/[^!-~]/.test(key ?? "")) throw new Error("CARBIUM_KEY holds a character no key has"); // grpc-js would print the key
if (key) meta.set("x-token", key);
const call = (method, request) => new Promise((resolve, reject) =>
  client[method](request, meta, { deadline: Date.now() + 10_000 }, (e, answer) => (e ? reject(e) : resolve(answer))));

// The QuoteError in a refusal's details, a google.rpc.Status.
const STATUS = protobuf.parse(`syntax = "proto3";
  message Status { int32 code = 1; string message = 2; repeated Any details = 3; }
  message Any { string type_url = 1; bytes value = 2; }`, { keepCase: true }).root.lookupType("Status");
const QuoteError = protobuf.loadSync("proto/" + FILE).lookupType("carbium.quotes.v1.QuoteError");
const quoteError = (e) => {
  const [raw] = e.metadata?.get("grpc-status-details-bin") ?? [];
  const any = raw && STATUS.decode(raw).details.find((d) => d.type_url.endsWith("/carbium.quotes.v1.QuoteError"));
  return any ? QuoteError.toObject(QuoteError.decode(any.value), { longs: String }) : null;
};

try {
  const q = await call("Quote", {
    src_mint: "So11111111111111111111111111111111111111112",
    dst_mint: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
    amount_in: "10000000",
    slippage_bps: 50,
  });
  const s = await call("Swap", { quote_id: q.quote_id, user_pubkey: process.env.WALLET });
  const quote = { srcAmountIn: q.src_amount_in, minAmountOut: q.min_amount_out, inputMint: q.input_mint, outputMint: q.output_mint };
  const why = swapRefusals(s.transaction.toString("base64"), { user: process.env.WALLET, quote });
  console.log("out", q.dest_amount_out, "at least", s.min_amount_out, "transaction", s.transaction.length, "bytes", why.length ? "do not sign: " + why.join("; ") : "check passed");
} catch (e) {
  console.error(grpc.status[e.code] ?? e, e.details ?? "", quoteError(e)); // ABORTED: ask for a new quote
  process.exitCode = 1;
}
client.close();
```

Python (`pip install grpcio grpcio-tools grpcio-status`, in an environment without the `carbium` package, since the generated folder has the same name):

```bash
python -m grpc_tools.protoc -Iproto --python_out=. --grpc_python_out=. carbium/quotes/v1/quotes.proto
```

```python
# quotes.py
import os, sys
import grpc
from grpc_status import rpc_status
from carbium.quotes.v1 import quotes_pb2 as pb, quotes_pb2_grpc as rpc

client = rpc.CarbonQuotesStub(grpc.secure_channel("services.carbium.sh:2053", grpc.ssl_channel_credentials()))
key = os.environ.get("CARBIUM_KEY")
meta = (("x-token", key),) if key else ()

try:
    q = client.Quote(pb.QuoteRequest(
        src_mint="So11111111111111111111111111111111111111112",
        dst_mint="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
        amount_in=10_000_000,
        slippage_bps=50,
    ), metadata=meta, timeout=10)
    s = client.Swap(pb.SwapRequest(quote_id=q.quote_id, user_pubkey=os.environ["WALLET"]), metadata=meta, timeout=10)
    print("out", q.dest_amount_out, "at least", s.min_amount_out, "transaction", len(s.transaction), "bytes")
except grpc.RpcError as e:
    print(e.code().name, e.details(), file=sys.stderr)  # ABORTED: ask for a new quote
    status = rpc_status.from_call(e)
    for detail in status.details if status else ():
        refusal = pb.QuoteError()
        if detail.Unpack(refusal):
            print(refusal.code, refusal.http_status, refusal.reason, refusal.why, refusal.retry_after_ms, file=sys.stderr)
    sys.exit(1)
```

Go (with `protoc` installed):

```bash
go mod init example
go install google.golang.org/protobuf/cmd/protoc-gen-go@latest
go install google.golang.org/grpc/cmd/protoc-gen-go-grpc@latest
MAP=module=example,Mcarbium/quotes/v1/quotes.proto=example/quotes
protoc -Iproto --go_out=. --go_opt=$MAP --go-grpc_out=. --go-grpc_opt=$MAP carbium/quotes/v1/quotes.proto
go mod tidy   # once main.go is there
```

```go
// main.go
package main

import (
	"context"
	"fmt"
	"os"
	"time"

	"google.golang.org/grpc"
	"google.golang.org/grpc/credentials"
	"google.golang.org/grpc/metadata"
	"google.golang.org/grpc/status"
	"google.golang.org/protobuf/proto"

	pb "example/quotes"
)

func main() {
	conn, err := grpc.NewClient("services.carbium.sh:2053", grpc.WithTransportCredentials(credentials.NewTLS(nil)))
	if err != nil {
		stop(err)
	}
	defer conn.Close()
	client := pb.NewCarbonQuotesClient(conn)
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if key := os.Getenv("CARBIUM_KEY"); key != "" {
		ctx = metadata.AppendToOutgoingContext(ctx, "x-token", key)
	}

	q, err := client.Quote(ctx, &pb.QuoteRequest{
		SrcMint:     "So11111111111111111111111111111111111111112",
		DstMint:     "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
		AmountIn:    10_000_000,
		SlippageBps: proto.Uint32(50),
	})
	if err != nil {
		stop(err)
	}
	s, err := client.Swap(ctx, &pb.SwapRequest{QuoteId: q.GetQuoteId(), UserPubkey: os.Getenv("WALLET")})
	if err != nil {
		stop(err)
	}
	fmt.Println("out", q.DestAmountOut, "at least", s.MinAmountOut, "transaction", len(s.Transaction), "bytes")
}

func stop(err error) {
	st := status.Convert(err)
	fmt.Fprintln(os.Stderr, st.Code(), st.Message()) // Aborted: ask for a new quote
	for _, d := range st.Details() {
		if e, ok := d.(*pb.QuoteError); ok {
			fmt.Fprintln(os.Stderr, e.Code, e.HttpStatus, e.Reason, e.Why, e.GetRetryAfterMs())
		}
	}
	os.Exit(1)
}
```
