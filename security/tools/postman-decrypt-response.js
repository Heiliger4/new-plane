// Postman "Post-response" script: decrypts responses sent with X-Encrypt-Response: true.
// Put it on the collection (Scripts > Post-response) and store your key in the environment variable
// `responseEncryptionKey` (the base64 key from POST /api/users/me/response-encryption-keys/, shown once).
// Needs Postman v11+ (pm.require with npm packages).
const forge = pm.require("npm:node-forge@1.3.1");

if (pm.response.headers.get("X-Response-Encrypted") === "true") {
  const envelope = pm.response.json();
  const keyB64 = pm.environment.get("responseEncryptionKey");
  pm.test("a response key is configured", () => pm.expect(keyB64, "set responseEncryptionKey").to.be.a("string"));

  // Node-forge's API: the IV (the response nonce) is passed to decipher.start below
  // nosemgrep: javascript.node-crypto.security.create-de-cipher-no-iv.create-de-cipher-no-iv
  const decipher = forge.cipher.createDecipher("AES-GCM", forge.util.decode64(keyB64));
  decipher.start({
    iv: forge.util.decode64(envelope.nonce),
    additionalData: envelope.aad,
    tagLength: 128,
    tag: forge.util.createBuffer(forge.util.decode64(envelope.tag)),
  });
  decipher.update(forge.util.createBuffer(forge.util.decode64(envelope.ciphertext)));
  const authentic = decipher.finish();

  pm.test("response decrypts and is authentic (not tampered with)", () => pm.expect(authentic).to.equal(true));
  if (authentic) {
    const body = JSON.parse(forge.util.decodeUtf8(decipher.output.getBytes()));
    pm.environment.set("lastDecryptedResponse", JSON.stringify(body));
    console.log("Decrypted response:", body);
    // Show it in the Visualize tab
    pm.visualizer.set("<pre>{{json}}</pre>", { json: JSON.stringify(body, null, 2) });
  }
}
