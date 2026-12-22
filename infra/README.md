# Feature 14 - Azure configuration walkthrough

These files describe the approved **single-user, disposable learning demo**.
Generating or compiling them creates no Azure resources. Deployment, Entra app
registration, and opening public ingress require separate approval.

## Current deployed access

The existing app was switched to protected public ingress on 2026-12-06:
https://ca-ai-logistics-demo.proudrock-de001ce0.centralindia.azurecontainerapps.io

Azure provisioning succeeded. The live Microsoft login configuration,
single-user allowlist, HTTPS requirement, image and scaling settings were
verified unchanged; the public Web callback is registered. On 2026-12-06 at
03:41 UTC, TLS-verified anonymous requests to the UI and tested APIs returned
401, and `/.auth/login/aad` redirected to Microsoft with the correct client and
callback. Earlier connection failures no longer reproduced; their exact cause
was not established. Logs show successful UI, session and chat requests.
The user subsequently reported successful document upload, three Smart Chat
questions, and retrieval-memory inspection; request logs corroborated the calls.
Independent answer-grounding review and controlled non-owner sign-in denial
remain pending.

**Release closeout (2026-12-06):** Azure reports revision `0000005` Healthy,
but its configured image contains a duplicated `ghcr.io/` prefix. Bicep now
defaults to the tested planner-fix digest
`sha256:b121999202659a1c025b193027a6b5207cfb41a14f6e7e692d04f9a8b3035361`,
published by [CD run 47669117389](https://github.com/Charan1010/ai-logistics-assistant/actions/runs/47669117389).
The manifest is anonymously accessible and its hash matches. Compilation and
the public-preserving what-if passed; the correction has not been applied.
The earlier `7a4214...` digest remains allowed for rollback. These files need
a dedicated review PR. See the [Feature 14 closeout checklist](../docs/feature-14-azure-deployment.md#completion-status-2026-12-06).

The base parameter file intentionally remains internal-only for safe first
deployment. To preserve public access when redeploying this **existing,
auth-verified app**, append `enablePublicIngress=true` to both preview and
deployment commands. Never use that override for a fresh or replacement app.

## 1. What each file does

| File | Purpose |
|---|---|
| [main.bicep](main.bicep) | Creates the resource group at subscription scope, then calls the resource-group module. |
| [modules/app.bicep](modules/app.bicep) | Defines logging, the hosting environment, the container, and required Microsoft sign-in with an owner allowlist. |
| [main.parameters.json](main.parameters.json) | Non-secret example: resource names, region, and internal-only ingress. |
| [bicepconfig.json](bicepconfig.json) | Keeps formatting consistent. |

The subscription is selected by Azure CLI, not hardcoded in the template.
The approved target is **Azure subscription 1**,
`8f3151de-f9e7-4a88-b7d2-946c74dea474`, in **Central India**.

Central India is the selected region for users accessing the demo from India,
not because compute is cheaper: the checked Consumption CPU/memory rates match
East US, while Analytics log ingestion beyond the applicable allowance is
$3.22/GB here versus $2.30/GB in East US. Hosting here does not guarantee
India-only data processing: Groq and other external services have their own
processing locations and terms.

| Azure resource | Name | Why it exists |
|---|---|---|
| Resource group | `rg-ai-logistics-demo` | Groups the demo resources for management and cleanup. |
| Container Apps environment | `cae-ai-logistics-demo` | Provides managed container hosting using the Consumption profile. |
| Container App | `ca-ai-logistics-demo` | Runs the exact tested GHCR image; no rebuild or ACR needed. |
| Log Analytics | `log-ai-logistics-demo` | Stores console/system logs with 30-day retention. |
| Auth configuration | Container App child named `current` | Requires Entra login and restricts access to the configured user's object ID. |

There is no separate VM, durable disk, database service, Key Vault, or Application
Insights resource in this first version. Secrets are secure deployment
parameters stored as Container Apps secrets, not ordinary environment values.
Only the Groq secret is passed to the application via `secretRef`.

The Container App declares a system-assigned managed identity, created only
when the template is deployed. It has no role assignments in this demo and
does not replace the separate Entra app registration used for browser sign-in.

## 2. CPU, RAM, and storage are different

- **1 vCPU** runs Python, document processing, embeddings, and searches.
- **2 GiB RAM** holds FastAPI, the loaded embedding model, Chroma working data,
  and chat sessions. The image's embedding-only test peaked at 909.3 MiB;
  this is provisional sizing, not a full-app capacity guarantee.
- **4 GiB temporary storage per replica** is the platform allowance at 1 vCPU.
  It is separate from RAM and needs no Azure Storage account. Chroma writes to
  `/app/data/chroma` here because the image uses `WORKDIR /app` and the app uses
  `./data/chroma`. Uploads and downloaded model weights also consume temporary space.
- **No durable storage**: container filesystem writes disappear when the
  container stops/restarts/is replaced. Chat sessions disappear on Python restart.
  Scaling to zero can lose all temporary demo data.

Only synthetic, disposable documents belong in this deployment. One replica
does not make data persistent. In single-revision mode, a replacement revision
may temporarily coexist with the old one during rollout; do not depend on local
state for continuity or cross-request correctness during deployment.

The scale rule permits 0-1 replicas and uses an HTTP concurrency target of 10.
This target is a scaling signal, **not a rate limit or a guarantee of 10 concurrent
requests**. Excess load can still queue or overwhelm the one instance.

The scale-down cooldown is explicitly **7200 seconds (2 hours)**. The first
Azure image download took more than five minutes; the default 300-second
cooldown allowed scale-down before startup finished. The longer cooldown gives
this image time to start while preserving a zero-replica minimum. It is not a
startup-probe timeout, does not speed up image downloads, and is not a guarantee
against arbitrarily slow starts. The two-hour setting keeps the demo warm longer
between visits. Compared with the previous 15-minute setting, it can add up to
105 minutes of runtime per idle cycle (about $0.189 at the illustrative active
compute rate, before grants). Actual billing depends on usage and applicable
rates. A smaller image remains a future optimization.

With minimum zero, the cooldown applies after the scaling trigger becomes
inactive; it is not a fixed two-hour lifetime from startup. Requests and
background polling can postpone scale-down. The UI's Admin view polls metrics
every five seconds while auto-refresh is active, so leaving it open can keep
the app busy.

After scale-down, the next request can trigger a new replica. On 2026-12-06,
a wake-up required a 342.43-second image pull plus application startup. A later
start may be faster if layers are cached, but cache reuse is not guaranteed.
The initial request can time out while activation continues. Models may also
need downloading/loading again on first use. Temporary documents/indexes and
in-memory conversations are not preserved by scale-to-zero.

For a responsive interview/demo window, a minimum of one avoids idle
scale-to-zero at the cost of ongoing replica billing. It does not prevent
restarts, provide durable storage, or make a single replica highly available.
The deployed minimum remains zero; changing it is a separate decision.

## 3. Compile locally (safe now)

From the application repository in PowerShell:

```powershell
az bicep version
# If missing: az bicep install
az bicep build --file .\infra\main.bicep --stdout > $null
if ($LASTEXITCODE -ne 0) { throw "Bicep compilation failed" }
```

Compilation checks syntax/types. It does not verify permissions, actual regional
capacity, image accessibility, Entra settings, or successful browser login.
No application code or Dockerfile changes are needed.
The resource-group declaration uses the provider-supported `2024-03-01` API
because the installed Bicep compiler lacks types for `2026-06-01`. Container Apps
and logging use the discovered GA versions with compiler type coverage.

## 4. Prerequisites before deployment (not performed by these files)

1. Verify the target with `az account show --query "{Name:name,ID:id}" -o table`.
   Do not continue in a different subscription without approving a changed plan.
2. Confirm registered providers `Microsoft.App` and
   `Microsoft.OperationalInsights`. Recheck quota, policies, and permission to
   deploy at subscription scope and create resources in the group.
3. Verify the pinned GHCR digest is anonymously pullable from a clean environment.
   The coordination check verified anonymous access to the exact manifest on
   2026-11-30. Azure-side layer download/startup is still a deployment check.
   A public GitHub repository does not prove its GHCR package is public.
   If private, use a minimally scoped GitHub credential with package read access.
   Supply **both** `ghcrUsername` and secure `ghcrPullToken`; otherwise leave both
   empty. Never change package visibility without a separate decision.
4. In Microsoft Entra ID, create a **single-tenant app registration** in the same
   tenant as the subscription, only after identity-setup approval. Record its
   application/client ID. If directory permissions deny this, stop and request
   an administrator's help; do not disable authentication.
5. Configure its Web authentication platform for Container Apps following the
   [official Entra setup guide](https://learn.microsoft.com/azure/container-apps/authentication-entra).
   The exact Web redirect URI is obtained from the internal deployment output
   in the next section. Enable the ID-token option required by that guide.
   Create a client secret, keep its **value** private, and record its expiry for
   rotation. These Bicep files do not create or rotate Entra credentials.
6. Obtain your user object ID in this tenant:
   `az ad signed-in-user show --query id -o tsv`.
   This is **not** the app registration's object ID, client ID, or email address.
   The `ownerObjectId` parameter permits this one user, not the whole tenant.
7. Have a valid Groq API key available privately. The template explicitly selects
   Groq text generation and leaves embedding offline mode disabled so TLS is
   verified. Local Ollama vision and voice workflows are outside this demo's
   acceptance scope; they are not made cloud-ready by this template.

## 5. Deploy internally first (requires separate deployment approval)

**Do not run deployment commands merely because scaffolding was approved.**
They create billable Azure resources, even with internal ingress.

The default is `enablePublicIngress=false`. Azure creates the container first
and then its authentication child resource. Keeping external ingress off avoids
exposing an unauthenticated public app during initial setup. Internal ingress
means reachable only within the Container Apps environment; do not put unrelated,
untrusted workloads into this demo environment.

After approval, use interactive Azure CLI from PowerShell. Required parameters
omitted from the example are prompted for; secret parameters use hidden input.
Do not supply keys as literal command arguments, paste them into this document,
save them in the tracked JSON, or enable CLI debug logging. Never commit a
secret-bearing parameter file. If the terminal cannot prompt, stop and arrange
an approved secret-management method instead.

For the approved unattended setup, the coordinator instead generated a
Git-ignored parameter file under the active onboarding session's `private`
directory, with Windows file permissions restricted to the current account.
It contains the real Entra credential and the approved existing local Groq key.
It is **not encrypted**: administrators and processes running as that Windows
account can access it. Never display it, attach it to chat, or copy it into
tracked files. Reuse it for retries rather than generating another credential.

Pass that file as a second parameter file after the non-secret example:
`--parameters .\infra\main.parameters.json "@$privateParametersPath"`.
Set `$privateParametersPath` to the existing private file's path, not its
contents. This avoids putting keys in command arguments and avoids unattended
prompting. Keep debug logging disabled. The credential's expiry is recorded in
the ignored session context; rotate it and redeploy the native secret before
expiry. The callback URL must still be configured after the internal bootstrap;
creating the registration alone does not make browser sign-in ready.

```powershell
# Read-only preview; prompts for required IDs and secrets.
az deployment sub what-if --location centralindia --name ai-logistics-demo `
  --template-file .\infra\main.bicep --parameters .\infra\main.parameters.json
if ($LASTEXITCODE -ne 0) { throw "Preview failed; do not deploy" }

# Run ONLY after reviewing the preview and approving resource creation.
az deployment sub create --location centralindia --name ai-logistics-demo `
  --template-file .\infra\main.bicep --parameters .\infra\main.parameters.json
if ($LASTEXITCODE -ne 0) { throw "Deployment failed; do not enable public ingress" }
```

For private GHCR, supply the non-secret `ghcrUsername` and arrange a hidden prompt
for `ghcrPullToken` (its default is empty, so it is not normally prompted).
Do not proceed with private GHCR until secure credential input is configured.

Read only the non-secret outputs:

```powershell
az deployment sub show --name ai-logistics-demo --query properties.outputs -o json
```

Use `entraRedirectUri` as the exact Entra **Web** redirect URI. The internal app
URL is not intended to work from your laptop/browser yet. Startup/readiness
probes reach the application port directly, without excluding `/api/health`
from public authentication.

## 6. Verify authentication, then approve external access

Before changing ingress, inspect the `current` auth resource using the Portal
or ARM API. Verify all of these:

- Platform authentication and the Microsoft provider are enabled.
- Unauthenticated requests redirect to login, not `AllowAnonymous`.
- HTTPS is required.
- Issuer identifies the subscription tenant; client ID matches the registration.
- Allowed audiences match the client ID.
- `defaultAuthorizationPolicy.allowedPrincipals.identities` contains only your
  tenant user object ID.
- The client-secret reference exists, and the Entra Web redirect URI matches
  the generated output.

Do not enable external ingress if any check is unresolved. After explicit
external-access approval, redeploy the **same template and same identity/secret
values** with `--parameters enablePublicIngress=true` appended to the command.
The existing authentication resource remains enabled while ingress changes.
Never use this flag on the first deployment, on a replacement/deleted app, or
while simultaneously changing authentication; bootstrap internally again.
Re-read the redirect URI output after the ingress change and verify Entra still
matches it before testing sign-in.

Test immediately:

1. An anonymous request must not return the UI (the verified response is 401).
   Open `/.auth/login/aad` to start the Microsoft sign-in redirect.
2. Anonymous API calls, including upload/search, must not return application data.
3. Your account must sign in successfully and load the UI.
4. A different account must be denied access; successful login alone is not enough.
5. Upload a synthetic policy, search it, and ask a grounded question.
6. Inspect container logs and actual memory; revise sizing if necessary.

If unauthorized access is observed, immediately disable external ingress and
investigate. Do not weaken authentication to make a smoke test pass. Native
Entra authentication also has platform-owned login/callback paths; do not
mistake those for unprotected application APIs.

## 7. Costs and cleanup

### Manual release and recovery

Publishing to GHCR does not update Azure. For each manual release, verify the
publication checks and manifest digest, update the Bicep allowlist/default,
then compile and preview. After approval, deploy with the existing private
parameters and `enablePublicIngress=true` to preserve protected public access.
Never insert secrets into a PR or use a mutable tag as proof of image identity.

Verify the live image, latest ready revision, health, traffic, scale, and auth
policy after rollout. In single-revision mode Azure keeps the old revision
until the replacement is ready. Do not disable authentication or manually stop
the healthy revision to force a failed rollout.

If the new release is unusable, preview and approve redeployment of the prior
tested image with this additional parameter:

```powershell
containerImage=ghcr.io/charan1010/ai-logistics-assistant@sha256:7a4214ec0da606760f156d9b8deea3ef7917906a0f1891ae92fa20d03f4265b9
```

Use the same template, private parameters, and public-access override; retain
the owner allowlist and scale settings. This restores the older code, including
its known planner limitation, not lost uploads or conversations. Verify browser
access and application behavior after recovery. A controlled recovery drill
has not yet been completed; this is a procedure, not a claim that it passed.

### Cost and cleanup notes

Illustrative Central India compute: 1 vCPU + 2 GiB costs $0.108 per active hour before
grants at the rates checked during planning. At 2 active hours/day for 30 days,
that is $6.48 gross or $1.08 after unused CPU/memory grants. Assumes zero replicas
for the rest of the time. Cold starts and scale-down delays count toward usage.

Analytics log ingestion is $3.22/GB beyond the applicable 5 GB allowance.
These are not total-bill guarantees. Model API calls, networking, excess requests,
extended log retention, taxes and other usage are separate. Configure budget
alerts before deployment; alerts do not impose a spending cap.

When finished, review the contents of `rg-ai-logistics-demo` in the Portal and
explicitly approve deleting that resource group. This deletes the app and logs.
The Entra app registration and any GitHub credential exist outside the group:
remove/revoke them separately if dedicated to this demo. Do not delete shared
identity resources or credentials.

See [Feature 14](../docs/feature-14-azure-deployment.md) for the full lesson.
