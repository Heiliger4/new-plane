# HashiCorp Vault server for Eaglelion (single node). Secrets are stored encrypted on disk with Vault's integrated
# Raft storage, in a Docker volume, so they survive restarts; Vault starts sealed and is unsealed with its keys
# (infrastructure/vault/scripts/start.py). The port is published on 127.0.0.1 only (compose.yml).
ui            = true
disable_mlock = true # recommended with Raft storage; the container doesn't swap
api_addr      = "http://127.0.0.1:18200" # the published port (compose.yml)
cluster_addr  = "http://127.0.0.1:8201"

storage "raft" {
  path    = "/vault/file" # the image prepares this folder for its vault user
  node_id = "eaglelion-vault-1"
}

# Plain HTTP inside the container only: reachable from this machine alone. Any shared or production Vault must
# terminate TLS here (tls_cert_file / tls_key_file) or in front of it.
listener "tcp" {
  address     = "0.0.0.0:8200"
  tls_disable = true
}
