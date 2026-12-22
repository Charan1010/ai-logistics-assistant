# Feature 17: Ingestion Timing Logs

## Goal and plan

Find where document ingestion spends its time before changing its concurrency.

1. Keep the existing request-timing middleware.
2. Measure each real ingestion operation with `time.perf_counter()`.
3. Emit JSON through the existing stdout logger, correlated by request ID.
4. Test successful uploads, rejected documents, and failed stages.
5. After review and deployment, upload synthetic documents and query Azure logs.

This feature adds measurement only. It does not add a queue, worker, database,
Azure service, or new API response fields. Ingestion remains synchronous within
the async upload handler, and the HTTP response still waits for indexing.
Features 15 (RAG evaluation) and 16 (durable storage) keep their numbers.

## What gets measured

```text
POST /api/documents/upload
  Middleware request timer
    Ingestion total timer
      read_upload
      save_file
      parse
      chunk
      model_acquire
      embed
      vector_store_acquire
      index
    Ingestion total ends
  Middleware records request duration and HTTP status
```

| Stage | Actual work included |
|---|---|
| `read_upload` | Read the framework's uploaded-file object into memory and count bytes |
| `save_file` | Open, write, and close the local destination file |
| `parse` | Obtain the document processor, extract text, and reject empty text |
| `chunk` | Split text and collect the chunk strings |
| `model_acquire` | Get the cached embedding model, or initialize/download it on first use |
| `embed` | Run `embed_batch()` including conversion of vectors to Python lists |
| `vector_store_acquire` | Get the cached Chroma store, or initialize it on first use |
| `index` | Run `add_document()`, including metadata preparation and Chroma insertion |
| `total` | Handler validation through creation of its response object, including intervening work |

`model_acquire` does **not** mean the model loads on every upload. A cached model
should be quick to obtain. To compare cold and warm runs, record whether the
process is fresh and whether model files were cached; no cold/warm flag is
inferred from duration. This measurement does not separately time model download.

`read_upload` is not network upload time: FastAPI may already have received and
spooled the multipart file before entering this handler. Ingestion total,
middleware request duration, and browser-observed latency are different
measurements. The total includes stage logging overhead; it is not an exact sum
of stage durations. It excludes Azure activation/image pulls before the handler.

## Code locations

- [main.py](../app/main.py): stage boundaries around the existing upload operations.
- [logging_config.py](../app/logging_config.py): reusable ingestion timer and
  explicit JSON field allowlist.
- [middleware.py](../app/middleware.py): existing request ID and HTTP timing,
  unchanged by this feature.
- [test_api.py](../tests/test_api.py): isolated route and timer regression tests.

Stage records use `message="ingestion_stage"`. The single total record uses
`message="ingestion_total"` and `stage="total"`. Both include:

- `request_id`: same ID returned in the HTTP response's `X-Request-ID` header.
- `document_id`: generated upload-attempt ID; successful uploads return it too.
- `path`, `method`, `stage`, `duration_ms`, and `outcome` (`success` or `error`).
- `file_type`, `file_size_bytes`, and `chunk_count` as they become available.

Early stage records do not yet have a chunk count. A failed stage emits an
`error` timing at WARNING level, followed by an `error` total. No later stages
run. Unsupported types produce only an error total. Requests rejected before
the handler starts do not have ingestion timings.

The timer does not suppress errors or change HTTP error responses. It emits
no filename, document text, vector values, credentials, or exception messages.
This guarantee applies to the **new timing records**, not existing logs from
parsing libraries or existing HTTP error details.

## Where to see the logs

Locally, run the app normally and upload a synthetic document from the UI.
Look in the server terminal for `ingestion_stage` and `ingestion_total`.

On Azure, first publish and deploy an image containing this feature using the
existing review/release process. The existing Container Apps console-log
collection forwards these records to `log-ai-logistics-demo`; no new service or
logging SDK is required. Collection can take a few minutes. The records remain
in Log Analytics after restart/scale-to-zero, subject to retention.

### All ingestion timings, displayed in IST

In Azure Portal, open the Log Analytics workspace, select **Logs**, switch to
**KQL mode**, paste the complete query, and select **Run**:

```kusto
ContainerAppConsoleLogs_CL
| where TimeGenerated > ago(24h)
| where ContainerAppName_s == "ca-ai-logistics-demo"
| extend entry = parse_json(Log_s)
| where tostring(entry.message) in ("ingestion_stage", "ingestion_total")
| project
    Time_IST = datetime_utc_to_local(todatetime(entry.timestamp), 'Asia/Kolkata'),
    revision = RevisionName_s,
    request_id = tostring(entry.request_id),
    document_id = tostring(entry.document_id),
    endpoint = tostring(entry.path),
    stage = tostring(entry.stage),
    duration_ms = todouble(entry.duration_ms),
    outcome = tostring(entry.outcome),
    file_type = tostring(entry.file_type),
    file_size_bytes = tolong(entry.file_size_bytes),
    chunk_count = toint(entry.chunk_count)
| order by Time_IST desc
| take 200
```

### Follow one upload, including the middleware's final status

Copy the `X-Request-ID` from the upload response in browser Developer Tools,
or copy a request ID from the previous query. Replace the placeholder:

```kusto
let upload_request_id = "PASTE-REQUEST-ID-HERE";
ContainerAppConsoleLogs_CL
| where TimeGenerated > ago(24h)
| where ContainerAppName_s == "ca-ai-logistics-demo"
| extend entry = parse_json(Log_s)
| where tostring(entry.request_id) == upload_request_id
| project
    Time_IST = datetime_utc_to_local(todatetime(entry.timestamp), 'Asia/Kolkata'),
    event = tostring(entry.message),
    endpoint = tostring(entry.path),
    stage = tostring(entry.stage),
    duration_ms = todouble(entry.duration_ms),
    outcome = tostring(entry.outcome),
    http_status = toint(entry.status_code)
| order by Time_IST asc
```

The HTTP status belongs to the middleware record; intermediate stage records do
not predict the final response status. Failed attempts remain visible in both
queries. `total` is not another processing stage: do not add it to stage durations.

## Verification and next experiment

Run the focused tests and lint from the repository root in PowerShell:

```powershell
$env:EMBEDDINGS_OFFLINE_MODE = 'false'
.\venv\Scripts\python.exe -m pytest tests\test_api.py -k 'ingestion_timing or ingestion_timer or api_health' -q --tb=short
.\venv\Scripts\python.exe -m ruff check app\logging_config.py app\main.py tests\test_api.py --select E,F,W --ignore E501
```

Tests use the real upload route and temporary upload paths with controlled
processor/model/store results. They verify stage order, correlation, elapsed
milliseconds, permitted fields, unchanged responses, and failure handling;
they are not performance benchmarks and do not touch existing documents.

After deployment, compare one fresh-process upload with repeated warm uploads.
Record file size, actual chunk count, model/cache state, revision, and CPU/RAM.
Measure the browser's full upload latency as well. Then test bounded concurrent
uploads in an isolated environment, observing other API latency and failures.
Do not treat laptop timings as Azure measurements or four samples as a reliable
tail-latency estimate. No new performance results are claimed by this feature.

## Acceptance

- Successful uploads emit eight ordered stage records plus one total.
- Stage and total errors are visible without adding sensitive payloads.
- Ingestion records correlate with existing request timing and response IDs.
- Existing upload response shape, processing order, and error behavior remain.
- Focused tests and lint pass before release.
- After release, verify one synthetic upload's records in Azure. Until then,
  the old deployed image cannot emit these new stage logs.
