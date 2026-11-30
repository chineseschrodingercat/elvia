# Archive reader preview

Use Node.js for bundled KaTeX typesetting. Run this from the repository root after `uv sync --locked`. Choose a separate
directory for the demo database. Reusing that directory keeps local submissions.

```powershell
uv run --no-sync python -m website.archive_preview.server --data "$env:LOCALAPPDATA/ELVIA/archive-reader-preview"
```

Open [the preview menu](http://127.0.0.1:8874/preview) for the reader, author
workspace and review queue. The four loopback ports starting at 8874 stand in
for signed-in roles on this computer. This preview has no mail worker.

The Wei case uses the public author statement and the versioned NeurIPS record.
The assessment shown on the locally approved author revision is Minhao's
selection for this preview. The two synthetic cases demonstrate version
selection and first-time submission. All edits and decisions stay in the demo
database.

The published paper directory is available at `/papers`. The reader prepares
MathML from the bound research records at startup. Opening a proof uses the
math already in the document. Citations and full AI context are available on
their own links.

With an existing local demo running, add `--reader-port 8884` to the command
and specify that demo's data directory to open a read-only reader alongside
it. The author and administrator links continue to use the existing workspaces.
