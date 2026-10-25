# Terraform (reserved)

Terraform for cloud infrastructure (networks, databases, object storage, DNS). One folder per environment,
shared modules under `modules/`. State lives in a remote backend, never in this repository, and so do secrets.
