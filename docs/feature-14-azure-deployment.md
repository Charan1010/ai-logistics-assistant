# Feature 14: First Azure Deployment

**Cloud deployment extension - after Feature 13: GHCR image publishing**

Run the AI Logistics Assistant on Azure Container Apps and verify it through
an HTTPS website address. This is a protected learning demo, not yet a
multi-user production service.

**Status:** protected demo deployed; final acceptance and infrastructure PR
closeout pending. The steps below remain the repeatable deployment lesson,
not instructions to create a second environment.

## Completion Status (2026-12-06)

- Public HTTPS access with owner-only Microsoft sign-in is deployed in Central
  India. Scale remains 0-1 with a 7200-second cooldown and 1 vCPU / 2 GiB.
- Anonymous UI/API rejection and the Microsoft login redirect were verified.
  The user reported successful document upload, three Smart Chat questions,
  and retrieval-memory inspection; successful request logs corroborated the
  activity, not independent review of answer grounding.
- The latest read-only Azure check reports revision `0000005` Healthy, with
  one replica and 100% traffic. However, its configured image still reads
  `ghcr.io/ghcr.io/charan1010/ai-logistics-assistant:sha-2b4a3ee`.
  Reconcile that duplicated registry prefix and verify the running release
  against the intended published digest before final sign-off. Health alone
  does not establish image identity or Planner correctness.
- Bicep now defaults to the tested planner-fix image digest
  `sha256:b121999202659a1c025b193027a6b5207cfb41a14f6e7e692d04f9a8b3035361`.
  GHCR anonymous manifest access and the manifest hash were verified. The
  earlier `7a4214...` release remains explicitly allowed for rollback.
- Bicep compilation and the public-preserving deployment preview passed.
  The preview changes the image and shows provider defaults/array ordering;
  it creates no new resources. Applying it still requires deployment approval.
- The infrastructure and documentation are being prepared on
  `feature/azure-container-apps`; PR creation/merge is still pending. The merged planner fix
  [PR #18](https://github.com/Charan1010/ai-logistics-assistant/pull/18) contains
  the client fix and tests, not the Azure infrastructure.

**Closeout before marking the whole feature complete:**

1. Reconcile live image configuration with the intended tested release and IaC;
   verify Planner after the release and record the exact deployed image.
2. Complete controlled non-owner access denial and restart/data-loss checks,
   and test the documented recovery procedure using disposable data.
3. Review a separate Feature 14 infrastructure/docs PR: include `infra/`, related
   ignore rules, and these deployment notes. Keep credentials and private
   deployment/session files out of Git; exclude unrelated workflow edits.
4. Validate Bicep and the PR's scoped changes, then obtain review and merge.

Storage design can proceed while closing these items, but do not label Feature
14 fully complete or mix storage implementation into its closeout PR.

## What You'll Build

| Artifact | What it does |
|---|---|
| Azure Container App | Runs the existing application image |
| Container Apps environment | Provides the hosting boundary and networking configuration |
| Resource group | Groups this demo's Azure resources for management and cleanup |
| Bicep infrastructure files | Describe the approved resources so setup is repeatable |
| Secret and access configuration | Supplies the Groq key and protects app features |
| Deployment notes | Record the image digest, URL, validation results, costs, and recovery steps |

No new AI capability is required. Text chat and document retrieval move from
local execution to cloud hosting. Vision, shared databases, and automated Azure
releases remain separate work.

## Connection to Earlier Features

| Earlier feature | What we reuse |
|---|---|
| Conversation memory | Existing session behavior, with restart-related data loss acknowledged |
| Document ingestion and retrieval | Embedding model and Chroma search |
| Smart routing | Selection between direct answers, RAG, and hybrid retrieval |
| Production design | Logs and health endpoint |
| Containerization | Existing Docker image and non-root runtime |
| GHCR publishing (Feature 13) | Published image, without rebuilding it differently for Azure |

The roadmap's earlier phase labels are separate from feature numbering.
This lesson implements the first-deployment milestone in
[PRODUCTION_ROADMAP.md](PRODUCTION_ROADMAP.md).

## New Concepts

| Concept | Meaning in this feature |
|---|---|
| Subscription | Azure billing and access boundary |
| Region | Geographical location where resources run |
| Resource group | Named group of related resources; not a server |
| Container Apps | Managed service that starts and runs our container |
| Ingress | Configuration that forwards web requests to our app |
| Replica | One running copy of the app |
| Secret reference | Supplies a protected value to the app without putting it in the image |
| Bicep | Azure infrastructure-as-code language |
| Image digest | Content fingerprint that selects exact image contents |
| Revision | A version of the Container App configuration |

```text
GHCR image -> Azure Container Apps -> Our Python application
                                          |
Browser -------- HTTPS -------------------+
                                          |
                                          +-> Chroma: document retrieval
                                          +-> Groq: answer generation
```

Azure runs our Python code. Groq runs the language model. The embedding model
runs inside our app, so container memory still matters.

## Before You Start

- Use the `ai-logistics-assistant` repository, not a bootcamp starter or solution.
- Have permission to use the intended Azure subscription.
- Confirm the published GHCR image and record its digest.
- Use a valid Groq key stored securely, never pasted into this guide.
- Use only synthetic or explicitly approved demo documents.
- Review existing working-tree changes before creating a feature branch.

Suggested branch when implementation begins: `feature/azure-container-apps`.
Creating this guide does not create that branch or approve commits and pushes.

## Your Task

### Step 1 - Sign in and confirm the subscription

Run these in PowerShell when beginning the lesson:

```powershell
az version
az login
az account list --query "[].{Name:name,Id:id,Default:isDefault}" --output table
```

Choose the authorized subscription. Replace the placeholder before running:

```powershell
az account set --subscription "<approved-subscription-id>"
az account show --query "{Name:name,Id:id}" --output table
```

These commands authenticate and select the target; they do not deploy the app.
Do not publish account details or credentials in deployment notes.

**Checkpoint:** the intended subscription is selected.

### Step 2 - Check the app before creating resources

Inspect the existing [Dockerfile](../Dockerfile), [configuration](../app/config.py),
and [embedding loader](../app/embeddings.py).

- Verify startup and the actual browser UI in the packaged image.
- Check that text generation uses Groq rather than a laptop's Ollama server.
- Test model download/loading in a fresh container; measure memory and startup time.
- Confirm certificate verification is not disabled in cloud configuration.
- Identify the access protection required for sensitive read/write/admin routes.
- Decide how the UI will authenticate without exposing a shared key in JavaScript.
- Keep unsupported vision functionality clearly unavailable.

**Why test the image?** Passing code tests does not guarantee the Docker image
contains everything the app needs. Our image was missing the UI files, so the
server could report healthy without serving the browser page.

To catch this before Azure deployment, [deploy.yml](../.github/workflows/deploy.yml)
builds the image once, starts it on a GitHub runner, and checks that the health
endpoint responds and the expected HTML page is served. Only if these checks
pass does it push that same tested image to GHCR. There is no rebuild.
The health check retries temporary connection failures, including connection
resets during startup, for up to 60 attempts. If the app never becomes healthy
or the HTML check fails, publication stops.

**Check embeddings in the image too.** CI's upload/search tests exercise real
embeddings in the runner's Python environment. The health/UI check above does
not load the model, so it cannot prove embeddings work inside Docker.

Before publishing, the `Verify cold embedding model load` step:

1. Starts a separate, fresh container from the same candidate image, as its
   normal non-root user. No laptop files, API keys, or cache volumes are passed in.
2. Uses an empty Hugging Face cache and online mode. The app's
   `get_embedding_model()` helper downloads and loads `all-MiniLM-L6-v2`.
3. Embeds `Warehouse closes at 6 PM` and requires 384 finite numbers.
4. Prints `cold_load_seconds` (library import, download, and loading),
   `first_encode_seconds`, and `peak_process_rss_mib` in the Actions step log.

A download/loading error, invalid vector, or the step's 10-minute timeout blocks
publication. The test container and its downloaded cache are discarded; this
does not bake model weights into the published image.

Peak process memory is an initial measurement, not the whole app's memory
requirement. FastAPI, Chroma, documents, and concurrent requests need additional
measurement and headroom before choosing an Azure memory limit.

Confirm the publishing workflow passes for the changed commit. These basic
checks do not test browser interactions, AI responses, or retrieval; Step 6
tests those in the deployed Azure application.

**Checkpoint:** required fixes, resource needs, and demo limitations are recorded.
Do not select a memory size solely from an example.

### Step 3 - Review the Azure plan and cost

Prepare the subscription, region, resource group, Container Apps environment,
app configuration, logging destination, and cost estimate.

Start with at most one replica because sessions and tasks are process-local.
Choose whether the minimum is zero or one:

- **Zero:** can stop while idle; the next request may wait for startup.
- **One:** avoids intentionally scaling to zero but still permits restarts and
  replacement. It does not make memory durable.

Include hosting, logs, storage if used, and separate Groq usage. Check current
pricing and quotas. Budget alerts notify; they do not guarantee a spending cap.

**Approval gate 1:** approve the plan before generating infrastructure files
or making the planned deployment-related application changes.

### Step 4 - Prepare the approved infrastructure and access changes

Generate Bicep files under `infra/` in the application repository, after approval.
Exact file names and parameters are chosen with the plan.

Configure:

- The image by digest, not only the mutable `latest` tag.
- HTTPS ingress forwarding to port `8000`.
- Groq settings and an environment-variable reference to the stored secret.
- A lightweight health probe using `/api/health`.
- The approved memory, replica limits, logging, and storage choices.
- Registry pull credentials only if the image actually requires them.

Implement the approved access controls and their tests. Protect sensitive reads
as well as writes. Restrict CORS where needed, but do not treat it as authentication.

Validate Bicep and review Azure's **what-if** preview of resource changes.
Inspect the preview; it is not proof that the app itself will work.

**Checkpoint:** configuration validates, access tests pass, and the preview
contains only the intended resources.

### Step 5 - Approve resource creation and deploy

Present the final subscription, region, resource group, resource changes, and
cost estimate.

**Approval gate 2:** explicitly approve resource creation. Approval to write
Bicep is not approval to deploy it.

Then run the deployment command generated for that approved plan. Azure pulls
the selected GHCR image and starts it. Record the image digest, app revision,
and resulting HTTPS address.

Azure does not read our local [docker-compose.yml](../docker-compose.yml).
Its named Chroma volume, environment file, and host Ollama address do not
automatically transfer to the cloud.

**Checkpoint:** the container starts and an HTTPS address is available.

## Run It and Verify

### Step 6 - Test the deployed application

Use the actual address returned by deployment:

```powershell
$appUrl = "https://<deployed-app-hostname>"
Invoke-RestMethod -Uri "$appUrl/api/health"
```

On this protected deployment an anonymous request returns 401; do not add an
authentication exclusion just to run this command. Through an approved
authenticated request, expect `status: healthy`. This only checks basic responsiveness.

Then verify through the browser and the approved authentication flow:

| Test | Expected result |
|---|---|
| Open the UI | Page and its assets load |
| Call a protected API without authorization | Access is rejected |
| Inspect `/api/status` with authorization | Intended provider/model configuration is reported |
| Ask a general logistics question | A real Groq answer returns |
| Upload a small synthetic warehouse policy | Ingestion completes |
| Search for a fact in that policy | Matching source text is returned |
| Ask Smart Chat about the policy | Routing, retrieved sources, and answer agree with the document |
| Inspect logs | Startup and request outcomes are visible without exposing secrets |
| Perform an agreed controlled restart | Data behavior matches the accepted limitations |

The existing CI evaluation has a broken retrieval adapter and does not load
test documents. A green evaluation is not a substitute for these live checks.
Repairing that evaluation remains Feature 15, now deferred until after durable
storage and still required before automatic Azure releases.

## Storage and Memory in This Feature

| Data | First-demo behavior |
|---|---|
| Conversations and task state | In RAM; lost on process restart |
| Original uploaded documents | Temporary files under `/app/data/uploads`; no Blob Storage archive |
| Chroma chunks and vectors | Local files under `/app/data/chroma`; no durable volume mounted |
| Retrieval history and feedback | In RAM; digest derived on demand, not a separate durable store |
| Local Docker volume | Stays on the local Docker host; not copied to Azure |
| Embedding model files | A fresh container may need a download if no cache is available |

Use disposable demo documents and expect to re-upload after replacement if
storage is ephemeral. A network file share is not automatically safe for
SQLite-backed Chroma. Durable storage is the next implementation milestone,
Feature 16, after this deployment's closeout.

## Operation and Cleanup

### Step 7 - Record how to operate the demo

- Locate container startup errors and request logs.
- Record how to deploy or reactivate a known-good revision and verify it.
- Record the resources and where to review charges.
- Document cleanup for the exact approved resource group.
- Inspect the group's contents and get confirmation before deleting it:
  deletion also removes contained resources and data.

Restoring an old app revision does not recover lost conversations or undo
database changes. Do not claim rollback works until the procedure is tested.

## Definition of Done

- [x] Subscription, region, design, and cost were reviewed.
- [x] Infrastructure files were approved before generation.
- [x] Resource creation received separate approval.
- [ ] An identified image digest runs at the HTTPS address (initial deployment verified; latest release reconciliation pending).
- [x] Anonymous access to tested protected UI/API routes is rejected.
- [ ] Controlled non-owner sign-in is denied.
- [ ] Browser, real chat, ingestion, search, and document-answer checks pass (user-reported success and request logs; independent grounding review pending).
- [ ] Restart-related data limitations are demonstrated and documented.
- [x] Logs, recovery cautions, and cleanup instructions are available in the [infrastructure walkthrough](../infra/README.md).
- [ ] Recovery from an unsuccessful release is demonstrated and documented.
- [ ] Changes are ready for review; nothing is committed or pushed without approval.
- [ ] Feature 14 infrastructure/docs PR is reviewed and merged.

## Next Feature

**Next implementation: Feature 16 - Durable Storage**

Persist conversations, original uploaded documents, chunks/vectors, and
retrieval history/feedback outside the app container. The proposed design is
Blob Storage plus PostgreSQL/pgvector, subject to cost and access review and
separate provisioning approval. Verify persistence across restart, replacement,
and scale-to-zero while preserving existing chat and retrieval behavior.

**Deferred, not cancelled:** Feature 15 (real RAG evaluations) and automated
Azure deployment. Keep their existing plans; implement retrieval quality gates
before enabling automatic Azure releases. Background jobs, safe concurrency,
and multi-replica scaling remain separate later milestones in the
[production roadmap](PRODUCTION_ROADMAP.md).
