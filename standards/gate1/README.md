# Gate 1 public trust anchor

`Artem.ed25519.pub.pem` in this directory is the only accepted pin. It must contain Artem's Ed25519 SubjectPublicKeyInfo PEM, supplied by Artem through the operator channel and reviewed before installation. It is intentionally absent until that happens; project writes fail closed. Do not install a fixture key.

Artem keeps the private key on an operator-controlled machine that agents cannot access. Export **only the public key** on that machine:

```bash
openssl pkey -in /operator/private/gate1-ed25519.pem -pubout -out Artem.ed25519.pub.pem
```

Install or rotate the pin through reviewed changes to the trusted AGR checkout, not in an agent's job or env configuration. Deploy the reviewed verifier and pin together from a location agents cannot modify. This is a tool guard, not a defence against rewriting the verifier or its trust anchor in an untrusted checkout. Rotation invalidates signatures made with the former key. See [the signing procedure](../../docs/procedure/gate1-tool-stop.md).
