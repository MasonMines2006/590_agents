"""Mason's coding agent: a Responses API loop with shell and file tools.

The same class also runs the four PIVOT arms (see pivot.py): pass an `Arm` and the
agent swaps its coding tools for that arm's physics-question tools.
"""

import asyncio
import contextlib
import json
import os
import signal
from pathlib import Path
from typing import Any, cast

from openai.types.responses import (
    FunctionToolParam,
    Response,
    ResponseFunctionToolCall,
)

from agents590.contracts import RunContext
from agents590.masons_special_agent.pivot import (
    BASE_PROMPT,
    PIVOT_ALLOWED_COMMANDS,
    PIVOT_MAX_TURNS,
    PIVOT_SKILLS_DIR,
    STEAM_PROPERTIES_TOOL,
    SUBMIT_ANSWER_TOOL,
    SUBMITTED_PREFIX,
    Arm,
    pivot_shell_refusal,
    run_steam_properties,
    split_python_heredoc,
    steam_libraries_reachable,
    submit_answer,
)
from agents590.masons_special_agent.policy import (
    READ_ONLY_COMMANDS,
    check_path,
    plan_mode_refusal,
    shell_refusal,
)
from agents590.masons_special_agent.pressure_tool import (
    CONVERT_PRESSURE_TOOL,
    run_convert_pressure,
)
from agents590.masons_special_agent.redaction import redact
from agents590.masons_special_agent.shell_env import shell_environment
from agents590.masons_special_agent.shell_output import read_bounded
from agents590.masons_special_agent.skills import SKILLS_DIR, load_skill, skills_prompt
from agents590.masons_special_agent.tracing import RunTracer, configure_logging, logger
from agents590.provider import UNCOpenAISettings

ALLOWED_COMMANDS = [
    "pwd",
    "ls",
    "cat",
    "head",
    "tail",
    "grep",
    "rg",
    "find",
    "sed",
    "sort",
    "diff",
    "wc",
    "echo",
    "touch",
    "mkdir",
    "cp",
    "mv",
    "rm",
    "git",
    "python3",
    "pytest",
    "uv",
    "make",
]

# Default number of model calls per run; `--max-turns` overrides it.
MAX_LOOPS = 30
SHELL_TIMEOUT_SECONDS = 60
# Long outputs (a huge file, a noisy test run) would flood the model's context,
# so every tool result is cut to this many characters.
MAX_OUTPUT_CHARS = 10_000
# Shell output budget per stream (stdout and stderr each get half of the total),
# keeping the start and the end of the output. See shell_output.py.
MAX_SHELL_OUTPUT_BYTES = MAX_OUTPUT_CHARS // 2
# A time limit for the WHOLE run (every model call and tool call together), so a
# stuck run ends with a clear message instead of hanging. From Yewon's agent,
# which used 100 s; ours is longer because our shell timeout is 60 s, not 10 s.
RUN_TIMEOUT_SECONDS = 600
# Cap on how many tokens one model reply may produce. Higher than Yewon's 1024
# because write_file sends whole files as one tool-call argument.
MAX_OUTPUT_TOKENS = 8192
# The main agent (depth 0) may start subagents with the delegate tool, but a
# subagent (depth 1) may not start its own. This stops runaway recursion.
MAX_DELEGATION_DEPTH = 1
# A repo's AGENTS.md goes into the system prompt on every model call, so cap it.
MAX_AGENTS_MD_CHARS = 4_000

# The shell's environment (no API keys, non-interactive git, and for the PIVOT
# arms no access to the agent's own venv) is built in shell_env.py.

SYSTEM_PROMPT = """You are a careful coding agent working in a repository.

Work in this order:
1. Inspect: read the relevant files and search for every place the task touches.
2. Edit: make the smallest change that fully does the task. Use write_file to
   create or rewrite files; it is safer than editing code with sed.
3. Verify: run the code or tests to check your change, and fix any problems.

Rules:
- The shell tool only runs commands whose first word is one of: {commands}.
- Every shell result starts with the exit code. A non-zero exit code means the
  command failed; read stderr and fix the problem before continuing.
- Do not edit, create, or delete files the task does not ask about.
- When you are done, reply with a short summary of what you changed."""

PLAN_MODE_PROMPT = """
PLAN MODE (--plan): this run is read-only. Do not change anything.
- write_file is disabled.
- The shell only runs these read-only commands: {commands}, plus
  `git status|log|diff|show`. Redirects (>), `;`, `&&` and `$(...)` are refused.
- Inspect the code, then reply with a step-by-step plan: the files to change,
  what to change in each, and how to verify it."""


# Sent once (arms with submit_nudge only) when the model answered in text instead of
# calling submit_answer. In the primary run luna did this twice with the right number.
TEXT_ANSWER_NUDGE = (
    "You replied in text but did not call submit_answer, so nothing was recorded. "
    "Call submit_answer now with your final value and unit."
)

# Arm B3v only (exploratory, pivot/CLOSE_THE_GAP_PLAN.md): the reply to the FIRST valid
# submit_answer. The answer file is already written, so if the model stops here the
# provisional answer is graded; a second submit_answer overwrites it and ends the run.
VERIFY_REQUEST = (
    "Recorded provisionally: {answer}. Check it once before it is final: "
    "(1) re-read the question: which quantity, which unit, gauge or absolute pressure; "
    "(2) recompute the final number with python3 from your tool results, without rounding; "
    "(3) call submit_answer again with the checked value (the same value if it was right). "
    "If you do not call submit_answer again, this answer stands."
)

# Sent once to a PIVOT arm whose reply had neither a tool call nor text.
EMPTY_REPLY_NUDGE = (
    "Your last reply had no tool call and no text. If you have your answer, call "
    "submit_answer now; otherwise continue with your tools."
)


def truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    """Cut long text and say how much was dropped, so the model knows it is partial."""
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n...[truncated {len(text) - limit} characters]"


def project_conventions(cwd: Path) -> str:
    """Return the repo's AGENTS.md as a system-prompt section, or "" if there is none.

    AGENTS.md is where a repository writes down its rules for coding agents
    ("run make test", "add a docstring to every function", ...). Putting it in
    the system prompt means the model sees it before its first tool call.
    """
    path = cwd / "AGENTS.md"
    if not path.is_file():
        return ""
    try:
        text = path.read_text().strip()
    except (OSError, UnicodeDecodeError) as error:
        logger.info("could not read AGENTS.md: %s", error)
        return ""
    if not text:
        return ""
    logger.info("loaded AGENTS.md (%d characters)", len(text))
    return "\n\nProject conventions (from AGENTS.md):\n" + truncate(text, MAX_AGENTS_MD_CHARS)


async def stop_process_group(
    proc: asyncio.subprocess.Process, readers: list["asyncio.Task[str]"]
) -> None:
    """Kill a shell and every process it started, then stop reading its pipes.

    proc.kill() alone would only stop the shell and leave children (pytest,
    a server, ...) running. start_new_session=True gave them all one process
    group, so killpg stops the whole group. (Yewon's agent does the same.)
    """
    with contextlib.suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGKILL)
    await proc.wait()
    for reader in readers:
        reader.cancel()
    # return_exceptions=True: we expect CancelledError here and don't want it raised.
    await asyncio.gather(*readers, return_exceptions=True)


# Offered only to agents that are allowed to delegate (see tool_definitions).
DELEGATE_TOOL: FunctionToolParam = {
    "type": "function",
    "name": "delegate",
    "description": (
        "Give a self-contained subtask to a fresh subagent and return its final answer. "
        "The subagent has the same tools and working directory but none of your "
        "conversation, so describe the task fully. Use it for big, separate "
        "investigations whose tool output you do not need to see yourself."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "The complete subtask description"},
        },
        "required": ["task"],
        "additionalProperties": False,
    },
    "strict": True,
}


class MasonsSpecialAgent:
    """A model/tool loop with a whitelisted shell, file tools, skills and subagents."""

    def __init__(self, depth: int = 0, arm: Arm | None = None) -> None:
        # 0 for the agent the CLI starts; each delegate() call adds 1.
        self.depth = depth
        # None = the normal coding agent. An Arm = one PIVOT tool setup.
        self.arm = arm

    tools: list[FunctionToolParam] = [
        {
            "type": "function",
            "name": "shell",
            "description": "Run one shell command and return its exit code, stdout, and stderr.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The shell command to execute",
                    },
                },
                "required": ["command"],
                "additionalProperties": False,
            },
            "strict": True,
        },
        {
            "type": "function",
            "name": "read_file",
            "description": "Return the full text of a file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path to read"},
                },
                "required": ["path"],
                "additionalProperties": False,
            },
            "strict": True,
        },
        {
            "type": "function",
            "name": "write_file",
            "description": (
                "Create or overwrite a file with the given content. "
                "Missing parent directories are created."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path to write"},
                    "content": {"type": "string", "description": "The complete new file text"},
                },
                "required": ["path", "content"],
                "additionalProperties": False,
            },
            "strict": True,
        },
        {
            "type": "function",
            "name": "load_skill",
            "description": "Return the full text of one of the skills listed in your instructions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "The skill name, e.g. 'editing-large-files'",
                    },
                },
                "required": ["name"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    ]

    def tool_named(self, name: str) -> FunctionToolParam:
        """One of the coding tools above, looked up by name."""
        return next(tool for tool in self.tools if tool["name"] == name)

    def tool_definitions(self) -> list[FunctionToolParam]:
        """The tools this agent offers the model; subagents get no delegate tool."""
        if self.arm is not None:
            # A PIVOT arm: only that arm's tools, and never file writes or subagents.
            arm_tools: list[FunctionToolParam] = []
            if self.arm.shell:
                arm_tools.append(self.tool_named("shell"))
            if self.arm.steam_tool:
                arm_tools += [STEAM_PROPERTIES_TOOL, self.tool_named("load_skill")]
            if self.arm.pressure_tool:
                arm_tools.append(CONVERT_PRESSURE_TOOL)
            return [*arm_tools, SUBMIT_ANSWER_TOOL]
        if self.depth < MAX_DELEGATION_DEPTH:
            return [*self.tools, DELEGATE_TOOL]
        return self.tools

    def provider_settings(self, context: RunContext) -> UNCOpenAISettings:
        """Prefer the per-run model to the environment's configured deployment."""
        return UNCOpenAISettings.from_env(model=context.model)

    async def tool_shell(
        self,
        cmd: str,
        cwd: Path,
        whitelist: list[str] = ALLOWED_COMMANDS,
        isolate_python: bool = False,
    ) -> str:
        if not cmd.strip():
            return "[error] Empty command."
        # The PIVOT arms may send a multi-line `python3 - <<'EOF'` script. Then only
        # its first line goes through the one-line check below.
        heredoc = split_python_heredoc(cmd) if isolate_python else None
        checked_line = heredoc[0] if heredoc is not None else cmd
        # Checks every program in a pipeline and refuses `;`, `&&`, `$(...)`.
        refusal = shell_refusal(checked_line, set(whitelist))
        # The PIVOT arms also refuse installing or downloading packages.
        if refusal is None and isolate_python:
            refusal = pivot_shell_refusal(cmd)
        if refusal is not None:
            return f"[error] {refusal}"

        # i got this from https://docs.python.org/3/library/asyncio-subprocess.html#asyncio.create_subprocess_shell
        # start_new_session puts the shell and everything it starts (pytest, etc.)
        # in their own process group, so a timeout can stop all of them at once.
        proc = await asyncio.create_subprocess_shell(
            cmd,
            stdin=asyncio.subprocess.DEVNULL,  # nobody can type into it, so never wait for input
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=cwd,
            env=shell_environment(isolate_python=isolate_python),
            start_new_session=True,
        )
        assert proc.stdout is not None and proc.stderr is not None
        # Read both pipes at the same time while the command runs. Each stream
        # keeps at most MAX_SHELL_OUTPUT_BYTES (its start and its end), so a huge
        # stdout can never push the error message in stderr out.
        readers = [
            asyncio.create_task(read_bounded(proc.stdout, MAX_SHELL_OUTPUT_BYTES)),
            asyncio.create_task(read_bounded(proc.stderr, MAX_SHELL_OUTPUT_BYTES)),
        ]
        try:
            async with asyncio.timeout(SHELL_TIMEOUT_SECONDS):
                await proc.wait()
                stdout, stderr = await asyncio.gather(*readers)
        except (TimeoutError, asyncio.CancelledError) as error:
            # CancelledError happens when the whole run hits RUN_TIMEOUT_SECONDS
            # mid-command. Either way, stop the command and everything it started.
            await stop_process_group(proc, readers)
            if isinstance(error, asyncio.CancelledError):
                raise
            logger.info("shell %r timed out", cmd)
            return f"[error] The command timed out after {SHELL_TIMEOUT_SECONDS} seconds: {cmd}"

        logger.info("shell %r exited with %s", cmd, proc.returncode)
        # Always send the exit code and both streams.
        return f"[exit code {proc.returncode}]\n[stdout]\n{stdout}\n[stderr]\n{stderr}"

    def tool_read_file(self, raw_path: str, cwd: Path) -> str:
        try:
            path = check_path(raw_path, cwd)
            text = path.read_text()
        except (OSError, UnicodeDecodeError, ValueError) as error:
            return f"[error] Could not read {raw_path}: {error}"
        if len(text) <= MAX_OUTPUT_CHARS:
            return text
        # Rewriting a file from a cut-off copy would silently delete its end, so say so.
        return (
            truncate(text) + "\n[warning] This file is longer than shown. Do not rewrite it with "
            "write_file from this partial copy; read the rest with `sed -n` first."
        )

    def tool_write_file(self, raw_path: str, content: str, cwd: Path) -> str:
        try:
            path = check_path(raw_path, cwd, write=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        except (OSError, ValueError) as error:
            return f"[error] Could not write {raw_path}: {error}"
        return f"Wrote {len(content)} characters to {path}"

    async def tool_delegate(self, task: str, context: RunContext, tracer: RunTracer | None) -> str:
        """Run *task* in a fresh subagent and return its final answer."""
        # The model only sees this tool when allowed, but check anyway: the
        # model can still send a tool name it was not offered.
        if self.depth >= MAX_DELEGATION_DEPTH:
            return "[error] Subagents cannot delegate further; do the task yourself."
        logger.info("delegate (depth %d): %s", self.depth + 1, truncate(task, 200))
        subagent = MasonsSpecialAgent(depth=self.depth + 1)
        sub_provider = subagent.provider_settings(context)
        sub_tracer = RunTracer(model=sub_provider.model, write_trajectory=False)
        try:
            # Same cwd and limits (including --plan), but a brand-new conversation.
            answer = await subagent.run_traced(sub_provider, sub_tracer, task, context)
        finally:
            # Count the subagent's tokens even if it crashed part-way.
            if tracer is not None:
                tracer.add_subagent_usage(sub_tracer)
        return truncate(answer)

    async def handle_tool_call(
        self,
        action: ResponseFunctionToolCall,
        context: RunContext,
        tracer: RunTracer | None = None,
    ) -> str:
        """Run one tool call and always return text for the model, even on errors.

        *tracer* is the caller's tracer; delegate() adds the subagent's tokens to it.
        """
        cwd = context.cwd
        # action.arguments is a JSON string like '{"command": "ls"}', not a dict.
        try:
            parsed: object = json.loads(action.arguments)
        except json.JSONDecodeError:
            return "[error] Tool arguments were not valid JSON."
        if not isinstance(parsed, dict):
            return "[error] Tool arguments must be a JSON object."
        # JSON object keys are always strings; the values are checked one by one below.
        args = cast(dict[str, object], parsed)

        if self.arm is not None:
            return await self.handle_arm_tool_call(action.name, args, context, tracer)

        command = args.get("command")
        path = args.get("path")
        content = args.get("content")
        name = args.get("name")
        task = args.get("task")

        if action.name == "shell":
            if not isinstance(command, str):
                return "[error] shell needs a 'command' string."
            if context.plan_only:
                refusal = plan_mode_refusal(command)
                if refusal is not None:
                    logger.info("shell %r refused: %s", command, refusal)
                    return f"[error] {refusal}"
            return await self.tool_shell(command, cwd=cwd)
        if action.name == "read_file":
            if not isinstance(path, str):
                return "[error] read_file needs a 'path' string."
            logger.info("read_file %s", path)
            return self.tool_read_file(path, cwd)
        if action.name == "write_file":
            if not isinstance(path, str) or not isinstance(content, str):
                return "[error] write_file needs 'path' and 'content' strings."
            if context.plan_only:
                logger.info("write_file %s refused: plan mode", path)
                return "[error] write_file is disabled in --plan mode (read-only)."
            logger.info("write_file %s (%d characters)", path, len(content))
            return self.tool_write_file(path, content, cwd)
        if action.name == "load_skill":
            if not isinstance(name, str):
                return "[error] load_skill needs a 'name' string."
            logger.info("load_skill %s", name)
            return load_skill(name)
        if action.name == "delegate":
            if not isinstance(task, str) or not task.strip():
                return "[error] delegate needs a non-empty 'task' string."
            return await self.tool_delegate(task, context, tracer)
        logger.info("unknown tool %s", action.name)
        return f"[error] Unknown tool: {action.name}"

    async def handle_arm_tool_call(
        self,
        name: str,
        args: dict[str, object],
        context: RunContext,
        tracer: RunTracer | None,
    ) -> str:
        """Run one tool call for a PIVOT arm. Tools the arm doesn't offer are refused."""
        offered = {tool["name"] for tool in self.tool_definitions()}
        if name not in offered:
            logger.info("tool %s refused: not in arm %s", name, self.arm)
            return f"[error] {name} is not available in this arm."
        if name == "submit_answer":
            submission = submit_answer(args, context.cwd)
            logger.info("submit_answer: %s", submission.message)
            if submission.ok and tracer is not None:
                tracer.extra["submitted"] = submission.answer
            return submission.message
        if name == "shell":
            command = args.get("command")
            if not isinstance(command, str):
                return "[error] shell needs a 'command' string."
            return await self.tool_shell(
                command, cwd=context.cwd, whitelist=PIVOT_ALLOWED_COMMANDS, isolate_python=True
            )
        if name == "steam_properties":
            logger.info("steam_properties %s", json.dumps(args))
            return run_steam_properties(args)
        if name == "convert_pressure":
            logger.info("convert_pressure %s", json.dumps(args))
            return run_convert_pressure(args)
        # load_skill: only the PIVOT skills folder (the steam-properties doc).
        skill = args.get("name")
        if not isinstance(skill, str):
            return "[error] load_skill needs a 'name' string."
        logger.info("load_skill %s", skill)
        return load_skill(skill, PIVOT_SKILLS_DIR)

    def system_prompt(self, context: RunContext) -> str:
        """The instructions sent with every model call."""
        if self.arm is not None:
            # Identical for every arm except the final, arm-specific paragraph.
            return BASE_PROMPT + self.arm.help_text()
        instructions = SYSTEM_PROMPT.format(commands=", ".join(ALLOWED_COMMANDS))
        instructions += skills_prompt(SKILLS_DIR)
        instructions += project_conventions(context.cwd)
        if context.plan_only:
            instructions += PLAN_MODE_PROMPT.format(commands=", ".join(sorted(READ_ONLY_COMMANDS)))
        return instructions

    async def run(self, instruction: str, context: RunContext) -> str:
        configure_logging()
        UNC_provider = self.provider_settings(context)
        tracer = RunTracer(model=UNC_provider.model)
        return await self.run_traced(UNC_provider, tracer, instruction, context)

    async def run_traced(
        self,
        UNC_provider: UNCOpenAISettings,
        tracer: RunTracer,
        instruction: str,
        context: RunContext,
    ) -> str:
        """Run the task with a tracer chosen by the caller (run() or tool_delegate())."""
        instructions = self.system_prompt(context)
        tracer.record_instruction(instruction)
        if self.arm is not None:
            tracer.extra["arm"] = self.arm.name
            tracer.extra["nudges"] = 0
            # The leak check: could this run's shell import a steam library?
            # Recorded for every PIVOT run, so the analysis can drop leaky runs.
            reachable = await steam_libraries_reachable(context.cwd)
            tracer.extra["steam_libraries_reachable"] = reachable
            if reachable:
                logger.info("WARNING: the shell can import %s", reachable)

        # `finally` runs even if the API call or a tool crashes, so the token
        # totals still reach Harbor for failed runs.
        try:
            return await self.run_loop(UNC_provider, instructions, instruction, context, tracer)
        finally:
            tracer.finish()

    async def run_loop(
        self,
        UNC_provider: UNCOpenAISettings,
        instructions: str,
        instruction: str,
        context: RunContext,
        tracer: RunTracer,
    ) -> str:
        """Run the model/tool loop, stopping if the whole run takes too long."""
        try:
            async with asyncio.timeout(RUN_TIMEOUT_SECONDS):
                return await self.model_tool_loop(
                    UNC_provider, instructions, instruction, context, tracer
                )
        except TimeoutError:
            logger.info("stopping: run went over %s seconds", RUN_TIMEOUT_SECONDS)
            tracer.stop_reason = "time_limit"
            return f"Stopped: the run went over its {RUN_TIMEOUT_SECONDS}-second time limit."

    async def model_tool_loop(
        self,
        UNC_provider: UNCOpenAISettings,
        instructions: str,
        instruction: str,
        context: RunContext,
        tracer: RunTracer,
    ) -> str:
        # The Dec 2 follow-up arms ask for a patient client; every other run keeps the
        # original 30 s timeout with no retries.
        patient = self.arm is not None and self.arm.patient_api
        client = (
            UNC_provider.create_async_client(timeout=120.0, max_retries=2)
            if patient
            else UNC_provider.create_async_client()
        )
        async with client as UNC_client:
            items: list[Any] = [{"role": "user", "content": instruction}]
            # `or` falls back to the default when the flag was not given (None).
            default_turns = MAX_LOOPS if self.arm is None else PIVOT_MAX_TURNS
            max_turns = context.max_turns or default_turns
            tool_calls_made = 0
            # PIVOT arms get ONE reminder after an empty reply (see below).
            nudges_left = 1 if self.arm is not None else 0
            submit_nudges_left = 1 if self.arm is not None and self.arm.submit_nudge else 0
            # Arm B3v only: the first valid submission is provisional (see VERIFY_REQUEST).
            verifies_left = 1 if self.arm is not None and self.arm.verify_submit else 0
            provisional = False  # True once a provisional answer has been written

            for _turn in range(max_turns):
                UNC_client_response: Response = await UNC_client.responses.create(
                    model=UNC_provider.model,
                    input=items,
                    store=False,
                    tools=self.tool_definitions(),
                    background=False,
                    instructions=instructions,
                    max_output_tokens=MAX_OUTPUT_TOKENS,
                    # One tool call per reply keeps each step easy to follow in the trace.
                    parallel_tool_calls=False,
                    # With store=False the server keeps nothing, so ask for the model's
                    # (encrypted) reasoning back and replay it next turn. Without it the
                    # model forgets its own reasoning between tool calls. (Yewon's agent
                    # does the same.)
                    include=["reasoning.encrypted_content"],
                )
                tracer.record_response(UNC_client_response)

                # A reply cut off by max_output_tokens (or failed) may hold a
                # half-written tool call, so don't run it. (Status checks from Yewon's
                # agent.) Test fakes leave status as None, which is treated as fine.
                status = UNC_client_response.status
                if status not in (None, "completed"):
                    logger.info("stopping: model reply status=%s", status)
                    tracer.stop_reason = "incomplete_reply"
                    return f"Stopped: the model reply did not complete (status={status})."

                actions: list[ResponseFunctionToolCall] = []
                for action in UNC_client_response.output:
                    if isinstance(action, ResponseFunctionToolCall):
                        actions.append(action)

                # no pending actions, so were done!
                if not actions:
                    if provisional:
                        # B3v: the model stopped after its provisional answer, which stands.
                        logger.info("no resubmission after the check; provisional answer stands")
                        tracer.stop_reason = "submitted"
                        return UNC_client_response.output_text or "Provisional answer stands."
                    if not UNC_client_response.output_text.strip() and nudges_left > 0:
                        # Seen in the first live A1 trial: the model computed the right
                        # number, then replied with nothing. One logged reminder gives
                        # it a chance to submit instead of losing the answer.
                        nudges_left -= 1
                        tracer.extra["nudges"] = 1
                        logger.info("empty model reply; sending one reminder")
                        items += UNC_client_response.output
                        items.append({"role": "user", "content": EMPTY_REPLY_NUDGE})
                        continue
                    if not UNC_client_response.output_text.strip():
                        kinds = [getattr(item, "type", "?") for item in UNC_client_response.output]
                        logger.info("stopping: empty model reply (output items: %s)", kinds)
                        tracer.stop_reason = "empty_reply"
                        return "Stopped: the model returned neither a tool call nor an answer."
                    if submit_nudges_left > 0:
                        # Follow-up arms only: one reminder to record the text answer.
                        submit_nudges_left -= 1
                        tracer.extra["submit_nudges"] = 1
                        logger.info("text answer without submit_answer; sending one reminder")
                        items += UNC_client_response.output
                        items.append({"role": "user", "content": TEXT_ANSWER_NUDGE})
                        continue
                    # For an arm this means it answered in text without submit_answer.
                    tracer.stop_reason = "answered" if self.arm is None else "no_submission"
                    return UNC_client_response.output_text

                items += UNC_client_response.output

                # Every function_call needs a function_call_output with the same call_id.
                for action in actions:
                    limit = context.max_tool_calls
                    if limit is not None and tool_calls_made >= limit:
                        logger.info("stopping: reached --max-tool-calls %d", limit)
                        tracer.stop_reason = "tool_call_limit"
                        return f"Stopped: reached the limit of {limit} tool calls."
                    tool_calls_made += 1
                    # redact() blanks out API keys before the model, the ATIF
                    # file or the logs can see them (e.g. after `cat .env`).
                    output = redact(await self.handle_tool_call(action, context, tracer))
                    submitted = action.name == "submit_answer" and output.startswith(
                        SUBMITTED_PREFIX
                    )
                    if submitted and verifies_left > 0:
                        # B3v: keep the answer file, but ask for one check before ending.
                        verifies_left -= 1
                        provisional = True
                        submitted = False
                        tracer.extra["verify_first"] = tracer.extra.get("submitted")
                        logger.info("provisional answer; asking for one check")
                        output = VERIFY_REQUEST.format(answer=output.removeprefix(SUBMITTED_PREFIX))
                    tracer.record_tool_result(action.call_id, output, action.name)
                    items += [
                        {
                            "type": "function_call_output",
                            "call_id": action.call_id,
                            "output": output,
                        }
                    ]
                    # A valid submit_answer ends the run: the answer file is written,
                    # so another model call would only cost tokens.
                    if submitted:
                        tracer.stop_reason = "submitted"
                        return output

        # B3v: out of turns after a provisional answer, which is still on disk and graded.
        tracer.stop_reason = "submitted" if provisional else "turn_limit"
        return f"Could not finish the task in {max_turns} model calls."
