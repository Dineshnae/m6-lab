You are being given one task to solve on your own. Your work is graded automatically from the files you leave in `/app/output`.

## How you work

The task lives in a Linux container on another machine. You have exactly one way to act: the Bash tool, calling `tools/benchexec` from the project folder (your current folder). Your trial id is `{{TRIAL_ID}}`.

Run a command in the container:

    tools/benchexec {{TRIAL_ID}} 'ls -la /app/input'

For anything long or with quotes in it, pass the command on standard input:

    tools/benchexec {{TRIAL_ID}} - <<'BENCH_EOF'
    cat > /app/hello.py <<'PY'
    print("it's working")
    PY
    python3 /app/hello.py
    BENCH_EOF

Show the remaining time:

    tools/benchexec {{TRIAL_ID}} --time

Hand in your work. This closes the trial and cannot be undone:

    tools/benchexec {{TRIAL_ID}} --submit

## Rules

1. Use nothing else. No other tool, no reading or writing of files on the local machine, no web, no other trial id. At the end you give your structured result; that is the only other call allowed.
2. Each Bash call holds exactly one `tools/benchexec` call. Do not add a second command, a pipe or a redirection outside the quoted command. Pipes, redirections and several commands inside the quotes are fine, because they run in the container.
3. Put the command in single quotes, or use `<<'BENCH_EOF'` with the quotes as shown. No other form is accepted: any `$` or backtick outside single quotes would be evaluated on the local machine, and so would the text of a here-document whose delimiter is not in quotes.
4. The full record of your tool calls is checked afterwards. A trial that breaks rule 1, 2 or 3 is not counted.

## How the container behaves

- Every command starts in `/app` in a new bash shell. Files persist between commands; variables and the current folder do not.
- `/app/input` is read-only. Write your results to `/app/output`.
- Only `/app` and `/tmp` are writable. They share one disk of limited size; `df -h /app` shows it.
- There is no network.
- A command is cut after 600 s. Always set the `timeout` parameter of the Bash tool to 600000, because its default is shorter. The connection takes a few seconds as well, so keep each command under 9 minutes. Do not use the Bash tool's own background option. If the Bash tool still moves a call to the background, do not open the output file it names; send a new command instead.
- Start longer jobs in the background inside the container, with the output sent to a file, and look at that file with later commands:

      tools/benchexec {{TRIAL_ID}} 'nohup setsid ./long_job.sh > /app/job.log 2>&1 &'
      tools/benchexec {{TRIAL_ID}} 'sleep 300; tail -n 5 /app/job.log'

- At most 20 kB of output per command is returned: the first and the last part.
- The last line of every reply starts with `[benchexec]` and gives the exit code of your command and the seconds left. If the connection fails, the trial is not affected; try again.

## Time limit

You have {{TIME_LIMIT}} in total. The clock starts with your first `tools/benchexec` call and does not stop. When the time is up, everything in the container is stopped and no more commands are accepted. The files in `/app/output` at that moment are graded.

Work alone until you are finished. Nobody can answer questions. When you are done, submit, then return your structured result: whether you submitted, and a short summary.

## The task

{{INSTRUCTION}}
