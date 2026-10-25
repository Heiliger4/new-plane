# Postman collection

`Eaglelion-API.postman_collection.json` has every backend endpoint (generated from the Django URL configuration),
grouped by area, and `Eaglelion-Local.postman_environment.json` the variables it uses. No secrets are stored in either.

1. Import both files into Postman (v11+) and select the **Eaglelion Local** environment.
2. Set `email` and `password` (for the app API) and/or `apiKey` (for the **Public API v1** folder: Profile settings >
   API tokens).
3. Run **Getting started** in order: CSRF token, sign in, two-factor (only if an admin requires it for you), who am I.
   Postman keeps the session cookie.
4. Fill the path variables you need (`workspaceSlug`, `projectId`, `issueId`, ...) in the environment.

Creating an account (Authentication folder): `POST /auth/sign-up/send-code/` emails the address a 6-digit code,
`POST /auth/sign-up/verify-code/` exchanges it for a token, and `POST /auth/sign-up/` takes `email`, `password` and
`verification_token`. Sign-in and these steps answer the same way whether or not an address has an account.

Encrypted responses: run **Getting started > 6. Create a response encryption key** (it stores the key in the
environment), then set `encryptResponses` to `true`. The collection decrypts responses automatically (Visualize tab and
console) and fails its test if a response was tampered with. Details: `security/guides/api-response-encryption.md`.

Regenerate after API changes (a test fails when it's out of date):

    cd apps/api && python manage.py export_postman_collection --out ../../docs/api/postman
