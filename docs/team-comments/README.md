# Private comments on a shared selection

**Design decision for [issue 18](https://github.com/DeepanshuMishraa/bloodmail/issues/18), not a shipping service.** Share an immutable copy of reviewed content with named people. A discussion is neither a mailbox nor a live subscription to a conversation. No hosting, sign-in or upload is enabled by this proposal.

Open [the interactive study](preview.html) from a checkout. Everything is synthetic and stays in memory. Share as Alex, switch to an invited account, post a note, then switch to an unrelated account. Remove access as Alex and try the same discussion again. The account picker simulates verified identities; it is not authentication.

## What someone sees

1. **Reader → Share selection.** Show which mailbox is sharing. No message, file or person is preselected. Select individual messages and then individual files. Show sender, timestamp, the complete plain-text excerpt, and file names and sizes. Skip drafts, raw headers, Bcc, provider IDs, remote images and tracking pixels. Resolve quoted text locally; if a clean excerpt cannot be established, require manual selection and review. Never upload hidden quoted history or an entire MIME part as a fallback. For files, review the original bytes, not just a preview; warn that file metadata travels too.
2. **Review.** List the actual recipients by name and full verified address, the owner, the exact selected messages and files, and expiration. Show “Future replies stay private.” No wildcard, domain, group, public link or implicit grant to the original mail participants. Changing the selection, account, recipient identity or file bytes invalidates confirmation. On cancel, nothing leaves the device. A new message, even in the same provider thread, requires a new share.
3. **Private comments.** Keep a lock, the audience and **Post comment** visible. On narrow windows put the discussion below the snapshot; keep the same reading and tab order. Guests see only the snapshot, not a route into the original mailbox. The owner can remove a person or end the entire discussion. Adding people requires a new share; old comments do not follow it.

## Trust boundary

Use a separate, opt-in team service. It needs a verified directory, a transactional access list and private file storage; the anonymous [tracking relay](../../relay/README.md), mail provider, and local MCP listener are not suitable. Operators of this service can read the selected content. Explain that before enabling it. Do not claim end-to-end encryption.

| Boundary | Decision |
| --- | --- |
| Identity | Authenticate with the team's configured OIDC issuer and an audience restricted to the team service. Verify issuer, audience, expiry, nonce and signature with an established library. Bind each active mailbox to a separately verified membership. Derive the principal from the server session and immutable `(tenant, issuer, subject, mailbox membership)` tuple. Never authorize by email text, alias, display name, request body, or possession of a URL. |
| Creation | Resolve active, same-tenant directory members, enforce sharing policy, then commit the frozen selection, file references, owner and grants together. Use an account-scoped idempotency key. Staging objects are owner-only and expire after an hour if commit fails. Never give the service a provider token. |
| Storage | Isolate by tenant and discussion. Encrypt records and file objects at rest with managed keys; require TLS. Store only the reviewed fields, invited member IDs, comments, timestamps and expiry. No message content, addresses, access tokens or filenames in logs. No third-party analytics. |
| Authorization | Check active membership, tenant, live discussion, expiration and owner or explicit grant on **every** list, read, attachment byte range, notification, stream event and write. Derive authorship from the session. Check each child belongs to the requested discussion. Return the same unavailable result for unknown, revoked and unauthorized objects, and omit them from lists and counts. No public object URLs; proxy files through the authorized service with `no-store`. |
| Revocation | Serialize grants, posts and removal on the discussion record. Only the owner can remove members or close. Increment the access revision and terminate affected streams. Recheck at delivery, drop older responses on the client, and reject stale operations. Removal blocks subsequent requests, not bytes already received. Losing membership revokes grants; losing the owner closes the discussion. A future account with the same address gets no access. |

## No path back into mail

Keep the snapshot and comments out of `Mail`, `Draft`, thread bodies, full-text indexes and the send queue. The comments panel owns its text buffer, undo stack and focus. Return inserts a line; **Post comment** or its scoped modifier shortcut only calls the discussion service. Never let the event fall through to Send. Reply, Reply All and Forward start from the owner’s original [mail record](../../src/mail/compose.blood), not the rendered reader or its selection. Guests cannot send as the owner. Exclude discussions from exports, quoted history, provider drafts, AI prompts and MCP tools. Notifications are generic and open only after reauthorization.

## Offline and deletion

Do not put shared data or unsent notes in the offline mail cache. Keep it in memory only, with `no-store` responses, a maximum 60-second online lease and immediate clearing on loss of connectivity, lock, account switch, sign-out or denial. Cancel reads, close file viewers and discard unsent comments; never queue posts for retry. Reconnect requires fresh authorization. The owner’s original mail remains unchanged. People can keep screenshots, copies or downloaded files; revocation cannot recall them.

Expire 30 days after creation, not last activity. Removing a member keeps prior comments for remaining members until expiry. Closing or expiring denies access immediately; purge primary content, files and grants within 24 hours. Keep revocation tombstones across restores and age out isolated encrypted backups within 30 days. Retain only content-free audit events (actor ID, action, opaque discussion ID and time) for 30 days. Deleting the original mail does not silently delete or extend a share; show **End sharing** separately.

## Validation

Run `node --test docs/team-comments/policy.test.mjs`. The in-memory reference model exercises the snapshot boundary, comment separation, positive and negative access, expiry and revocation. It takes already authenticated principal IDs and a trusted clock. It does **not** implement a network boundary.

Before production, repeat with two real test tenants, an invited identity, an uninvited colleague, a removed identity, and a second mailbox of the same person. Exercise file ranges, list counts, concurrent post/removal, delayed responses after account switch, offline reconnect and backup restore. With a unique marker in a comment, inspect the actual serialized reply, reply-all, forward, saved draft, AI and MCP payloads: none may contain the marker. Check a new inbound message and attachment never appear in an earlier share.
