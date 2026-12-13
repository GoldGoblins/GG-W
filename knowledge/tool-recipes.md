# Fixed local job-review recipe

This is inspectable working code in backend/tool_recipe.py, not a planner or
an arbitrary code/shell executor. It filters owned job-table data locally and
can observe one explicitly selected existing FLOW run. It never submits jobs,
starts providers/models/services, cancels a worker, or changes task approval.
The choice of this concrete FLOW example is an implementation choice, not a
claim that the user selected FLOW as the only desired business case.

## Local input and conditions

Save UTF-8 JSON with exactly schema and rows:

```json
{"schema":"gg.tool-recipe.job-table.v1","rows":[
 {"id":"owned-1","seq":1,"state":"FAILED","ok":false,"cost":1.25,"stage":null,"tags":["åäö"],"raw_output":"not sent to the model"},
 {"id":"owned-2","seq":2,"state":"COMPLETED","ok":true}
]}
```

Run with the installed workspace interpreter:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m backend.tool_recipe filter owned-jobs.json
```

The fixed rule failed-jobs.1 selects FAILED/BLOCKED/CANCELLED. It projects only
id,seq,key,state,stage,attempts,duration_ms,cost,ok,tags, retaining JSON types and
Unicode; missing optional fields become null. It excludes all other fields,
including raw output/prompt/error bodies, and counts exclusions. Invalid typed
records are counted separately from valid nonmatching records. Ordering follows
the source table or ascending FLOW sequence; there is no hidden ranking/model.

Limits:8MiB input,50,000 rows,16KiB default output (8–64KiB configurable),60s
maximum shared recipe deadline. Actual input revision, recipe source revision,
rule version, bytes before/after, counts, steps and source completeness are
returned. Output-cap omission is PARTIAL/RECIPE_OUTPUT_LIMIT, not zero matches.
The input is read with the existing regular-file/no-follow helper, bounded
before parsing; duplicate JSON fields and nonfinite numbers are rejected.
Paths become lexical absolute paths without resolving aliases. UNC paths and
existing symlink/reparse components are rejected with platform_files.is_link
before opening the next component; the final open retains NOFOLLOW/NONBLOCK.
The optional cancel marker uses the same checks again at each checkpoint.
This reuses existing platform guarantees: the ancestor walk is not claimed to
be race-proof against concurrent directory replacement.
No input or result is saved automatically and no model call is made.

## Existing-run observation

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m backend.tool_recipe observe <existing-public-run> --timeout 5 --cancel-file <owned-stop-marker>
```

Angle-bracket values are placeholders. Run this only for an existing run in
the current approved task, with the current desktop's privately supplied FLOW
endpoint. Missing endpoint returns an error; it never starts a replacement.
Do not copy endpoint/client/approval values into a command or chat. No FLOW
submit/pause/resume/cancel/fork operation is available in this recipe.

For a run already selected through the current native FLOW view, use explicit
`observe <existing-public-run> --recovered --timeout 5` to read that exact
selection without operator ownership. This uses the existing native read
recovery context; it cannot select a run, restore execution approval or grant
control. Missing selection, another run or a changed task/turn remains an
error. The default observation route does not fall back to recovery.

Recovered observations require the native read-only envelope and bind every
snapshot/job page to its exact view and current selection. READY/RUNNING waits
within the shared finite deadline; a PAUSED or terminal run can return its job
pages. Cancellation, source/target fences, output/page/call limits and expired
read-slice rules remain the same. A public job row may omit its redundant run
ID, but an explicitly foreign ID is rejected.

The normal recipe route selects current FLOW wait/status/jobs definitions;
explicit recovered observation selects recover. Both use the existing passive
adapter reader and retain the current source references.
The named recipe adapter documents and validates typed arguments against the
existing FLOW payload/time validators; it does not pretend that a missing
native JSON Schema has been supplied by a tool. Only these relevant definitions
are returned; it does not enumerate every adapter for the model. Definitions
are rechecked against the actual loaded client's source before further reads.
Metadata gives no new execution/task authority.

Existing flow_operator.wait performs finite observation in at most0.25s slices.
The recipe checks its shared deadline and optional stop marker between calls,
then reads up to16 pages of200 jobs. It permits at most128 recipe API calls;
each wait can issue up to two existing status observations, each jobs call one
page. recipe_api_calls counts these recipe requests, not underlying native
status polls:128 is not a claim of128 underlying transport calls.
Only the existing FLOW_COMMAND_EXPIRED error from a status/wait slice can
continue as another finite observation; expired_status_slices reports it.
Total deadline, cancellation, target/source fences and the recipe call cap
are checked before the next observation. Other native errors still stop.
Existing transport database/replacement cleanup is itself bounded and can
finish after a recipe deadline; there is no detached waiter or retry worker.
Endpoint drift, a different returned run, nonmonotone cursor, unavailable
definition or changed source stops the recipe rather than following a new
target. Incomplete pages retain their cursor and known unread count, or null
when unknown; they never become an empty successful result. Filtering is local
after typed native JSON arrives. FLOW transport/lifecycle reads can write their
existing owned transport bookkeeping; observation is not a storage-free read.

Create the explicitly chosen stop-marker file to cancel observation, or press
Ctrl+C in this recipe's own CLI session. This stops recipe observation only;
the existing worker is not cancelled. No marker is created or deleted by the
recipe. Ctrl+C is handled through the existing client's interruption receipt
when delivered inside wait/command. Do not send it to an unrelated chat/run.

Exit0 DONE,3 PARTIAL,124 TIMEOUT,130 CANCELLED,2 input/transport error. Native
permission absence stays UNKNOWN_NOT_RETURNED. The recipe never manufactures
a permission/owner/approval. Use the bounded returned result in the current
conversation; submitting it to a model is a separate already-authorized step.

This delivers original20.13's fixed local filtering/observation example.
It does not claim20.16 browser/native component parity or extend QIP imports.

## Native MCP input continuation

The same recipe CLI has a fixed `blender-call` consumer. It starts only the
bundled Blender MCP with its existing `--read-only` restriction. There is no
server path, endpoint, provider, shell command or unrestricted flag in its
input. The current native operation is resolved from the actual source and
the same process's protocol/catalog before the call. Native read-only errors
remain native errors; `complete` describes a response, not successful work.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m backend.tool_recipe blender-call export_glb --arguments '{}'
```

That example returns the native read-only refusal and does not export a file.
Read-only inspection tools may contact the user's already-running Blender
sidecar and therefore require the active task's named network/read scope.
The recipe does not authorize or start Blender or its sidecar.

For a selected compatible tool that returns `input_required`, the recipe
shows a separate INPUT_REQUIRED result with its exact input requests. With no
answers, it exits4 and closes the session; it does not pretend that a later
invocation is the same call. To supply explicitly chosen data within one call,
`--responses` accepts one local JSON array of response objects. Each object is
used only after a corresponding input request is displayed and must contain
exactly that request's keys. Duplicate/nonfinite JSON and excess rounds fail.
Opaque requestState stays in RAM with the original call and is not shown for
the user to copy or edit. Input answers cannot lift the native read-only mode.

The public `blender_tool_call(operation, arguments, respond=...)` API lets a
current client display the same request and return an explicitly chosen
response synchronously. The callback receives the display card, without
opaque requestState or private task-pointer data. It owns its own display/
input waiting; transport timeout continues running while it waits. Before a
continuation is sent, the original task selection, operation, arguments,
native source and transport deadline are checked again. Returning `None`
stops incomplete. No answer is inferred or generated automatically.

The bundled server currently rejects export in read-only mode before asking
for its path. This consumer does not claim that a form or dynamic catalog is
available for every tool, server or MCP version. Positive input continuation
and subscriptions are CODE-tested through an actual owned compatible stdio
peer; they are not claims of a live Blender export or external integration.

## Task examples and measured catalog output

`catalog-evaluate` joins a selected task/namespace, exact source and recipe
documentation to a real fixed example. It accepts no code, command, executable,
provider or adapter from the source table. Its supported paths are deliberately
limited; a named tool without an example remains MISSING_RUNNABLE_EXAMPLE.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m backend.tool_recipe catalog-evaluate "misslyckade jobb" --input owned-jobs.json
.\.venv-windows\Scripts\python.exe -X utf8 -B -m backend.tool_recipe catalog-evaluate "failed jobs" --run <existing-public-run> --recovered --timeout 3
.\.venv-windows\Scripts\python.exe -X utf8 -B -m backend.tool_recipe catalog-evaluate "exportera glb"
```

The first path checks the existing local filter; it does not verify a native
FLOW connection. The second uses the same existing-run observation, selection,
recovery and task guards described above, and can never submit/start a job.
The third is a negative example: it checks the actual native read-only refusal
and explicitly does not claim that a GLB was exported.

The returned record preserves the original language, selected namespace,
separate platform/install/input/resource/documentation/function fields, exact
source references, retrieved_at and declared versus observed/unknown version.
It also includes actual result fields and canonical UTF-8 bytes/Unicode code
points for selected metadata and the returned result. A failed native example
is ERROR even when a transport API returned JSON successfully.

Those size measurements are **not model token counts**. Exact token evaluation
can be selected explicitly with `--encoding o200k_base`. This optional path
uses the verified tiktoken0.14.0 CPython3.13 WindowsAMD64 artifact and one verified
o200k_base vocabulary stored under the current user's DATA_ROOT/tokenizers.
`requirements-tokenizer.txt` and `config/dependencies.json` record the original
distributors, versions, supported artifact and vocabulary hash. Installation and
the vocabulary download are explicit task-scoped actions; startup and ordinary
catalog reading never install or fetch them. Other artifacts/platforms remain
unavailable until separately verified.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m backend.tool_recipe catalog-evaluate "failed jobs" --input owned-jobs.json --encoding o200k_base
```

The counter reads one verified vocabulary snapshot and constructs native CoreBPE
directly from those RAM bytes and the registered pattern/specials extracted
as literal data from the pinned official constructor source. It does not call
the public Python Encoding/core wrapper, package initializer, get_encoding,
a registry factory, a cache loader or any network fallback. The extension's
first load is hash-bound while its Windows file handle denies writes/deletion;
an earlier native load without this private binding is explicitly unavailable.
The captured native constructor creates the one core before its private
binding is published. That core and native method descriptors remain private,
so later public wrapper/cache changes do not
change the counting implementation or rebuild it from an unverified factory.
Missing/corrupt/replaced vocabulary or package files return an explicit
unavailable measurement; they never download replacements. The loaded package,
constructor/core/extension, vocabulary and exact serialized payload are bound
to reported versions/hashes. Raw JSON uses UTF-8, ensure_ascii=false, compact
separators and insertion order; special-token spellings inside JSON strings
are encoded as ordinary text. No inferred model framing is added.

`encoding_tokens` therefore counts the exact declared raw JSON in o200k_base,
with a reproducible token-ID digest. It does **not** assert actual current
Codex/provider usage, tokenizer choice or prompt framing; `model_tokens.count`
remains unknown. Without explicit encoding or an available verified offline
dependency, the evaluation retains its dependency plan and PARTIAL/exit3.
With a passing fixed case and both raw-JSON counts verified, it returns
EVALUATED/exit0. Missing examples are PROPOSED/exit4. Neither outcome promotes a
catalog declaration or negative test into a verified external integration or a
complete user goal. No inference or provider is started.
