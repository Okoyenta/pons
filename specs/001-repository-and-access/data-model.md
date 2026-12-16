# Data model: Repository and Access

pons stores no data here. These are the things the files and settings describe.

## Target

What a run is started for. The name is also the GitHub environment.

| Target | Inventory file | Expected roles | Queue | Branches | Approval | `SOPS_AGE_KEY` |
|---|---|---|---|---|---|---|
| `staging` | `prod.oci.yml` | `app`, `workers` | `servers-prod` | `main` | no | staging's |
| `prod` | `prod.oci.yml` | `app`, `workers` | `servers-prod` | `main` | owner | prod's |
| `shared` | `prod.oci.yml` | `app`, `workers` | `servers-prod` | `main` | owner | shared's |
| `uat` | `uat.oci.yml` | `uat` | `servers-uat` | any | no | none |
| `dev` | `dev.oci.yml` | `dev` | `servers-dev` | `main` | no | dev's |

Rules: an unknown target is refused. A target's expected roles are a minimum, not a full list.

## Credential set

| Field | Production | uat and dev |
|---|---|---|
| Cloud identity | `pons` | `pons-uat-dev` |
| Login key | `pons-ci` | `pons-ci-uat-dev` |
| Access token | `pons-access-ci`, prod vault | `pons-access-ci`, uat or dev vault |
| Held by | `staging`, `prod`, `shared` | `uat`, `dev` |

Stored names in every environment: `OCI_USER_OCID`, `OCI_FINGERPRINT`, `OCI_TENANCY_OCID`, `OCI_REGION`,
`OCI_PRIVATE_KEY`, `SSH_PRIVATE_KEY`. The access token is never stored; it is read at run time.

## Server (read from the cloud, never written)

| Field | Source |
|---|---|
| Name | display name, for example `prod-app` |
| Groups | `env_<env>` and `role_<role>`, from tags |
| Address | `ssh-<role>.appliedintelligent.com` |
| User | `ubuntu` |

Included only when `managed_by` is `terra` and the server is running.

## Terra values (committed, not secret)

Compartment ids for prod, uat and dev (in the inventory files) and vault ids for the same three (in
`group_vars/all.yml`), copied by pull request from terra's bootstrap outputs `compartment_ids` and
`vault_ids`.

## Encryption key

| Key | Private half | Public half |
|---|---|---|
| `staging`, `prod`, `shared`, `dev` | that GitHub environment, as `SOPS_AGE_KEY` | `.sops.yaml` |
| recovery | offline with the owner only | `.sops.yaml`, in every rule |

Rules: five different keys, all post-quantum (`age1pq1…`). Life: created by the owner, proved, used; replaced when lost or exposed. After
an exposure, every secret it could open is replaced too.

## Secrets file

`secrets/<staging|prod|shared|dev>.sops.yaml`. None exists at the end of this work. Valid only when every
value is encrypted and the recipients are exactly its environment's key and the recovery key.
