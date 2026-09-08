# efoy connectors authenticate with a truAuth API key acting as the key owner

The first real connector (efoy invoicing) authenticates server-to-server with a truAuth **API key** that truAuth treats as the key owner's user credential (`enableSessionForAPIKeys`), sent as `X-Api-Key` on every dispatch request. efoy's middleware forwards it to truAuth's `get-session` and pins tenancy to the key owner's business. Because every connector today is inside the truwrk ecosystem, the connector uses the **same** truAuth API key that authenticates its org to in@ — one key, one identity. A connector outside the ecosystem could instead carry its own distinct credential.

Status: accepted

Considered Options:
- Forward a stored user session cookie — works today but expires and needs manual renewal; rejected as operationally fragile.
- Mint a service credential per connector — heavier than needed; a truAuth API key already provides identity, expiry, and revocation.

Consequences:
- The connector's identity is the key owner: any invoice dispatched through it lands in the key owner's organization. Provision the key to the correct business's owner.
- The `api_key` field on a connector is now a truAuth key (a user credential), not a generic shared secret. Treat it like a password; store securely and never log it.
- efoy's REST auth now accepts either a session cookie or `X-Api-Key`; our dispatch sends the latter.
- The connector-management API never reveals the full key back to a browser: `connector_payload` returns a masked form (last four characters). The full key lives only in the server-side connector record and is presented by the dispatch worker via `X-Api-Key` at delivery. Matches truAuth's "shown once / never revealed" posture.
