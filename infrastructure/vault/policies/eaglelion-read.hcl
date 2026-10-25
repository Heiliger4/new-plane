# Applications and CI: read Eaglelion's settings, nothing else.
path "secret/data/eaglelion/*" {
  capabilities = ["read"]
}
path "secret/metadata/eaglelion/*" {
  capabilities = ["read", "list"]
}
