from __future__ import annotations

from app.activities.fields import (
    COMMON_MAX_ATTEMPTS,
    COMMON_NEXT,
    COMMON_TYPE,
    ActivityDefinition,
    FieldSpec,
)
from app.activities.types import ActivityType

SCRIPT = ActivityDefinition(
    type=ActivityType.SCRIPT.value,
    category="worker",
    claimed_by_worker=True,
    summary="Execute a command or script.",
    description=(
        "A worker claims the activity, runs `command` as an argv list (not a shell "
        "string), captures exit code/stdout/stderr, and reports succeeded/failed. "
        "Use for builds, migrations, data jobs, and local tooling."
    ),
    fields=[
        COMMON_TYPE,
        FieldSpec(
            name="command",
            kind="command",
            required=True,
            description="Argv list executed by the worker.",
            examples=(["python", "job.py"], ["echo", "hello"]),
        ),
        FieldSpec(
            name="cwd",
            kind="string",
            required=False,
            description="Optional working directory for the command.",
            examples=(".", "/tmp/work"),
        ),
        FieldSpec(
            name="env",
            kind="object",
            required=False,
            description="Extra environment variables merged into the worker env.",
            examples=({"MODE": "batch"},),
        ),
        FieldSpec(
            name="timeout_seconds",
            kind="int",
            required=False,
            description="Soft timeout hint for the worker (seconds).",
            default=3600,
            min_value=1,
            max_value=86400,
        ),
        COMMON_MAX_ATTEMPTS,
        COMMON_NEXT,
    ],
    yaml_example="""
  build:
    type: script
    command: ["python", "scripts/build.py"]
    cwd: "."
    env: {MODE: "ci"}
    timeout_seconds: 600
    next: [publish]
""".strip(
        "\n"
    ),
    notes=(
        "command must be a YAML list, never a single shell string.",
        "Lattice does not execute scripts in-process; workers do.",
    ),
)

SLEEP = ActivityDefinition(
    type=ActivityType.SLEEP.value,
    category="worker",
    claimed_by_worker=True,
    summary="Wait for a fixed duration.",
    description=(
        "Worker claims the activity, sleeps `seconds`, then reports succeeded. "
        "Useful for backoff gaps, rate-limit pacing, and demo pipelines."
    ),
    fields=[
        COMMON_TYPE,
        FieldSpec(
            name="seconds",
            kind="int",
            required=True,
            description="How long to sleep.",
            min_value=0,
            max_value=86400,
            examples=(1, 5, 30),
        ),
        COMMON_MAX_ATTEMPTS,
        COMMON_NEXT,
    ],
    yaml_example="""
  pause:
    type: sleep
    seconds: 5
    next: [resume]
""".strip(
        "\n"
    ),
    notes=("seconds=0 is allowed and completes immediately after claim.",),
)

TEST = ActivityDefinition(
    type=ActivityType.TEST.value,
    category="worker",
    claimed_by_worker=True,
    summary="Evaluate an assertion; fail the branch if false.",
    description=(
        "Worker evaluates `assert` against the run input/context. On false, report "
        "failed (optionally retrying). On true, report succeeded and continue."
    ),
    fields=[
        COMMON_TYPE,
        FieldSpec(
            name="assert",
            kind="string",
            required=True,
            description="Expression or predicate the worker understands.",
            examples=("true", "env.CHECKS_OK == true", "input.count > 0"),
        ),
        FieldSpec(
            name="message",
            kind="string",
            required=False,
            description="Human-readable failure message template.",
            examples=("expected checks to pass",),
        ),
        COMMON_MAX_ATTEMPTS,
        COMMON_NEXT,
    ],
    yaml_example="""
  verify:
    type: test
    assert: "input.ready == true"
    message: "input not ready"
    next: [done]
""".strip(
        "\n"
    ),
    notes=("Expression language is worker-defined; seed workers may treat literals only.",),
)

RETRY = ActivityDefinition(
    type=ActivityType.RETRY.value,
    category="control",
    claimed_by_worker=False,
    summary="Re-run a child activity until success or attempts exhausted.",
    description=(
        "Control node. Queues `then` (or an inline nested `activity` expanded to "
        "`{key}__body`). The child's max_attempts is raised to this retry policy. "
        "When the child succeeds, retry succeeds and follows `next`."
    ),
    fields=[
        COMMON_TYPE,
        FieldSpec(
            name="then",
            kind="activity_ref",
            required=False,
            description="Child activity key to retry.",
            examples=("unit_script",),
        ),
        FieldSpec(
            name="activity",
            kind="object",
            required=False,
            description="Inline nested activity body (compiled to a synthetic child key).",
        ),
        FieldSpec(
            name="max_attempts",
            kind="int",
            required=False,
            description="Attempts for the child activity.",
            default=3,
            min_value=1,
            max_value=100,
            examples=(3, 5),
        ),
        COMMON_NEXT,
    ],
    yaml_example="""
  unit:
    type: retry
    max_attempts: 3
    then: unit_script
    next: [lint]
  unit_script:
    type: script
    command: ["pytest", "-q"]
""".strip(
        "\n"
    ),
    notes=(
        "Provide either then or activity (inline).",
        "Inline activity is rewritten to `{key}__body` at parse time.",
    ),
)

PARALLEL = ActivityDefinition(
    type=ActivityType.PARALLEL.value,
    category="control",
    claimed_by_worker=False,
    summary="Run several branches at once, then continue.",
    description=(
        "Queues every branch activity. When all branches have succeeded, the parallel "
        "node succeeds and queues `next`. Branch count is capped (default max 10)."
    ),
    fields=[
        COMMON_TYPE,
        FieldSpec(
            name="branches",
            kind="activity_ref_list",
            required=True,
            description="Activities to run concurrently.",
            examples=(["a", "b", "c"],),
        ),
        FieldSpec(
            name="max_parallel",
            kind="int",
            required=False,
            description="Upper bound on branch count (validation).",
            default=10,
            min_value=1,
            max_value=10,
        ),
        COMMON_NEXT,
    ],
    yaml_example="""
  checks:
    type: parallel
    max_parallel: 3
    branches: [unit, lint, pause]
    next: [verify]
""".strip(
        "\n"
    ),
    notes=(
        "Branches should not point `next` outside the parallel join; use parallel.next.",
        "If any branch fails terminally, the workflow fails.",
    ),
)

MUTEX = ActivityDefinition(
    type=ActivityType.MUTEX.value,
    category="control",
    claimed_by_worker=False,
    summary="Hold a named exclusive lock while a child runs.",
    description=(
        "Acquires mutex `lock`, queues `then`, and releases the lock when `then` "
        "succeeds. A second workflow trying to take the same lock while held is rejected."
    ),
    fields=[
        COMMON_TYPE,
        FieldSpec(
            name="lock",
            kind="string",
            required=True,
            description="Mutex name (global within the Lattice deployment).",
            examples=("nightly-lock", "migrate-lock"),
        ),
        FieldSpec(
            name="then",
            kind="activity_ref",
            required=True,
            description="Activity to run while the lock is held.",
            examples=("prep",),
        ),
        COMMON_NEXT,
    ],
    yaml_example="""
  gate:
    type: mutex
    lock: nightly-lock
    then: prep
""".strip(
        "\n"
    ),
    notes=("Lock TTL is controlled by LEASE_TTL_SECONDS.",),
)

SEQUENCE = ActivityDefinition(
    type=ActivityType.SEQUENCE.value,
    category="control",
    claimed_by_worker=False,
    summary="Run children one after another.",
    description=(
        "Queues the first child, then each subsequent child when the previous succeeds. "
        "When the last child succeeds, sequence succeeds and follows `next`."
    ),
    fields=[
        COMMON_TYPE,
        FieldSpec(
            name="children",
            kind="activity_ref_list",
            required=True,
            description="Ordered list of activity keys.",
            examples=(["step1", "step2", "step3"],),
        ),
        COMMON_NEXT,
    ],
    yaml_example="""
  pipeline:
    type: sequence
    children: [extract, transform, load]
    next: [notify]
""".strip(
        "\n"
    ),
    notes=("Prefer sequence for linear groups; use next links for simple two-step chains.",),
)

HTTP = ActivityDefinition(
    type=ActivityType.HTTP.value,
    category="worker",
    claimed_by_worker=True,
    summary="Perform an HTTP request and treat status as success/failure.",
    description=(
        "Worker sends an HTTP request (`method`, `url`, optional headers/body/json). "
        "By default 2xx is success; `expect_status` can require an exact code. "
        "Response body may be returned in the report output for downstream `set`/`test`."
    ),
    fields=[
        COMMON_TYPE,
        FieldSpec(
            name="method",
            kind="string",
            required=False,
            description="HTTP method.",
            default="GET",
            examples=("GET", "POST", "PUT"),
        ),
        FieldSpec(
            name="url",
            kind="string",
            required=True,
            description="Request URL.",
            examples=("https://example.test/health", "http://127.0.0.1:8080/hook"),
        ),
        FieldSpec(
            name="headers",
            kind="object",
            required=False,
            description="HTTP headers.",
            examples=({"Accept": "application/json"},),
        ),
        FieldSpec(
            name="body",
            kind="string",
            required=False,
            description="Raw request body.",
        ),
        FieldSpec(
            name="json",
            kind="object",
            required=False,
            description="JSON body (worker serializes).",
        ),
        FieldSpec(
            name="expect_status",
            kind="int",
            required=False,
            description="If set, only this status code counts as success.",
            min_value=100,
            max_value=599,
            examples=(200, 201, 204),
        ),
        FieldSpec(
            name="timeout_seconds",
            kind="int",
            required=False,
            default=30,
            min_value=1,
            max_value=600,
        ),
        COMMON_MAX_ATTEMPTS,
        COMMON_NEXT,
    ],
    yaml_example="""
  ping:
    type: http
    method: GET
    url: "https://example.test/health"
    expect_status: 200
    next: [done]
""".strip(
        "\n"
    ),
    notes=(
        "Workers must not follow redirects to internal networks unless explicitly allowed.",
        "Prefer expect_status for webhooks that return 201/204.",
    ),
)

SWITCH = ActivityDefinition(
    type=ActivityType.SWITCH.value,
    category="control",
    claimed_by_worker=False,
    summary="Choose one branch from named cases.",
    description=(
        "Evaluates `match` against the run input/context (engine uses a simple equality "
        "match in the seed). Queues the matching case activity, or `default` if present. "
        "When that child succeeds, switch succeeds. (Field is named `match` because YAML "
        "1.1 treats bare `on` as a boolean.)"
    ),
    fields=[
        COMMON_TYPE,
        FieldSpec(
            name="match",
            kind="string",
            required=True,
            description="Input path or literal key used for matching, e.g. input.mode.",
            examples=("input.mode", "input.region"),
        ),
        FieldSpec(
            name="cases",
            kind="cases",
            required=True,
            description="Map of case value -> activity key.",
            examples=({"fast": "fast_path", "slow": "slow_path"},),
        ),
        FieldSpec(
            name="default",
            kind="activity_ref",
            required=False,
            description="Activity key if no case matches.",
            examples=("fallback",),
        ),
        COMMON_NEXT,
    ],
    yaml_example="""
  route:
    type: switch
    match: input.mode
    cases:
      fast: fast_path
      slow: slow_path
    default: fallback
    next: [done]
""".strip(
        "\n"
    ),
    notes=("Case values are compared as strings after coercion.",),
)

SET = ActivityDefinition(
    type=ActivityType.SET.value,
    category="control",
    claimed_by_worker=False,
    summary="Merge variables into the workflow run context.",
    description=(
        "Engine-managed. Writes `vars` into the run's mutable context (stored on the "
        "workflow run input/context document). Succeeds immediately and continues to "
        "`next`. Useful before `test`/`switch`/`http` steps."
    ),
    fields=[
        COMMON_TYPE,
        FieldSpec(
            name="vars",
            kind="vars",
            required=True,
            description="Key/value map merged into run context.",
            examples=({"CHECKS_OK": True, "attempt": 1},),
        ),
        COMMON_NEXT,
    ],
    yaml_example="""
  mark_ready:
    type: set
    vars:
      CHECKS_OK: true
      phase: "verify"
    next: [verify]
""".strip(
        "\n"
    ),
    notes=("set never claims a worker; it completes during engine activation.",),
)


ALL_DEFINITIONS: tuple[ActivityDefinition, ...] = (
    SCRIPT,
    SLEEP,
    TEST,
    RETRY,
    PARALLEL,
    MUTEX,
    SEQUENCE,
    HTTP,
    SWITCH,
    SET,
)


def definitions_by_type() -> dict[str, ActivityDefinition]:
    return {d.type: d for d in ALL_DEFINITIONS}


def catalog_markdown() -> str:
    """Render a human catalog from definitions (useful in /docs or README snippets)."""
    lines = [
        "# Lattice activity catalog",
        "",
        "These ten activity types are valid values for `type:` in workflow YAML.",
        "",
    ]
    for d in ALL_DEFINITIONS:
        lines.append(f"## `{d.type}` ({d.category})")
        lines.append("")
        lines.append(d.summary)
        lines.append("")
        lines.append(d.description)
        lines.append("")
        lines.append("### Fields")
        lines.append("")
        for f in d.fields:
            req = "required" if f.required else "optional"
            lines.append(f"- `{f.name}` ({f.kind}, {req}): {f.description}")
        lines.append("")
        lines.append("### Example")
        lines.append("")
        lines.append("```yaml")
        lines.append(d.yaml_example)
        lines.append("```")
        lines.append("")
        if d.notes:
            lines.append("### Notes")
            lines.append("")
            for n in d.notes:
                lines.append(f"- {n}")
            lines.append("")
    return "\n".join(lines)
