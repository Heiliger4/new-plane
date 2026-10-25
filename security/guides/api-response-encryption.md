# Encrypted API responses (`X-Encrypt-Response`)

An optional extra layer for API clients: when a signed-in client sends `X-Encrypt-Response: true`, JSON responses
(including error responses) come back encrypted with AES-256-GCM under a key only that client and the server know.
Without the header (or with `false`) every response is exactly as before.

**HTTPS stays mandatory.** This protects response bodies from things that can see decrypted HTTPS traffic between
the server and the client — TLS-terminating proxies, debugging tools, logs of intermediaries, response caches — and
binds each response to the key it was encrypted for. It does not replace TLS, and it does not hide headers, status
codes, URLs or response sizes.

## Key model

The web, admin and public apps are browser apps talking to the API over HTTPS with session cookies; a browser app
can't keep a decryption key secret (anything in public JavaScript is public), so they don't use this. It is meant
for API clients that can hold a secret: Postman, scripts, integrations.

- Each person provisions their own keys. A key is a random 256-bit AES key, **shown once**, when it is created.
- The server stores keys encrypted at rest with its data key ring (`DATA_ENCRYPTION_KEYS`), never in plain text.
- Keys are never sent in a request. Requests name a key by its public id (`X-Encryption-Key-Id`), or use the
  newest one.
- Up to 5 active keys per person; revoked keys are never used again. Creating and revoking keys is recorded in the
  workspace activity log.

| Endpoint                                                              | Purpose                                                                       |
| --------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| `POST /api/users/me/response-encryption-keys/` `{"label": "postman"}` | Create a key. Returns `key_id` and `key` (base64; the only time it is shown). |
| `GET /api/users/me/response-encryption-keys/`                         | List your keys (ids, labels, dates; never the key).                           |
| `DELETE /api/users/me/response-encryption-keys/<key_id>/`             | Revoke a key.                                                                 |

These endpoints accept a browser session or an API key (`X-Api-Key`), and always answer in plain JSON.

## Request headers

| Header                | Values                                                                                                       |
| --------------------- | ------------------------------------------------------------------------------------------------------------ |
| `X-Encrypt-Response`  | `true` to encrypt, `false` (or absent) for plain JSON. Anything else: `400 INVALID_ENCRYPT_RESPONSE_HEADER`. |
| `X-Encryption-Key-Id` | Optional: which of your keys to use (`rek_` + 32 hex). Default: your newest active key.                      |

All checks happen **before** the request is processed, so a request that can't be encrypted changes nothing:

| Situation                               | Response (plain JSON)                    |
| --------------------------------------- | ---------------------------------------- |
| Header value isn't `true`/`false`       | `400 INVALID_ENCRYPT_RESPONSE_HEADER`    |
| Not signed in / no valid API key        | `401 ENCRYPTION_REQUIRES_AUTHENTICATION` |
| No active key                           | `400 ENCRYPTION_KEY_NOT_PROVISIONED`     |
| Malformed key id                        | `400 INVALID_ENCRYPTION_KEY_ID`          |
| Key unknown, someone else's, or revoked | `400 ENCRYPTION_KEY_UNAVAILABLE`         |

The header never grants access: authentication and authorization run exactly as without it (a `403` is still a
`403`, just encrypted).

## Response format

Encrypted responses keep their status code and carry `X-Response-Encrypted: true`,
`Content-Type: application/vnd.eaglelion.encrypted+json`, `Cache-Control: no-store` and
`Vary: X-Encrypt-Response, X-Encryption-Key-Id`. The body:

```json
{
  "encrypted": true,
  "version": 1,
  "alg": "AES-256-GCM",
  "kid": "rek_3f9a…",
  "nonce": "base64 (12 bytes, random for every response)",
  "ciphertext": "base64",
  "tag": "base64 (16-byte GCM authentication tag)",
  "aad": "eaglelion-response-v1|rek_3f9a…|200",
  "content_type": "application/json"
}
```

- Algorithm: AES-256-GCM, 96-bit random nonce per response, 128-bit tag.
- Associated data (`aad`) binds the format version, key id and HTTP status code: changing any of them, or any
  byte of the ciphertext, nonce or tag, makes decryption fail.
- Encoding: standard base64 with padding.
- Not encrypted (and marked `X-Response-Encrypted: false`): empty responses (`204`, `304`), file downloads,
  streams and anything that isn't JSON.

To decrypt: `AES-256-GCM-decrypt(key, nonce, ciphertext || tag, aad)` → the original JSON bytes.

## Testing in Postman

1. Authenticate Postman: an API key in `X-Api-Key` (Profile settings → API tokens), or a browser session cookie.
2. Send `POST {{base}}/api/users/me/response-encryption-keys/` with body `{"label": "postman"}`. Copy `key` from
   the response into a Postman **environment** variable `responseEncryptionKey` (mark it _secret_), and note `key_id`.
3. On the collection, open **Scripts → Post-response** and paste
   [`postman-decrypt-response.js`](postman-decrypt-response.js) (Postman v11+, it loads `node-forge` via
   `pm.require`).
4. Send any request, e.g. `GET {{base}}/api/v1/users/me/`:
   - without `X-Encrypt-Response`: the normal JSON;
   - with `X-Encrypt-Response: true`: the encrypted envelope in **Body**, the decrypted JSON in **Visualize** and the
     console, and a passing test "response decrypts and is authentic". Edit one character of the stored key and send
     again: the test fails (wrong key); the same happens for any modified response.
   - with `X-Encrypt-Response: maybe`: `400 INVALID_ENCRYPT_RESPONSE_HEADER`.

From a shell: `curl … -H "X-Encrypt-Response: true" | RESPONSE_ENCRYPTION_KEY=… python security/tools/decrypt-api-response.py`.

## Key rotation

- **Client keys:** create a new key (it becomes the default), move clients to it, then revoke the old one. During the
  switch a client can keep using the old key with `X-Encryption-Key-Id`.
- **Server key ring:** put a new key first in `DATA_ENCRYPTION_KEYS`, deploy, run
  `python manage.py rotate_data_encryption` (re-encrypts every stored key and secret), then remove the old key.

## Threat model and limitations

Protects against: response bodies being read by TLS-intercepting middleboxes, proxies or logging that sees decrypted
traffic; responses being altered or replayed under another status or key without detection.

Doesn't protect against: a compromised client (it holds the key); a compromised server; traffic analysis (sizes,
timing, URLs, headers); requests (only responses are encrypted). Anyone who can read your API key can also create a
response key for your account, so protect API keys accordingly.
