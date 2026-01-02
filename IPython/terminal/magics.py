"""Extra magics for terminal use."""

# Copyright (c) IPython Development Team.
# Distributed under the terms of the Modified BSD License.


import asyncio
from logging import error
import os
import sys
import threading
import time

from IPython.core.error import TryNext, UsageError
from IPython.core.magic import Magics, magics_class, line_magic
from IPython.lib.clipboard import ClipboardEmpty
from IPython.testing.skipdoctest import skip_doctest
from IPython.utils.text import SList, strip_email_quotes
from IPython.utils import py3compat

def get_pasted_lines(sentinel, l_input=py3compat.input, quiet=False):
    """ Yield pasted lines until the user enters the given sentinel value.
    """
    if not quiet:
        print("Pasting code; enter '%s' alone on the line to stop or use Ctrl-D." \
              % sentinel)
        prompt = ":"
    else:
        prompt = ""
    while True:
        try:
            l = l_input(prompt)
            if l == sentinel:
                return
            else:
                yield l
        except EOFError:
            print('<EOF>')
            return


@magics_class
class TerminalMagics(Magics):
    def __init__(self, shell):
        super(TerminalMagics, self).__init__(shell)

    def store_or_execute(self, block, name, store_history=False):
        """ Execute a block, or store it in a variable, per the user's request.
        """
        if name:
            # If storing it for further editing
            self.shell.user_ns[name] = SList(block.splitlines())
            print("Block assigned to '%s'" % name)
        else:
            b = self.preclean_input(block)
            self.shell.user_ns['pasted_block'] = b
            self.shell.using_paste_magics = True
            try:
                self.shell.run_cell(b, store_history)
            finally:
                self.shell.using_paste_magics = False

    def preclean_input(self, block):
        lines = block.splitlines()
        while lines and not lines[0].strip():
            lines = lines[1:]
        return strip_email_quotes('\n'.join(lines))

    def rerun_pasted(self, name='pasted_block'):
        """ Rerun a previously pasted command.
        """
        b = self.shell.user_ns.get(name)

        # Sanity checks
        if b is None:
            raise UsageError('No previous pasted block available')
        if not isinstance(b, str):
            raise UsageError(
                "Variable 'pasted_block' is not a string, can't execute")

        print("Re-executing '%s...' (%d chars)"% (b.split('\n',1)[0], len(b)))
        self.shell.run_cell(b)

    @line_magic
    def autoindent(self, parameter_s = ''):
        """Toggle autoindent on/off (deprecated)"""
        self.shell.set_autoindent()
        print("Automatic indentation is:",['OFF','ON'][self.shell.autoindent])

    @skip_doctest
    @line_magic
    def cpaste(self, parameter_s=''):
        """Paste & execute a pre-formatted code block from clipboard.

        You must terminate the block with '--' (two minus-signs) or Ctrl-D
        alone on the line. You can also provide your own sentinel with '%paste
        -s %%' ('%%' is the new sentinel for this operation).

        The block is dedented prior to execution to enable execution of method
        definitions. '>' and '+' characters at the beginning of a line are
        ignored, to allow pasting directly from e-mails, diff files and
        doctests (the '...' continuation prompt is also stripped).  The
        executed block is also assigned to variable named 'pasted_block' for
        later editing with '%edit pasted_block'.

        You can also pass a variable name as an argument, e.g. '%cpaste foo'.
        This assigns the pasted block to variable 'foo' as string, without
        dedenting or executing it (preceding >>> and + is still stripped)

        '%cpaste -r' re-executes the block previously entered by cpaste.
        '%cpaste -q' suppresses any additional output messages.

        Do not be alarmed by garbled output on Windows (it's a readline bug).
        Just press enter and type -- (and press enter again) and the block
        will be what was just pasted.

        Shell escapes are not supported (yet).

        See Also
        --------
        paste : automatically pull code from clipboard.

        Examples
        --------
        ::

          In [8]: %cpaste
          Pasting code; enter '--' alone on the line to stop.
          :>>> a = ["world!", "Hello"]
          :>>> print(" ".join(sorted(a)))
          :--
          Hello world!

        ::
          In [8]: %cpaste
          Pasting code; enter '--' alone on the line to stop.
          :>>> %alias_magic t timeit
          :>>> %t -n1 pass
          :--
          Created `%t` as an alias for `%timeit`.
          Created `%%t` as an alias for `%%timeit`.
          354 ns ± 224 ns per loop (mean ± std. dev. of 7 runs, 1 loop each)
        """
        opts, name = self.parse_options(parameter_s, 'rqs:', mode='string')
        if 'r' in opts:
            self.rerun_pasted()
            return

        quiet = ('q' in opts)

        sentinel = opts.get('s', u'--')
        block = '\n'.join(get_pasted_lines(sentinel, quiet=quiet))
        self.store_or_execute(block, name, store_history=True)

    @line_magic
    def paste(self, parameter_s=''):
        """Paste & execute a pre-formatted code block from clipboard.

        The text is pulled directly from the clipboard without user
        intervention and printed back on the screen before execution (unless
        the -q flag is given to force quiet mode).

        The block is dedented prior to execution to enable execution of method
        definitions. '>' and '+' characters at the beginning of a line are
        ignored, to allow pasting directly from e-mails, diff files and
        doctests (the '...' continuation prompt is also stripped).  The
        executed block is also assigned to variable named 'pasted_block' for
        later editing with '%edit pasted_block'.

        You can also pass a variable name as an argument, e.g. '%paste foo'.
        This assigns the pasted block to variable 'foo' as string, without
        executing it (preceding >>> and + is still stripped).

        Options:

          -r: re-executes the block previously entered by cpaste.

          -q: quiet mode: do not echo the pasted text back to the terminal.

        IPython statements (magics, shell escapes) are not supported (yet).

        See Also
        --------
        cpaste : manually paste code into terminal until you mark its end.
        """
        opts, name = self.parse_options(parameter_s, 'rq', mode='string')
        if 'r' in opts:
            self.rerun_pasted()
            return
        try:
            block = self.shell.hooks.clipboard_get()
        except TryNext as clipboard_exc:
            message = getattr(clipboard_exc, 'args')
            if message:
                error(message[0])
            else:
                error('Could not get text from the clipboard.')
            return
        except ClipboardEmpty as e:
            raise UsageError("The clipboard appears to be empty") from e

        # By default, echo back to terminal unless quiet mode is requested
        if 'q' not in opts:
            sys.stdout.write(self.shell.pycolorize(block))
            if not block.endswith("\n"):
                sys.stdout.write("\n")
            sys.stdout.write("## -- End pasted text --\n")

        self.store_or_execute(block, name, store_history=True)

    # Class-level: add a '%cls' magic only on Windows
    if sys.platform == 'win32':
        @line_magic
        def cls(self, s):
            """Clear screen.
            """
            os.system("cls")

    @line_magic
    def cc(self, parameter_s=""):
        """Generate code with a Claude agent and insert it for editing."""
        instruction = parameter_s.strip()
        if not instruction:
            raise UsageError("Usage: %cc <instruction>")

        prompt = self._cc_build_prompt(instruction)
        try:
            result = self._cc_run_with_progress(prompt)
            code = self._cc_normalize_code(self._cc_extract_text(result))
            if not code:
                raise RuntimeError("empty response from agent")
        except Exception as exc:
            error_comment = f"# %cc error: {self._cc_compact_error(str(exc))}"
            self.shell.set_next_input(error_comment, replace=True)
            return

        self.shell.set_next_input(code, replace=True)

    def _cc_build_prompt(self, user_prompt):
        context_lines = self._cc_collect_context()
        context = "\n".join(context_lines)

        instructions = "You are producing python code for a REPL. Reply to the User Prompt below with only python code (multi-line allowed)."
        if context:
            instructions = instructions + "Always use the provided context to maximally simplify your response"

        prompt = f"## Instructions\n{instructions}\n\n## User Prompt\n{user_prompt}"
        if context:
            prompt = f"## Context\n{context}\n\n" + prompt

        return prompt

    def _cc_collect_context(self, limit=50):
        lines = [f"CWD: {os.getcwd()}"]
        entries = self.shell.history_manager.get_tail(
            n=limit,
            raw=True,
            output=False,
            include_latest=False,
        )
        for _session, _line, entry in entries:
            if not entry:
                continue
            cleaned = entry.strip()
            if not cleaned or cleaned.startswith("%cc"):
                continue
            cleaned = cleaned.replace("\n", "\n... ")
            lines.append(f">>> {cleaned}")
        return lines

    def _cc_run_with_progress(self, prompt):
        result_holder = {}
        error_holder = {}

        def _target():
            try:
                result_holder["value"] = self._cc_invoke_agent(prompt)
            except Exception as exc:
                error_holder["error"] = exc

        thread = threading.Thread(target=_target, daemon=True)
        thread.start()
        self._cc_print_progress(thread)
        if "error" in error_holder:
            raise error_holder["error"]
        return result_holder.get("value")

    def _cc_print_progress(self, thread):
        dots = 0
        prefix = "# cc: "
        while thread.is_alive():
            dots = (dots % 3) + 1
            sys.stdout.write("\r" + prefix + ("." * dots))
            sys.stdout.flush()
            time.sleep(1)
        if dots:
            clear_len = len(prefix) + 3
            sys.stdout.write("\r" + (" " * clear_len) + "\r")
            sys.stdout.flush()

    def _cc_invoke_agent(self, prompt):
        try:
            from claude_agent_sdk import ClaudeAgentOptions, query
        except Exception as exc:
            raise RuntimeError("claude-agent-sdk is not available") from exc

        stderr_lines = []

        def _stderr_cb(text):
            stderr_lines.append(text)

        async def _runner():
            options = ClaudeAgentOptions(
                cwd=os.getcwd(),
                model="sonnet",
                stderr=_stderr_cb,
            )
            text_parts = []
            async for message in query(prompt=prompt, options=options):
                if not self._cc_is_assistant_message(message):
                    continue
                text = self._cc_extract_text(message)
                if text:
                    text_parts.append(text)
            return "".join(text_parts)

        try:
            return asyncio.run(_runner())
        except Exception as exc:
            stderr_text = "".join(stderr_lines).strip()
            if stderr_text:
                raise RuntimeError(f"{exc} (stderr: {stderr_text})") from exc
            raise

    def _cc_extract_text(self, result):
        if isinstance(result, str):
            return result
        if isinstance(result, dict):
            for key in ("code", "text", "content", "output"):
                if key in result:
                    return self._cc_flatten_content(result[key])
        for attr in ("code", "text", "content", "output"):
            if hasattr(result, attr):
                return self._cc_flatten_content(getattr(result, attr))
        return ""

    def _cc_flatten_content(self, content):
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, str):
                    parts.append(item)
                elif isinstance(item, dict):
                    if "text" in item:
                        parts.append(item["text"])
                    elif "content" in item:
                        parts.append(str(item["content"]))
                    else:
                        parts.append(str(item))
                else:
                    if hasattr(item, "text"):
                        parts.append(getattr(item, "text"))
                    elif hasattr(item, "content"):
                        parts.append(str(getattr(item, "content")))
                    else:
                        parts.append(str(item))
            return "".join(parts)
        return str(content)

    def _cc_normalize_code(self, text):
        code = text.strip()
        if "```" in code:
            code = self._cc_extract_fenced(code)
        elif "`" in code and "\n" not in code:
            code = self._cc_extract_inline_code(code)
        return code.rstrip()

    def _cc_extract_fenced(self, text):
        lines = text.splitlines()
        in_block = False
        block = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("```"):
                if in_block:
                    break
                in_block = True
                continue
            if in_block:
                block.append(line)
        if block:
            return "\n".join(block).strip("\n")
        return text.strip()

    def _cc_extract_inline_code(self, text):
        first = text.find("`")
        if first == -1:
            return text
        second = text.find("`", first + 1)
        if second == -1:
            return text
        return text[first + 1 : second].strip()

    def _cc_compact_error(self, text):
        return " ".join(text.split())

    def _cc_is_assistant_message(self, message):
        if isinstance(message, dict):
            return "content" in message
        return hasattr(message, "content")
